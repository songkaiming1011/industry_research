"""Verify task IDs, null decisions, temporal scope, copied inputs and a read-only CLI."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from industry_core.date_policy import instant
from industry_core.run_context import code_manifest, file_hash, load_research_config, read_json, within
from industry_core.run_view import run_digest
from industry_core.state_policy import forbid_secrets


def main():
    if (OUT / 'verification.json').exists():
        raise RuntimeError('Use fresh verification evidence')
    tasks = read_json(OUT / 'tasks.json')
    config = load_research_config(OUT / 'review_workspace_config.json')
    root = Path(config['data_root'])
    folder = root / 'runs' / tasks['run_id']
    manifest = read_json(folder / 'artifact_manifest.json')
    cutoff = instant(config['research_cutoff'])
    def payload(name):
        if file_hash(folder / name) != manifest['artifacts'][name]['sha256']:
            raise RuntimeError('Canonical artifact changed')
        return read_json(folder / name)['payload']
    relations = {r['relation_id']: r for r in payload('processed/relations.json')}
    mappings = {r['object_id']: r for r in payload('processed/entity_mapping_candidates.json')}
    events = {r['object_id']: r for r in payload('processed/event_review_candidates.json')}
    sources = {(s['document_id'], s['document_version']): s for s in payload('processed/sources.json')}
    rows = []
    def check(name, ok):
        rows.append({'check': name, 'passed': bool(ok)})
    check('relation_ids_complete', {r['relation_id'] for r in tasks['relation_queue']} == set(relations))
    check('relations_canonical_and_undecided', all(r['relation'] == relations[r['relation_id']] and r['human_decision'] is None
                                                 and r['reviewer_id'] is None for r in tasks['relation_queue']))
    refs = [s for r in tasks['relation_queue'] for s in r['sources']] + [r['source'] for r in tasks['mapping_reading_sample']]
    check('source_bindings_and_dates', all(s['source_sha256'] == sources[(s['document_id'], s['document_version'])]['sha256']
                                         and instant(s['published_at']) <= cutoff and s['locator'] for s in refs))
    check('mapping_sample_only_known_unresolved', all(r['candidate'] == mappings[r['candidate']['object_id']]
                                                    and r['candidate']['program_status'] == 'unresolved'
                                                    and r['human_decision'] is None and r['reviewer_id'] is None for r in tasks['mapping_reading_sample']))
    check('event_queue_known_and_undecided', all(r['candidate'] == events[r['candidate']['object_id']]
                                               and instant(r['candidate']['event']['available_at']) <= cutoff
                                               and r['human_decision'] is None and r['reviewer_id'] is None for r in tasks['event_queue']))
    finance = tasks['financial_requested_observations']
    check('seventy_unique_requested_slots', len(finance) == len({r['task_id'] for r in finance}) == 70)
    check('requests_within_cutoff_not_asserted_values', all(instant(r['requested_period'] + '-12-31') <= cutoff
          and all(r[k] is None for k in ('confirmed_raw_value', 'confirmed_unit', 'confirmed_currency', 'confirmed_scope', 'confirmed_locator', 'reviewer_id', 'reviewed_at')) for r in finance))
    check('copied_financial_input_still_empty', read_json(within(root, config['metrics']))['metrics'] == [])
    check('copied_review_inputs_still_empty', read_json(within(root, config['financial_reviews']))['records'] == []
          and read_json(within(root, config['reviewed_relations']))['review_records'] == []
          and read_json(within(root, config['reviewed_relations'])).get('knowledge_review_records', []) == [])
    original = payload('logs/build_inputs.json')['files']
    check('original_build_inputs_unchanged', all(file_hash(within(root, r['path'])) == r['sha256'] for r in original.values()))
    check('still_verification_unconfirmed', config['acceptance_profile'] == 'verification' and tasks['cutoff_confirmed'] is False)
    env = {k: v for k, v in os.environ.items() if not any(x in k.upper() for x in ('API_KEY', 'TOKEN', 'SECRET', 'PASSWORD'))}
    env.update(PYTHONIOENCODING='utf-8', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
    args = [sys.executable, '-X', 'utf8', 'scripts/review_industry_relations.py', 'list', '--config',
            str(OUT / 'review_workspace_config.json'), '--run-id', tasks['run_id'], '--status', 'candidate']
    start = time.monotonic()
    with (OUT / 'relation_cli_readonly.log').open('x', encoding='utf-8') as stream:
        proc = subprocess.run(args, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    displayed = [line.split('\t')[0] for line in (OUT / 'relation_cli_readonly.log').read_text(encoding='utf-8').splitlines() if '\t' in line]
    check('new_workspace_readonly_cli', proc.returncode == 0 and set(displayed) == set(relations))
    check('snapshot_preserved', run_digest(root, tasks['run_id']) == tasks['snapshot_digest'])
    check('source_preserved', code_manifest(ROOT)['code_version'] == tasks['source'])
    protected = read_json(ROOT / 'docs/implementation_v2/offline_completion_20261029/preservation_before.json')['protected_files']
    check('lock_and_thresholds_unchanged', all(file_hash(ROOT / p) == sha for p, sha in protected.items()))
    documents = [OUT / '执行安排与确认清单.md', OUT / '关系审核导航.md', OUT / '抽取标注导航.md']
    missing = []
    for doc in documents:
        for target in re.findall(r'\]\(([^)]+)\)', doc.read_text(encoding='utf-8')):
            if not target.startswith(('https://', 'http://', '#')) and not (doc.parent / target).is_file():
                missing.append({'document': doc.name, 'target': target})
    check('document_links_valid', not missing)
    result = {'passed': all(r['passed'] for r in rows), 'checks': rows, 'missing_links': missing,
              'readonly_cli': {'command': args, 'exit_code': proc.returncode, 'seconds': round(time.monotonic() - start, 3), 'listed_relations': len(displayed)},
              'actual_human_decisions_created': 0, 'actual_gold_created': 0, 'new_metric_facts': 0,
              'production_source_modified': False, 'full_regression_rerun': False, 'network_executed': False}
    forbid_secrets(result)
    with (OUT / 'verification.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=1)
    files = {p.name: file_hash(p) for p in OUT.iterdir() if p.is_file() and p.name != 'delivery_files_final.json'}
    with (OUT / 'delivery_files_final.json').open('x', encoding='utf-8') as stream:
        json.dump(files, stream, ensure_ascii=False, indent=1)
    print(json.dumps({'passed': result['passed'], 'checks': len(rows), 'failed': [r['check'] for r in rows if not r['passed']], 'relations_listed': len(displayed)}))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
