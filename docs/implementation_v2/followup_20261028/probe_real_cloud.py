"""Deferred online probe against a real completed snapshot. Never run implicitly."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.errors import IndustryError, InputError
from industry_core.run_context import load_research_config, file_hash
from industry_core.run_view import RunView, run_digest
from industry_core.state_policy import forbid_secrets
from industry_reporting.stages import build_qa_engine


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config', default='config/industry/battery_r6_verification.json')
    p.add_argument('--run-id', required=True)
    p.add_argument('--model', required=True)
    p.add_argument('--question', default='宁德时代主要产品有哪些？')
    p.add_argument('--expect', choices=['cloud_success', 'fallback'], default='cloud_success')
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--execute-cloud', action='store_true', help='Use only after separate online authorization')
    args = p.parse_args()
    try:
        if not args.execute_cloud:
            raise InputError('Explicit --execute-cloud is required after obtaining online authorization')
        if args.output.exists():
            raise InputError('Use a new evidence file; earlier evidence is immutable')
        config = load_research_config(args.config)
        config['configured_model'] = args.model
        view = RunView(config['data_root'], args.run_id)
        if not any(s['provenance_kind'] in {'original', 'authorized_excerpt'} for s in view.payload('processed/sources.json')):
            raise InputError('The real-snapshot probe requires actual registered sources')
        before = run_digest(view.data_root, args.run_id)
        qa = build_qa_engine(view, args.run_id, config, requested_mode='research_full')
        qa.cache = None
        if not qa.llm.available():
            raise InputError('Credential environment variable is absent; no online call executed')
        answer = qa.answer(args.question, user_action=True)
        execution = answer.execution
        checks = {'snapshot_unchanged': before == run_digest(view.data_root, args.run_id),
                  'not_cached': not execution['cache_hit'],
                  'actual_attempt_recorded': bool(execution.get('attempts'))}
        if args.expect == 'cloud_success':
            checks.update(cloud=execution['effective_mode'] == 'cloud',
                          claims_valid=bool(answer.claims) and all(c.check_status == 'passed' for c in answer.claims),
                          evidence_present=bool(answer.evidence))
        else:
            checks.update(local_fallback=execution['effective_mode'] == 'local_template',
                          fallback_reason_present=bool(execution.get('fallback_reason')))
        record = {'probe_sha256': file_hash(__file__), 'run_id': args.run_id, 'run_code_version': view.context.code_version,
                  'expected': args.expect, 'online_executed': checks['actual_attempt_recorded'],
                  'passed': all(checks.values()), 'checks': checks, 'answer': answer.to_dict()}
        forbid_secrets(record)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('x', encoding='utf-8') as stream:
            json.dump(record, stream, ensure_ascii=False, indent=1)
        print(json.dumps({'passed': record['passed'], 'expected': args.expect, 'output': str(args.output)}))
        return 0 if record['passed'] else 1
    except IndustryError as exc:
        print(json.dumps(exc.as_dict(), ensure_ascii=False))
        return exc.exit_code


if __name__ == '__main__': raise SystemExit(main())
