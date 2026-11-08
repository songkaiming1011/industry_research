"""Wait for the new report build, then record real tail acceptance and delivery checks."""
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from industry_core.run_context import file_hash, read_json


def run(label, *arguments, expected=0):
    result = subprocess.run([sys.executable, '-X', 'utf8', str(OUT / 'run_checks.py'), '--label', label, '--', *arguments], cwd=ROOT)
    record = read_json(OUT / (label + '.json'))
    if record['exit_code'] != expected:
        raise RuntimeError('Unexpected exit code in ' + label)
    return record


def main():
    built = OUT / 'detached_report_build.json'
    started = time.monotonic()
    while not built.is_file():
        if time.monotonic() - started > 10800:
            raise RuntimeError('Report build wait exceeded three hours')
        time.sleep(15)
    if read_json(built)['exit_code'] != 0:
        raise RuntimeError('Real report build failed; no acceptance attempted')
    run_id = 'battery_followup_verify_005'
    stage = ROOT / 'data/industry/runs/.staging' / run_id
    prefix = {p.relative_to(stage).as_posix(): file_hash(p) for p in stage.rglob('*') if p.is_file()
              and p.name not in {'run.json', 'artifact_manifest.json'}}
    with (OUT / 'real_prefix_hashes.json').open('x', encoding='utf-8') as stream:
        json.dump(prefix, stream, indent=1)
    relative = 'evaluation/human_work_followup005_20261028'
    run('final_worklist', 'scripts/prepare_industry_reviews.py', '--run-id', run_id, '--output', relative)
    run('final_accept', 'scripts/industry_pipeline.py', 'accept', '--config', 'config/industry/battery_r6_verification.json',
        '--run-id', run_id, '--validation-inputs', 'data/industry/' + relative + '/validation_manifest.json')
    completed = ROOT / 'data/industry/runs' / run_id
    unchanged = all(file_hash(completed / name) == digest for name, digest in prefix.items())
    with (OUT / 'real_prefix_preservation.json').open('x', encoding='utf-8') as stream:
        json.dump({'passed': unchanged, 'files': len(prefix)}, stream)
    if not unchanged:
        raise RuntimeError('Prerequisite artifacts changed during tail acceptance')
    run('delivery_check', str(OUT / 'check_delivery.py'), '--run-id', run_id, '--output', str(OUT / 'delivery_checks.json'))
    for profile in ('minimal', 'full'):
        run('audit_' + profile, 'scripts/validate_industry_run.py', '--run-id', run_id, '--profile', profile,
            '--output', str(OUT / ('audit_' + profile + '_gaps.json')), expected=1)
    run('final_real_ui', 'docs/implementation_v2/R9/probe_dashboard.py', '--run-id', run_id,
        '--output', str(OUT / 'final_real_ui_outputs'))
    run('final_performance', 'scripts/benchmark_industry.py', '--config', 'config/industry/battery_r6_verification.json',
        '--run-id', run_id, '--samples', '20', '--cold-samples', '3', '--output', str(OUT / 'performance_samples.json'))
    print('real_verification_delivery_checks_finished', flush=True)


if __name__ == '__main__': main()
