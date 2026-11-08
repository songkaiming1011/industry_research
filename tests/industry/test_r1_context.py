"""Synthetic regression inputs only; nothing here is a real research source."""
from dataclasses import FrozenInstanceError, replace
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from industry_core.date_policy import instant, publication_available, require_available, tightened_cutoff, select_known_version
from industry_core.errors import InputError, GateError, IntegrityError, StageUnavailable
from industry_core.legacy_adapter import migrate_legacy_as_of_date, adapt_legacy_evidence
from industry_core.pipeline import execute_stages, preflight
from industry_core.run_context import canonical_bytes, load_research_config, within, file_hash, code_manifest
from industry_core.schemas import SCHEMA_VERSION, RunContext, SourceRef, Claim, ValidationResult, ReviewRecord, Relation, ExecutionContext
from industry_core.snapshot_store import SnapshotStore
from industry_core.state_policy import require_transition, require_provenance

ROOT = Path(__file__).resolve().parents[2]
DIGEST = hashlib.sha256(b'synthetic_fixture').hexdigest()


@pytest.fixture
def context():
    return RunContext(
        run_id='fixture_r1', schema_version=SCHEMA_VERSION, industry_id='synthetic_fixture',
        company_ids=('CATL',), research_cutoff='2024-06-30', timezone='Asia/Shanghai',
        report_periods=('2023',), comparison_scope='consolidated_group', build_mode='offline',
        document_manifest_hash=DIGEST, financial_data_hash=DIGEST, dictionary_hash=DIGEST,
        reviewed_relations_hash=DIGEST, code_version='sha256:' + DIGEST,
        parser_version='fixture_v1', chunker_version='fixture_v1',
        embedding_model_id='lexical_fallback', embedding_revision='fixture_v1', embedding_files_hash=DIGEST,
        retrieval_config={'weights': {'bm25': 1.0}}, prompt_version='fixture_v1',
        report_template_version='fixture_v1', configured_model=None,
        created_at='2024-07-01T12:00:00+08:00', run_status='created',
        acceptance_profile='verification', acceptance_config_hash=DIGEST,
    )


def make_snapshot(tmp_path, context):
    store = SnapshotStore(tmp_path)
    store.create(context)
    store.transition(context.run_id, 'building')
    store.write_artifact(context.run_id, 'processed/fixture.json', {'value': 110, 'provenance_kind': 'synthetic_fixture'}, artifact_type='fixture')
    store.finalize(context.run_id, required_artifacts=['processed/fixture.json'], acceptance_passed=True)
    return store


def test_day_disclosures_are_not_usable_at_intraday_cutoff():
    available = publication_available('2024-04-10', 'day')
    assert available.isoformat() == '2024-04-10T23:59:59.999999+08:00'
    with pytest.raises(GateError):
        require_available(available, '2024-04-10T10:00:00+08:00')
    require_available(available, '2024-04-10')


def test_report_period_cannot_make_later_disclosure_available():
    with pytest.raises(GateError):
        require_available('2024-04-10', '2023-12-31')
    assert instant('2024-04-10T00:00:00Z') == instant('2024-04-10T08:00:00+08:00')


@pytest.mark.parametrize('value', [None, '', '2024-unknown', True, 'not-a-date'])
def test_unknown_dates_rejected(value):
    with pytest.raises(InputError):
        instant(value)


def test_explicit_precision_and_availability_order():
    with pytest.raises(InputError):
        instant('2024-04-10', 'time')
    with pytest.raises(GateError):
        require_available('2024-04-10T10:00:00+08:00', '2024-05-01', published_at='2024-04-10', date_precision='day')
    with pytest.raises(InputError):
        tightened_cutoff('2024-04-01', '2024-05-01')


def test_later_restatement_does_not_replace_known_value():
    records = [{'version': '1', 'value': 100, 'available_at': '2024-04-01'}, {'version': '2', 'value': 110, 'available_at': '2024-08-01'}]
    assert select_known_version(records, '2024-06-30')['value'] == 100
    assert select_known_version(records, '2024-08-01')['value'] == 110
    assert select_known_version(records, '2024-03-01') is None


def test_context_and_nested_configuration_are_immutable(context):
    with pytest.raises(FrozenInstanceError):
        context.run_id = 'other'
    with pytest.raises(TypeError):
        context.retrieval_config['weights']['bm25'] = 0
    restored = RunContext.from_dict(context.to_dict())
    assert restored == context
    assert restored.research_cutoff.endswith('23:59:59.999999+08:00')


