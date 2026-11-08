"""Reuse the locked isolated environment with new local-only inputs and empty outputs."""
import importlib.metadata
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from industry_core.run_context import file_hash, read_json, load_research_config, within


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--destination', default='clean_rebuild_data')
    parser.add_argument('--config-output', default='clean_rebuild_research.json')
    parser.add_argument('--input-evidence', default='clean_rebuild_inputs.json')
    parser.add_argument('--run-id', default='followup_clean_verify_001')
    parser.add_argument('--build-label', default='clean_rebuild_pipeline')
    args = parser.parse_args()
    destination = within(OUT, args.destination)
    if destination.exists():
        raise RuntimeError('Clean rebuild destination must not exist')
    versions = {}
    for line in (ROOT / 'requirements-industry.lock.txt').read_text(encoding='utf-8-sig').splitlines():
        match = re.fullmatch(r'([A-Za-z0-9_.-]+)==([^ ;]+)', line.strip())
        if match:
            actual = importlib.metadata.version(match[1])
            if actual != match[2]:
                raise RuntimeError('Isolated environment disagrees with locked dependency version')
            versions[match[1]] = actual
    if not versions or sys.prefix == sys.base_prefix:
        raise RuntimeError('An installed locked virtual environment is required')
    subprocess.run([sys.executable, '-m', 'pip', 'check'], check=True)
    config = load_research_config(ROOT / 'config/industry/battery_core_verification.json')
    original = Path(config['data_root'])
    destination.mkdir()
    files = {config[k] for k in ('manifest', 'metrics', 'metric_catalog', 'reviewed_relations', 'dictionary')}
    documents = read_json(within(original, config['manifest']))['documents']
    files.update(s['local_path'] for s in documents)
    files.add('evaluation/retrieval_dev_questions_v1.json')
    model = within(original, config['model_directory'])
    files.update(p.relative_to(original).as_posix() for p in model.rglob('*') if p.is_file())
    copies = []
    for relative in sorted(files):
        source = within(original, relative)
        target = within(destination, relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        digest = file_hash(source)
        if file_hash(target) != digest:
            raise RuntimeError('Copied local input hash differs')
        copies.append({'path': relative, 'sha256': digest})
    if (destination / 'runs').exists():
        raise RuntimeError('Run outputs must be empty before rebuild')
    configuration = read_json(ROOT / 'config/industry/battery_core_verification.json')
    configuration['data_root'] = str(destination.resolve())
    config_path = within(OUT, args.config_output)
    with config_path.open('x', encoding='utf-8') as stream:
        json.dump(configuration, stream, ensure_ascii=False, indent=1)
    with within(OUT, args.input_evidence).open('x', encoding='utf-8') as stream:
        json.dump({'python_executable': sys.executable, 'lock_sha256': file_hash(ROOT / 'requirements-industry.lock.txt'),
                   'installation': 'Existing R10 locked environment reused; no new installation or download',
                   'versions': versions, 'copied_files': copies, 'initial_run_outputs_empty': True}, stream, ensure_ascii=False, indent=1)
    env = dict(os.environ, HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
    result = subprocess.run([sys.executable, '-X', 'utf8', str(OUT / 'run_checks_closeout02.py'), '--label', args.build_label, '--',
                             'scripts/industry_pipeline.py', 'build', '--config', str(config_path), '--run-id', args.run_id],
                            cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                            creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == 'nt' else 0)
    return result.returncode


if __name__ == '__main__': raise SystemExit(main())
