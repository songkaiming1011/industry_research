"""New unlabelled inputs and configs, plus offline locked-environment inventory."""
import importlib.metadata
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from industry_core.run_context import code_manifest, file_hash, read_json
from industry_core.run_view import run_digest
from scripts.prepare_industry_rebuild import prepare
from industry_reporting.llm_client import PROMPT_VERSION
from industry_reporting.report_builder import TEMPLATE_VERSION


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=1)


def inventory():
    versions = {}
    for line in (ROOT / 'requirements-industry.lock.txt').read_text(encoding='utf-8-sig').splitlines():
        match = re.fullmatch(r'([A-Za-z0-9_.-]+)==([^ ;]+)', line.strip())
        if match:
            actual = importlib.metadata.version(match[1])
            if actual != match[2]:
                raise RuntimeError('Locked package version differs')
            versions[match[1]] = actual
    if not versions or sys.prefix == sys.base_prefix:
        raise RuntimeError('Locked isolated environment required')
    write(OUT / 'clean_environment.json', {'python': sys.executable, 'versions': versions,
                                         'lock_sha256': file_hash(ROOT / 'requirements-industry.lock.txt'),
                                         'new_install_performed': False, 'basis': 'previously installed locked R10 environment, versions rechecked'})


def main():
    root = ROOT / 'data/industry'
    base = 'annotations/offline_completion_20261029'
    review = root / base / 'financial_reviews.json'
    questions = root / 'labels/offline_completion_20261029/acceptance_questions.json'
    dev = root / 'labels/offline_completion_20261029/development_questions.json'
    manifest = root / base / 'validation_inputs.json'
    write(review, {'schema_version': '2.0.0', 'records': []})
    write(questions, read_json(ROOT / 'config/industry/retrieval_acceptance_questions_v1.json'))
    write(dev, read_json(root / 'evaluation/retrieval_dev_questions_v1.json'))
    write(manifest, {'schema_version': '2.0.0', 'input_set_version': 'offline_completion_unlabeled_v1',
                     'inputs': {role: {'path': p.relative_to(root).as_posix(), 'sha256': file_hash(p)}
                                for role, p in [('acceptance_questions', questions), ('development_questions', dev)]}})
    config = read_json(ROOT / 'config/industry/battery_core_verification.json')
    config.update(data_root=str(root), financial_reviews=review.relative_to(root).as_posix(),
                  evaluation_inputs=manifest.relative_to(root).as_posix(), prompt_version=PROMPT_VERSION,
                  report_template_version=TEMPLATE_VERSION)
    write(OUT / 'verification_config.json', config)
    result = prepare(OUT / 'verification_config.json', OUT / 'clean_data', OUT / 'clean_config.json')
    write(OUT / 'clean_inputs.json', result)
    write(OUT / 'source_manifest_frozen.json', code_manifest(ROOT))
    write(OUT / 'preservation_before.json', {'snapshots': {run: run_digest(root, run) for run in
          ('demo_run_001', 'demo_run_002', 'battery_core_verify_002')},
          'protected_files': {p: file_hash(ROOT / p) for p in ('requirements-industry.lock.txt', 'config/industry/acceptance_v2.json')}})
    print(json.dumps({'status': 'prepared', 'new_human_records': 0, 'clean_inputs': len(result['files']), 'runs_directory_exists': result['runs_directory_exists']}))


if __name__ == '__main__':
    inventory() if '--inventory' in sys.argv else main()