@pytest.mark.parametrize('updates', [
    {'run_id': '../escape'}, {'schema_version': '1.0'}, {'document_manifest_hash': 'bad'},
    {'retrieval_config': {'api_key': 'synthetic-secret'}}, {'research_cutoff': None},
    {'timezone': 'UTC'}, {'build_mode': 'pretend-cloud'},
])
def test_bad_context_rejected(context, updates):
    with pytest.raises(InputError):
        replace(context, **updates)


def test_zero_checks_cannot_be_passed():
    with pytest.raises(InputError):
        ValidationResult('fixture', 'passed', (), (), 'fixture_v1')


def test_model_review_cannot_impersonate_human():
    with pytest.raises(InputError):
        ReviewRecord('review1', 'relation1', DIGEST, 'human_approved', 'model_review', 'fixture_model', '', '2024-06-30T12:00:00+08:00')


@pytest.mark.parametrize('profile', ['minimal', 'full'])
@pytest.mark.parametrize('kind', ['synthetic_fixture', 'legacy_unverified'])
def test_formal_profiles_reject_synthetic_and_legacy(profile, kind):
    with pytest.raises(GateError):
        require_provenance(kind, profile)


def test_legacy_date_is_not_guessed():
    result = migrate_legacy_as_of_date({'as_of_date': '2023-12-31'})
    assert result.payload['research_cutoff'] is None
    assert result.payload['published_at'] is None
    assert result.status == 'legacy_unverified'
    explicit = migrate_legacy_as_of_date({'as_of_date': '2023-12-31'}, meaning='report_period')
    assert explicit.payload['content_period_end'] == '2023-12-31'
    assert explicit.payload['research_cutoff'] is None


def test_source_and_old_evidence_migration():
    source = SourceRef('legacy_doc', '1', 'Synthetic fixture', 'https://example.invalid/fixture', {'type': 'legacy_unverified', 'raw_page': 1}, '2024-04-01', '2024-04-01', 'legacy_unverified')
    evidence = adapt_legacy_evidence({'chunk_id': 'c1', 'source_document': 'legacy_doc', 'text': 'Synthetic fixture content', 'confidence': 0.99, 'bm25_score': 2}, run_id='fixture_r1', source_ref=source)
    assert evidence.score_details == {'bm25_raw': 2}
    assert evidence.verification_status == 'not_checked'
    assert evidence.source_ref.provenance_kind == 'legacy_unverified'


@pytest.mark.parametrize('path', ['../escape.json', 'C:/escape.json', '/escape', 'nested/../../escape', 'nested//empty'])
def test_paths_cannot_escape_root(tmp_path, path):
    with pytest.raises(InputError):
        within(tmp_path, path)


def test_snapshot_roundtrip_is_bound_and_immutable(tmp_path, context):
    store = make_snapshot(tmp_path, context)
    loaded = store.load_run(context.run_id)
    assert loaded.run_status == 'completed'
    assert store.load_artifact(context.run_id, 'processed/fixture.json', expected_type='fixture')['value'] == 110
    with pytest.raises(InputError):
        store.create(context)
    with pytest.raises(GateError):
        store.transition(context.run_id, 'building')


@pytest.mark.parametrize('mutation', ['hash', 'missing', 'schema', 'run', 'context'])
def test_corrupt_snapshots_rejected(tmp_path, context, mutation):
    store = make_snapshot(tmp_path, context)
    folder = tmp_path / 'runs' / context.run_id
    path = folder / 'processed/fixture.json'
    if mutation == 'missing':
        path.unlink()
    elif mutation == 'context':
        data = json.loads((folder / 'run.json').read_text())
        data['report_periods'] = ['2022']
        (folder / 'run.json').write_text(json.dumps(data))
    else:
        data = json.loads(path.read_text())
        if mutation == 'schema': data['schema_version'] = '1.0'
        elif mutation == 'run': data['run_id'] = 'another_run'
        else: data['payload']['value'] = 999999
        path.write_text(json.dumps(data))
    with pytest.raises((IntegrityError, InputError)):
        store.load_run(context.run_id)


def test_cross_run_copy_is_rejected(tmp_path, context):
    store = make_snapshot(tmp_path, context)
    import shutil
    shutil.copytree(tmp_path / 'runs' / context.run_id, tmp_path / 'runs' / 'other_run')
    with pytest.raises(IntegrityError):
        store.load_run('other_run')


