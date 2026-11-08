"""V2 metric catalog: definitions, unit systems, direction and growth measure. No values."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from industry_core.errors import InputError
from industry_core.run_context import read_json
from industry_core.schemas import SCHEMA_VERSION

DIRECTIONS = frozenset({'higher_is_better', 'lower_is_better', 'neutral'})
GROWTH_MEASURES = frozenset({'relative', 'percentage_point'})
VALUE_TYPES = frozenset({'period_flow', 'cumulative_flow', 'point_balance', 'ratio'})
FLOW_TYPES = frozenset({'period_flow', 'cumulative_flow'})
FORMULA_KINDS = frozenset({'ratio', 'one_minus_ratio'})


class MetricCatalog:
    def __init__(self, data):
        if not isinstance(data, dict) or data.get('schema_version') != SCHEMA_VERSION:
            raise InputError('Metric catalog has no supported V2 contract')
        self.version = data.get('catalog_version') or ''
        if not self.version:
            raise InputError('Metric catalog requires catalog_version')
        self.unit_systems = data.get('unit_systems') or {}
        self.scopes = frozenset(data.get('statement_scopes') or ())
        rounding = data.get('rounding') or {}
        self.amount_places = int(rounding.get('amount_places', 2))
        self.ratio_places = int(rounding.get('ratio_places', 4))
        if rounding.get('mode', 'ROUND_HALF_UP') != 'ROUND_HALF_UP':
            raise InputError('Only ROUND_HALF_UP rounding is implemented')
        for name, system in self.unit_systems.items():
            if not system.get('base_unit') or not system.get('scales'):
                raise InputError(f'Unit system {name} lacks base unit or scales')
            system['scales'] = {unit: Decimal(str(scale)) for unit, scale in system['scales'].items()}
        self.metrics = {}
        for row in data.get('metrics', ()):
            code = row.get('metric_code')
            if not code or code in self.metrics:
                raise InputError('Metric codes must be present and unique')
            if row.get('unit_system') not in self.unit_systems:
                raise InputError(f'{code}: unknown unit system')
            if row.get('direction') not in DIRECTIONS or row.get('growth_measure') not in GROWTH_MEASURES:
                raise InputError(f'{code}: invalid direction or growth measure')
            if not row.get('value_types') or set(row['value_types']) - VALUE_TYPES:
                raise InputError(f'{code}: invalid value types')
            if not row.get('definition'):
                raise InputError(f'{code}: a written definition is required')
            self.metrics[code] = row
        for code, row in self.metrics.items():
            formula = row.get('formula')
            if formula is None:
                continue
            if formula.get('kind') not in FORMULA_KINDS or not formula.get('formula_id'):
                raise InputError(f'{code}: invalid formula')
            for part in ('numerator', 'denominator'):
                if formula.get(part) not in self.metrics:
                    raise InputError(f'{code}: formula input {formula.get(part)} is not catalogued')
            if row['value_types'] != ['ratio']:
                raise InputError(f'{code}: formula metrics are ratios')

    @classmethod
    def load(cls, path):
        return cls(read_json(path))

    def metric(self, code):
        if code not in self.metrics:
            raise InputError(f'Metric {code} is not in catalog {self.version}')
        return self.metrics[code]

    def unit_system(self, code):
        return self.unit_systems[self.metric(code)['unit_system']]

    def first_batch(self):
        return [code for code, row in self.metrics.items() if row.get('first_batch')]

    def normalize(self, code, value_raw, unit_raw, currency_raw):
        """Return (value, unit, currency, rule_id). Never converts across currencies."""
        system = self.unit_system(code)
        if unit_raw not in system['scales']:
            raise InputError(f'{code}: unit {unit_raw!r} does not belong to {self.metric(code)["unit_system"]}')
        currency = None
        if system.get('requires_currency'):
            if not currency_raw:
                raise InputError(f'{code}: an amount requires an explicit currency')
            currency = currency_raw
        elif currency_raw:
            raise InputError(f'{code}: a non-monetary metric cannot carry a currency')
        value = None if value_raw is None else Decimal(str(value_raw)) * system['scales'][unit_raw]
        return value, system['base_unit'], currency, f'{self.version}:{self.metric(code)["unit_system"]}:{unit_raw}'

    def disclosure_tolerance(self, code, value_raw, unit_raw):
        """Half a unit of the last disclosed digit, in the base unit."""
        exponent = Decimal(str(value_raw)).as_tuple().exponent
        step = Decimal(1).scaleb(min(exponent, 0) if isinstance(exponent, int) else 0)
        return step / 2 * self.unit_system(code)['scales'][unit_raw]

    def quantize(self, code, value):
        if value is None:
            return None
        places = self.ratio_places if self.metric(code)['unit_system'] in {'ratio', 'share'} else self.amount_places
        return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)

    def describe(self):
        return {'catalog_version': self.version, 'metrics': [
            {k: row.get(k) for k in ('metric_code', 'name', 'first_batch', 'unit_system', 'direction', 'growth_measure', 'default_scope', 'definition')}
            | ({'formula': row['formula']} if 'formula' in row else {}) for row in self.metrics.values()]}
