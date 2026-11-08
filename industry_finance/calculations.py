"""V2 financial calculations over MetricFact objects.

Every result carries its inputs (metric_id, value, source locator) and formula.
Missing, incomparable or undefined cases return a status with a reason, never 0.
"""
from __future__ import annotations

import collections
import re
from datetime import date
from decimal import Decimal

from industry_core.date_policy import instant
from industry_core.errors import InputError

CALCULATION_VERSION = 'metric-calculations-v2-comparison'
QUARTER_END = {1: (3, 31), 2: (6, 30), 3: (9, 30), 4: (12, 31)}
QUARTER_START = {1: (1, 1), 2: (4, 1), 3: (7, 1), 4: (10, 1)}
EXCLUDED_QUALITY = frozenset({'rejected', 'superseded'})
RATE_PLACES = Decimal('0.000001')
PERIOD = re.compile(r'^(\d{4})(?:(H1)|Q([1-4])|Q1-Q([1-4]))?$')


def _day(value):
    return date.fromisoformat(str(value)[:10])


def fact_period(fact):
    """(year, kind): 'C<n>' = cumulative from Jan 1 through quarter n, 'Q<n>' = single quarter."""
    start, end = _day(fact.period_start), _day(fact.period_end)
    quarter = next((q for q, (m, d) in QUARTER_END.items() if (end.month, end.day) == (m, d)), None)
    if quarter is None:
        raise InputError(f'{fact.metric_id}: period end is not a calendar quarter end')
    if fact.value_type == 'point_balance':
        return end.year, f'B{quarter}'
    if fact.period_type == 'quarter':
        if (start.year, start.month, start.day) != (end.year, *QUARTER_START[quarter]):
            raise InputError(f'{fact.metric_id}: single-quarter period does not span one quarter')
        return end.year, f'Q{quarter}'
    if (start.year, start.month, start.day) != (end.year, 1, 1):
        raise InputError(f'{fact.metric_id}: cumulative periods must start on Jan 1')
    expected = {'annual': {4}, 'half_year': {2}, 'quarter_cumulative': {1, 2, 3}}[fact.period_type]
    if quarter not in expected:
        raise InputError(f'{fact.metric_id}: {fact.period_type} cannot end in quarter {quarter}')
    return end.year, f'C{quarter}'


def parse_period(text):
    """'2024' annual, '2024H1', '2024Q1' single quarter, '2024Q1-Q3' cumulative."""
    match = PERIOD.fullmatch(str(text))
    if not match:
        raise InputError(f'Unsupported period label: {text!r}')
    year = int(match.group(1))
    if match.group(2):
        return year, 'C2'
    if match.group(3):
        return year, f'Q{match.group(3)}'
    if match.group(4):
        return year, f'C{match.group(4)}'
    return year, 'C4'


def period_label(year, kind):
    n = int(kind[1])
    if kind[0] == 'Q':
        return f'{year}Q{n}'
    if kind[0] == 'B':
        return f'{year}-{QUARTER_END[n][0]:02d}-{QUARTER_END[n][1]:02d}'
    return {4: f'{year}', 2: f'{year}H1'}.get(n, f'{year}Q1-Q{n}')


def scope_parts(scope):
    if scope.startswith('segment:'):
        return 'segment', scope.split(':', 1)[1]
    return scope, None


def _input_row(fact, derivation):
    return {'metric_id': fact.metric_id, 'metric_code': fact.metric_code, 'period': period_label(*fact_period(fact)),
            'value': str(fact.value_normalized), 'unit': fact.unit_normalized, 'currency': fact.currency_normalized,
            'value_raw': str(fact.value_raw), 'unit_raw': fact.unit_raw,
            'statement_scope': fact.statement_scope, 'business_segment': fact.business_segment,
            'source_document_id': fact.source_document_id, 'source_document_version': fact.source_document_version,
            'source_locator': dict(fact.source_locator), 'quality_status': fact.quality_status, 'derivation': derivation}


