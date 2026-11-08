"""Raw necessary-failure subprocess records; all generated inputs are synthetic_fixture."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests/industry'))
from test_r6_retrieval import _project
from industry_core.run_context import read_json

out = Path(__file__).parent / 'failure_cli'
out.mkdir()
records = []


def run(name, args, *, cwd=ROOT):
    command = [sys.executable, '-X', 'utf8', *map(str, args)]
    result = subprocess.run(command, cwd=cwd, capture_output=True, encoding='utf-8')
    with (out / (name + '.log')).open('x', encoding='utf-8') as f:
        f.write(result.stdout + '\n' + result.stderr + '\nexit=' + str(result.returncode))
    record = {'case_id': name, 'fixture_kind': 'synthetic_fixture', 'command': command, 'exit_code': result.returncode,
              'required_result': 'nonzero', 'passed': result.returncode != 0}
    records.append(record)
    return result


for name in ('missing_original', 'changed_original_hash'):
    directory = out / name
    config = _project(directory)
    raw = read_json(config)
    manifest = read_json(directory / raw['manifest'])
    if name == 'missing_original':
        manifest['documents'][0]['local_path'] = 'sources/nonexistent_fixture.html'
    else:
        manifest['documents'][0]['sha256'] = '0' * 64
    path = directory / 'fault_manifest.json'
    with path.open('x', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False)
    run(name, [ROOT / 'scripts/industry_pipeline.py', 'build', '--config', config, '--manifest', path.name, '--run-id', name])

directory = out / 'graph_fault'
config = _project(directory)
program = "import sys; sys.path.insert(0,sys.argv[1]); import knowledge.stages as k; k.graph_stage=lambda *a: (_ for _ in ()).throw(RuntimeError('synthetic_fixture')); from industry_core.cli import run_cli; raise SystemExit(run_cli(sys.argv[2:]))"
args = ['-c', program, ROOT, 'build', '--config', config, '--run-id', 'graph_failure_fixture']
run('graph_exception', args)
stage = directory / 'runs/.staging/graph_failure_fixture'
assert read_json(stage / 'run.json')['run_status'] == 'failed'
assert not (directory / 'runs/graph_failure_fixture').exists()
run('dirty_run_id_reuse', args)
run('unknown_resume_flag', [ROOT / 'scripts/industry_pipeline.py', 'build', '--resume'])
run('required_model_missing', ['-c', "from retrieval.embedding_provider import verify_model_directory; verify_model_directory('nonexistent_fixture_model', model_id='synthetic_fixture', revision='fixture')"])
with (out / 'results.json').open('x', encoding='utf-8') as f:
    json.dump({'passed': all(r['passed'] for r in records), 'records': records}, f, ensure_ascii=False, indent=2)
print([(r['case_id'], r['exit_code']) for r in records])
raise SystemExit(0 if all(r['passed'] for r in records) else 1)
