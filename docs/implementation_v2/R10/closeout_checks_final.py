"""Final real-run integrity, deterministic business rebuild and source preservation."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.run_context import code_manifest, load_research_config, read_json, file_hash, canonical_bytes
from industry_core.run_view import RunView


def normalized(value):
    if isinstance(value, dict):
        return {k: normalized(v) for k, v in value.items() if k not in {
            'run_id', 'report_id', 'generated_at', 'timings_ms', 'elapsed_ms', 'timings_seconds'}}
    if isinstance(value, list):
        return [normalized(v) for v in value]
    return value


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    out = {'checks': [], 'runs': {}}
    def check(name, ok, **detail):
        out['checks'].append({'check': name, 'passed': bool(ok), **detail})
    configurations = {'demo_run_002': ROOT / 'config/industry/battery_r6_verification.json',
                      'r10_clean_real_002': Path(__file__).parent / 'final_clean_research.json'}
    views = {}
    source = read_json(Path(__file__).parent / 'source_manifest_final.json')
    check('final_source_matches_frozen_manifest', source == code_manifest(ROOT))
    for run_id, path in configurations.items():
        config = load_research_config(path)
        view = RunView(config['data_root'], run_id)
        views[run_id] = view
        check(run_id + ':completed', view.context.run_status == 'completed' and not view.is_staging)
        check(run_id + ':frozen_code', view.context.code_version == source['code_version'])
        decision = view.payload('evaluation/acceptance.json')
        check(run_id + ':verification_only', decision['passed'] is True and decision['profile'] == 'verification')
        logs = [view.payload(f'logs/build_{i:03}.json') for i in range(1, 11)]
        check(run_id + ':ten_stages', len(logs[-1]['events']) == 10 and all(x['status'] == 'succeeded' for x in logs[-1]['events']))
        report = view.payload('reports/report.json')
        exports = {}
        for name, record in view.payload('logs/report_summary.json')['files'].items():
            item = view.payload(f'reports/exports/{name}.json')
            content = base64.b64decode(item['content_base64'], validate=True)
            digest = hashlib.sha256(content).hexdigest()
            check(run_id + ':explicit_profile:' + name, 'verification' in content.decode('utf-8') and 'minimal/full' in content.decode('utf-8'))
            check(run_id + ':export:' + name, bool(content) and digest == record['sha256'] == item['sha256'] and item['report_id'] == report['report_id'])
            exports[name] = {'sha256': digest, 'bytes': len(content)}
        decision['claim_records'] = len(decision['claim_records'])
        check(run_id + ':report_profile', report['acceptance_profile'] == view.context.acceptance_profile)
        decision['evidence_records'] = len(decision['evidence_records'])
        decision.pop('financial')
        out['runs'][run_id] = {'context': view.context.to_dict(), 'decision': decision, 'report_id': report['report_id'], 'report_state': report['state'],
                              'exports': exports, 'sources': len(view.payload('processed/sources.json')), 'chunks': len(view.payload('processed/chunks.json')),
                              'relations': len(view.payload('processed/relations.json')), 'events': len(view.payload('processed/events.json')),
                              'metrics': len(view.payload('processed/metrics.json'))}
    a, b = views.values()
    for relative in ['processed/' + name + '.json' for name in ['sources', 'chunks', 'entities', 'relations', 'relation_evidence', 'events', 'event_evidence',
                                                                              'metrics', 'financial_comparisons', 'research_scores']] + [
            'graphs/graph.json', 'indices/chunk_entities.json', 'indices/retrieval_config.json', 'qa/answers.json', 'reports/report.json']:
        left, right = normalized(a.payload(relative)), normalized(b.payload(relative))
        check('deterministic:' + relative, left == right,
              normalized_sha256_a=hashlib.sha256(canonical_bytes(left)).hexdigest(), normalized_sha256_b=hashlib.sha256(canonical_bytes(right)).hexdigest())
    check('same_embedding_vectors', a.payload('indices/chunk_vectors.json')['vectors']['sha256'] == b.payload('indices/chunk_vectors.json')['vectors']['sha256'])
    baseline = read_json(ROOT / 'docs/implementation_v2/R8/closeout_20261027/historical_audit_hashes.before.json')
    audit_rows = baseline['files'] if isinstance(baseline, dict) and 'files' in baseline else baseline
    if isinstance(audit_rows, dict):
        audit_rows = [{'path': k, 'sha256': v} for k, v in audit_rows.items()]
    for row in audit_rows:
        check('historical_audit:' + row['path'], file_hash(ROOT / row['path']) == row['sha256'])
    previous = read_json(ROOT / 'data/industry/runs/.staging/battery_r9_verify_001/logs/source_manifest.json')['payload']
    old, new = ({r['path']: r['sha256'] for r in m['files']} for m in (previous, source))
    changed = sorted(k for k in old if k in new and old[k] != new[k])
    allowed = ['industry_core/pipeline.py', 'industry_core/snapshot_store.py', 'scripts/validate_industry_run.py', 'scripts/verify_industry_r0.py', 'tests/industry/test_r1_context.py',
               'industry_reporting/report_builder.py', 'industry_reporting/report_render.py']
    check('old_source_preserved', not set(old) - set(new) and changed == sorted(allowed), changed_existing_files=changed,
          missing_files=sorted(set(old)-set(new)), new_files=sorted(set(new)-set(old)))
    check('frozen_gate_thresholds_unchanged', file_hash(ROOT / 'config/industry/acceptance_v2.json') == old['config/industry/acceptance_v2.json'])
    check('lock_unchanged', file_hash(ROOT / 'requirements-industry.lock.txt') == old['requirements-industry.lock.txt'])
    out['passed'] = all(c['passed'] for c in out['checks'])
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(json.dumps({'passed': out['passed'], 'checks': len(out['checks']), 'failed': [c['check'] for c in out['checks'] if not c['passed']]}, ensure_ascii=False))
    return 0 if out['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
