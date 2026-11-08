"""Non-issuer and policy paths; every source and policy name is synthetic_fixture."""
from dataclasses import replace
import json

import pytest

from industry_core.errors import IndustryError
from industry_core.pipeline import build
from industry_core.run_context import load_research_config, file_hash, read_json
from industry_core.run_view import RunView
from test_r6_retrieval import _project


def public_project(tmp_path, text):
    path = _project(tmp_path)
    config = load_research_config(path)
    dictionary_path = tmp_path / config['dictionary']
    dictionary = read_json(dictionary_path)
    dictionary['entities'].append({'entity_id': 'POL_SYNTHETIC', 'name': '合成政策', 'entity_type': 'policy', 'aliases': ['合成政策'], 'codes': {}})
    dictionary_path.write_text(json.dumps(dictionary, ensure_ascii=False), encoding='utf-8')
    original = tmp_path / 'sources/synthetic_policy.html'
    original.write_text('<p>' + text + '</p>', encoding='utf-8')
    manifest_path = tmp_path / config['manifest']
    manifest = read_json(manifest_path)
    manifest['documents'].append({**manifest['documents'][0], 'document_id': 'synthetic_policy', 'source_document_key': 'synthetic_policy',
                                   'local_path': 'sources/synthetic_policy.html', 'company_ids': [], 'source_type': 'government_policy',
                                   'title': 'synthetic_fixture policy', 'sha256': file_hash(original)})
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding='utf-8')
    return config


def test_public_policy_has_explicit_subject_and_does_not_invent_company_impact(tmp_path):
    config = public_project(tmp_path, 'synthetic_fixture：2024年3月1日，合成政策管理办法发布，合成政策适用于宁德时代。')
    build(config, run_id='public_policy_fixture', stage='report')
    view = RunView(tmp_path, 'public_policy_fixture', include_staging=True)
    relations = view.payload('processed/relations.json')
    affects = [r for r in relations if r['relation_type'] == 'AFFECTS']
    assert affects and all(r['subject_id'] == 'POL_SYNTHETIC' and r['object_id'] == 'CATL' for r in affects)
    assert all(r['review_status'] == 'candidate' for r in affects)
    events = view.payload('processed/events.json')
    assert any('POL_SYNTHETIC' in e['subject_ids'] and e['event_type'] == 'policy_release' for e in events)
    from industry_core.dashboard_service import DashboardData
    data = DashboardData(view, companies=('CATL',), periods=view.context.report_periods, cutoff=view.context.research_cutoff)
    rows, _ = data.events(subjects=('POL_SYNTHETIC',))
    assert rows and all(e['event_type'] == 'policy_release' for e in rows)


def test_industry_policy_without_company_does_not_assume_all_companies(tmp_path):
    config = public_project(tmp_path, 'synthetic_fixture：2024年3月1日，合成政策管理办法发布。')
    build(config, run_id='industry_policy_fixture', stage='report')
    view = RunView(tmp_path, 'industry_policy_fixture', include_staging=True)
    assert not [r for r in view.payload('processed/relations.json') if r['relation_type'] == 'AFFECTS']
    event = next(e for e in view.payload('processed/events.json') if e['event_type'] == 'policy_release')
    assert event['subject_ids'] == ['POL_SYNTHETIC'] and not event['affected_ids']


def test_negated_policy_effect_is_not_a_candidate(tmp_path):
    config = public_project(tmp_path, 'synthetic_fixture：合成政策不适用于宁德时代。')
    build(config, run_id='negated_policy_fixture', stage='extract')
    view = RunView(tmp_path, 'negated_policy_fixture', include_staging=True)
    assert not [r for r in view.payload('processed/relation_candidates.json') if r['relation_type'] == 'AFFECTS']


def test_issuer_filing_still_requires_exactly_one_issuer(tmp_path):
    from knowledge.stages import _issuer
    from industry_core.schemas import SourceDocument
    config = public_project(tmp_path, 'synthetic_fixture')
    source = SourceDocument.from_dict(read_json(tmp_path / config['manifest'])['documents'][0])
    with pytest.raises(IndustryError):
        _issuer(replace(source, company_ids=()))
