"""Source-cell checks and immutable review records; never infer human approval."""
from dataclasses import replace
from datetime import datetime
from decimal import Decimal, InvalidOperation
import re

from industry_core.date_policy import SHANGHAI, instant
from industry_core.errors import GateError, InputError
from industry_core.run_context import canonical_bytes, digest_bytes, file_hash, read_json, within
from industry_core.schemas import MetricReviewRecord, SCHEMA_VERSION


def review_input_hash(fact, source, catalog_hash):
    value = fact.to_dict()
    for key in ('quality_status', 'comparison_status'):
        value.pop(key)
    return digest_bytes(canonical_bytes({'fact': value, 'source': source.to_dict(), 'catalog_sha256': catalog_hash}))


def load_reviews(path):
    data = read_json(path)
    if data.get('schema_version') != SCHEMA_VERSION or not isinstance(data.get('records'), list):
        raise InputError('Financial reviews require a V2 records list')
    return parse_reviews(data['records'])


def parse_reviews(rows):
    records = [r if isinstance(r, MetricReviewRecord) else MetricReviewRecord.from_dict(r) for r in rows]
    if len({r.review_record_id for r in records}) != len(records):
        raise InputError('Duplicate financial review record ID')
    return records


def _index(value):
    if type(value) is not int or value < 0:
        raise InputError('Table indices must be nonnegative integers')
    return value


def _cell(source, locator, root):
    path = within(root, source.local_path)
    if file_hash(path) != source.sha256:
        raise GateError('Financial review original hash mismatch')
    metadata = source.to_dict()
    kind = locator.get('type')
    named = {}
    if kind == 'csv' and source.media_type in {'text/csv', 'text/tab-separated-values'}:
        from ingestion.real_parsers import read_csv
        paragraphs = read_csv(path, metadata)['paragraphs']
        matching = [p for p in paragraphs if p['locator']['row_start'] == locator.get('row_start')]
        if len(matching) != 1 or locator.get('column') not in matching[0]['cells']:
            raise GateError('Financial CSV cell does not exist')
        named = matching[0]['cells']
        text, context = named[locator['column']], matching[0]['text']
    elif kind == 'html' and source.media_type in {'text/html', 'application/xhtml+xml'}:
        from ingestion.real_parsers import read_html
        tables = read_html(path, metadata)['tables']
        try:
            table = tables[_index(locator.get('table_index'))]
            text = table['rows'][_index(locator.get('row_index'))][_index(locator.get('column_index'))]
        except IndexError as exc:
            raise GateError('Financial HTML cell does not exist') from exc
        context = ' '.join(str(c or '') for row in table['rows'] for c in row)
    elif kind == 'pdf' and source.media_type == 'application/pdf':
        import pymupdf
        page_number = locator.get('physical_page')
        if type(page_number) is not int or page_number < 1:
            raise InputError('Financial PDF cell needs its physical page')
        try:
            with pymupdf.open(path) as document:
                page = document[page_number - 1]
                tables = page.find_tables().tables
                table = tables[_index(locator.get('table_index'))]
                if locator.get('bbox') is not None and list(table.bbox) != list(locator['bbox']):
                    raise GateError('Financial table bounding box changed')
                text = table.extract()[_index(locator.get('row_index'))][_index(locator.get('column_index'))]
                context = page.get_text()
        except (IndexError, RuntimeError) as exc:
            raise GateError('Financial PDF cell does not exist') from exc
    else:
        raise GateError('Verified financial facts require an actual supported table cell')
    if text is None or not str(text).strip():
        raise GateError('The source financial cell is empty')
    return str(text), str(context), named


