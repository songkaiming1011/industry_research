"""Check Git candidates or export the staged tree for isolated smoke checks."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def main():
    inventory = json.loads((OUT / 'inventory.json').read_text(encoding='utf-8'))
    planned = {r['path'] for r in inventory['files']}
    if sys.argv[1] == 'ignore-extras':
        actual = set(git('ls-files', '--others', '--exclude-standard', '-z').decode('utf-8').strip('\0').split('\0'))
        missing = planned - actual
        if missing:
            raise ValueError('Planned inputs ignored: ' + repr(sorted(missing)))
        extras = sorted(actual - planned)
        with (ROOT / '.gitignore').open('a', encoding='utf-8', newline='\n') as stream:
            stream.write('\n# Existing generated artifacts excluded from the initial collaboration baseline.\n')
            for path in extras:
                escaped = path.replace('[', '\\[').replace(']', '\\]').replace('?', '\\?').replace('*', '\\*')
                stream.write('/' + escaped + '\n')
        print(json.dumps({'excluded_existing_generated_files': len(extras)}))
        return
    staged = set(git('ls-files', '-z').decode('utf-8').strip('\0').split('\0'))
    if staged != planned:
        raise ValueError('Stage differs from reviewed inventory')
    for row in inventory['files']:
        import hashlib
        staged_data = git('show', ':' + row['path'])
        if hashlib.sha256(staged_data).hexdigest() != row['sha256']:
            raise ValueError('Staged bytes differ: ' + row['path'])
    checkout = OUT / 'clone_check'
    if checkout.exists():
        raise FileExistsError('Keep earlier checks; select a new output directory')
    checkout.mkdir()
    tree = sys.argv[2]
    with tarfile.open(fileobj=io.BytesIO(git('archive', tree))) as archive:
        archive.extractall(checkout, filter='data')
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    for key in list(env):
        if key.endswith(('_API_KEY', '_TOKEN', '_SECRET')):
            env.pop(key, None)
    env.update(PYTHONUTF8='1', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_DATASETS_OFFLINE='1')
    checks = []
    commands = [
        ('collection', ['-m', 'pytest', 'tests/industry', '--collect-only', '-q', '-p', 'no:cacheprovider']),
        ('smoke', ['-m', 'pytest',
                   'tests/industry/test_r6_retrieval.py::test_alias_and_chinese_name_target_the_same_company',
                   'tests/industry/test_r5_finance.py::test_catalog_has_six_first_batch_metrics_with_explicit_definitions',
                   'tests/industry/test_r5_finance.py::test_yoy_compares_same_period_last_year',
                   '-q', '-p', 'no:cacheprovider']),
    ]
    for name, args in commands:
        result = subprocess.run([sys.executable, *args], cwd=checkout, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (OUT / (name + '.log')).write_bytes(result.stdout)
        checks.append({'name': name, 'exit_code': result.returncode})
        print(json.dumps(checks[-1]), flush=True)
        if result.returncode:
            raise SystemExit(result.returncode)
    result = {'staged_files': len(staged), 'tree': tree, 'staged_bytes_match': True,
              'secret_pattern_candidates': len(inventory['secret_candidates']), 'checks': checks,
              'full_regression_rerun': False, 'runtime_assets_in_git': False, 'remote_push': False}
    (OUT / 'verification.json').write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
