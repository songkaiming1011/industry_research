"""Canonical acceptance decisions over one immutable run and frozen profile limits."""
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
import base64
import hashlib

from .date_policy import instant, require_available
from .errors import IndustryError, InputError, GateError
from .run_context import canonical_bytes, digest_bytes, file_hash, read_json, within, code_manifest
from .schemas import Claim, MetricFact, MetricRequest, Relation, SourceDocument
from .dashboard_service import DashboardData
from industry_evaluation.retrieval import ratio

VALIDATOR_VERSION = 'run-validator-v2.2-question-experiments'


def _minimum(value, threshold, *, detail=None):
    return {'status': 'passed' if value is not None and value >= threshold else 'failed',
            'value': value, 'threshold': threshold, 'detail': detail}


def source_checks(view):
    from ingestion.real_parsers import read_pdf, read_html, read_csv
    sources = view.payload('processed/sources.json')
    chunks = view.payload('processed/chunks.json')
    source_map, originals, records = {}, {}, []
    for row in sources:
        s = SourceDocument.from_dict(row)
        key = (s.document_id, s.document_version)
        source_map[key] = s
        result = {'kind': 'source', 'document_id': s.document_id, 'version': s.document_version,
                  'expected_sha256': s.sha256, 'valid': False, 'available': False}
        try:
            path = within(view.data_root, s.local_path)
            result['actual_sha256'] = file_hash(path)
            if result['actual_sha256'] != s.sha256:
                raise GateError('Original source hash changed')
            require_available(s.published_at, view.context.research_cutoff, published_at=s.published_at, date_precision=s.date_precision)
            result['available'] = True
            reader = {'application/pdf': read_pdf, 'text/html': read_html, 'application/xhtml+xml': read_html,
                      'text/csv': read_csv, 'text/tab-separated-values': read_csv}[s.media_type]
            parsed = reader(path, s.to_dict(), **({'tables': False} if reader == read_pdf else {}))
            originals[key] = {p['paragraph_id']: p for p in parsed['paragraphs']}
            result['valid'] = s.authenticity_status == 'verified' and s.source_status in {'validated', 'archived'}
        except (IndustryError, OSError, KeyError) as exc:
            result['error_code'] = exc.code if isinstance(exc, IndustryError) else 'source_unreadable'
        records.append(result)
    for c in chunks:
        row = {'kind': 'chunk', 'chunk_id': c['chunk_id'], 'document_id': c['document_id'], 'valid': False, 'available': False}
        try:
            source = source_map[(c['document_id'], c['document_version'])]
            require_available(c['available_at'], view.context.research_cutoff, published_at=source.published_at, date_precision=source.date_precision)
            row['available'] = True
            restored = []
            if c['run_id'] != view.context.run_id or not c['locator']['parts']:
                raise GateError('Chunk has no original locator/run binding')
            for part in c['locator']['parts']:
                p = originals[(c['document_id'], c['document_version'])][part['paragraph_id']]
                loc = {k: v for k, v in part.items() if k not in {'paragraph_id', 'char_start', 'char_end'}}
                if loc != p['locator'] or not 0 <= part['char_start'] < part['char_end'] <= len(p['text']):
                    raise GateError('Chunk original locator mismatch')
                restored.append(p['text'][part['char_start']:part['char_end']])
            text = '\n'.join(restored)
            row['valid'] = text == c['text'] and hashlib.sha256(text.encode('utf-8')).hexdigest() == c['content_hash']
        except (IndustryError, KeyError, TypeError) as exc:
            row['error_code'] = exc.code if isinstance(exc, IndustryError) else 'invalid_locator'
        records.append(row)
    return {'records': records, 'valid': sum(r['valid'] for r in records), 'total': len(records),
            'available': sum(r['available'] for r in records)}