def check_observation(fact, source, catalog, *, data_root):
    from .calculations import fact_period, period_label
    if fact.company_id not in source.company_ids or (fact.source_document_id, fact.source_document_version) != (source.document_id, source.document_version):
        raise GateError('Financial fact company/source mismatch')
    if source.authenticity_status != 'verified' or source.source_status not in {'validated', 'archived'}:
        raise GateError('Financial original is not validated')
    normalized = catalog.normalize(fact.metric_code, fact.value_raw, fact.unit_raw, fact.currency_raw)
    if (fact.value_normalized, fact.unit_normalized, fact.currency_normalized) != normalized[:3] or fact.value_raw is None:
        raise GateError('Financial normalized value/unit/currency disagrees with catalog')
    if fact.value_type not in catalog.metric(fact.metric_code)['value_types']:
        raise GateError('Financial value type disagrees with catalog')
    text, context, named = _cell(source, fact.source_locator, data_root)
    number = text.strip().replace(',', '').replace('，', '').replace('%', '').replace('％', '').replace(' ', '').replace('\n', '')
    if number.startswith(('(', '（')) and number.endswith((')', '）')):
        number = '-' + number[1:-1]
    try:
        numeric = Decimal(number)
    except InvalidOperation as exc:
        raise GateError('Financial source cell is not an unambiguous number') from exc
    if not numeric.is_finite() or numeric != fact.value_raw:
        raise GateError('Financial source cell value differs from the supplied raw value')
    expected = {'company': (('company_id', 'company'), fact.company_id), 'metric': (('metric_code',), fact.metric_code),
                'unit': (('unit',), fact.unit_raw), 'currency': (('currency',), fact.currency_raw or ''),
                'period': (('period',), period_label(*fact_period(fact))),
                'scope': (('scope', 'statement_scope'), fact.statement_scope)}
    quotes = dict(fact.source_locator.get('context_quotes') or {})
    for field, (columns, value) in expected.items():
        column = next((k for k in columns if k in named), None)
        if column is not None:
            if str(named[column]).strip() != str(value):
                raise GateError('Financial source ' + field + ' differs from the supplied metadata')
        elif field == 'currency' and not fact.currency_raw:
            continue
        else:
            quote = quotes.get(field)
            if not isinstance(quote, str) or not quote.strip() or ' '.join(quote.split()) not in ' '.join(context.split()):
                raise GateError('Financial ' + field + ' context needs an exact original quote')
    return {'value_text': text, 'numeric_value': str(numeric), 'locator': dict(fact.source_locator),
            'context_sha256': digest_bytes(context.encode('utf-8')), 'metadata_fields_checked': sorted(expected),
            'semantic_scope_confirmation': 'requires_actual_human_review'}


def create_review(fact, source, catalog, catalog_hash, *, data_root, label, reviewer_type, reviewer_id, comment):
    if label not in {'verified', 'rejected'} or reviewer_type != 'human':
        raise InputError('This registration path is for an actual human decision only')
    if not reviewer_id.strip() or not comment.strip():
        raise InputError('An actual reviewer ID and reason are required')
    if file_hash(within(data_root, source.local_path)) != source.sha256:
        raise GateError('Financial original changed')
    observation = check_observation(fact, source, catalog, data_root=data_root) if label == 'verified' else {'decision': 'human_rejected'}
    reviewed_at = datetime.now(SHANGHAI).isoformat()
    identity = [review_input_hash(fact, source, catalog_hash), label, reviewer_id, reviewed_at]
    return MetricReviewRecord('metric_review_' + digest_bytes(canonical_bytes(identity))[:24], fact.metric_id, identity[0], source.sha256,
                              catalog_hash, label, reviewer_type, reviewer_id, comment, reviewed_at, observation)


def apply_metric_reviews(facts, sources, records, *, catalog, catalog_hash, data_root):
    records = parse_reviews(records)
    source_map = {(s.document_id, s.document_version): s for s in sources}
    if {r.metric_id for r in records} - {f.metric_id for f in facts}:
        raise GateError('Financial reviews reference metrics outside this input version')
    output, assessments = [], []
    for fact in facts:
        source = source_map[(fact.source_document_id, fact.source_document_version)]
        eligible = [r for r in records if r.metric_id == fact.metric_id and r.reviewer_type == 'human'
                    and r.input_hash == review_input_hash(fact, source, catalog_hash)
                    and r.source_sha256 == source.sha256 and r.catalog_sha256 == catalog_hash]
        eligible.sort(key=lambda r: (instant(r.reviewed_at, 'time'), r.review_record_id))
        if eligible:
            latest_time = instant(eligible[-1].reviewed_at, 'time')
            if len({r.label for r in eligible if instant(r.reviewed_at, 'time') == latest_time}) > 1:
                raise GateError('Conflicting financial decisions at the same timestamp')
        status, record_id, observation = 'unverified', None, None
        if eligible:
            current = eligible[-1]
            record_id = current.review_record_id
            status = current.label
            if status == 'verified':
                observation = check_observation(fact, source, catalog, data_root=data_root)
                if canonical_bytes(observation) != canonical_bytes(current.observation):
                    raise GateError('Financial review observation differs from the canonical source cell')
        output.append(replace(fact, quality_status=status))
        assessments.append({'metric_id': fact.metric_id, 'quality_status': status, 'applied_review_id': record_id,
                            'input_hash': review_input_hash(fact, source, catalog_hash), 'observation': observation,
                            'stale_review_ids': [r.review_record_id for r in records if r.metric_id == fact.metric_id and r not in eligible]})
    checked = sum(f.quality_status in {'verified', 'rejected'} for f in output)
    verified = sum(f.quality_status == 'verified' for f in output)
    return output, {'status': 'review_records_applied', 'metrics': assessments, 'verified_count': verified,
                    'human_reviewed_count': checked, 'human_value_check_coverage': checked / len(facts) if facts else None,
                    'human_original_value_accuracy': verified / checked if checked else None}
