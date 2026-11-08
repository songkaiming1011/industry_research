"""Informational quality-target proposal comparison; never modifies frozen acceptance."""
from industry_core.errors import InputError


def compare_quality_targets(extraction, *, target_version, targets):
    if not isinstance(target_version, str) or not target_version.strip() or not isinstance(targets, dict) or not targets:
        raise InputError('An explicit proposal version and target map are required')
    rows = []
    for name, threshold in sorted(targets.items()):
        if name not in {'normalization_accuracy', 'direction_accuracy', 'event_date_accuracy', 'high_confidence_human_pass_rate'}:
            raise InputError('Unsupported quality statistic')
        if type(threshold) not in (int, float) or not 0 <= threshold <= 1:
            raise InputError('Quality targets must be finite ratios from zero to one')
        metric = extraction['metrics'][name]
        n, d = metric['correct'], metric['total']
        if type(n) is not int or type(d) is not int or not 0 <= n <= d:
            raise InputError('Invalid raw quality denominator')
        value = n / d if d and extraction['status'] == 'evaluated' else None
        rows.append({'metric': name, 'numerator': n, 'denominator': d, 'value': value, 'proposed_threshold': threshold,
                     'status': 'not_evaluated' if value is None else 'meets_proposal' if value >= threshold else 'below_proposal'})
    return {'target_version': target_version, 'authority': 'informational_proposal_not_frozen_acceptance',
            'acceptance_config_modified': False, 'records': rows}