def test_required_failure_does_not_publish_completed(tmp_path, context):
    store = SnapshotStore(tmp_path)
    calls = []
    def failed(ctx, cfg, target):
        calls.append('ingest')
        raise RuntimeError('synthetic provider credential must never appear in logs')
    def after(ctx, cfg, target): calls.append('parse')
    with pytest.raises(GateError):
        execute_stages(context, {}, store, {'ingest': failed, 'parse': after}, required_stages=('ingest', 'parse'))
    assert calls == ['ingest']
    assert store.building_context(context.run_id).run_status == 'failed'
    assert not (tmp_path / 'runs' / context.run_id).exists()
    log = (tmp_path / 'runs/.staging' / context.run_id / 'logs/build_001.json').read_text()
    assert 'synthetic provider credential' not in log


def test_missing_stage_fails_run(tmp_path, context):
    store = SnapshotStore(tmp_path)
    with pytest.raises(StageUnavailable):
        execute_stages(context, {}, store, {}, required_stages=('ingest',))
    assert store.building_context(context.run_id).run_status == 'failed'


def test_missing_required_artifact_blocks_finalize(tmp_path, context):
    store = SnapshotStore(tmp_path)
    store.create(context)
    store.transition(context.run_id, 'building')
    with pytest.raises(IntegrityError):
        store.finalize(context.run_id, required_artifacts=['missing.json'], acceptance_passed=True)
    assert store.building_context(context.run_id).run_status == 'failed'


@pytest.mark.parametrize('script', [
    'industry_pipeline.py', 'build_industry_dataset.py', 'build_document_chunks.py',
    'extract_industry_relations.py', 'build_knowledge_graph.py', 'build_financial_analysis.py',
    'build_industry_retrieval_index.py', 'build_research_qa.py', 'build_report_system.py',
])
def test_cli_unknown_arguments_rejected(script):
    args = ['build'] if script == 'industry_pipeline.py' else []
    result = subprocess.run([sys.executable, str(ROOT/'scripts'/script), *args, '--config', str(ROOT/'config/industry/battery_research.json'), '--run-id', 'fixture_cli', '--r1-unknown-option'], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 2
    assert 'unrecognized arguments' in result.stderr


def test_no_research_date_is_inferred_from_now():
    with pytest.raises(InputError):
        load_research_config(ROOT/'config/industry/battery_research.json')


def test_valid_config_missing_sources_fails_without_samples(tmp_path):
    data = json.loads((ROOT/'config/industry/battery_research.json').read_text())
    data.update(research_cutoff='2024-06-30', data_root=str(tmp_path/'data'))
    config = tmp_path / 'config.json'
    config.write_text(json.dumps(data))
    result = subprocess.run([sys.executable, str(ROOT/'scripts/industry_pipeline.py'), 'build', '--config', str(config), '--run-id', 'no_sources'], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 1
    assert not (tmp_path/'data').exists()


def test_config_paths_are_resolved_from_config_location(tmp_path, monkeypatch):
    directory = tmp_path/'project/config'
    directory.mkdir(parents=True)
    data = json.loads((ROOT/'config/industry/battery_research.json').read_text())
    data.update(research_cutoff='2024-06-30', data_root='../data')
    target = directory/'research.json'
    target.write_text(json.dumps(data))
    monkeypatch.chdir(tmp_path)
    assert Path(load_research_config(target)['data_root']) == tmp_path/'project/data'


def test_cross_run_objects_cannot_be_written_inside_current_envelope(tmp_path, context):
    store = SnapshotStore(tmp_path)
    store.create(context)
    store.transition(context.run_id, 'building')
    with pytest.raises(IntegrityError):
        store.write_artifact(context.run_id, 'processed/mixed.json', {'chunks': [{'run_id': 'another_run', 'text': 'synthetic_fixture'}]}, artifact_type='chunks')


def test_unregistered_files_cannot_enter_completed_snapshot(tmp_path, context):
    store = make_snapshot(tmp_path, context)
    (tmp_path/'runs'/context.run_id/'unregistered.json').write_text('{}')
    with pytest.raises(IntegrityError):
        store.load_run(context.run_id)


def test_returned_stage_failure_is_not_success(tmp_path, context):
    store = SnapshotStore(tmp_path)
    with pytest.raises(GateError):
        execute_stages(context, {}, store, {'ingest': lambda *args: {'status': 'failed'}}, required_stages=('ingest',))
    assert store.building_context(context.run_id).run_status == 'failed'


def registered_fixture_config(tmp_path):
    data = json.loads((ROOT/'config/industry/battery_research.json').read_text())
    data.update(research_cutoff='2024-06-30', data_root=str(tmp_path), company_ids=['CATL'], acceptance_profile='verification')
    content = tmp_path/'sources/fixture.html'
    content.parent.mkdir()
    # R3 extraction requires each research company to be named in its sources.
    content.write_text('<p>Explicit synthetic_fixture only: CATL</p>')
    source = {
        'document_id': 'fixture_doc', 'document_version': 'v1', 'parent_document_id': None,
        'source_document_key': 'synthetic_fixture_1', 'title': 'Synthetic fixture', 'source_type': 'fixture',
        'source_name': 'synthetic_fixture', 'source_url': 'https://example.invalid/fixture', 'original_url': '',
        'published_at': '2024-04-10', 'date_precision': 'day', 'collected_at': '2024-07-01T12:00:00+08:00',
        'company_ids': ['CATL'], 'industry_id': 'battery', 'local_path': 'sources/fixture.html', 'media_type': 'text/html',
        'sha256': file_hash(content), 'source_status': 'validated', 'authenticity_status': 'verified',
        'license_note': 'Self-authored synthetic_fixture for tests only', 'content_period_start': '2023-01-01',
        'content_period_end': '2023-12-31', 'provenance_kind': 'synthetic_fixture',
    }
    for field in ('metrics', 'metric_catalog', 'reviewed_relations', 'dictionary'):
        target = tmp_path/data[field]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({'schema_version': SCHEMA_VERSION, 'records': []}))
    # R5 finance validates the catalog; definitions carry no values.
    (tmp_path/data['metric_catalog']).write_text((ROOT/'data/industry/financials/metric_catalog_v1.json').read_text(encoding='utf-8'), encoding='utf-8')
    (tmp_path/data['dictionary']).write_text(json.dumps({
        'schema_version': SCHEMA_VERSION, 'dictionary_version': 'synthetic_fixture', 'industry_id': 'battery',
        'entities': [{'entity_id': 'CATL', 'name': 'synthetic_fixture CATL', 'entity_type': 'company', 'role': 'research_company', 'aliases': ['CATL'], 'codes': {}}],
    }))
    manifest = tmp_path/data['manifest']
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({'schema_version': SCHEMA_VERSION, 'documents': [source]}))
    config = tmp_path/'research.json'
    config.write_text(json.dumps(data))
    return load_research_config(config), source, manifest


