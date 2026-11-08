"""One argument and exit-code contract for the pipeline and old script paths."""
import argparse
import json

from .errors import IndustryError, InputError
from .pipeline import STAGES, build, preflight, accept_run
from .run_context import load_research_config, within
from .schemas import MODES


def run_cli(argv=None, *, fixed_stage=None):
    parser = argparse.ArgumentParser(description='V2 industry research: explicit config, immutable runs, strict failure propagation')
    if fixed_stage is None:
        sub = parser.add_subparsers(dest='command', required=True)
        commands = [sub.add_parser('preflight'), sub.add_parser('build'), sub.add_parser('stage'), sub.add_parser('accept')]
    else:
        parser.set_defaults(command='stage', stage=fixed_stage)
        commands = [parser]
    for command in commands:
        command.add_argument('--config', required=True)
        command.add_argument('--data-root')
        command.add_argument('--manifest')
        command.add_argument('--profile', choices=['verification', 'minimal', 'full'])
        command.add_argument('--mode', choices=sorted(MODES))
        if command is not commands[0] or fixed_stage is not None:
            command.add_argument('--run-id', required=True)
    if fixed_stage is None:
        commands[2].add_argument('--stage', choices=STAGES, required=True)
        commands[3].add_argument('--validation-inputs')
    args = parser.parse_args(argv)
    try:
        config = load_research_config(args.config)
        if args.data_root:
            from pathlib import Path
            config['data_root'] = str(Path(args.data_root).resolve())
        if args.manifest:
            within(config['data_root'], args.manifest)
            config['manifest'] = args.manifest
        if args.mode:
            config['build_mode'] = args.mode
        if args.command == 'preflight':
            result = preflight(config, profile=args.profile)
        elif args.command == 'accept':
            result = accept_run(config, run_id=args.run_id, profile=args.profile, validation_inputs=args.validation_inputs)
        else:
            result = build(config, run_id=args.run_id, profile=args.profile, stage=getattr(args, 'stage', None))
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except IndustryError as exc:
        print(json.dumps(exc.as_dict(), ensure_ascii=False))
        return exc.exit_code
    except (OSError, ValueError, TypeError, KeyError):
        print(json.dumps({'status': 'failed', 'error_code': 'unexpected_input_or_runtime_failure'}))
        return 1


def legacy_stage_main(stage):
    return run_cli(fixed_stage=stage)