def _result(status, *, code, company_id, period, value=None, unit=None, currency=None, formula_id=None,
            expression=None, inputs=(), reason=None, **extra):
    inputs = list(inputs)
    return {'calculation_version': CALCULATION_VERSION, 'status': status, 'metric_code': code, 'company_id': company_id,
            'period': period, 'value': None if value is None else str(value), 'unit': unit, 'currency': currency,
            'formula_id': formula_id, 'expression': expression, 'inputs': inputs, 'reason': reason,
            'inputs_verified': bool(inputs) and all(i['quality_status'] == 'verified' for i in inputs), **extra}


class FactIndex:
    """Facts known at the cutoff; later restatements never backfill earlier runs."""

    def __init__(self, facts, catalog, *, cutoff):
        self.catalog = catalog
        self.cutoff = instant(cutoff)
        self._by_key = collections.defaultdict(list)
        self._scopes = collections.defaultdict(set)
        self.skipped = []
        for fact in facts:
            catalog.metric(fact.metric_code)
            if fact.quality_status in EXCLUDED_QUALITY:
                self.skipped.append({'metric_id': fact.metric_id, 'reason': fact.quality_status})
                continue
            if instant(fact.available_at) > self.cutoff:
                self.skipped.append({'metric_id': fact.metric_id, 'reason': 'available_after_cutoff'})
                continue
            if fact.value_type not in catalog.metric(fact.metric_code)['value_types']:
                raise InputError(f'{fact.metric_id}: value type {fact.value_type} conflicts with the catalog')
            year, kind = fact_period(fact)
            segment = fact.business_segment if fact.statement_scope == 'segment' else None
            self._by_key[(fact.company_id, fact.metric_code, fact.statement_scope, segment, year, kind)].append(fact)
            self._scopes[(fact.company_id, fact.metric_code, year, kind)].add(fact.statement_scope if segment is None else f'segment:{segment}')

    def lookup(self, company_id, code, scope, year, kind):
        """Return (fact, None) or (None, (status, reason))."""
        statement_scope, segment = scope_parts(scope)
        candidates = self._by_key.get((company_id, code, statement_scope, segment, year, kind), [])
        if not candidates:
            others = sorted(self._scopes.get((company_id, code, year, kind), set()) - {scope})
            if others:
                return None, ('not_comparable', f'{period_label(year, kind)} 仅有 {others} 口径，与所需 {scope} 不可比')
            return None, ('insufficient', f'缺少 {company_id} {code} {period_label(year, kind)} {scope} 的数值')
        latest = max(instant(f.available_at) for f in candidates)
        current = [f for f in candidates if instant(f.available_at) == latest]
        values = {(f.value_normalized, f.unit_normalized, f.currency_normalized) for f in current}
        if len(values) > 1:
            return None, ('conflict', f'同一可用时间存在不一致数值: {sorted(f.metric_id for f in current)}')
        return min(current, key=lambda f: f.metric_id), None

    def restated_versions(self, company_id, code, scope, year, kind):
        statement_scope, segment = scope_parts(scope)
        return sorted(f.metric_id for f in self._by_key.get((company_id, code, statement_scope, segment, year, kind), []))


