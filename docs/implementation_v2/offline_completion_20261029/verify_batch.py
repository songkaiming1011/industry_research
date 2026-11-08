"""Read-only real checks on new snapshots, normalizing only run identity and timings."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from industry_core.run_context import canonical_bytes, code_manifest, digest_bytes, file_hash, read_json
from industry_core.run_view import RunView, run_digest
from industry_evaluation.quality_targets import compare_quality_targets
from knowledge.graph_queries import IndustryGraph


def normalize(value):
    if isinstance(value, dict):
        return {k: normalize(v) for k, v in value.items() if k not in {'run_id', 'report_id', 'generated_at', 'timings_ms', 'elapsed_ms', 'timings_seconds'}}
    if isinstance(value, list):
        return [normalize(v) for v in value]
    return value


def main():
    a = RunView(ROOT / 'data/industry', 'battery_offline_verify_001')
    b = RunView(OUT / 'clean_data', 'offline_clean_verify_001')
    frozen = read_json(OUT / 'source_manifest_frozen.json')
    rows = []
    def check(name, ok, **details):
        rows.append({'check': name, 'passed': bool(ok), **details})
    check('frozen_source', code_manifest(ROOT) == frozen and a.context.code_version == b.context.code_version == frozen['code_version'])
    for view in (a, b):
        check(view.context.run_id + ':completed_verification', view.context.run_status == 'completed' and view.context.acceptance_profile == 'verification')
        check(view.context.run_id + ':ten_stages', len(view.payload('logs/build_010.json')['events']) == 10 and all(e['status'] == 'succeeded' for e in view.payload('logs/build_010.json')['events']))
        check(view.context.run_id + ':acceptance', view.payload('evaluation/acceptance.json')['passed'])
        check(view.context.run_id + ':object_review_integrity', view.payload('evaluation/acceptance.json')['gates']['knowledge_review_integrity']['status'] == 'passed')
        check(view.context.run_id + ':no_human_financial_values', view.payload('processed/metrics.json') == [] and view.payload('processed/financial_reviews.json')['records'] == [])
        check(view.context.run_id + ':no_mapping_or_event_decisions', all(r['status'] == 'candidate' for r in view.payload('processed/entity_mapping_reviews.json'))
              and all(r['review_status'] == 'candidate' for r in view.payload('processed/reviewed_events.json')))
        extraction = view.payload('evaluation/extraction.json')
        check(view.context.run_id + ':extraction_corpus_binding', extraction['corpus_sha256'] == view.manifest['artifacts']['processed/chunks.json']['sha256'])
        check(view.context.run_id + ':unlabeled', extraction['labeled_sentences'] == 0)
        check(view.context.run_id + ':all_event_support_sampled', {e['sentence_id'] for e in view.payload('processed/event_evidence.json')}
              <= {r['sentence_id'] for r in extraction['records']})
        policies = {s['document_id'] for s in view.payload('processed/sources.json') if s['source_type'] == 'policy'}
        policy_ev = [e for e in view.payload('processed/event_evidence.json') if e['document_id'] in policies]
        check(view.context.run_id + ':eight_policy_publication_supports', len({e['document_id'] for e in policy_ev}) == 8)
        check(view.context.run_id + ':policy_dates_explicit', all(e.get('date_basis') == 'source_publication_not_enactment_or_effective_date' for e in policy_ev))
        report = view.payload('reports/report.json')
        check(view.context.run_id + ':eight_policy_backgrounds', sum(f.get('kind') == 'policy_background' for s in report['sections'] for f in s['facts']) == 8)
        check(view.context.run_id + ':no_failed_report_claims', all(c['check_status'] != 'failed' for s in report['sections'] for c in s['claims']))
        for baseline, result in view.payload('evaluation/retrieval_acceptance.json')['baselines'].items():
            check(view.context.run_id + ':' + baseline + ':new_metrics_na_without_gold', all(result[k] is None for k in ('recall_at_3', 'ndcg_at_3', 'ndcg_at_5')))
    artifacts = ['processed/' + n + '.json' for n in ('sources', 'chunks', 'entities', 'relations', 'relation_evidence', 'events', 'event_evidence',
                  'metrics', 'financial_reviews', 'financial_comparisons', 'research_scores', 'entity_mapping_candidates', 'entity_mapping_reviews',
                  'event_review_candidates', 'reviewed_events', 'event_review_application')] + [
                  'graphs/graph.json', 'indices/chunk_entities.json', 'indices/retrieval_config.json', 'qa/answers.json', 'reports/report.json']
    for path in artifacts:
        left, right = normalize(a.payload(path)), normalize(b.payload(path))
        check('deterministic:' + path, left == right, main_sha256=digest_bytes(canonical_bytes(left)), clean_sha256=digest_bytes(canonical_bytes(right)))
    check('embedding_vectors_equal', a.payload('indices/chunk_vectors.json')['vectors']['sha256'] == b.payload('indices/chunk_vectors.json')['vectors']['sha256'])
    extraction_business = [normalize({k: value for k, value in view.payload('evaluation/extraction.json').items() if k != 'corpus_sha256'}) for view in (a, b)]
    check('deterministic:extraction_business', extraction_business[0] == extraction_business[1])
    packets = [v.payload('evaluation/question_answers.json') for v in (a, b)]
    predictions = [[{'question': r['question'], 'request': r['request'], 'answer': normalize(r['answer'])} for r in p['records']] for p in packets]
    check('twenty_scoped_predictions_equal', len(predictions[0]) == len(predictions[1]) == 20 and predictions[0] == predictions[1])
    check('question_packets_bound_to_current_run_and_source', all(p['run_id'] == v.context.run_id and p['execution_code_version'] == frozen['code_version'] for p, v in zip(packets, (a, b))))
    check('zero_human_answer_judgements', all(v.payload('evaluation/question_answer_judgements.json')['judged_questions'] == 0 for v in (a, b)))
    clean_inputs = read_json(OUT / 'clean_inputs.json')
    check('clean_input_copy_honest', clean_inputs['all_input_hashes_match'] and not clean_inputs['runs_directory_exists'])
    for role in ('financial_reviews', 'evaluation_inputs'):
        binding = a.payload('logs/build_inputs.json')['files'][role]
        check('clean_copied_optional:' + role, file_hash(OUT / 'clean_data' / binding['path']) == binding['sha256'])
    for role, entry in read_json(ROOT / 'data/industry/annotations/offline_completion_20261029/validation_inputs.json')['inputs'].items():
        check('clean_copied_referenced:' + role, file_hash(OUT / 'clean_data' / entry['path']) == entry['sha256'])
    graph = IndustryGraph(a.payload('graphs/graph.json'))
    overlaps = {kind: graph.shared_counterparties(['CATL', 'BYD'], kind=kind) for kind in ('suppliers', 'customers')}
    for kind, result in overlaps.items():
        check('accepted_overlap_' + kind + '_insufficient', graph.shared_counterparties(['CATL', 'BYD'], kind=kind, review_statuses={'human_approved'})['status'] == 'insufficient')
    before = read_json(OUT / 'preservation_before.json')
    for run, digest in before['snapshots'].items():
        check('old_snapshot_unchanged:' + run, run_digest(ROOT / 'data/industry', run) == digest)
    for path, digest in before['protected_files'].items():
        check('protected_file:' + path, file_hash(ROOT / path) == digest)
    for profile in ('minimal', 'full'):
        decision = read_json(OUT / ('audit_' + profile + '.json'))
        command = read_json(OUT / ('audit_' + profile + '.command.json'))
        check(profile + '_actually_fails', decision['passed'] is False and len(decision['gaps']) > 0 and command['exit_code'] == 1)
    proposal = compare_quality_targets(a.payload('evaluation/extraction.json'), target_version='v2_suggested_pending_user_approval',
                                       targets={'normalization_accuracy': .95, 'direction_accuracy': .90})
    with (OUT / 'quality_target_comparison.json').open('x', encoding='utf-8') as stream:
        json.dump(proposal, stream, ensure_ascii=False, indent=1)
    result = {'passed': all(r['passed'] for r in rows), 'checks': rows, 'source': frozen['code_version'],
              'normalization': 'Run/report IDs, generation timestamps and measured timings excluded. Extraction corpus envelope hash is verified against each own run separately; all sample text, predictions, metrics, counts and strata compared. Other business values retained.',
              'overlaps': overlaps, 'main': a.context.to_dict(), 'clean': b.context.to_dict()}
    with (OUT / 'business_checks.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=1)
    print(json.dumps({'passed': result['passed'], 'checks': len(rows), 'failed': [r['check'] for r in rows if not r['passed']]}))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
