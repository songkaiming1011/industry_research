"""Exercise the handoff in a separate clone without installing or downloading anything."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
CHECKOUT = OUT / 'relocation_check'
PACKAGE = ROOT / 'docs/协作硬盘交付包_20261108'


def main():
    for relative in ('scripts/check_industry_collaboration.py', 'docs/协作人工核对配置.json'):
        target = CHECKOUT / relative
        if target.exists():
            raise FileExistsError('Do not overwrite earlier verification files: ' + relative)
        shutil.copyfile(ROOT / relative, target)
    with zipfile.ZipFile(PACKAGE / '01_原文模型与验证快照.zip') as archive:
        for info in archive.infolist():
            target = (CHECKOUT / info.filename).resolve()
            if not target.is_relative_to(CHECKOUT.resolve()) or target.exists():
                raise ValueError('Unsafe or existing extraction target')
            archive.extract(info, CHECKOUT)
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    for key in list(env):
        if key.endswith(('_API_KEY', '_TOKEN', '_SECRET')):
            env.pop(key, None)
    env.update(PYTHONUTF8='1', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_DATASETS_OFFLINE='1')
    checker = [sys.executable, '-X', 'utf8', 'scripts/check_industry_collaboration.py']
    commands = [
        ('relocated_semantic', checker + ['--archive', str(PACKAGE / '01_原文模型与验证快照.zip'), '--semantic-smoke'], 0),
        ('collection', [sys.executable, '-m', 'pytest', 'tests/industry', '--collect-only', '-q', '-p', 'no:cacheprovider'], 0),
        ('smoke', [sys.executable, '-m', 'pytest',
                   'tests/industry/test_r6_retrieval.py::test_alias_and_chinese_name_target_the_same_company',
                   'tests/industry/test_r5_finance.py::test_catalog_has_six_first_batch_metrics_with_explicit_definitions',
                   'tests/industry/test_r5_finance.py::test_yoy_compares_same_period_last_year',
                   '-q', '-p', 'no:cacheprovider'], 0),
        ('wrong_project_root', checker + ['--project-root', str(CHECKOUT / 'docs')], 1),
    ]
    bad_archive = CHECKOUT / 'corrupted_archive.zip'
    bad_archive.write_bytes(b'synthetic_fixture_not_a_real_asset_archive')
    commands.append(('corrupt_archive_rejected', checker + ['--archive', str(bad_archive)], 1))
    checks = []
    for name, command, expected in commands:
        print(json.dumps({'check_start': name}), flush=True)
        result = subprocess.run(command, cwd=CHECKOUT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (OUT / (name + '.log')).write_bytes(result.stdout)
        checks.append({'name': name, 'exit_code': result.returncode, 'expected_exit_code': expected})
        if result.returncode != expected:
            raise RuntimeError('Check differs from expected exit status: ' + name)
    manifest = json.loads((PACKAGE / '交付清单.json').read_text(encoding='utf-8'))
    for row in manifest['files']:
        path = PACKAGE / row['name']
        with path.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != row['sha256']:
                raise ValueError('Delivery folder changed')
    result = {'checks': checks, 'separate_clone': True, 'asset_files': 116,
              'archive_extracted_and_checked': True, 'package_manifest_verified': True,
              'same_existing_virtual_environment_used': True, 'fresh_dependency_install': False,
              'partner_browser_check': False, 'partner_remote_push_check': False,
              'full_regression': False, 'network_downloads': False, 'cloud_calls': False}
    (OUT / 'verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
