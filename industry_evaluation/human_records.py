"""Validate supplied human records; this module never creates reviews."""
from industry_core.date_policy import instant
from industry_core.errors import InputError
from industry_core.run_context import read_json, within

DIMENSIONS = ('factual_correctness', 'evidence_sufficiency', 'numeric_consistency', 'structure_comparison', 'risks_limitations')


def human_records(view):
    from industry_core.input_bundle import frozen_validation_inputs
    report = view.payload('reports/report.json')
    frozen = frozen_validation_inputs(view)
    result = {'report_id': report['report_id'], 'status': 'not_evaluated_no_human_review', 'report_records': [], 'browser_records': []}
    for kind, field in [('report', 'report_records'), ('browser', 'browser_records')]:
        path = within(view.data_root, f'evaluation/{kind}_reviews_v1.json')
        if frozen is not None:
            data = frozen.get(kind + '_reviews')
            if data is None:
                continue
        else:
            if not path.is_file():
                continue
            data = read_json(path)
        if data.get('schema_version') != '2.0.0':
            raise InputError('Human review file must use the V2 schema')
        for record in data.get('records', []):
            if record.get('run_id') != view.context.run_id:
                continue
            if record.get('report_id') != report['report_id']:
                raise InputError('Human review names the wrong report for the selected run')
            if (record.get('reviewer_type') != 'human' or not record.get('reviewer_id') or not record.get('reviewed_at')
                    or record.get('report_sha256') != view.manifest['artifacts']['reports/report.json']['sha256']):
                raise InputError('Human review must bind to an actual reviewer and exact report artifact')
            instant(record['reviewed_at'], 'time')
            if kind == 'report':
                ratings = record.get('ratings', {})
                if set(ratings) != set(DIMENSIONS) or any(type(v) not in (int, float) or not 1 <= v <= 5 for v in ratings.values()):
                    raise InputError('Report human review requires all five rating dimensions')
            elif record.get('selection_checked') is not True or record.get('download_checked') is not True:
                raise InputError('Browser review must record actual selection and download checks')
            if not isinstance(record.get('unresolved_critical_errors'), list):
                raise InputError('Human review must enumerate unresolved critical errors')
            result[field].append(record)
    for field in ('report_records', 'browser_records'):
        latest = {}
        for record in sorted(result[field], key=lambda r: instant(r['reviewed_at'], 'time')):
            previous = latest.get(record['reviewer_id'])
            if previous is not None and instant(previous['reviewed_at'], 'time') == instant(record['reviewed_at'], 'time') and previous != record:
                raise InputError('Conflicting human decisions at the same timestamp')
            latest[record['reviewer_id']] = record
        result[field] = list(latest.values())
    ratings = [v for r in result['report_records'] for v in r['ratings'].values()]
    result['independent_report_reviewers'] = len(result['report_records'])
    result['mean_report_rating'] = sum(ratings) / len(ratings) if ratings else None
    result['unresolved_critical_errors'] = [e for r in result['report_records'] + result['browser_records'] for e in r['unresolved_critical_errors']]
    if result['report_records'] or result['browser_records']:
        result['status'] = 'human_records_supplied'
    return result
