"""Synthetic fixtures for frozen evaluation inputs and report-then-accept safety."""
import json
from pathlib import Path

import pytest

from industry_core.errors import IndustryError
from industry_core.pipeline import build
from industry_core.run_context import read_json, load_research_config, file_hash
from industry_core.run_view import RunView, run_digest
from test_r6_retrieval import _project


def test_report_then_accept_only_executes_missing_tail(tmp_path):
    from industry_core.pipeline import accept_run
    config = load_research_config(_project(tmp_path))
    build(config, run_id='accept_fixture', stage='report')
    stage = tmp_path / 'runs/.staging/accept_fixture'
    before = {p.relative_to(stage).as_posix(): file_hash(p) for p in stage.rglob('*') if p.is_file()
              and p.name not in {'run.json', 'artifact_manifest.json'}}
    result = accept_run(config, run_id='accept_fixture')
    assert result['status'] == 'completed'
    view = RunView(tmp_path, 'accept_fixture')
    assert view.payload('evaluation/acceptance.json')['passed']
    for name, digest in before.items():
        assert file_hash(view.folder / name) == digest
    assert len(view.payload('logs/build_010.json')['events']) == 10
    with pytest.raises(IndustryError):
        accept_run(config, run_id='accept_fixture')


@pytest.mark.parametrize('change', ['config', 'source', 'code', 'artifact', 'model', 'missing_stage'])
def test_accept_refuses_stale_or_damaged_build_without_publication(tmp_path, monkeypatch, change):
    from industry_core.pipeline import accept_run
    config = load_research_config(_project(tmp_path))
    build(config, run_id='stale_fixture', stage='report')
    stage = tmp_path / 'runs/.staging/stale_fixture'
    if change == 'config':
        config['retrieval'] = {**config['retrieval'], 'candidate_pool': 1}
    elif change == 'source':
        (tmp_path / 'sources/fixture.html').write_text('modified synthetic_fixture', encoding='utf-8')
    elif change == 'code':
        monkeypatch.setattr('industry_core.pipeline.code_manifest', lambda _: {'code_version': 'sha256:' + '1' * 64})
    elif change == 'artifact':
        path = stage / 'reports/report.json'
        path.write_text(path.read_text(encoding='utf-8') + ' ', encoding='utf-8')
    elif change == 'model':
        monkeypatch.setattr('industry_core.pipeline._embedding_hash', lambda _: '1' * 64)
    else:
        (stage / 'logs/build_009.json').rename(stage / 'missing_fixture.log')
    with pytest.raises(IndustryError):
        accept_run(config, run_id='stale_fixture')
    assert not (tmp_path / 'runs/stale_fixture').exists()


def test_external_labels_are_frozen_before_evaluation_and_not_reread(tmp_path):
    from industry_core.pipeline import accept_run
    config = load_research_config(_project(tmp_path))
    build(config, run_id='labels_fixture', stage='report')
    view = RunView(tmp_path, 'labels_fixture', include_staging=True)
    from industry_reporting.stages import build_qa_engine
    from industry_evaluation.retrieval import corpus_binding
    qa = build_qa_engine(view, view.context.run_id, config)
    question = {'question_set_version': 'synthetic_fixture_labels', 'split': 'acceptance', 'corpus_binding': corpus_binding(qa.search), 'questions': [
        {'question_id': 'synthetic_fixture_q', 'query': '宁德时代的主要产品', 'label_status': 'human_labeled',
         'relevant_chunk_ids': [qa.search.chunks[0]['chunk_id']], 'annotator_type': 'human',
         'annotator_id': 'synthetic_fixture_identity', 'labeled_at': '2026-10-28T12:00:00+08:00'}]}
    labels = tmp_path / 'labels.json'
    labels.write_text(json.dumps(question, ensure_ascii=False), encoding='utf-8')
    manifest = tmp_path / 'validation.json'
    manifest.write_text(json.dumps({'schema_version': '2.0.0', 'input_set_version': 'synthetic_fixture',
                                    'inputs': {'acceptance_questions': {'path': 'labels.json', 'sha256': file_hash(labels)}}}), encoding='utf-8')
    accept_run(config, run_id='labels_fixture', validation_inputs=manifest)
    final = RunView(tmp_path, 'labels_fixture')
    actual = final.payload('evaluation/retrieval_acceptance.json')['baselines']['hybrid']
    assert actual['n_labeled'] == 1 and actual['recall_at_5'] == 1.0
    labels.write_text('{}', encoding='utf-8')
    from industry_core.input_bundle import frozen_validation_inputs
    assert frozen_validation_inputs(final)['acceptance_questions'] == question


def test_invalid_evaluation_input_hash_never_publishes(tmp_path):
    from industry_core.pipeline import accept_run
    config = load_research_config(_project(tmp_path))
    build(config, run_id='bad_labels_fixture', stage='report')
    labels = tmp_path / 'labels.json'
    labels.write_text('{}', encoding='utf-8')
    manifest = tmp_path / 'validation.json'
    manifest.write_text(json.dumps({'schema_version': '2.0.0', 'input_set_version': 'synthetic_fixture',
                                    'inputs': {'acceptance_questions': {'path': 'labels.json', 'sha256': '1' * 64}}}), encoding='utf-8')
    with pytest.raises(IndustryError):
        accept_run(config, run_id='bad_labels_fixture', validation_inputs=manifest)
    assert not (tmp_path / 'runs/bad_labels_fixture').exists()


def test_new_run_cannot_finalize_by_shortening_required_artifacts(tmp_path):
    from industry_core.snapshot_store import SnapshotStore
    config = load_research_config(_project(tmp_path))
    build(config, run_id='bypass_fixture', stage='report')
    store = SnapshotStore(tmp_path)
    with pytest.raises(IndustryError):
        store.finalize('bypass_fixture', required_artifacts=['reports/report.json'], acceptance_passed=True)
    assert not (tmp_path / 'runs/bypass_fixture').exists()
