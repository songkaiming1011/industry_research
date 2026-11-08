"""Synthetic fixtures for consuming actual question-set review bindings at accept."""
import json
import pytest

from industry_core.errors import IndustryError
from industry_core.pipeline import build, accept_run
from industry_core.run_context import read_json, load_research_config, file_hash, code_manifest
from industry_core.run_view import RunView
from industry_reporting.stages import build_qa_engine
from industry_evaluation.qa_experiment import run_question_set, review_template
from industry_evaluation.retrieval import corpus_binding
from tests.industry.test_r6_retrieval import _project, ROOT


@pytest.mark.parametrize('tamper', [False, True])
def test_accept_replays_exact_question_before_consuming_human_judgement(tmp_path, tamper):
    config = load_research_config(_project(tmp_path))
    run_id = 'experiment_accept_fixture'
    build(config, run_id=run_id, stage='report')
    view = RunView(tmp_path, run_id, include_staging=True)
    qa = build_qa_engine(view, run_id, config)
    questions = {'question_set_version': 'synthetic_fixture_scoped', 'split': 'acceptance', 'corpus_binding': corpus_binding(qa.search), 'questions': [
        {'question_id': 'synthetic_fixture_noanswer', 'query': '宁德时代主要产品信息', 'company_ids': ['CATL'], 'source_types': ['html'],
         'label_status': 'human_labeled_no_answer', 'should_answer': False, 'relevant_chunk_ids': [],
         'annotator_type': 'human', 'annotator_id': 'synthetic_fixture_identity', 'labeled_at': '2026-10-28T12:00:00+08:00'}]}
    packet = run_question_set(view, qa, questions, execution_code_version=code_manifest(ROOT)['code_version'])
    reviews = review_template(packet)
    reviews['records'] = [{'question_id': 'synthetic_fixture_noanswer', 'answer_sha256': packet['records'][0]['answer_sha256'],
                           'reviewer_type': 'human', 'reviewer_id': 'synthetic_fixture_identity', 'reviewed_at': '2026-10-28T12:00:00+08:00',
                           'comment': 'synthetic_fixture judgement only', 'makes_unsupported_answer': False}]
    if tamper: reviews['records'][0]['answer_sha256'] = 'b' * 64
    paths = {}
    for role, payload in [('acceptance_questions', questions), ('answer_reviews', reviews)]:
        path = tmp_path / (role + '.json')
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
        paths[role] = {'path': path.name, 'sha256': file_hash(path)}
    manifest = tmp_path / 'late_inputs.json'
    manifest.write_text(json.dumps({'schema_version': '2.0.0', 'input_set_version': 'synthetic_fixture', 'inputs': paths}), encoding='utf-8')
    if tamper:
        with pytest.raises(IndustryError): accept_run(config, run_id=run_id, validation_inputs=manifest)
        assert not (tmp_path / 'runs' / run_id).exists()
        assert read_json(tmp_path / 'runs/.staging' / run_id / 'run.json')['run_status'] == 'failed'
    else:
        accept_run(config, run_id=run_id, validation_inputs=manifest)
        completed = RunView(tmp_path, run_id)
        scored = completed.payload('evaluation/question_answer_judgements.json')
        assert scored['no_answer_judged_count'] == 1 and scored['no_answer_false_answer_rate'] == 0
        assert completed.payload('evaluation/question_answers.json')['experiment_id'] == packet['experiment_id']


def test_no_human_inspection_does_not_pass_critical_error_gate(tmp_path):
    from industry_core.run_validator import validate_run
    config = load_research_config(_project(tmp_path))
    build(config, run_id='unreviewed_fixture', stage='report')
    view = RunView(tmp_path, 'unreviewed_fixture', include_staging=True)
    result = validate_run(view, config, profile='full')
    gate = result['gates']['human_review_no_unresolved_critical_errors']
    assert gate['value'] is None and gate['status'] == 'failed'


def test_validate_stage_itself_rejects_changed_source(tmp_path, monkeypatch):
    config = load_research_config(_project(tmp_path))
    build(config, run_id='changed_validator_fixture', stage='report')
    monkeypatch.setattr('industry_core.run_validator.code_manifest', lambda _: {'code_version': 'sha256:' + 'f' * 64})
    with pytest.raises(IndustryError): accept_run(config, run_id='changed_validator_fixture')
    folder = tmp_path / 'runs/.staging/changed_validator_fixture'
    assert read_json(folder / 'run.json')['run_status'] == 'failed'
    assert not (folder / 'evaluation/acceptance.json').exists()
