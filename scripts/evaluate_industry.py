"""Save V2 per-item evaluation records outside an immutable run."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from industry_core.errors import IndustryError
from industry_core.run_context import load_research_config, read_json
from industry_core.run_view import RunView
from industry_evaluation.runner import evaluate_run


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='config/industry/battery_r6_verification.json')
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--include-staging', action='store_true')
    parser.add_argument('--split', choices=['acceptance', 'development', 'all'], default='all')
    parser.add_argument('--questions', type=Path)
    parser.add_argument('--extraction-labels', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.output.exists():
            from industry_core.errors import InputError
            raise InputError('Evaluation output already exists; use a fresh directory')
        config = load_research_config(args.config)
        view = RunView(config['data_root'], args.run_id, include_staging=args.include_staging)
        outputs = evaluate_run(view, config, questions=read_json(args.questions) if args.questions else None,
                               extraction_labels=read_json(args.extraction_labels) if args.extraction_labels else None)
        args.output.mkdir(parents=True)
        for name, value in outputs.items():
            if name.startswith('retrieval_') and args.split != 'all' and name != 'retrieval_' + args.split:
                continue
            with (args.output / (name + '.json')).open('x', encoding='utf-8') as stream:
                json.dump(value, stream, ensure_ascii=False, indent=1)
        print(json.dumps({'run_id': args.run_id, 'execution': 'offline', 'evaluation': {k: v.get('status', 'raw_records_saved') for k, v in outputs.items()}}, ensure_ascii=False))
        return 0 if outputs['failure_injection']['status'] == 'passed' else 1
    except IndustryError as exc:
        print(json.dumps(exc.as_dict(), ensure_ascii=False))
        return exc.exit_code
    except (OSError, ValueError, TypeError, KeyError):
        print(json.dumps({'status': 'failed', 'error_code': 'evaluation_input_or_runtime_failure'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