class Calculator:
    def __init__(self, index):
        self.index = index
        self.catalog = index.catalog

    def _fail(self, failure, *, code, company_id, period, **extra):
        status, reason = failure
        return _result(status, code=code, company_id=company_id, period=period, reason=reason, **extra)

    def _direct(self, company_id, code, scope, year, kind, derivation='reported'):
        fact, failure = self.index.lookup(company_id, code, scope, year, kind)
        label = period_label(year, kind)
        if failure:
            return self._fail(failure, code=code, company_id=company_id, period=label)
        versions = self.index.restated_versions(company_id, code, scope, year, kind)
        return _result('computed', code=code, company_id=company_id, period=label, value=fact.value_normalized,
                       unit=fact.unit_normalized, currency=fact.currency_normalized, formula_id='reported_value',
                       expression=fact.metric_code, inputs=[_input_row(fact, derivation)],
                       superseded_versions=[v for v in versions if v != fact.metric_id])

    def _ratio(self, company_id, code, scope, year, kind):
        formula = self.catalog.metric(code)['formula']
        label = period_label(year, kind)
        parts = {part: self.period_value(company_id, formula[part], scope, label) for part in ('numerator', 'denominator')}
        inputs = parts['numerator']['inputs'] + parts['denominator']['inputs']
        for part in parts.values():
            if part['status'] != 'computed':
                return _result(part['status'], code=code, company_id=company_id, period=label, formula_id=formula['formula_id'],
                               expression=formula['expression'], inputs=inputs, reason=f'公式输入不可用: {part["reason"]}')
        numerator, denominator = (parts[p] for p in ('numerator', 'denominator'))
        if (numerator['unit'], numerator['currency']) != (denominator['unit'], denominator['currency']):
            return _result('not_comparable', code=code, company_id=company_id, period=label, formula_id=formula['formula_id'],
                           expression=formula['expression'], inputs=inputs, reason='分子分母单位或币种不同')
        base = Decimal(denominator['value'])
        if base == 0:
            return _result('undefined', code=code, company_id=company_id, period=label, formula_id=formula['formula_id'],
                           expression=formula['expression'], inputs=inputs, reason='分母为零')
        ratio = Decimal(numerator['value']) / base
        if formula['kind'] == 'one_minus_ratio':
            ratio = 1 - ratio
        return _result('computed', code=code, company_id=company_id, period=label, value=self.catalog.quantize(code, ratio),
                       unit='ratio', currency=None, formula_id=formula['formula_id'], expression=formula['expression'], inputs=inputs)

    def period_value(self, company_id, code, scope, period):
        year, kind = parse_period(period)
        meta = self.catalog.metric(code)
        if kind[0] == 'Q':
            return self.single_quarter(company_id, code, scope, year, int(kind[1]))
        if meta['value_types'] == ['point_balance']:
            return self._direct(company_id, code, scope, year, f'B{kind[1]}', 'point_balance_at_period_end')
        direct = self._direct(company_id, code, scope, year, kind)
        if direct['status'] == 'insufficient' and kind == 'C1':
            direct = self._direct(company_id, code, scope, year, 'Q1', 'single_q1_equals_cumulative_q1')
        if direct['status'] == 'insufficient' and 'formula' in meta:
            return self._ratio(company_id, code, scope, year, kind)
        return direct

    def single_quarter(self, company_id, code, scope, year, quarter):
        meta = self.catalog.metric(code)
        label = f'{year}Q{quarter}'
        if meta['value_types'] == ['point_balance']:
            return self._direct(company_id, code, scope, year, f'B{quarter}', 'point_balance_at_quarter_end')
        direct = self._direct(company_id, code, scope, year, f'Q{quarter}')
        if direct['status'] != 'insufficient':
            return direct
        if meta['value_types'] == ['ratio']:
            if 'formula' in meta:
                return self._ratio(company_id, code, scope, year, f'Q{quarter}')
            return _result('insufficient', code=code, company_id=company_id, period=label,
                           reason='比率不能由累计比率相减得到单季值，且无公式输入')
        if quarter == 1:
            return self._direct(company_id, code, scope, year, 'C1', 'cumulative_q1_equals_single_q1')
        current = self._direct(company_id, code, scope, year, f'C{quarter}')
        prior = self._direct(company_id, code, scope, year, f'C{quarter - 1}')
        if prior['status'] == 'insufficient' and quarter == 2:
            prior = self._direct(company_id, code, scope, year, 'Q1')
        inputs = current['inputs'] + prior['inputs']
        expression = f'{period_label(year, f"C{quarter}")} - {period_label(year, f"C{quarter - 1}")}'
        formula_id = 'annual_minus_q1_q3_cumulative' if quarter == 4 else 'cumulative_difference'
        for part in (current, prior):
            if part['status'] != 'computed':
                reason = part['reason']
                if quarter == 4 and part is prior:
                    reason = f'缺少前三季度累计，不能由年度值推算 Q4（{reason}）'
                return _result(part['status'], code=code, company_id=company_id, period=label, formula_id=formula_id,
                               expression=expression, inputs=inputs, reason=reason)
        if (current['unit'], current['currency']) != (prior['unit'], prior['currency']):
            return _result('not_comparable', code=code, company_id=company_id, period=label, formula_id=formula_id,
                           expression=expression, inputs=inputs, reason='两期累计值单位或币种不同')
        value = Decimal(current['value']) - Decimal(prior['value'])
        return _result('computed', code=code, company_id=company_id, period=label, value=value, unit=current['unit'],
                       currency=current['currency'], formula_id=formula_id, expression=expression, inputs=inputs)

    def yoy(self, company_id, code, scope, period):
        year, kind = parse_period(period)
        base_period = period_label(year - 1, kind)
        return growth(self.catalog, self.period_value(company_id, code, scope, period),
                      self.period_value(company_id, code, scope, base_period), comparison='yoy')

    def qoq(self, company_id, code, scope, period):
        year, kind = parse_period(period)
        if kind[0] != 'Q':
            return _result('not_applicable', code=code, company_id=company_id, period=period,
                           reason='环比只定义于相邻的单季期间', comparison='qoq')
        quarter = int(kind[1])
        base_period = f'{year - 1}Q4' if quarter == 1 else f'{year}Q{quarter - 1}'
        return growth(self.catalog, self.period_value(company_id, code, scope, period),
                      self.period_value(company_id, code, scope, base_period), comparison='qoq')


