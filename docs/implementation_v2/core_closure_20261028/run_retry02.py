"""One-shot offline verification runner, launched by the Windows task scheduler."""
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from industry_core.date_policy import SHANGHAI
from industry_core.run_context import code_manifest, file_hash, read_json
from industry_core.run_view import RunView

MAIN = 'battery_core_verify_002'
CLEAN = 'core_clean_verify_002'
CONFIG = 'config/industry/battery_core_verification.json'
ENV = dict(os.environ, HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
PYTHON = str(ROOT / '.venv-industry/Scripts/python.exe')


def session_id():
    import ctypes
    from ctypes import wintypes
    value = wintypes.DWORD()
    if not ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(value)):
        raise RuntimeError('Cannot determine native task session')
    return value.value



def record(event, **details):
    with (OUT / 'retry02_milestones.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps({'at': datetime.now(SHANGHAI).isoformat(), 'event': event, **details}, ensure_ascii=False) + '\n')


def command(label, *arguments, expected=0):
    record('command_started', label=label)
    subprocess.run([PYTHON, '-X', 'utf8', str(OUT / 'run_checks_retry02.py'), '--label', label, '--', *map(str, arguments)], cwd=ROOT, env=ENV, check=False, stdin=subprocess.DEVNULL,
                   creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == 'nt' else 0)
    result = read_json(OUT / (label + '.json'))
    record('command_exited', label=label, exit_code=result['exit_code'])
    if result['exit_code'] != expected:
        raise RuntimeError('Unexpected exit in ' + label)
    return result


def main():
    if (OUT / 'retry02_result.json').exists() or (ROOT / 'data/industry/runs/.staging' / MAIN).exists():
        raise RuntimeError('Durable run IDs and outputs must be new')
    frozen = read_json(OUT / 'source_manifest_frozen.json')
    regression = read_json(OUT / 'exit_verification_final/results.json')
    if not regression['passed'] or regression['offline_test_summary']['failures'] or regression['offline_test_summary']['errors']:
        raise RuntimeError('Final isolated offline regression must pass before real builds')
    if code_manifest(ROOT) != frozen:
        raise RuntimeError('Source differs from the frozen tested manifest')
    record('started', main_run=MAIN, clean_run=CLEAN, source=frozen['code_version'], pid=os.getpid(), session_id=session_id())
    clean = None
    failure = None
    try:
        command('retry02_report_build', 'scripts/industry_pipeline.py', 'stage', '--stage', 'report', '--config',
                CONFIG, '--run-id', MAIN)
        stage = ROOT / 'data/industry/runs/.staging' / MAIN
        prefix = {p.relative_to(stage).as_posix(): file_hash(p) for p in stage.rglob('*') if p.is_file()
                  and p.name not in {'run.json', 'artifact_manifest.json'}}
        with (OUT / 'retry02_prefix_hashes.json').open('x', encoding='utf-8') as stream:
            json.dump(prefix, stream, indent=1)
        relative = 'evaluation/human_work_core002_20261028'
        command('retry02_worklist', 'scripts/prepare_industry_reviews.py', '--config', CONFIG, '--run-id', MAIN, '--output', relative)
        command('retry02_accept', 'scripts/industry_pipeline.py', 'accept', '--config', CONFIG,
                '--run-id', MAIN, '--validation-inputs', 'data/industry/' + relative + '/validation_manifest.json')
        completed = ROOT / 'data/industry/runs' / MAIN
        unchanged = all(file_hash(completed / name) == digest for name, digest in prefix.items())
        with (OUT / 'retry02_prefix_preservation.json').open('x', encoding='utf-8') as stream:
            json.dump({'passed': unchanged, 'files': len(prefix)}, stream)
        if not unchanged:
            raise RuntimeError('Prerequisite artifacts changed during accept')
        command('retry02_delivery_check', OUT / 'check_delivery.py', '--run-id', MAIN, '--output', OUT / 'retry02_delivery_checks.json')
        for profile in ('minimal', 'full'):
            command('retry02_audit_' + profile, 'scripts/validate_industry_run.py', '--config', CONFIG, '--run-id', MAIN, '--profile', profile,
                    '--output', OUT / ('retry02_audit_' + profile + '_gaps.json'), expected=1)
        command('retry02_ui', OUT / 'probe_dashboard.py', '--config', CONFIG, '--run-id', MAIN, '--output', OUT / 'retry02_ui_outputs')
        command('retry02_policy_checks', OUT / 'check_policies.py', '--run-id', MAIN, '--output', OUT / 'retry02_policy_checks.json')
        command('retry02_question_replay', 'scripts/replay_industry_questions.py', '--config', CONFIG, '--run-id', MAIN,
                '--questions', 'config/industry/retrieval_acceptance_questions_v1.json', '--output', OUT / 'retry02_question_replay')
    except Exception as exc:
        failure = type(exc).__name__
        record('main_check_failed', error_type=failure)
    if failure is None:
        clean_python = ROOT / '.venv-industry-r10/Scripts/python.exe'
        with (OUT / 'retry02_clean_launcher.log').open('x', encoding='utf-8') as stream:
            clean = subprocess.Popen([str(clean_python), '-X', 'utf8', str(OUT / 'run_checks_retry02.py'), '--label', 'retry02_clean_setup', '--',
                                      str(OUT / 'rebuild_clean_retry02.py'), '--destination', 'retry02_clean_data', '--config-output', 'retry02_clean_research.json',
                                      '--input-evidence', 'retry02_clean_inputs.json', '--run-id', CLEAN, '--build-label', 'retry02_clean_pipeline'],
                                     cwd=ROOT, env=ENV, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                                     creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == 'nt' else 0)
        record('clean_worker_started', pid=clean.pid)
    clean_exit = clean.wait() if clean is not None else 1
    record('clean_worker_exited', exit_code=clean_exit)
    if clean_exit != 0:
        failure = failure or 'CleanRebuildFailed'
    if failure is None:
        try:
            command('retry02_compare', OUT / 'compare_rebuild.py', '--main-run', MAIN, '--clean-root', 'retry02_clean_data',
                    '--clean-run', CLEAN, '--output', 'retry02_comparison.json')
            command('retry02_performance', 'scripts/benchmark_industry.py', '--config', CONFIG,
                    '--run-id', MAIN, '--samples', '20', '--cold-samples', '3', '--output', OUT / 'retry02_performance_samples.json')
            command('retry02_credential_check', OUT / 'check_credentials_retry02.py', '--run-id', MAIN, '--output', 'retry02_credential_scan.json')
        except Exception as exc:
            failure = type(exc).__name__
            record('final_check_failed', error_type=failure)
    result = {'passed': failure is None, 'error_type': failure, 'main_run': MAIN, 'clean_run': CLEAN,
              'source': frozen['code_version'], 'profile': 'verification', 'cutoff_confirmed': False,
              'online_executed': False, 'human_evaluation_completed': False,
              'finished_at': datetime.now(SHANGHAI).isoformat()}
    if failure is None:
        view = RunView(ROOT / 'data/industry', MAIN)
        result['data'] = {'sources': len(view.payload('processed/sources.json')), 'chunks': len(view.payload('processed/chunks.json')),
                          'relations': len(view.payload('processed/relations.json')), 'events': len(view.payload('processed/events.json')),
                          'metrics': len(view.payload('processed/metrics.json'))}
    with (OUT / 'retry02_result.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=1)
    record('finished', passed=result['passed'])
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    try:
        exit_code = main()
    except Exception as exc:
        record('launcher_failed', error_type=type(exc).__name__)
        exit_code = 1
    raise SystemExit(exit_code)
