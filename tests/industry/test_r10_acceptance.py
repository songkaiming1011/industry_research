"""R10 acceptance and evaluation counterexamples, always synthetic_fixture."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from industry_core.pipeline import build
from industry_core.run_context import load_research_config, read_json
from industry_core.run_view import RunView
from test_r6_retrieval import _project

ROOT = Path(__file__).resolve().parents[2]


def test_empty_output_full_chain_publishes_only_after_canonical_acceptance(tmp_path):
    config = load_research_config(_project(tmp_path))
    result = build(config, run_id='r10_clean_fixture')
    assert result['status'] == 'completed'
    view = RunView(tmp_path, 'r10_clean_fixture')
    decision = view.payload('evaluation/acceptance.json')
    assert decision['passed'] is True
    assert decision['profile'] == 'verification'
    assert decision['gates']['key_financial_check_coverage']['value'] is None
    assert decision['gates']['key_financial_check_coverage']['status'] == 'not_applicable'
    assert view.payload('evaluation/failure_injection.json')['rejection_rate'] == 1.0


def test_formal_audit_does_not_upgrade_verification_or_write_old_run(tmp_path):
    config = load_research_config(_project(tmp_path))
    build(config, run_id='r10_partial_fixture', stage='report')
    from industry_core.run_validator import validate_run
    view = RunView(tmp_path, 'r10_partial_fixture', include_staging=True)
    decision = validate_run(view, config, profile='full')
    assert decision['passed'] is False
    assert decision['gates']['minimum_reviewed_relations']['value'] == 0
    assert decision['gates']['minimum_common_metrics']['value'] == 0
    assert decision['gates']['minimum_evaluation_queries']['status'] == 'failed'
    assert not view.has('evaluation/acceptance.json')


def test_recall_means_fraction_of_relevant_evidence_and_no_labels_means_na():
    from industry_evaluation.retrieval import score_retrieval
    assert score_retrieval(['a'], {'label_status': 'unlabeled'})['recall_at_5'] is None
    scored = score_retrieval(['a', 'z'], {'label_status': 'synthetic_fixture', 'should_answer': True,
                                                'relevant_chunk_ids': ['a', 'b']}, allow_synthetic=True)
    assert scored['recall_at_5'] == 0.5
    assert scored['mrr_at_5'] == 1.0
    no_answer = score_retrieval(['z'], {'label_status': 'synthetic_fixture', 'should_answer': False,
                                      'relevant_chunk_ids': []}, allow_synthetic=True)
    assert no_answer['false_evidence'] is True


def test_unknown_cli_flags_fail_nonzero():
    result = subprocess.run([sys.executable, str(ROOT / 'scripts/industry_pipeline.py'), 'build', '--resume-dirty'], capture_output=True)
    assert result.returncode != 0


@pytest.fixture
def partial(tmp_path):
    config = load_research_config(_project(tmp_path))
    build(config, run_id='r10_partial', stage='report')
    return config, RunView(tmp_path, 'r10_partial', include_staging=True)


@pytest.mark.parametrize('mutation', ['source_missing', 'source_hash', 'future_chunk', 'locator', 'wrong_quote'])
def test_source_date_and_locator_failures_are_measured_not_hidden(partial, mutation):
    from industry_core.run_validator import source_checks
    from industry_core.run_context import file_hash
    config, view = partial
    if mutation.startswith('source_'):
        path = Path(config['data_root']) / view.payload('processed/sources.json')[0]['local_path']
        path.write_text('tampered synthetic_fixture', encoding='utf-8') if mutation == 'source_hash' else path.rename(path.with_suffix('.missing'))
    else:
        chunk = view.payload('processed/chunks.json')[0]
        if mutation == 'future_chunk':
            chunk['available_at'] = '2099-01-01T00:00:00+08:00'
        elif mutation == 'locator':
            chunk['locator']['parts'][0]['char_end'] += 20000
        else:
            chunk['text'] = 'forged synthetic_fixture'
    checked = source_checks(view)
    assert checked['valid'] < checked['total'] or checked['available'] < checked['total']


def test_failure_injection_contains_raw_records_and_real_checks(partial):
    from industry_evaluation.failures import failure_injection
    from industry_reporting.stages import build_qa_engine
    config, view = partial
    records = failure_injection(build_qa_engine(view, view.context.run_id, config))
    assert records['total'] == 7 and records['rejected'] == 7
    assert {r['case_id'] for r in records['records']} >= {'cross_run_claim', 'future_evidence', 'unknown_metric'}
    assert all(r['actual_json'] if 'actual_json' in r else r['actual'] for r in records['records'])


@pytest.mark.parametrize('problem', ['missing_identity', 'wrong_corpus', 'future_label', 'split_leak', 'unknown_status'])
def test_labels_require_provenance_scope_and_independent_split(problem):
    from test_r6_retrieval import engine
    from industry_evaluation.retrieval import check_question_set, corpus_binding
    from industry_core.errors import InputError
    search = engine()
    q = {'question_id': 'acc_fixture', 'query': 'CATL product test', 'label_status': 'human_labeled',
         'relevant_chunk_ids': ['c_catl_product'], 'annotator_type': 'human', 'annotator_id': 'synthetic_fixture_annotator',
         'labeled_at': '2026-10-27T12:00:00+08:00'}
    data = {'question_set_version': 'synthetic_fixture', 'split': 'acceptance', 'corpus_binding': corpus_binding(search), 'questions': [q]}
    dev = {'questions': [{'question_id': 'dev_fixture', 'query': 'other fixture question'}]}
    if problem == 'missing_identity':
        q['annotator_id'] = None
    elif problem == 'wrong_corpus':
        data['corpus_binding'] = {}
    elif problem == 'future_label':
        q['relevant_chunk_ids'] = ['c_catl_future']
    elif problem == 'split_leak':
        dev['questions'][0]['query'] = q['query']
    else:
        q['label_status'] = 'model_review'
    with pytest.raises(InputError):
        check_question_set(data, search, development=dev)


def test_empty_human_labels_keep_all_extraction_metrics_na(partial):
    from industry_evaluation.extraction import extraction_evaluation
    from retrieval.stages import _dictionary
    config, view = partial
    result = extraction_evaluation(view, _dictionary(config, view.context))
    assert result['labeled_sentences'] == 0
    assert result['metrics']['entity']['precision'] is None
    assert result['metrics']['relation']['recall'] is None
    assert result['metrics']['event_date_accuracy']['value'] is None
    assert result['records'] and all(r['annotator_id'] is None for r in result['records'])


def test_keyword_baseline_does_not_claim_semantic_results():
    from test_r6_retrieval import engine
    from industry_evaluation.retrieval import retrieval_evaluation
    results = retrieval_evaluation(engine(), {'question_set_version': 'synthetic_fixture', 'split': 'development',
                                          'questions': [{'question_id': 'fixture_q', 'query': 'CATL products', 'label_status': 'unlabeled'}]})
    assert results['baselines']['semantic']['status'] == 'not_evaluated_no_semantic_model'
    assert results['baselines']['bm25']['recall_at_5'] is None


def test_graph_exception_fails_cli_and_publishes_no_snapshot(tmp_path):
    config_path = _project(tmp_path)
    program = "import sys; sys.path.insert(0,sys.argv[1]); import knowledge.stages as k; k.graph_stage=lambda *a: (_ for _ in ()).throw(RuntimeError('synthetic_fixture graph failure')); from industry_core.cli import run_cli; raise SystemExit(run_cli(sys.argv[2:]))"
    command = [sys.executable, '-c', program, str(ROOT), 'build', '--config', str(config_path), '--run-id', 'r10_graph_failure']
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode != 0
    stage = tmp_path / 'runs/.staging/r10_graph_failure'
    assert read_json(stage / 'run.json')['run_status'] == 'failed'
    assert read_json(stage / 'logs/build_005.json')['payload']['events'][-1]['stage'] == 'graph'
    assert not (tmp_path / 'runs/r10_graph_failure').exists()
    again = subprocess.run(command, capture_output=True, text=True)
    assert again.returncode != 0
    assert read_json(stage / 'run.json')['run_status'] == 'failed'


def test_cli_readonly_formal_audit_nonzero_and_no_snapshot_upgrade(partial, tmp_path):
    config, view = partial
    result = subprocess.run([sys.executable, str(ROOT / 'scripts/validate_industry_run.py'), '--config', config['config_path'],
                             '--run-id', view.context.run_id, '--profile', 'full', '--include-staging', '--output', str(tmp_path / 'audit.json')],
                            capture_output=True, text=True)
    assert result.returncode == 1
    decision = read_json(tmp_path / 'audit.json')
    assert decision['passed'] is False and 'frozen_profile_binding' in decision['gaps']
    assert read_json(view.folder / 'run.json')['run_status'] == 'building'


def test_same_frozen_inputs_rebuild_same_business_objects(tmp_path):
    config = load_research_config(_project(tmp_path))
    build(config, run_id='rebuild_fixture_a')
    build(config, run_id='rebuild_fixture_b')
    def normalized(value):
        if isinstance(value, dict):
            return {k: normalized(v) for k, v in value.items() if k not in {'run_id'}}
        if isinstance(value, list):
            return [normalized(v) for v in value]
        return value
    a, b = RunView(tmp_path, 'rebuild_fixture_a'), RunView(tmp_path, 'rebuild_fixture_b')
    for name in ('sources', 'chunks', 'entities', 'relations', 'events', 'metrics', 'financial_comparisons'):
        assert normalized(a.payload('processed/' + name + '.json')) == normalized(b.payload('processed/' + name + '.json'))
    assert normalized(a.payload('graphs/graph.json')) == normalized(b.payload('graphs/graph.json'))


def test_false_canonical_acceptance_cannot_be_published(partial):
    from industry_core.snapshot_store import SnapshotStore
    from industry_core.errors import GateError
    config, view = partial
    store = SnapshotStore(config['data_root'])
    store.write_artifact(view.context.run_id, 'evaluation/acceptance.json', {'run_id': view.context.run_id, 'passed': False,
                         'profile': 'verification', 'acceptance_config_hash': view.context.acceptance_config_hash}, artifact_type='acceptance')
    with pytest.raises(GateError):
        store.finalize(view.context.run_id, required_artifacts=['evaluation/acceptance.json'], acceptance_passed=True)
    assert store.building_context(view.context.run_id).run_status == 'failed'


def test_validate_only_is_accepted_but_not_published(tmp_path):
    config = load_research_config(_project(tmp_path))
    result = build(config, run_id='r10_validate_only', stage='validate')
    assert result['acceptance_status'] == 'passed'
    assert result['published_snapshot'] is False and result['run_status'] == 'building'
    assert not (tmp_path / 'runs/r10_validate_only').exists()


def test_benchmark_records_fresh_process_and_warm_samples(tmp_path):
    config = load_research_config(_project(tmp_path))
    build(config, run_id='r10_bench_fixture')
    output = tmp_path / 'benchmark.json'
    result = subprocess.run([sys.executable, str(ROOT / 'scripts/benchmark_industry.py'), '--config', config['config_path'],
                             '--run-id', 'r10_bench_fixture', '--output', str(output), '--samples', '2', '--cold-samples', '1'],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    value = read_json(output)
    assert len(value['cold']) == 1 and len(value['warm']['samples']) == 2
    assert value['warm']['documents'] == 1 and value['warm']['chunks'] > 0
    assert value['warm_statistics']['search_seconds']['n'] == 2


def test_human_report_records_require_actual_identity_and_artifact_hash(partial):
    from industry_evaluation.human_records import human_records
    from industry_core.errors import InputError
    config, view = partial
    target = Path(config['data_root']) / 'evaluation/report_reviews_v1.json'
    target.parent.mkdir()
    record = {'run_id': view.context.run_id, 'report_id': view.payload('reports/report.json')['report_id'],
              'reviewer_type': 'model_review', 'reviewer_id': 'synthetic_fixture_model', 'reviewed_at': '2026-10-27T12:00:00+08:00',
              'report_sha256': view.manifest['artifacts']['reports/report.json']['sha256']}
    target.write_text(json.dumps({'schema_version': '2.0.0', 'records': [record]}), encoding='utf-8')
    with pytest.raises(InputError):
        human_records(view)


def test_forged_evaluation_summary_cannot_publish(tmp_path, monkeypatch):
    from industry_evaluation import runner
    from industry_core.errors import GateError
    original = runner.evaluate_run
    def forged(*args, **kwargs):
        result = original(*args, **kwargs)
        result['failure_injection']['records'][0]['rejected'] = False
        return result
    monkeypatch.setattr(runner, 'evaluate_run', forged)
    config = load_research_config(_project(tmp_path))
    with pytest.raises(GateError):
        build(config, run_id='r10_forged_summary')
    folder = tmp_path / 'runs/.staging/r10_forged_summary'
    decision = read_json(folder / 'evaluation/acceptance.json')['payload']
    assert decision['passed'] is False and 'failure_records_integrity' in decision['gaps']
    assert read_json(folder / 'run.json')['run_status'] == 'failed'
    assert not (tmp_path / 'runs/r10_forged_summary').exists()


def test_labeled_retrieval_scores_text_and_structured_evidence_separately():
    from test_r6_retrieval import engine
    from industry_evaluation.retrieval import retrieval_evaluation, corpus_binding
    search = engine()
    identity = {'annotator_type': 'human', 'annotator_id': 'synthetic_fixture_annotator', 'labeled_at': '2026-10-27T12:00:00+08:00'}
    dataset = {'question_set_version': 'synthetic_fixture', 'split': 'acceptance', 'corpus_binding': corpus_binding(search), 'questions': [
        {**identity, 'question_id': 'text_fixture', 'query': 'CATL 主要产品', 'label_status': 'human_labeled', 'relevant_chunk_ids': ['c_catl_product']},
        {**identity, 'question_id': 'structured_fixture', 'query': 'CATL customer fixture', 'label_status': 'human_labeled_no_answer',
         'evidence_kind': 'relation', 'should_answer': False, 'relevant_relation_ids': []}]}
    result = retrieval_evaluation(search, dataset)['baselines']['hybrid']
    assert result['n_human_labeled_total'] == 2 and result['n_labeled'] == 1
    assert result['recall_at_5'] == 1.0
    assert result['structured_scores']['relation']['recall_at_5'] is None


def test_report_and_all_three_exports_name_the_frozen_acceptance_profile():
    from test_r8_report import make_report
    from industry_reporting.report_render import export_bundle
    report = make_report()
    assert report['acceptance_profile'] == 'verification'
    files, manifest = export_bundle(report)
    assert len(files) == 3
    for _, content in files.values():
        assert 'verification' in content.decode('utf-8')
        assert 'minimal/full' in content.decode('utf-8')


def test_report_profile_cannot_disagree_with_its_run(partial):
    from industry_core.run_validator import validate_run
    config, view = partial
    view.payload('reports/report.json')['acceptance_profile'] = 'full'
    result = validate_run(view, config)
    assert result['gates']['report_context']['status'] == 'failed'
