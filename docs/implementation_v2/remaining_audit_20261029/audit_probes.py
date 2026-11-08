"""Offline diagnostics only; synthetic fixtures never enter the real research inputs."""
from collections import Counter
import json
from pathlib import Path
import socket
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))


def deny_network(*args, **kwargs):
    raise RuntimeError('Audit probe is offline')


socket.socket.connect = deny_network
from industry_core.errors import IndustryError
from industry_core.input_bundle import build_inputs
from industry_core.run_context import code_manifest, file_hash, load_research_config, read_json
from industry_core.run_view import RunView
from scripts.prepare_industry_rebuild import prepare
from tests.industry.test_r6_retrieval import _project
from tests.industry.test_core_qa_growth import annual, build


def write_new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def main():
    started = time.monotonic()
    source = code_manifest(ROOT)
    results = {'mode': 'offline_read_only_audit', 'source': source['code_version'], 'probes': {}}
    fixture = OUT / 'synthetic_fixture_inputs'
    if fixture.exists():
        raise RuntimeError('Use a fresh diagnostic directory')
    fixture.mkdir()
    config_path = _project(fixture)
    config = read_json(config_path)
    review = fixture / 'annotations/synthetic_fixture_financial_reviews.json'
    questions = fixture / 'labels/synthetic_fixture_acceptance.json'
    manifest = fixture / 'annotations/synthetic_fixture_validation_inputs.json'
    write_new(review, {'schema_version': '2.0.0', 'review_version': 'synthetic_fixture', 'records': []})
    write_new(questions, {'question_set_version': 'synthetic_fixture', 'split': 'acceptance', 'questions': []})
    write_new(manifest, {'schema_version': '2.0.0', 'input_set_version': 'synthetic_fixture', 'inputs': {
        'acceptance_questions': {'path': questions.relative_to(fixture).as_posix(), 'sha256': file_hash(questions)}}})
    config.update(financial_reviews=review.relative_to(fixture).as_posix(), evaluation_inputs=manifest.relative_to(fixture).as_posix())
    explicit_config = fixture / 'synthetic_fixture_formal_input_paths.json'
    write_new(explicit_config, config)
    destination = OUT / 'synthetic_fixture_rebuild'
    rebuilt_config = OUT / 'synthetic_fixture_rebuild_config.json'
    prepared = prepare(explicit_config, destination, rebuilt_config)
    required = [f.relative_to(fixture).as_posix() for f in (review, manifest, questions)]
    missing = [name for name in required if not (destination / name).is_file()]
    try:
        build_inputs(load_research_config(rebuilt_config))
        downstream = {'accepted': True}
    except IndustryError as exc:
        downstream = {'accepted': False, 'error_code': exc.code, 'exit_code': exc.exit_code}
    results['probes']['optional_rebuild_inputs'] = {
        'provenance_kind': 'synthetic_fixture', 'reported_status': prepared['status'],
        'copied_hashes_match': prepared['all_input_hashes_match'], 'missing_declared_or_referenced_inputs': missing,
        'downstream_frozen_input_check': downstream, 'gap_reproduced': bool(missing) and not downstream['accepted']}
    question = '宁德时代2023年营业收入与2022年相比增加多少？'
    answer = build(facts=annual()).answer(question).to_dict()
    expected_difference = '1000000000'
    results['probes']['comparison_difference'] = {
        'provenance_kind': 'synthetic_fixture', 'question': question,
        'expected_difference_CNY': expected_difference,
        'actual_transforms': [f.get('transform') for f in answer['facts']],
        'derived_difference_claim_present': any(str(c.get('stated_value')) == expected_difference for c in answer['claims']),
        'answer': answer}
    view = RunView(ROOT / 'data/industry', 'battery_core_verify_002')
    extraction = view.payload('evaluation/extraction.json')
    sources = view.payload('processed/sources.json')
    policy_ids = {s['document_id'] for s in sources if s['source_type'] == 'policy'}
    event_evidence = view.payload('processed/event_evidence.json')
    results['real_snapshot'] = {
        'run_id': view.context.run_id, 'status': view.context.run_status, 'profile': view.context.acceptance_profile,
        'digest': view.digest, 'source_version': view.context.code_version,
        'policy_documents': len(policy_ids),
        'policy_document_event_evidence': sum(e['document_id'] in policy_ids for e in event_evidence),
        'affects_candidates': sum(r['relation_type'] == 'AFFECTS' for r in view.payload('processed/relation_candidates.json')),
        'event_types': dict(Counter(e['event_type'] for e in view.payload('processed/events.json'))),
        'extraction_sample_count': extraction['sample_count'], 'extraction_strata': extraction['strata'],
        'extraction_human_labeled': extraction['labeled_sentences'],
        'extraction_sampling': extraction['sampling'], 'financial_facts': len(view.payload('processed/metrics.json'))}
    old_delivery = read_json(ROOT / 'docs/implementation_v2/R10/delivery_final/manifest.json')
    results['old_delivery_index'] = {'run_id': old_delivery['run_id'], 'source_assets': sum(a['kind'] == 'original_source' for a in old_delivery['local_assets']),
                                     'note': 'Historical user-selected demo, unchanged; newer verification snapshot needs a separate index.'}
    results['production_source_unchanged'] = code_manifest(ROOT) == source
    previous = read_json(OUT.parent / 'core_closure_20261028/closeout03_main_preservation.json')
    results['main_snapshot_unchanged_since_closeout'] = view.digest == previous['after_digest']
    results['elapsed_seconds'] = round(time.monotonic() - started, 3)
    write_new(OUT / 'probe_results.json', results)
    print(json.dumps({
        'audit_completed': True, 'rebuild_gap_reproduced': results['probes']['optional_rebuild_inputs']['gap_reproduced'],
        'difference_claim_present': results['probes']['comparison_difference']['derived_difference_claim_present'],
        'production_source_unchanged': results['production_source_unchanged'],
        'main_snapshot_unchanged': results['main_snapshot_unchanged_since_closeout']}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