def financial_evaluation(view, calculator):
    from industry_finance.calculations import compare_companies
    rows, common = [], defaultdict(set)
    for table in view.payload('processed/financial_comparisons.json')['tables']:
        request = MetricRequest(company_ids=tuple(r['company_id'] for r in table['rows']), metric_code=table['metric_code'],
                                period=table['period'], scope=table['scope'], currency=table['currency'])
        transform = table.get('transform', 'level')
        actual = compare_companies(calculator, request, transform=transform)
        matches = canonical_bytes(table) == canonical_bytes(actual)
        rows.append({'request': request.to_dict(), 'transform': transform, 'stored': table, 'recomputed': actual, 'matches': matches})
        if transform == 'level' and actual['rows'] and all(r['status'] == 'computed' and r.get('inputs_verified') for r in actual['rows']):
            common[str(table['period'])].add(table['metric_code'])
    facts = view.payload('processed/metrics.json')
    review_quality = {'human_original_value_accuracy': None, 'human_value_check_coverage': None, 'human_reviewed_count': 0}
    review_consistent = not any(f['quality_status'] == 'verified' for f in facts)
    if view.has('processed/financial_reviews.json'):
        from industry_finance.metric_review import apply_metric_reviews
        actual_facts, review_quality = apply_metric_reviews([MetricFact.from_dict(f) for f in facts],
              [SourceDocument.from_dict(s) for s in view.payload('processed/sources.json')], view.payload('processed/financial_reviews.json')['records'],
              catalog=calculator.catalog, catalog_hash=view.payload('processed/metric_catalog.json')['catalog_sha256'], data_root=view.data_root)
        review_consistent = canonical_bytes([f.to_dict() for f in actual_facts]) == canonical_bytes(facts)
    return {'status': 'program_recomputed', 'records': rows, 'program_consistency': ratio(sum(r['matches'] for r in rows), len(rows)),
            'facts': len(facts), 'verified_facts': sum(f['quality_status'] == 'verified' for f in facts),
            'human_original_value_accuracy': review_quality['human_original_value_accuracy'],
            'human_value_check_coverage': review_quality['human_value_check_coverage'], 'review_record_consistency': review_consistent,
            'human_status': 'reviewed_records_present' if review_quality['human_reviewed_count'] else 'not_evaluated_no_human_value_checks',
            'common_verified_metrics_by_period': {p: sorted(v) for p, v in common.items()},
            'common_verified_metric_count': max(map(len, common.values()), default=0)}


def evidence_checks(view, data):
    from industry_visualization.evidence_cards import adapt_evidence
    records, objects = [], []
    for section in view.payload('reports/report.json')['sections']:
        objects.extend(('report:' + section['section_id'], e) for e in section['evidence'])
    for answer in view.payload('qa/answers.json')['answers']:
        objects.extend(('qa:' + answer['question_id'], e) for e in answer['evidence'])
    for edge in view.payload('graphs/graph.json')['edges']:
        objects.extend(('relation:' + edge['relation_id'], e) for e in edge['evidence'])
    objects.extend(('event:' + e['event_id'], e) for e in view.payload('processed/event_evidence.json'))
    for origin, evidence in objects:
        row = {'origin': origin, 'evidence_id': evidence.get('evidence_id'), 'valid': False}
        try:
            adapt_evidence(evidence, run_id=view.context.run_id, cutoff=data.cutoff, chunks=data.chunks, sources=data.sources)
            row['valid'] = True
        except IndustryError as exc:
            row['error_code'] = exc.code
        records.append(row)
    cutoff = instant(data.cutoff)
    for kind, values, key in [('relation', view.payload('processed/relations.json'), 'relation_id'),
                               ('event', view.payload('processed/events.json'), 'event_id'),
                               ('metric', view.payload('processed/metrics.json'), 'metric_id')]:
        for item in values:
            valid = instant(item['available_at']) <= cutoff
            if kind == 'metric':
                source = data.sources.get((item['source_document_id'], item['source_document_version']))
                valid = valid and source is not None and bool(item['source_locator']) and item['published_at'] == source['published_at']
            records.append({'origin': kind, 'object_id': item[key], 'valid': valid})
    return {'records': records, 'valid': sum(r['valid'] for r in records), 'total': len(records)}


