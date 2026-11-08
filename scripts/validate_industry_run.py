"""Read-only V2 integrity and profile audit of an explicitly selected run."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from industry_core.errors import IndustryError
from industry_core.run_view import RunView
from industry_core.run_context import load_research_config
from industry_core.run_validator import validate_run


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--config', default=str(Path(__file__).resolve().parents[1] / 'config/industry/battery_r6_verification.json'))
    parser.add_argument('--data-root', type=Path)
    parser.add_argument('--include-staging', action='store_true')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--profile', choices=['verification', 'minimal', 'full'], required=True)
    args = parser.parse_args(argv)
    try:
        config = load_research_config(args.config)
        if args.data_root:
            config['data_root'] = str(args.data_root.resolve())
        view = RunView(config['data_root'], args.run_id, include_staging=args.include_staging)
        result = validate_run(view, config, profile=args.profile)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open('x', encoding='utf-8') as stream:
                json.dump(result, stream, ensure_ascii=False, indent=2)
        print(json.dumps({'run_id': args.run_id, 'profile': args.profile, 'passed': result['passed'], 'gaps': result['gaps']}, ensure_ascii=False))
        return 0 if result['passed'] else 1
    except IndustryError as exc:
        print(json.dumps(exc.as_dict(), ensure_ascii=False))
        return exc.exit_code
    except (OSError, ValueError, TypeError, KeyError):
        print(json.dumps({'status': 'failed', 'error_code': 'audit_input_or_runtime_failure'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
