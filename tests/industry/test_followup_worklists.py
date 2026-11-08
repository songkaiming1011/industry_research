"""Synthetic fixture worklists never impersonate human reviews."""
import pytest
from industry_core.pipeline import build
from industry_core.run_context import load_research_config, read_json, file_hash
from industry_core.errors import InputError
from tests.industry.test_r6_retrieval import _project
from scripts.prepare_industry_reviews import prepare


def test_prepare_empty_records_and_exact_hashes(tmp_path):
    config = load_research_config(_project(tmp_path))
    build(config, run_id='worklist_fixture', stage='report')
    result = prepare(config, 'worklist_fixture', 'evaluation/worklist_fixture')
    assert result['records_created'] == 0
    manifest = read_json(tmp_path / 'evaluation/worklist_fixture/validation_manifest.json')
    for role, row in manifest['inputs'].items():
        assert file_hash(tmp_path / row['path']) == row['sha256']
        assert read_json(tmp_path / row['path'])['records'] == []
    work = read_json(tmp_path / 'evaluation/worklist_fixture/worklist.json')
    assert work['report_id'] and work['answers'] and work['sentences']
    with pytest.raises(InputError): prepare(config, 'worklist_fixture', 'evaluation/worklist_fixture')
    from scripts.prepare_industry_reviews import seal
    entry = next(iter(manifest['inputs'].values()))
    path = tmp_path / entry['path']
    path.write_text(path.read_text(encoding='utf-8') + '\n', encoding='utf-8')
    seal(config, 'evaluation/worklist_fixture/validation_manifest.json', 'evaluation/worklist_fixture/sealed.json')
    sealed = read_json(tmp_path / 'evaluation/worklist_fixture/sealed.json')
    assert next(iter(sealed['inputs'].values()))['sha256'] == file_hash(path)
    assert next(iter(manifest['inputs'].values()))['sha256'] != file_hash(path)
