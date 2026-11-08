"""Read-only checks on a completed main snapshot, followed by one fresh full clean build."""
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
PYTHON = str(ROOT / '.venv-industry/Scripts/python.exe')
ENV = dict(os.environ, HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
FLAGS = (subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == 'nt' else 0


def record(event, **values):
    with (OUT / 'closeout03_milestones.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps({'at': datetime.now(SHANGHAI).isoformat(), 'event': event, **values}, ensure_ascii=False) + '\n')


def command(label, *arguments, python=PYTHON):
    record('command_started', label=label)
    with (OUT / (label + '.driver.log')).open('x', encoding='utf-8') as output:
        completed = subprocess.run([python, '-X', 'utf8', str(OUT / 'run_checks_closeout02.py'), '--label', label, '--', *map(str, arguments)],
                                   cwd=ROOT, env=ENV, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT, creationflags=FLAGS)
    data = read_json(OUT / (label + '.command.json'))
    record('command_exited', label=label, exit_code=data['exit_code'], wrapper_exit=completed.returncode)
    if completed.returncode != 0 or data['exit_code'] != 0:
        raise RuntimeError('Remaining-work command failed: ' + label)


def main():
    if (OUT / 'closeout03_result.json').exists() or (OUT / 'closeout03_clean_data').exists():
        raise RuntimeError('Use new remaining-work outputs')
    frozen = read_json(OUT / 'source_manifest_frozen.json')
    if code_manifest(ROOT) != frozen or not read_json(OUT / 'exit_verification_final/results.json')['passed']:
        raise RuntimeError('Tested production source changed')
    view = RunView(ROOT / 'data/industry', MAIN)
    if view.context.run_status != 'completed' or view.context.acceptance_profile != 'verification':
        raise RuntimeError('A completed verification main snapshot is required')
    for name in ('retry02_delivery_checks.json', 'retry02_policy_checks.json', 'retry02_ui_outputs/results.json'):
        if not read_json(OUT / name)['passed']:
            raise RuntimeError('Prior real checks have not passed')
    record('started', run_id=MAIN, clean_run=CLEAN, source=frozen['code_version'], main_digest=view.digest)
    failure = None
    try:
        command('closeout03_native_probe', OUT / 'probe_no_console_recording.py')
        previous = OUT / 'closeout02_question_replay_outputs'
        if any(file_hash(previous / name) != digest for name, digest in read_json(previous / 'files.json').items()):
            raise RuntimeError('Recorded successful question replay changed')
        packet = read_json(previous / 'question_answers.json')
        if packet['run_id'] != MAIN or packet['execution_code_version'] != frozen['code_version'] or len(packet['records']) != 20:
            raise RuntimeError('Question replay does not match the completed run and tested code')
        record('prior_question_replay_verified', actual_program_exit=0, prior_wrapper_exit=120, questions=20)
        command('closeout03_clean_setup', OUT / 'rebuild_clean_closeout02.py', '--destination', 'closeout03_clean_data',
                '--config-output', 'closeout03_clean_research.json', '--input-evidence', 'closeout03_clean_inputs.json',
                '--run-id', CLEAN, '--build-label', 'closeout03_clean_pipeline', python=str(ROOT / '.venv-industry-r10/Scripts/python.exe'))
        command('closeout03_compare', OUT / 'compare_rebuild.py', '--main-run', MAIN, '--clean-root', 'closeout03_clean_data',
                '--clean-run', CLEAN, '--output', 'closeout03_comparison.json')
        command('closeout03_performance', 'scripts/benchmark_industry.py', '--config', CONFIG, '--run-id', MAIN,
                '--samples', '20', '--cold-samples', '3', '--output', OUT / 'closeout03_performance_samples.json')
        command('closeout03_credential_check', OUT / 'check_credentials_retry02.py', '--run-id', MAIN, '--output', 'closeout03_credential_scan.json')
        after = RunView(ROOT / 'data/industry', MAIN)
        if after.digest != view.digest or code_manifest(ROOT) != frozen:
            raise RuntimeError('Main snapshot or tested source changed during remaining checks')
        with (OUT / 'closeout03_main_preservation.json').open('x', encoding='utf-8') as stream:
            json.dump({'passed': True, 'before_digest': view.digest, 'after_digest': after.digest}, stream)
    except Exception as exc:
        failure = type(exc).__name__
        record('failed', error_type=failure)
    result = {'passed': failure is None, 'error_type': failure, 'main_run': MAIN, 'clean_run': CLEAN,
              'source': frozen['code_version'], 'profile': 'verification', 'cutoff_confirmed': False,
              'online_executed': False, 'human_evaluation_completed': False,
              'finished_at': datetime.now(SHANGHAI).isoformat(), 'main_snapshot_writes': False}
    with (OUT / 'closeout03_result.json').open('x', encoding='utf-8') as stream:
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