def test_fixture_preflight_and_formal_profile_separation(tmp_path):
    config, source, manifest = registered_fixture_config(tmp_path)
    assert preflight(config)['independent_sources'] == 1
    with pytest.raises(GateError):
        preflight(config, profile='minimal')


@pytest.mark.parametrize('mutation', ['missing', 'hash', 'future', 'unknown'])
def test_registered_source_failures_are_hard_gates(tmp_path, mutation):
    config, source, manifest = registered_fixture_config(tmp_path)
    if mutation == 'missing': (tmp_path/source['local_path']).unlink()
    elif mutation == 'hash': (tmp_path/source['local_path']).write_text('tampered synthetic fixture')
    elif mutation == 'future': config['research_cutoff'] = '2024-04-10T10:00:00+08:00'
    else:
        source.update(published_at=None, date_precision='unknown')
        manifest.write_text(json.dumps({'schema_version': SCHEMA_VERSION, 'documents': [source]}))
    with pytest.raises(GateError):
        preflight(config)


def test_formal_snapshot_cannot_use_a_shortened_required_set(tmp_path, context):
    formal = replace(context, acceptance_profile='full')
    store = SnapshotStore(tmp_path)
    store.create(formal)
    store.transition(formal.run_id, 'building')
    store.write_artifact(formal.run_id, 'fixture.json', {'fixture': True}, artifact_type='fixture')
    with pytest.raises(IntegrityError):
        store.finalize(formal.run_id, required_artifacts=['fixture.json'], acceptance_passed=True)


