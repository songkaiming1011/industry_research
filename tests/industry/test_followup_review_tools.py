"""Review tool selection/integrity tests, without any actual human decisions."""
from pathlib import Path
import importlib.util
import json

import pytest

from industry_core.pipeline import build
from industry_core.run_context import read_json, load_research_config
from test_r6_retrieval import _project

ROOT = Path(__file__).resolve().parents[2]


def tool():
    spec = importlib.util.spec_from_file_location('synthetic_fixture_relation_tool', ROOT / 'scripts/review_industry_relations.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_relation_status_filter_is_not_ignored(tmp_path, capsys):
    config_path = _project(tmp_path)
    build(load_research_config(config_path), run_id='review_filter_fixture', stage='report')
    app = tool()
    assert app.main(['list', '--config', str(config_path), '--run-id', 'review_filter_fixture', '--status', 'human_approved']) == 0
    assert not capsys.readouterr().out.strip()
    assert app.main(['list', '--config', str(config_path), '--run-id', 'review_filter_fixture', '--status', 'candidate']) == 0
    assert 'PRODUCES' in capsys.readouterr().out


def test_relation_show_refuses_altered_snapshot(tmp_path, capsys):
    path = _project(tmp_path)
    build(load_research_config(path), run_id='review_tamper_fixture', stage='extract')
    location = tmp_path / 'runs/.staging/review_tamper_fixture/processed/relation_candidates.json'
    location.write_text(location.read_text(encoding='utf-8') + ' ', encoding='utf-8')
    result = tool().main(['list', '--config', str(path), '--run-id', 'review_tamper_fixture'])
    assert result != 0
