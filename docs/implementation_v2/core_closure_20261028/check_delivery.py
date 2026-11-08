"""Read-only follow-up evidence; preserves historical runs and gate files."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.run_context import code_manifest, file_hash, read_json, load_research_config
from industry_core.run_view import RunView
from industry_core.date_policy import instant


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    config = load_research_config(ROOT / 'config/industry/battery_core_verification.json')
    view = RunView(config['data_root'], args.run_id)
    checks = []
    def check(name, value): checks.append({'check': name, 'passed': bool(value)})
    baseline = read_json(Path(__file__).parent / 'baseline_source_manifest.json')
    current = code_manifest(ROOT)
    old, new = ({r['path']: r['sha256'] for r in m['files']} for m in (baseline, current))
    changed = sorted(k for k in old.keys() & new.keys() if old[k] != new[k])
    check('no_previous_source_deleted', not old.keys() - new.keys())
    for name in ('config/industry/acceptance_v2.json', 'requirements-industry.lock.txt'):
        check('unchanged:' + name, old[name] == new[name])
    legacy = [k for k in old if k.startswith(('analysis/', 'backtest/', 'factors/', 'ml/', 'risk_model/', 'utils/'))]
    check('old_multifactor_source_unchanged', all(old[k] == new[k] for k in legacy))
    audit = read_json(ROOT / 'docs/implementation_v2/R8/closeout_20261027/historical_audit_hashes.before.json')
    audit = audit.get('files', audit) if isinstance(audit, dict) else audit
    if isinstance(audit, dict): audit = [{'path': k, 'sha256': v} for k, v in audit.items()]
    for row in audit: check('audit:' + row['path'], file_hash(ROOT / row['path']) == row['sha256'])
    for run_id in ('demo_run_001', 'demo_run_002'):
        previous = RunView(config['data_root'], run_id)
        check('previous_snapshot_integrity:' + run_id, previous.context.run_status == 'completed')
    check('source_frozen', view.context.code_version == current['code_version'])
    check('completed_verification_only', view.context.run_status == 'completed' and view.context.acceptance_profile == 'verification')
    acceptance = view.payload('evaluation/acceptance.json')
    check('acceptance_passed', acceptance['passed'] is True)
    check('frozen_validation_inputs', acceptance['validation_inputs_sha256'] == view.manifest['artifacts']['evaluation/input_bundle.json']['sha256'])
    events = view.payload('logs/build_010.json')['events']
    check('ten_successful_stages', len(events) == 10 and all(r['status'] == 'succeeded' for r in events))
    report = view.payload('reports/report.json')
    exports = {}
    for name, record in view.payload('logs/report_summary.json')['files'].items():
        item = view.payload('reports/exports/' + name + '.json')
        blob = base64.b64decode(item['content_base64'], validate=True)
        check('export:' + name, blob and hashlib.sha256(blob).hexdigest() == record['sha256'] == item['sha256'] and item['report_id'] == report['report_id'])
        exports[name] = {'bytes': len(blob), 'sha256': record['sha256']}
    sources = view.payload('processed/sources.json')
    for source in sources:
        check('original_hash:' + source['document_id'], file_hash(Path(config['data_root']) / source['local_path']) == source['sha256'])
    chunks = view.payload('processed/chunks.json')
    check('cutoff', all(instant(r['available_at']) <= instant(view.context.research_cutoff) for r in chunks))
    check('report_run', report['run_id'] == args.run_id and report['research_cutoff'] == view.context.research_cutoff)
    relations = view.payload('processed/relations.json')
    metrics = view.payload('processed/metrics.json')
    result = {'passed': all(c['passed'] for c in checks), 'checks': checks, 'code_version': current['code_version'],
              'changed_source': changed, 'added_source': sorted(new.keys() - old.keys()),
              'run_id': args.run_id, 'profile': view.context.acceptance_profile, 'cutoff_confirmation': 'user_declined_confirmation_verification_only',
              'sources': len(sources), 'chunks': len(chunks), 'relations': len(relations),
              'human_approved_relations': sum(r['review_status'] == 'human_approved' for r in relations),
              'events': len(view.payload('processed/events.json')), 'metrics': len(metrics),
              'verified_metrics': sum(r['quality_status'] == 'verified' for r in metrics),
              'exports': exports, 'human_summary': acceptance['human_review_summary'], 'online': acceptance['online_status']}
    with args.output.open('x', encoding='utf-8') as stream: json.dump(result, stream, ensure_ascii=False, indent=1)
    print(json.dumps({'passed': result['passed'], 'checks': len(checks), 'failed': [c['check'] for c in checks if not c['passed']]}, ensure_ascii=False))
    return 0 if result['passed'] else 1


if __name__ == '__main__': raise SystemExit(main())
