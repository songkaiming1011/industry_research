"""Bounded credential-pattern scan and final read-only evidence aggregation."""
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from industry_core.run_context import code_manifest, file_hash, read_json
from industry_core.run_view import RunView, run_digest
from industry_core.state_policy import forbid_secrets


def main():
    view = RunView(ROOT / 'data/industry', 'battery_offline_verify_001')
    frozen = read_json(OUT / 'source_manifest_frozen.json')
    baseline = {r['path']: r['sha256'] for r in read_json(OUT / 'baseline.json')['files']}
    current = code_manifest(ROOT)
    paths = {ROOT / r['path'] for r in current['files'] if baseline.get(r['path']) != r['sha256']
             and r['path'].startswith(('industry_', 'knowledge/', 'scripts/', 'tests/industry/'))}
    work = ROOT / 'data/industry/evaluation/offline_work_packet_20261029'
    for folder in (view.folder, OUT / 'delivery', work):
        paths.update(p for p in folder.rglob('*') if p.is_file() and p.suffix in {'.json', '.md', '.html', '.py', '.log', '.txt'})
    paths.update(p for p in OUT.iterdir() if p.is_file() and p.suffix in {'.json', '.md', '.html', '.py', '.log', '.txt'})
    findings = []
    for path in sorted(paths):
        data = path.read_bytes()
        kinds = []
        if re.search(rb'\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}', data):
            kinds.append('provider_key_pattern')
        if path.suffix == '.json':
            try:
                forbid_secrets(read_json(path))
            except Exception:
                kinds.append('sensitive_field_or_invalid_json')
        if kinds:
            findings.append({'path': path.relative_to(ROOT).as_posix(), 'kinds': kinds})
    snapshot = read_json(OUT / 'delivery/assets_manifest.json')
    preserved = all(run_digest(ROOT / 'data/industry', run) == digest for run, digest in read_json(OUT / 'preservation_before.json')['snapshots'].items())
    extraction = view.payload('evaluation/extraction.json')
    drafts = read_json(work / 'financial_drafts.json')
    index_ok = snapshot['snapshot_digest'] == view.digest and snapshot['snapshot_source'] == frozen['code_version'] and snapshot['same_source_version']
    passed = (not findings and current == frozen and preserved and index_ok
              and read_json(OUT / 'business_checks.json')['passed'] and read_json(OUT / 'delivery_checks.json')['passed']
              and read_json(OUT / 'policy_checks.json')['passed'] and read_json(OUT / 'app_test_outputs/results.json')['passed'])
    result = {'passed': passed, 'source': current['code_version'], 'scan': {'files': len(paths), 'findings': findings,
              'scope': 'changed project code, current batch records, new main run, delivery and work packet; known key patterns and JSON sensitive fields',
              'environment_credential_values_available': False, 'general_security_certification': False},
              'old_snapshots_preserved': preserved, 'delivery_index_bound': index_ok,
              'main': view.context.run_id, 'sources': len(view.payload('processed/sources.json')), 'chunks': len(view.payload('processed/chunks.json')),
              'candidate_relations': len(view.payload('processed/relations.json')), 'events': len(view.payload('processed/events.json')),
              'mapping_occurrences': len(view.payload('processed/entity_mapping_candidates.json')),
              'extraction_samples': extraction['sample_count'], 'extraction_labels': extraction['labeled_sentences'],
              'financial_drafts': len(drafts['records']), 'metric_facts': len(view.payload('processed/metrics.json')),
              'actual_approved_relations': sum(r['review_status'] == 'human_approved' for r in view.payload('processed/relations.json')),
              'online': 'not_run', 'human_acceptance': 'not_completed', 'overall_final_acceptance_completed': False}
    with (OUT / 'final_checks.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in result.items() if k != 'scan'}, ensure_ascii=False))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