def validate_run(view, config, *, profile=None, prepared=None):
    from ingestion.source_importer import independent_source_count
    from industry_reporting.claim_validator import CanonicalStore, ClaimValidator, summarize
    from knowledge.entity_dictionary import CanonicalDictionary
    from knowledge.review_store import apply_reviews, load_review_records
    ctx = view.context
    profile = profile or ctx.acceptance_profile
    frozen = view.payload('logs/acceptance_config.json')
    if profile not in frozen['profiles']:
        raise InputError('Unknown frozen acceptance profile')
    limits, gates = frozen['profiles'][profile], {}
    gates['frozen_acceptance_config'] = _minimum(int(digest_bytes(canonical_bytes(frozen)) == ctx.acceptance_config_hash), 1)
    gates['frozen_profile_binding'] = _minimum(int(profile == ctx.acceptance_profile), 1,
                                              detail='A read-only audit cannot upgrade a verification snapshot')
    if ctx.supplemental_inputs_hash is not None:
        from .input_bundle import verify_build_inputs
        build_config = {**config, 'acceptance_profile': ctx.acceptance_profile}
        verify_build_inputs(view, build_config)
    data = DashboardData(view, companies=ctx.company_ids, cutoff=ctx.research_cutoff, periods=ctx.report_periods)
    # Config validation also checks the frozen dictionary and metric catalog hashes.
    data.config(config['config_path']) if 'config_path' in config else None
    for field, expected in [('manifest', ctx.document_manifest_hash), ('metrics', ctx.financial_data_hash),
                            ('dictionary', ctx.dictionary_hash), ('reviewed_relations', ctx.reviewed_relations_hash)]:
        gates['input_hash_' + field] = _minimum(int(file_hash(within(view.data_root, config[field])) == expected), 1)
    if prepared is None:
        prepared = source_checks(view)
    required = set(frozen['required_artifacts']) - {'evaluation/acceptance.json'}
    missing = sorted(required - set(view.manifest['artifacts']))
    gates['required_artifacts'] = {'status': 'passed' if not missing else 'failed', 'missing': missing,
                                   'acceptance_artifact': 'self_written_after_decision', 'value': len(required) - len(missing), 'threshold': len(required)}
    for key, n in [('valid_source_hashes_and_locators', prepared['valid']), ('available_before_cutoff', prepared['available'])]:
        gates[key] = {**_minimum(ratio(n, prepared['total']), frozen['mandatory_ratios'][key]), 'numerator': n, 'denominator': prepared['total']}
    sources = [SourceDocument.from_dict(s) for s in view.payload('processed/sources.json')]
    allowed = {'original', 'authorized_excerpt'} | ({'synthetic_fixture'} if limits['allow_synthetic'] else set())
    gates['source_provenance'] = _minimum(int(all(s.provenance_kind in allowed for s in sources)), 1)
    gates['minimum_sources'] = _minimum(independent_source_count(sources, profile), limits['minimum_sources'])
    covered = set().union(*(set(s.company_ids) for s in sources)) if sources else set()
    gates['minimum_companies'] = _minimum(len(set(ctx.company_ids) & covered), limits['minimum_companies'])
    gates['all_research_companies_covered'] = _minimum(int(set(ctx.company_ids) <= covered), 1)
    dictionary = CanonicalDictionary.load(within(view.data_root, config['dictionary']), research_company_ids=ctx.company_ids)
    calculator = data.calculator(config)
    checked_evidence = evidence_checks(view, data)
    gates['displayed_evidence_and_object_cutoff'] = {**_minimum(ratio(checked_evidence['valid'], checked_evidence['total']), 1.0),
                                                   'numerator': checked_evidence['valid'], 'denominator': checked_evidence['total']}
    financial = financial_evaluation(view, calculator)
    gates['financial_program_consistency'] = _minimum(financial['program_consistency'], 1.0)
    gates['financial_review_integrity'] = _minimum(int(financial['review_record_consistency']), 1)
    from knowledge.object_reviews import apply_records as apply_object_records, load_records as load_object_records
    object_artifacts = {'processed/entity_mapping_candidates.json', 'processed/entity_mapping_reviews.json',
                        'processed/event_review_candidates.json', 'processed/reviewed_events.json', 'processed/event_review_application.json'}
    object_workflow = any(r['path'] == 'knowledge/object_reviews.py' for r in view.payload('logs/source_manifest.json')['files'])
    if object_workflow:
        complete = object_artifacts <= set(view.manifest['artifacts'])
        valid = False
        if complete:
            object_records = load_object_records(within(view.data_root, config['reviewed_relations']))
            _, mapping_log = apply_object_records(view.payload('processed/entity_mapping_candidates.json'), object_records)
            events, event_log = apply_object_records(view.payload('processed/event_review_candidates.json'), object_records)
            expected_events = [{**r['event'], 'review_status': r['review_status']} for r in events]
            valid = (mapping_log == view.payload('processed/entity_mapping_reviews.json')
                     and event_log == view.payload('processed/event_review_application.json')
                     and expected_events == view.payload('processed/reviewed_events.json'))
        gates['knowledge_review_integrity'] = _minimum(int(complete and valid), 1)
    gates['minimum_common_metrics'] = _minimum(financial['common_verified_metric_count'], limits['minimum_common_metrics'])
    relations = [Relation.from_dict(r) for r in view.payload('processed/relation_candidates.json')]
    evidence = [e for e in view.payload('processed/relation_evidence.json') if 'text' in e]
    by_id = {e['evidence_id']: e for e in evidence}
    by_relation = {r.relation_id: [by_id[e] for e in r.evidence_ids if e in by_id] for r in relations}
    applied, _, unknown = apply_reviews(relations, by_relation, load_review_records(within(view.data_root, config['reviewed_relations'])))
    stored_relations = view.payload('processed/relations.json')
    gates['review_integrity'] = _minimum(int(not unknown and canonical_bytes([r.to_dict() for r in applied]) == canonical_bytes(stored_relations)), 1)
    gates['minimum_reviewed_relations'] = _minimum(sum(r.review_status == 'human_approved' for r in applied), limits['minimum_reviewed_relations'])
    canonical = CanonicalStore(run_id=ctx.run_id, cutoff=ctx.research_cutoff, chunks=data.chunks.values(), sources=data.sources.values(),
                               relations=stored_relations, relation_evidence=evidence, calculator=calculator, dictionary=dictionary)
    validator = ClaimValidator(canonical)
    report = view.payload('reports/report.json')
    records, report_claims = [], []
    for origin, claims in [('report:' + s['section_id'], s['claims']) for s in report['sections']] + [
            ('qa:' + a['question_id'], a['claims']) for a in view.payload('qa/answers.json')['answers']]:
        for row in claims:
            actual = validator.validate(Claim.from_dict(row))
            records.append({'origin': origin, 'stored': row, 'rechecked': actual.to_dict(), 'matches': actual.check_status == row['check_status']})
            if origin.startswith('report:'):
                report_claims.append(actual)
    gates['claim_status_integrity'] = _minimum(int(all(r['matches'] and r['rechecked']['check_status'] != 'failed' for r in records)), 1)
    # Every metric Claim must be checked; text numbers also go through ClaimValidator.free_numbers.
    numbers = [c for c in report_claims if c.claim_type == 'metric']
    checked = [c for c in numbers if c.check_status in {'passed', 'failed'}]
    for key, n, d in [('key_financial_check_coverage', len(checked), len(numbers)),
                      ('key_financial_check_pass_rate', sum(c.check_status == 'passed' for c in checked), len(checked))]:
        gates[key] = {**_minimum(ratio(n, d), frozen['mandatory_ratios'][key]), 'numerator': n, 'denominator': d}
        if d == 0 and profile == 'verification':
            gates[key].update(status='not_applicable', detail='No financial Claims; verification tests the chain only. N/A is not 100%.')
    exports = []
    for name, entry in view.payload('logs/report_summary.json')['files'].items():
        payload = view.payload(f'reports/exports/{name}.json')
        blob = base64.b64decode(payload['content_base64'], validate=True)
        exports.append(bool(blob) and payload['report_id'] == report['report_id'] and hashlib.sha256(blob).hexdigest() == entry['sha256'] == payload['sha256'])
    gates['report_exports'] = _minimum(int(len(exports) == 3 and all(exports)), 1)
    gates['report_context'] = _minimum(int(report['run_id'] == ctx.run_id and report['research_cutoff'] == ctx.research_cutoff
                                          and set(report['company_ids']) == set(ctx.company_ids) and set(report['periods']) <= set(ctx.report_periods)
                                          and report.get('acceptance_profile', ctx.acceptance_profile) == ctx.acceptance_profile), 1)
    from industry_evaluation.human_records import human_records
    human = human_records(view)
    if profile != 'verification':
        gates['report_approved'] = _minimum(int(report['state'] == 'accepted'), 1)
    index = view.payload('indices/retrieval_config.json')
    gates['required_semantic_model'] = _minimum(int(index['provider']['is_semantic']), int(limits['require_semantic']))
    failures = view.payload('evaluation/failure_injection.json') if view.has('evaluation/failure_injection.json') else {}
    from types import SimpleNamespace
    from industry_evaluation.failures import failure_injection
    fresh_failures = failure_injection(SimpleNamespace(context=ctx, validator=validator))
    gates['failure_records_integrity'] = _minimum(int(canonical_bytes(failures) == canonical_bytes(fresh_failures)), 1)
    gates['known_forgery_rejection_rate'] = _minimum(fresh_failures['rejection_rate'], frozen['mandatory_ratios']['known_forgery_rejection_rate'])
    if profile != 'verification':
        retrieval = view.payload('evaluation/retrieval_acceptance.json') if view.has('evaluation/retrieval_acceptance.json') else {}
        hybrid = retrieval.get('baselines', {}).get('hybrid', {})
        for key, measured in [('minimum_evaluation_queries', hybrid.get('n_human_labeled_total', 0)), ('recall_at_5', hybrid.get('recall_at_5')), ('mrr_at_5', hybrid.get('mrr_at_5'))]:
            if key in limits:
                gates[key] = _minimum(measured, limits[key])
        gates['human_browser_review'] = _minimum(sum(not r['unresolved_critical_errors'] for r in human['browser_records']), 1)
        reviewed = bool(human['report_records'] or human['browser_records'])
        gates['human_review_no_unresolved_critical_errors'] = _minimum(int(not human['unresolved_critical_errors']) if reviewed else None, 1)
        if 'minimum_independent_report_reviewers' in limits:
            reviewers = {r['reviewer_id'] for r in human['report_records'] if not r['unresolved_critical_errors']}
            gates['minimum_independent_report_reviewers'] = _minimum(len(reviewers), limits['minimum_independent_report_reviewers'])
            extraction = view.payload('evaluation/extraction.json') if view.has('evaluation/extraction.json') else {}
            gates['extraction_human_evaluated'] = _minimum(int(extraction.get('status') == 'evaluated'), 1)
            gates['extraction_quality_measured'] = _minimum(int(extraction.get('quality_completeness', {}).get('status') == 'complete'), 1)
    passed = all(g['status'] in {'passed', 'not_applicable'} for g in gates.values())
    from .input_bundle import VALIDATION_INPUT_ARTIFACT
    qa_modes = [a['execution']['effective_mode'] for a in view.payload('qa/answers.json')['answers']]
    return {'validator_version': VALIDATOR_VERSION, 'run_id': ctx.run_id, 'profile': profile, 'frozen_profile': ctx.acceptance_profile,
            'acceptance_config_hash': ctx.acceptance_config_hash, 'research_cutoff': ctx.research_cutoff,
            'passed': passed, 'scope': 'verification_only_not_minimal_or_full' if profile == 'verification' else profile,
            'gates': gates, 'gaps': [k for k, g in gates.items() if g['status'] == 'failed'],
            'claim_records': records, 'report_claim_summary': summarize(report_claims), 'financial': financial,
            'evidence_records': checked_evidence['records'],
            'validation_inputs_sha256': view.manifest['artifacts'].get(VALIDATION_INPUT_ARTIFACT, {}).get('sha256'),
            'human_status': human['status'], 'human_review_summary': {k: human[k] for k in ('independent_report_reviewers', 'mean_report_rating', 'unresolved_critical_errors')},
            'online_status': 'cloud_execution_recorded' if 'cloud' in qa_modes else 'not_run'}


