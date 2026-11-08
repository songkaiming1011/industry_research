"""Copy frozen local inputs into a fresh data root; never copy processed outputs."""
import argparse
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from industry_core.errors import InputError
from industry_core.run_context import file_hash, load_research_config, read_json, within
from industry_core.local_inputs import collect_local_inputs


def prepare(config_path, destination, config_output):
    config = load_research_config(config_path)
    root, destination, config_output = Path(config['data_root']), Path(destination).resolve(), Path(config_output)
    if destination.exists() or config_output.exists():
        raise InputError('Rebuild requires new input/output paths')
    if config_output.resolve().is_relative_to(destination):
        raise InputError('Rebuild configuration must be outside the input root')
    inputs = collect_local_inputs(config)
    destination.mkdir(parents=True)
    records = []
    for entry in inputs:
        relative = entry['path']
        source, target = within(root, relative), within(destination, relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        records.append({'path': relative, 'source_sha256': file_hash(source), 'copied_sha256': file_hash(target)})
        if records[-1]['source_sha256'] != entry['sha256'] or records[-1]['copied_sha256'] != entry['sha256']:
            raise InputError('Input changed during rebuild preparation')
    raw = read_json(config_path)
    raw['data_root'] = str(destination)
    config_output.parent.mkdir(parents=True, exist_ok=True)
    with config_output.open('x', encoding='utf-8') as f:
        json.dump(raw, f, ensure_ascii=False, indent=2)
    return {'status': 'prepared', 'config': str(config_output), 'data_root': str(destination), 'runs_directory_exists': (destination / 'runs').exists(),
            'all_input_hashes_match': all(r['source_sha256'] == r['copied_sha256'] for r in records), 'files': records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, type=Path)
    parser.add_argument('--destination', required=True, type=Path)
    parser.add_argument('--config-output', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Use a fresh evidence output')
    result = prepare(args.config, args.destination, args.config_output)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(json.dumps({k: v for k, v in result.items() if k != 'files'}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
