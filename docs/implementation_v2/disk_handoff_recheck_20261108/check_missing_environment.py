"""Verify the actual setup CLI rejects a fresh environment with no locked dependencies."""
import json
import os
from pathlib import Path
import subprocess
import sys

OUT = Path(__file__).parent
CHECKOUT = OUT / 'remote_clone'
ENVIRONMENT = OUT / '.venv-industry-missing-packages'


def main():
    if ENVIRONMENT.exists():
        raise FileExistsError('Preserve previous negative checks')
    creation = subprocess.run([sys.executable, '-m', 'venv', str(ENVIRONMENT)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    (OUT / 'empty_environment_creation.log').write_bytes(creation.stdout)
    if creation.returncode:
        raise SystemExit(creation.returncode)
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    env.update(PYTHONUTF8='1', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
    result = subprocess.run([str(ENVIRONMENT / 'Scripts/python.exe'), '-X', 'utf8',
                             'scripts/check_industry_collaboration.py'], cwd=CHECKOUT, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    (OUT / 'missing_dependency_rejected.log').write_bytes(result.stdout + result.stderr)
    payload = json.loads(result.stderr.decode('utf-8'))
    if result.returncode != 1 or payload['phase'] != 'dependencies' or not payload['message'].startswith('Missing locked package:'):
        raise ValueError('Missing dependencies did not fail at the expected guard')
    evidence = {'fresh_virtual_environment_created': True, 'dependency_install_attempted': False,
                'expected_exit': 1, 'actual_exit': result.returncode, 'result': payload,
                'network_downloads': False, 'environment_used_for_positive_validation': False}
    (OUT / 'missing_environment_verification.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(evidence, ensure_ascii=False))


if __name__ == '__main__':
    main()
