"""One immediate local batch, with console-free children and immutable execution records."""
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from industry_core.run_context import code_manifest, read_json
FLAGS = (subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == 'nt' else 0
PYTHON = ROOT / '.venv-industry/Scripts/python.exe'
CLEAN_PYTHON = ROOT / '.venv-industry-r10/Scripts/python.exe'
OFFLINE = str(OUT / 'offline_entry.py')


def record(event, **data):
    with (OUT / 'milestones.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps({'at': datetime.now().astimezone().isoformat(), 'event': event, **data}, ensure_ascii=False) + '\n')


def command(label, arguments, *, clean=False, expected_exit=0):
    record('command_started', label=label)
    env = {k: v for k, v in os.environ.items() if not any(s in k.upper() for s in ('API_KEY', 'TOKEN', 'PASSWORD', 'SECRET'))}
    env.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', PYTHONIOENCODING='utf-8')
    with (OUT / (label + '.driver.log')).open('x', encoding='utf-8') as stream:
        result = subprocess.run([str(CLEAN_PYTHON if clean else PYTHON), '-X', 'utf8', str(OUT / 'run_logged.py'), label, *map(str, arguments)],
                                cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT, creationflags=FLAGS)
    detail = read_json(OUT / (label + '.command.json'))
    record('command_finished', label=label, exit_code=detail['exit_code'], wrapper_exit=result.returncode, expected_exit=expected_exit)
    if result.returncode != expected_exit or detail['exit_code'] != expected_exit:
        raise RuntimeError('Recorded command failed: ' + label)


def main():
    result = {'passed': False, 'main_run': 'battery_offline_verify_001', 'clean_run': 'offline_clean_verify_001',
              'profile': 'verification', 'cutoff_confirmed': False, 'online_executed': False, 'overall_final_acceptance_completed': False}
    record('started', pid=os.getpid())
    try:
        checks = OUT / 'exit_verification_retry/results.json'
        deadline = time.monotonic() + 1200
        while not checks.exists():
            if time.monotonic() > deadline:
                raise RuntimeError('Offline regression result not available within wait budget')
            time.sleep(5)
        if not read_json(checks)['passed']:
            raise RuntimeError('Final isolated offline regression failed')
        frozen = read_json(OUT / 'source_manifest_frozen.json')
        if code_manifest(ROOT) != frozen:
            raise RuntimeError('Production source changed after preparation')
        result['source'] = frozen['code_version']
        command('clean_environment', [OUT / 'prepare_batch.py', '--inventory'], clean=True)
        command('clean_pip_check', ['-m', 'pip', 'check'], clean=True)
        command('main_pipeline', [OFFLINE, 'scripts/industry_pipeline.py', 'build', '--config', OUT / 'verification_config.json', '--run-id', result['main_run']])
        command('clean_pipeline', [OFFLINE, 'scripts/industry_pipeline.py', 'build', '--config', OUT / 'clean_config.json', '--run-id', result['clean_run']], clean=True)
        for profile in ('minimal', 'full'):
            command('audit_' + profile, [OFFLINE, 'scripts/validate_industry_run.py', '--config', OUT / 'verification_config.json',
                                         '--run-id', result['main_run'], '--profile', profile, '--output', OUT / ('audit_' + profile + '.json')], expected_exit=1)
        command('batch_business_checks', [OFFLINE, OUT / 'verify_batch.py'])
        command('delivery_checks', [OFFLINE, ROOT / 'docs/implementation_v2/core_closure_20261028/check_delivery.py', '--run-id', result['main_run'], '--output', OUT / 'delivery_checks.json'])
        command('policy_checks', [OFFLINE, ROOT / 'docs/implementation_v2/core_closure_20261028/check_policies.py', '--run-id', result['main_run'], '--output', OUT / 'policy_checks.json'])
        command('app_tests', [ROOT / 'docs/implementation_v2/core_closure_20261028/probe_dashboard.py', '--config', OUT / 'verification_config.json', '--run-id', result['main_run'], '--output', OUT / 'app_test_outputs'])
        command('performance', ['scripts/benchmark_industry.py', '--config', OUT / 'verification_config.json', '--run-id', result['main_run'], '--samples', '20', '--cold-samples', '3', '--output', OUT / 'performance_samples.json'])
        command('human_work_packet', [OFFLINE, 'scripts/prepare_industry_reviews.py', '--config', OUT / 'verification_config.json', '--run-id', result['main_run'], '--output', 'evaluation/offline_work_packet_20261029', '--blind'])
        command('delivery_index', [OFFLINE, 'scripts/export_industry_delivery.py', '--config', OUT / 'verification_config.json', '--run-id', result['main_run'], '--output', OUT / 'delivery',
                                  '--support-document', ROOT / 'docs/implementation_v2/core_closure_20261028/network/model_origin_verification.json',
                                  '--support-document', OUT / '操作与核对指南.md'])
        command('credential_and_final_checks', [OFFLINE, OUT / 'verify_final.py'])
        result['passed'] = True
    except Exception as exc:
        result['error_type'] = type(exc).__name__
        traceback.print_exc()
        record('failed', error_type=type(exc).__name__, detail=str(exc))
    result['finished_at'] = datetime.now().astimezone().isoformat()
    with (OUT / 'batch_result.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=1)
    record('finished', passed=result['passed'])
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    with (OUT / 'batch_driver.log').open('x', encoding='utf-8', buffering=1) as stream:
        sys.stdout = sys.stderr = stream
        raise SystemExit(main())