def growth(catalog, current, base, *, comparison):
    code, company_id = current['metric_code'], current['company_id']
    measure = catalog.metric(code)['growth_measure']
    inputs = current['inputs'] + base['inputs']
    common = dict(code=code, company_id=company_id, period=current['period'], inputs=inputs,
                  comparison=comparison, base_period=base['period'], growth_measure=measure,
                  current_value=current['value'], base_value=base['value'])
    for part, name in ((current, '本期'), (base, '基期')):
        if part['status'] != 'computed':
            return _result(part['status'], reason=f'{name}不可用: {part["reason"]}', **common)
    if (current['unit'], current['currency']) != (base['unit'], base['currency']):
        return _result('not_comparable', reason='本期与基期单位或币种不同', **common)
    now, before = Decimal(current['value']), Decimal(base['value'])
    change = now - before
    if measure == 'percentage_point':
        points = catalog.quantize(code, change) * 100
        return _result('computed', value=points, unit='percentage_point', formula_id=f'{comparison}_percentage_point',
                       expression='(current_ratio - base_ratio) × 100', change=str(change), **common)
    common.update(change=str(change), change_unit=current['unit'], change_currency=current['currency'])
    if before == 0:
        return _result('undefined', reason='基期为零，增长率无定义', formula_id=f'{comparison}_change', expression='current - base', **common)
    if before < 0:
        return _result('negative_base', reason='基期为负，只报告变化额', formula_id=f'{comparison}_change', expression='current - base', **common)
    if now < 0:
        return _result('sign_reversal', reason='由正转负（盈亏反转），只报告变化额', formula_id=f'{comparison}_change', expression='current - base', **common)
    rate = (change / before).quantize(RATE_PLACES)
    return _result('computed', value=rate, unit='ratio', formula_id=f'{comparison}_relative_growth',
                   expression='(current - base) / base', display=f'{rate * 100:.2f}%', **common)