def validate_stage(context, config, store, *, input_bundle=None):
    if context.supplemental_inputs_hash is not None and code_manifest(Path(__file__).resolve().parents[1])['code_version'] != context.code_version:
        raise GateError('Source changed before final validation; a new run is required')
    from .run_view import RunView
    from industry_evaluation.runner import evaluate_run
    view = RunView(config['data_root'], context.run_id, include_staging=True)
    from .input_bundle import validation_input_bundle, VALIDATION_INPUT_ARTIFACT
    store.write_artifact(context.run_id, VALIDATION_INPUT_ARTIFACT, input_bundle if input_bundle is not None else validation_input_bundle(view, config), artifact_type='validation_inputs')
    view = RunView(config['data_root'], context.run_id, include_staging=True)
    checks = source_checks(view)
    store.write_artifact(context.run_id, 'evaluation/source_checks.json', checks, artifact_type='source_checks')
    for name, payload in evaluate_run(view, config).items():
        store.write_artifact(context.run_id, f'evaluation/{name}.json', payload, artifact_type='evaluation_' + name)
    view = RunView(config['data_root'], context.run_id, include_staging=True)
    decision = validate_run(view, config, prepared=checks)
    store.write_artifact(context.run_id, 'evaluation/acceptance.json', decision, artifact_type='acceptance')
    if decision['passed'] is not True:
        raise GateError('Canonical acceptance failed; see evaluation/acceptance.json for each gap')
    return {'status': 'succeeded'}
