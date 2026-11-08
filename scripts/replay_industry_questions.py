"""Replay an independent question set offline, then score only actual supplied judgements."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from industry_core.errors import IndustryError, InputError, IntegrityError
from industry_core.dashboard_service import DashboardData
from industry_core.run_context import load_research_config, read_json, code_manifest, file_hash, within
from industry_core.run_view import RunView
from industry_core.schemas import SourceDocument
from industry_core.state_policy import forbid_secrets
from industry_reporting.stages import build_qa_engine
from industry_evaluation.qa_experiment import run_question_set, score_judgements, review_template

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='config/industry/battery_r6_verification.json')
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--include-staging', action='store_true')
    parser.add_argument('--questions', required=True, type=Path)
    parser.add_argument('--reviews', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.output.exists():
            raise InputError('Use a fresh experiment output directory')
        config = load_research_config(args.config)
        view = RunView(config['data_root'], args.run_id, include_staging=args.include_staging)
        data = DashboardData(view, companies=view.context.company_ids, periods=view.context.report_periods, cutoff=view.context.research_cutoff)
        data.config(args.config)
        for row in view.payload('processed/sources.json'):
            source = SourceDocument.from_dict(row)
            if file_hash(within(view.data_root, source.local_path)) != source.sha256:
                raise IntegrityError('An original source changed before question replay')
        code = code_manifest(ROOT)['code_version']
        engine = build_qa_engine(view, args.run_id, config, requested_mode='offline')
        packet = run_question_set(view, engine, read_json(args.questions), execution_code_version=code)
        scores = score_judgements(packet, read_json(args.reviews) if args.reviews else None)
        if code_manifest(ROOT)['code_version'] != code:
            raise IntegrityError('Source changed during question replay')
        outputs = {'question_answers.json': packet, 'judgements.json': scores, 'answer_reviews.template.json': review_template(packet)}
        for value in outputs.values():
            forbid_secrets(value)
        args.output.mkdir(parents=True)
        for name, value in outputs.items():
            with (args.output / name).open('x', encoding='utf-8') as stream:
                json.dump(value, stream, ensure_ascii=False, indent=1)
        with (args.output / 'files.json').open('x', encoding='utf-8') as stream:
            json.dump({name: file_hash(args.output / name) for name in outputs}, stream, indent=1)
        print(json.dumps({'run_id': args.run_id, 'execution': 'offline', 'questions': len(packet['records']),
                          'human_judged': scores['judged_questions'], 'quality_status': scores['status'],
                          'experiment_id': packet['experiment_id']}, ensure_ascii=False))
        return 0
    except IndustryError as exc:
        print(json.dumps(exc.as_dict(), ensure_ascii=False))
        return exc.exit_code
    except (OSError, KeyError, ValueError, TypeError):
        print(json.dumps({'status': 'failed', 'error_code': 'question_replay_input_or_runtime_failure'}))
        return 1


if __name__ == '__main__': raise SystemExit(main())
