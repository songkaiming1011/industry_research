"""Execute a project Python command offline, preserving distinct command/output evidence."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.run_context import code_manifest


def run(name, arguments, output=None):
    output = Path(output or Path(__file__).parent)
    output.mkdir(parents=True, exist_ok=True)
    log = output / (name + '.log')
    result = output / (name + '.command.json')
    if log.exists() or result.exists():
        raise RuntimeError('Command evidence paths must be new')
    started = time.monotonic()
    source = code_manifest(ROOT)['code_version']
    env = {k: v for k, v in os.environ.items() if not any(s in k.upper() for s in ('API_KEY', 'TOKEN', 'PASSWORD', 'SECRET'))}
    env.update(PYTHONIOENCODING='utf-8', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', PYTHONDONTWRITEBYTECODE='1')
    command = [sys.executable, '-X', 'utf8', *arguments]
    with log.open('x', encoding='utf-8') as stream:
        child = subprocess.run(command, cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                               creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == 'nt' else 0)
        stream.write(f'\nexit={child.returncode}\n')
    after = code_manifest(ROOT)['code_version']
    record = {'command': command, 'exit_code': child.returncode, 'seconds': round(time.monotonic() - started, 3),
              'source_before': source, 'source_after': after, 'source_unchanged': source == after,
              'finished_at': datetime.now().astimezone().isoformat(), 'log': str(log)}
    with result.open('x', encoding='utf-8') as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
    print(json.dumps(record, ensure_ascii=False), flush=True)
    return child.returncode if source == after else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('name')
    parser.add_argument('arguments', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    raise SystemExit(run(args.name, args.arguments))
