"""Single validation entry for QA/report Claims, checked against one run's canonical objects.

Caller-provided evidence text or values are never trusted: every cited object is looked up
again in the run, and numbers are recomputed from MetricFacts through the R5 calculator.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from industry_core.date_policy import instant
from industry_core.schemas import Claim

VALIDATOR_VERSION = 'claim-validator-v1.2-comparison'
TEXT_CLAIMS = frozenset({'text_fact', 'risk', 'interpretation'})
# Number with optional unit; years, ordinals and section numbers are recognized separately.
NUMBER = re.compile(r'(?<![A-Za-z0-9_.])(-?\d+(?:,\d{3})*(?:\.\d+)?)\s*(亿元|万元|元|%|个百分点|GWh|MWh)?')
YEAR_LIKE = re.compile(r'^(19|20)\d{2}$')


def _item(check, status, detail=None):
    return {'check': check, 'status': status, **({'detail': detail} if detail else {})}


class CanonicalStore:
    """Lookup of one run's objects by ID. Evidence IDs are 'ev_<chunk_id>'."""

    def __init__(self, *, run_id, cutoff, chunks, sources, relations=(), relation_evidence=(), calculator=None, dictionary=None):
        self.run_id = run_id
        self.dictionary = dictionary
        self.cutoff = instant(cutoff)
        self.chunks = {c['chunk_id']: c for c in chunks}
        self.sources = {(s['document_id'], s['document_version']): s for s in sources}
        self.relations = {r['relation_id']: r for r in relations}
        self.relation_evidence = {e['evidence_id']: e for e in relation_evidence if 'text' in e}
        self.calculator = calculator

    def chunk_for_evidence(self, evidence_id):
        if evidence_id.startswith('ev_'):
            return self.chunks.get(evidence_id[3:])
        return None


def _numeric(value):
    try:
        return Decimal(value).normalize()
    except InvalidOperation:
        return value


def numbers_in(text):
    """Numbers that look like stated values (years and bare small ordinals excluded)."""
    found = []
    for value, unit in NUMBER.findall(text):
        plain = value.replace(',', '')
        if not unit and (YEAR_LIKE.match(plain) or (plain.isdigit() and int(plain) < 10)):
            continue
        found.append((plain, unit))
    return found


