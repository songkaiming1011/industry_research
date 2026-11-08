"""Recheck only the UI audit affected by a mistaken mode assertion; preserve failed records."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

OUT = Path(__file__).parent
ROOT = OUT.parents[2]
CHECKOUT = OUT / 'remote_clone'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--finalize-only', action='store_true', help='Reuse the already successful UI run; repeat the read-only review listing')
    args = parser.parse_args()
    initial = json.loads((OUT / 'verification.json').read_text(encoding='utf-8'))
    assert next(c for c in initial['checks'] if c['name'] == 'full_industry_offline')['exit_code'] == 0
    assert next(c for c in initial['checks'] if c['name'] == 'setup_semantic')['exit_code'] == 0
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    for key in list(env):
        if key.endswith(('_API_KEY', '_TOKEN', '_SECRET')):
            env.pop(key, None)
    env.update(PYTHONUTF8='1', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_DATASETS_OFFLINE='1')
    commands = [
        ('real_snapshot_apptest_retry02', [sys.executable, '-X', 'utf8', str(OUT / 'audit_handoff.py'), '--checkout', str(CHECKOUT), '--ui']),
        ('relation_review_list', [sys.executable, '-X', 'utf8', 'scripts/review_industry_relations.py', 'list', '--config', 'docs/协作人工核对配置.json', '--run-id', 'battery_offline_verify_001', '--status', 'candidate']),
    ]
    checks = []
    if args.finalize_only:
        text = (OUT / 'real_snapshot_apptest_retry02.log').read_text(encoding='utf-8')
        ui_result = json.loads(text.splitlines()[-1])
        assert 'Traceback (most recent call last)' not in text
        assert len(ui_result['pages']) == 7 and ui_result['offline_answer_evidence'] > 0
        assert ui_result['download_rerun_navigation_stable'] and len(ui_result['export_hashes']) == 3
        checks.append({'name': 'real_snapshot_apptest_retry02', 'exit_code': 0,
                       'reused': True, 'source': 'Previously observed successful subprocess and its complete output log'})
        commands = [(name + '_final', command) for name, command in commands[1:]]
    for name, command in commands:
        log = OUT / (name + '.log')
        if log.exists():
            raise FileExistsError('Preserve earlier checks: ' + name)
        print(json.dumps({'start': name}), flush=True)
        process = subprocess.run(command, cwd=CHECKOUT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        log.write_bytes(process.stdout)
        checks.append({'name': name, 'exit_code': process.returncode})
        print(json.dumps(checks[-1]), flush=True)
        if process.returncode:
            raise SystemExit(process.returncode)
    if subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=CHECKOUT).strip():
        raise ValueError('Audit changed tracked files in the remote checkout')
    sys.path.insert(0, str(CHECKOUT))
    from industry_core.run_context import code_manifest
    local_rows = {r['path']: r['sha256'] for r in code_manifest(ROOT)['files']}
    remote_rows = {r['path']: r['sha256'] for r in code_manifest(CHECKOUT)['files']}
    if any(local_rows.get(path) != value for path, value in remote_rows.items()):
        raise ValueError('A delivered source/config differs from the tested remote checkout')
    scratch = sorted(local_rows.keys() - remote_rows.keys())
    for path in scratch:
        ignored = subprocess.run(['git', 'check-ignore', '--quiet', path], cwd=ROOT).returncode == 0
        if not path.startswith('tmp/') or not ignored:
            raise ValueError('Undelivered non-scratch source detected: ' + path)
    result = {**{k: v for k, v in initial.items() if k != 'checks'}, 'status': 'passed',
              'initial_checks': initial['checks'], 'followup_checks': checks, 'initial_audit_failure_retained': True,
              'audit_failure_reason': 'Audit compared effective_mode with offline; existing contract uses requested_mode=offline and effective_mode=local_template.',
              'corrected_checks': ['nonempty evidence', 'requested_mode=offline', 'effective_mode=local_template', 'effective_model=None'],
              'runtime_code_version': code_manifest(CHECKOUT)['code_version'],
              'excluded_ignored_local_scratch_sources': scratch, 'delivered_source_hashes_match': True,
              'tracked_tree_unchanged': True, 'fresh_locked_dependency_install': False,
              'partner_account_push': False, 'human_browser_check': False, 'cloud_calls': False,
              'model_downloads': False}
    (OUT / 'verification_final.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
