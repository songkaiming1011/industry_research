"""Record an actual command, without overwriting earlier R9 evidence."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
import os


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--label', required=True)
    parser.add_argument('arguments', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    output = Path(__file__).resolve().parent
    command = [sys.executable, '-X', 'utf8', *(args.arguments[1:] if args.arguments[:1] == ['--'] else args.arguments)]
    started = time.monotonic()
    with (output / (args.label + '.log')).open('x', encoding='utf-8') as stream:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                                creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == 'nt' else 0)
        stream.write('\nexit=' + str(result.returncode) + '\n')
    with (output / (args.label + '.command.json')).open('x', encoding='utf-8') as stream:
        json.dump({'command': command, 'exit_code': result.returncode, 'elapsed_seconds': round(time.monotonic() - started, 3)}, stream, indent=2)
    print(args.label, 'exit=' + str(result.returncode), flush=True)
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