class ClaimValidator:
    def __init__(self, store):
        self.store = store

    # ---------- evidence ----------
    def _check_evidence(self, claim):
        items, issues = [], []
        if not claim.evidence_ids:
            return [_item('evidence_present', 'insufficient')], ['Claim has no evidence']
        for evidence_id in claim.evidence_ids:
            chunk = self.store.chunk_for_evidence(evidence_id)
            if chunk is None:
                items.append(_item('evidence_exists', 'failed', evidence_id))
                issues.append(f'Evidence {evidence_id} is not in run {self.store.run_id}')
                continue
            if chunk.get('run_id') not in (None, self.store.run_id):
                items.append(_item('evidence_run', 'failed', evidence_id))
                issues.append(f'Evidence {evidence_id} belongs to another run')
                continue
            source = self.store.sources.get((chunk['document_id'], chunk['document_version']))
            if source is None:
                items.append(_item('evidence_source_version', 'failed', evidence_id))
                issues.append(f'Evidence {evidence_id} has no registered source version')
                continue
            if instant(chunk['available_at']) > self.store.cutoff:
                items.append(_item('evidence_available_by_cutoff', 'failed', evidence_id))
                issues.append(f'Evidence {evidence_id} was not available at the research cutoff')
                continue
            if claim.subject_ids and not (set(claim.subject_ids) & set(chunk['company_ids']) or claim.claim_type == 'interpretation'):
                if not any(self._mentions(chunk['text'], s) for s in claim.subject_ids):
                    items.append(_item('evidence_subject', 'failed', evidence_id))
                    issues.append(f'Evidence {evidence_id} is about {chunk["company_ids"]}, not {list(claim.subject_ids)}')
                    continue
            items.append(_item('evidence_exists', 'passed', evidence_id))
        return items, issues

    def _mentions(self, text, entity_id):
        if self.store.dictionary is None:
            return False
        from knowledge.entity_linker import find_mentions
        return any(m['entity_id'] == entity_id for m in find_mentions(text, self.store.dictionary)[0])

    def check_quote(self, evidence_id, quoted_text):
        """A displayed quote must be a substring of the canonical chunk text."""
        chunk = self.store.chunk_for_evidence(evidence_id)
        if chunk is None:
            return _item('quote_matches_canonical', 'failed', 'unknown evidence')
        normalized = ' '.join(quoted_text.split())
        return _item('quote_matches_canonical', 'passed' if normalized and normalized in ' '.join(chunk['text'].split()) else 'failed', evidence_id)

    # ---------- numbers ----------
    def _check_metric(self, claim):
        calc = self.store.calculator
        if calc is None:
            return [_item('metric_recomputed', 'insufficient')], ['No financial facts are loaded for this run']
        comparison = claim.formula_id in {'comparison_difference', 'comparison_percentage_point', 'comparison_relative_growth'}
        if claim.stated_value is None or not claim.metric_code or not claim.period or not claim.scope or len(claim.subject_ids) not in ({1, 2} if comparison else {1}):
            return [_item('metric_slots', 'failed')], ['Metric Claim must name company, metric, period, scope and value']
        try:
            catalog_meta = calc.catalog.metric(claim.metric_code)
        except Exception:
            return [_item('metric_catalogued', 'failed')], [f'Metric {claim.metric_code} is not in the catalog']
        transforms = {f'{kind}_{measure}': kind for kind in ('yoy', 'qoq') for measure in ('relative_growth', 'percentage_point')}
        transform = transforms.get(claim.formula_id)
        calculate = getattr(calc, transform) if transform else calc.period_value
        if comparison:
            from industry_finance.calculations import comparison_delta
            from industry_core.errors import InputError
            parts = str(claim.period).split('|')
            if len(parts) != 2 or not claim.input_fact_ids:
                return [_item('comparison_slots', 'failed')], ['Comparison requires both periods and input IDs']
            try:
                result = comparison_delta(calc, claim.subject_ids[0], claim.metric_code, claim.scope, parts[0],
                                          base_company_id=claim.subject_ids[-1], base_period=parts[1],
                                          relative=claim.formula_id == 'comparison_relative_growth')
            except InputError:
                return [_item('comparison_slots', 'failed')], ['Invalid comparison endpoints']
        else:
            result = calculate(claim.subject_ids[0], claim.metric_code, claim.scope, str(claim.period))
        if result['status'] != 'computed':
            return [_item('metric_recomputed', 'insufficient', result['status'])], [result['reason']]
        items = [_item('metric_recomputed', 'passed', result['formula_id'])]
        issues = []
        if claim.formula_id is not None and claim.formula_id != result['formula_id']:
            items.append(_item('metric_formula', 'failed'))
            issues.append('Claimed formula differs from the canonical recomputation')
        if transform == 'qoq' and '同比' in claim.text or transform == 'yoy' and '环比' in claim.text:
            items.append(_item('metric_comparison_kind', 'failed'))
            issues.append('Comparison wording contradicts the canonical formula')
        if (claim.unit, claim.currency) != (result['unit'], result['currency']):
            items.append(_item('metric_unit_currency', 'failed'))
            issues.append(f'Unit/currency {claim.unit}/{claim.currency} differs from {result["unit"]}/{result["currency"]}')
        actual = Decimal(result['value'])
        if result['formula_id'] in {'reported_value', 'cumulative_difference', 'annual_minus_q1_q3_cumulative', 'comparison_difference'}:
            # Tolerance follows the disclosed precision of each input, not a fixed 0.01.
            tolerance = sum((calc.catalog.disclosure_tolerance(r['metric_code'], r['value_raw'], r['unit_raw']) for r in result['inputs']), Decimal(0))
        else:
            tolerance = Decimal(1).scaleb(-calc.catalog.ratio_places) / 2
        if abs(claim.stated_value - actual) > tolerance:
            items.append(_item('metric_value', 'failed', f'stated {claim.stated_value}, recomputed {actual}'))
            issues.append(f'Stated value {claim.stated_value} differs from recomputed {actual}')
        else:
            items.append(_item('metric_value', 'passed'))
        input_ids = sorted(r['metric_id'] for r in result['inputs'])
        if claim.input_fact_ids and sorted(claim.input_fact_ids) != input_ids:
            items.append(_item('formula_inputs', 'failed'))
            issues.append('Claimed formula inputs differ from the canonical inputs')
        if not result['inputs_verified']:
            items.append(_item('metric_source_verified', 'insufficient'))
            issues.append('Financial inputs are source-linked but not numerically verified')
        return items, issues

    def _check_relation(self, claim):
        items, issues = [], []
        for relation_id in claim.input_fact_ids:
            relation = self.store.relations.get(relation_id)
            if relation is None:
                items.append(_item('relation_exists', 'failed', relation_id))
                issues.append(f'Relation {relation_id} is not in this run')
            elif relation['review_status'] not in {'human_approved', 'auto_accepted'}:
                items.append(_item('relation_reviewed', 'insufficient', relation['review_status']))
                issues.append(f'Relation {relation_id} is {relation["review_status"]}, not reviewed')
            elif instant(relation['available_at']) > self.store.cutoff:
                items.append(_item('relation_available_by_cutoff', 'failed', relation_id))
                issues.append(f'Relation {relation_id} postdates the cutoff')
            else:
                items.append(_item('relation_exists', 'passed', relation_id))
        if not claim.input_fact_ids:
            items.append(_item('relation_exists', 'insufficient'))
            issues.append('Relation Claim cites no relation')
        return items, issues

    def _free_numbers(self, claim, allowed):
        """Numbers in text that no checked slot or cited evidence accounts for."""
        texts = ' '.join(self.store.chunk_for_evidence(e)['text'] for e in claim.evidence_ids if self.store.chunk_for_evidence(e))
        # Compare by numeric value so 500000.0 and 500,000.00 are the same number.
        evidence_numbers = {_numeric(v) for v, _ in numbers_in(texts)}
        allowed_values = {_numeric(v) for v in allowed}
        loose = [v + u for v, u in numbers_in(claim.text) if _numeric(v) not in allowed_values and _numeric(v) not in evidence_numbers]
        if loose:
            return [_item('free_numbers', 'failed', ','.join(loose))], [f'Unverified numbers in text: {loose}']
        return [_item('free_numbers', 'passed')], []

    def validate(self, claim):
        if claim.run_id != self.store.run_id:
            return self._finish(claim, [_item('claim_run', 'failed')], ['Claim belongs to another run'])
        items, issues = [], []
        allowed = set()
        if claim.claim_type == 'metric':
            metric_items, metric_issues = self._check_metric(claim)
            items += metric_items
            issues += metric_issues
            if claim.stated_value is not None:
                allowed.add(format(claim.stated_value.normalize(), 'f'))
        elif claim.claim_type == 'relation':
            relation_items, relation_issues = self._check_relation(claim)
            items += relation_items
            issues += relation_issues
        if claim.claim_type not in {'metric', 'relation'} or claim.evidence_ids:
            evidence_items, evidence_issues = self._check_evidence(claim)
            items += evidence_items
            issues += evidence_issues
        number_items, number_issues = self._free_numbers(claim, allowed)
        items += number_items
        issues += number_issues
        return self._finish(claim, items, issues)

    def _finish(self, claim, items, issues):
        statuses = {i['status'] for i in items}
        if 'failed' in statuses:
            status = 'failed'
        elif 'insufficient' in statuses:
            status = 'insufficient'
        elif claim.claim_type == 'interpretation':
            status = 'requires_review'
        elif items:
            status = 'passed'
        else:
            status = 'not_checked'
        support = {'passed': 'machine_checked', 'requires_review': 'needs_human_judgement'}.get(status, 'unsupported' if status == 'failed' else 'insufficient')
        data = claim.to_dict()
        data.update(check_status=status, check_items=items, issues=issues, support_level=support)
        return Claim.from_dict(data)


def summarize(claims):
    """Coverage/pass statistics; a zero denominator is N/A, never 100%."""
    total = len(claims)
    linked = sum(bool(c.evidence_ids) or bool(c.input_fact_ids) for c in claims)
    applicable = [c for c in claims if c.check_status != 'not_applicable']
    checked = [c for c in applicable if c.check_status in {'passed', 'failed'}]
    ratio = lambda n, d: None if d == 0 else round(n / d, 4)
    return {'claims': total,
            'evidence_link_coverage': ratio(linked, total),
            'check_coverage': ratio(len(checked), len(applicable)),
            'checked_pass_rate': ratio(sum(c.check_status == 'passed' for c in checked), len(checked)),
            'not_checked': sum(c.check_status == 'not_checked' for c in claims),
            'insufficient': sum(c.check_status == 'insufficient' for c in claims),
            'failed': sum(c.check_status == 'failed' for c in claims),
            'requires_review': sum(c.check_status == 'requires_review' for c in claims)}