def comparison_delta(calculator, company_id, code, scope, period, *, base_company_id, base_period, relative=False):
    """Signed current-minus-base comparison with explicit endpoints, never inferred rates."""
    current = calculator.period_value(company_id, code, scope, period)
    base = calculator.period_value(base_company_id, code, scope, base_period)
    common = dict(code=code, company_id=company_id, period=f'{period}|{base_period}',
                  base_company_id=base_company_id, base_period=base_period, current_period=period,
                  current_value=current['value'], base_value=base['value'], inputs=current['inputs'] + base['inputs'])
    for part in (current, base):
        if part['status'] != 'computed':
            return _result(part['status'], reason=part['reason'], **common)
    if parse_period(period)[1] != parse_period(base_period)[1] or (current['unit'], current['currency']) != (base['unit'], base['currency']):
        return _result('not_comparable', reason='比较期间类型、单位或币种不同', **common)
    if relative:
        result = growth(calculator.catalog, current, base, comparison='comparison')
        return {**result, 'period': common['period'], 'base_company_id': base_company_id, 'current_period': period}
    change = Decimal(current['value']) - Decimal(base['value'])
    points = calculator.catalog.metric(code)['growth_measure'] == 'percentage_point'
    return _result('computed', value=change * 100 if points else change,
                   unit='percentage_point' if points else current['unit'], currency=None if points else current['currency'],
                   formula_id='comparison_percentage_point' if points else 'comparison_difference',
                   expression='(current - base) × 100' if points else 'current - base', **common)


def compare_companies(calculator, request, *, transform='level'):
    """Cross-company table for one MetricRequest. Ranks only fully comparable rows."""
    if transform not in {'level', 'yoy', 'qoq'}:
        raise InputError('Comparison transform must be level, yoy or qoq')
    catalog = calculator.catalog
    meta = catalog.metric(request.metric_code)
    needs_currency = catalog.unit_system(request.metric_code).get('requires_currency') and transform == 'level'
    rows = []
    for company_id in request.company_ids:
        if transform == 'yoy':
            row = calculator.yoy(company_id, request.metric_code, request.scope, request.period)
        elif transform == 'qoq':
            row = calculator.qoq(company_id, request.metric_code, request.scope, request.period)
        else:
            row = calculator.period_value(company_id, request.metric_code, request.scope, request.period)
        if row['status'] == 'computed' and needs_currency:
            if request.currency is None:
                row = {**row, 'status': 'not_comparable', 'reason': '金额比较必须指定币种'}
            elif row['currency'] != request.currency:
                row = {**row, 'status': 'not_comparable', 'reason': f'币种 {row["currency"]} 与 {request.currency} 不同，缺少有来源的汇率'}
        rows.append(row)
    computed = [r for r in rows if r['status'] == 'computed']
    blocked = [r['company_id'] for r in rows if r['status'] != 'computed']
    ranking, ranking_reason = None, None
    if meta['direction'] == 'neutral' and transform == 'level':
        ranking_reason = '该指标方向中性，不给优劣排名'
    elif blocked:
        ranking_reason = f'{blocked} 缺失或不可比，不排名'
    elif len({(r['unit'], r['currency']) for r in computed}) != 1:
        ranking_reason = '单位或币种不一致，不排名'
    else:
        # Growth of a neutral level metric (e.g. revenue) ranks higher-first; lower_is_better stays reversed.
        reverse = meta['direction'] != 'lower_is_better'
        ordered = sorted(computed, key=lambda r: Decimal(r['value']), reverse=reverse)
        ranking = [{'rank': i + 1, 'company_id': r['company_id'], 'value': r['value']} for i, r in enumerate(ordered)]
    return {'calculation_version': CALCULATION_VERSION, 'metric_code': request.metric_code, 'period': request.period,
            'scope': request.scope, 'currency': request.currency, 'transform': transform,
            'direction': meta['direction'], 'rows': rows, 'ranking': ranking, 'ranking_reason': ranking_reason}
