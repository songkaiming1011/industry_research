"""Compare business artifacts from the frozen code in two isolated output roots."""
import json
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from industry_core.run_context import canonical_bytes, digest_bytes, read_json
from industry_core.run_view import RunView


def normalized(value):
    if isinstance(value, dict):
        return {k: normalized(v) for k, v in value.items() if k not in {
            'run_id', 'report_id', 'generated_at', 'timings_ms', 'elapsed_ms', 'timings_seconds'}}
    if isinstance(value, list):
        return [normalized(v) for v in value]
    return value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--main-run', default='battery_followup_verify_005')
    parser.add_argument('--clean-root', default='clean_rebuild_data')
    parser.add_argument('--clean-run', default='followup_clean_verify_001')
    parser.add_argument('--output', default='clean_rebuild_comparison.json')
    args = parser.parse_args()
    a = RunView(ROOT / 'data/industry', args.main_run)
    b = RunView(OUT / args.clean_root, args.clean_run)
    frozen = read_json(OUT / 'source_manifest_frozen.json')['code_version']
    checks = []
    def check(name, ok, **details): checks.append({'check': name, 'passed': bool(ok), **details})
    check('same_frozen_code', a.context.code_version == b.context.code_version == frozen)
    check('completed_verification', all(v.context.run_status == 'completed' and v.context.acceptance_profile == 'verification' for v in (a, b)))
    for view in (a, b):
        check(view.context.run_id + ':canonical_acceptance', view.payload('evaluation/acceptance.json')['passed'])
        stages = view.payload('logs/build_010.json')['events']
        check(view.context.run_id + ':ten_successful_stages', len(stages) == 10 and all(s['status'] == 'succeeded' for s in stages))
    for relative in ['processed/' + name + '.json' for name in ['sources', 'chunks', 'entities', 'relations', 'relation_evidence', 'events', 'event_evidence',
                                                               'metrics', 'financial_reviews', 'financial_comparisons', 'research_scores']] + [
            'graphs/graph.json', 'indices/chunk_entities.json', 'indices/retrieval_config.json', 'qa/answers.json', 'reports/report.json']:
        left, right = normalized(a.payload(relative)), normalized(b.payload(relative))
        check('deterministic:' + relative, left == right, normalized_sha256_a=digest_bytes(canonical_bytes(left)),
              normalized_sha256_b=digest_bytes(canonical_bytes(right)))
    check('same_embedding_vectors', a.payload('indices/chunk_vectors.json')['vectors']['sha256'] == b.payload('indices/chunk_vectors.json')['vectors']['sha256'])
    packets = [v.payload('evaluation/question_answers.json') for v in (a, b)]
    predictions = [[{'question': r['question'], 'request': r['request'], 'answer': normalized(r['answer'])}
                    for r in p['records']] for p in packets]
    check('same_scoped_question_predictions', predictions[0] == predictions[1])
    check('question_packets_bound_to_each_run', all(p['run_id'] == v.context.run_id and p['execution_code_version'] == frozen
                                                   for p, v in zip(packets, (a, b))))
    check('no_question_judgements_fabricated', all(v.payload('evaluation/question_answer_judgements.json')['judged_questions'] == 0
                                                for v in (a, b)))
    result = {'passed': all(c['passed'] for c in checks), 'checks': checks, 'code_version': frozen,
              'normalization': 'Only run/report IDs, report generation timestamp and measured timing fields excluded; business values, evidence and formulas retained.',
              'fresh_install_this_round': False, 'environment': 'Previously installed locked .venv-industry-r10, versions rechecked, new empty run output'}
    with (OUT / args.output).open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=1)
    print(json.dumps({'passed': result['passed'], 'checks': len(checks), 'failed': [c['check'] for c in checks if not c['passed']]}))
    return 0 if result['passed'] else 1


if __name__ == '__main__': raise SystemExit(main())