def test_formal_artifact_rejects_nested_legacy_objects(tmp_path, context):
    formal = replace(context, acceptance_profile='minimal')
    store = SnapshotStore(tmp_path)
    store.create(formal)
    store.transition(formal.run_id, 'building')
    with pytest.raises(GateError):
        store.write_artifact(formal.run_id, 'mixed.json', {'rows': [{'provenance_kind': 'legacy_unverified'}]}, artifact_type='metrics')


@pytest.mark.parametrize('kind,current,target', [
    ('run', 'completed', 'building'), ('run', 'failed', 'completed'),
    ('source', 'registered', 'archived'), ('metric', 'unverified', 'superseded'),
    ('relation', 'rejected', 'human_approved'), ('claim', 'passed', 'not_checked'),
])
def test_forbidden_state_transitions(kind, current, target):
    with pytest.raises(GateError):
        require_transition(kind, current, target)


def test_high_confidence_is_not_a_human_review():
    with pytest.raises(InputError):
        Relation('r1', 'CATL', 'SUPPLIES', 'fixture_product', None, None,
                 '2024-04-01', ('e1',), {'fixture_doc': 'v1'}, 0.999,
                 {'model': 0.999}, 'synthetic_fixture', 'human_approved', (), 'direct')


def test_execution_modes_do_not_mutate_frozen_context(context):
    before = canonical_bytes(context)
    execution = ExecutionContext(context.run_id, 'offline', 'cached', 'fixture-model', 'fixture-model', True, None)
    assert execution.effective_mode == 'cached'
    assert canonical_bytes(context) == before
    with pytest.raises(InputError):
        ExecutionContext(context.run_id, 'offline', 'cloud', 'fixture-model', 'fixture-model', False, None)


def test_source_version_manifest_is_deterministic_and_sensitive_to_changes(tmp_path):
    path = tmp_path/'fixture.py'
    path.write_text('SYNTHETIC_FIXTURE = 100\n')
    first = code_manifest(tmp_path)
    assert first == code_manifest(tmp_path)
    path.write_text('SYNTHETIC_FIXTURE = 110\n')
    assert code_manifest(tmp_path)['code_version'] != first['code_version']


def test_cli_required_unavailable_stage_returns_nonzero_and_retains_failure(tmp_path):
    config, source, manifest = registered_fixture_config(tmp_path)
    path = tmp_path/'research.json'
    # Validate exists since R10; inject the same necessary-stage failure explicitly.
    program = "import sys; sys.path.insert(0, sys.argv[1]); import industry_core.run_validator as v; from industry_core.pipeline import unavailable_stage; v.validate_stage=unavailable_stage('validate'); from industry_core.cli import run_cli; raise SystemExit(run_cli(sys.argv[2:]))"
    result = subprocess.run([
        sys.executable, '-c', program, str(ROOT), 'build', '--config', str(path),
        '--run-id', 'fixture_unimplemented', '--profile', 'verification',
    ], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 1
    assert json.loads(result.stdout)['error_code'] == 'stage_not_implemented'
    stage = tmp_path/'runs/.staging/fixture_unimplemented'
    assert json.loads((stage/'run.json').read_text())['run_status'] == 'failed'
    assert not (tmp_path/'runs/fixture_unimplemented').exists()


def test_dashboard_default_does_not_load_unverified_data(tmp_path):
    from streamlit.testing.v1 import AppTest
    from unittest.mock import patch
    with patch('socket.socket.connect', side_effect=OSError('synthetic offline fixture')):
        app = AppTest.from_file(str(ROOT/'app/industry_dashboard.py'), default_timeout=30).run()
        app.text_input(key='research_data_root').set_value(str(tmp_path)).run()
    assert not app.exception
    assert not app.checkbox(key='legacy_unverified').value
    assert any('尚无已完成' in item.value for item in app.info)
    assert not any('demo_run_001' in item.value for item in app.info)


def test_dashboard_loads_selected_snapshot_and_rejects_tampering(tmp_path, context):
    from streamlit.testing.v1 import AppTest
    make_snapshot(tmp_path, context)
    app = AppTest.from_file(str(ROOT/'app/industry_dashboard.py'), default_timeout=30).run()
    app.text_input(key='research_data_root').set_value(str(tmp_path)).run()
    assert not app.exception
    assert app.selectbox(key='selected_run_id').value == context.run_id
    assert any('修复验证快照' in item.value for item in app.warning)
    path = tmp_path/'runs'/context.run_id/'processed/fixture.json'
    path.write_text('{}')
    app.run()
    assert any('完整性检查' in item.value for item in app.error)
