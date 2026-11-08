"""R3 entity, relation, event and review contracts (T05/T06).

Sentences here are self-authored synthetic_fixture text unless a test states it
reads the real dictionary file. They are never counted as research material.
"""
from dataclasses import replace
import hashlib
import json
from pathlib import Path

import pytest

from industry_core.errors import GateError, InputError
from industry_core.schemas import Event, Relation, ReviewRecord, SourceDocument
from knowledge.entity_dictionary import CanonicalDictionary
from knowledge.entity_linker import CanonicalEntityLinker, find_mentions
from knowledge.event_extractor import extract_events
from knowledge.relation_extractor import (extract_risk_candidates, extract_sentence_candidates, extract_share_signals,
                                          infer_share_competition, merge_candidates, validate_llm_candidate)
from knowledge.relation_patterns import compile_rules
from knowledge.review_store import append_review, apply_reviews, load_review_records, review_input_hash

ROOT = Path(__file__).resolve().parents[2]
COMPANIES = ('CATL', 'BYD', 'CALB', 'EVE', 'GOTION')
DIGEST = hashlib.sha256(b'synthetic_fixture').hexdigest()


@pytest.fixture(scope='module')
def dictionary():
    return CanonicalDictionary.load(ROOT / 'data/industry/dictionaries/battery_entities_v1.json', research_company_ids=COMPANIES)


@pytest.fixture(scope='module')
def rules():
    return compile_rules()


def fixture_source(company='CATL', document_id='fixture_doc', published='2024-03-16', source_type='annual_report', name='fixture exchange'):
    return SourceDocument(
        document_id=document_id, document_version='v1', parent_document_id=None, source_document_key=document_id,
        title='synthetic_fixture', source_type=source_type, source_name=name, source_url='https://example.invalid/' + document_id,
        original_url='', published_at=published, date_precision='day', collected_at='2024-07-01T12:00:00+08:00',
        company_ids=(company,), industry_id='battery', local_path='sources/fixture.pdf', media_type='application/pdf',
        sha256=DIGEST, source_status='validated', authenticity_status='verified', license_note='synthetic_fixture',
        content_period_start='2023-01-01', content_period_end='2023-12-31', provenance_kind='synthetic_fixture',
    )


def sentence(text, sentence_id='s1', document_id='fixture_doc', chunk_id='c1'):
    return {'sentence_id': sentence_id, 'chunk_id': chunk_id, 'document_id': document_id, 'document_version': 'v1', 'text': text}


def extract(text, dictionary, rules, *, issuer='CATL', is_table=False):
    source = fixture_source(issuer)
    return extract_sentence_candidates(sentence(text), dictionary, rules, issuer_id=issuer, source=source, chunk={'chunk_id': 'c1', 'is_table': is_table})


# ---- T05 entities ----------------------------------------------------------

@pytest.mark.parametrize('text', ['宁德时代2023年报告', 'CATL annual', '證券代碼：300750'])
def test_company_aliases_and_code_share_one_id(dictionary, text):
    linker = CanonicalEntityLinker(dictionary)
    if '300750' in text:
        result = linker.link([{'text': text}], 'battery')[0]
    else:
        result = {'entity_id': find_mentions(text, dictionary)[0][0]['entity_id']}
    assert result['entity_id'] == 'CATL'


def test_traditional_chinese_alias_maps_to_standard_id(dictionary):
    mentions, _ = find_mentions('中創新航與奇瑞、吉利、長安等客戶深入合作', dictionary)
    ids = [m['entity_id'] for m in mentions]
    assert ids[0] == 'CALB'
    # Ambiguous 吉利/长安 are resolved only because unambiguous 奇瑞 is in the list.
    assert {'ORG_CHERY', 'ORG_GEELY', 'ORG_CHANGAN'} <= set(ids)


def test_list_of_only_ambiguous_aliases_stays_unresolved(dictionary):
    mentions, unresolved = find_mentions('吉利、長安', dictionary)
    assert not mentions and {u['candidate_entity_id'] for u in unresolved} == {'ORG_GEELY', 'ORG_CHANGAN'}


def test_original_offsets_survive_normalization(dictionary):
    text = '本集團與奇\n瑞合作'
    mentions, _ = find_mentions(text, dictionary)
    chery = next(m for m in mentions if m['entity_id'] == 'ORG_CHERY')
    assert text[chery['char_start']:chery['char_end']] == '奇\n瑞'


def test_long_sentence_is_never_confirmed_as_entity(dictionary):
    linker = CanonicalEntityLinker(dictionary)
    result = linker.link([{'text': '宁德时代是一家专注于锂离子电池研发、生产和销售的高新技术企业'}], 'battery')[0]
    assert result['entity_id'] is None and result['status'] == 'candidate'


@pytest.mark.parametrize('text', ['宁德', '比亚迪汽车工业', '未知电池公司'])
def test_fuzzy_or_unknown_names_are_not_matched(dictionary, text):
    assert CanonicalEntityLinker(dictionary).link([{'text': text}], 'battery')[0]['entity_id'] is None


@pytest.mark.parametrize('text,blocked', [
    ('北京市东城区东长安街1号', 'ORG_CHANGAN'),
    ('子公司时代长安动力电池有限公司', 'ORG_CHANGAN'),
    ('一汽大众和上汽大众均为合资企业', 'ORG_VW_GROUP'),
    ('推进基础设施现代化', 'ORG_HYUNDAI'),
    ('缓解大众补能焦虑', 'ORG_VW_GROUP'),
])
def test_stop_spans_and_isolated_ambiguous_words_do_not_link(dictionary, text, blocked):
    mentions, _ = find_mentions(text, dictionary)
    assert blocked not in {m['entity_id'] for m in mentions}


def test_ambiguous_alias_without_context_is_left_unresolved(dictionary):
    mentions, unresolved = find_mentions('理想状态下效率较高', dictionary)
    assert 'ORG_LI_AUTO' not in {m['entity_id'] for m in mentions}
    mentions, unresolved = find_mentions('公司获得大众海外市场定点', dictionary)
    assert 'ORG_VW_GROUP' in {m['entity_id'] for m in mentions}


def test_latin_alias_requires_token_boundary(dictionary):
    assert 'EVE' not in {m['entity_id'] for m in find_mentions('EVERY customer', dictionary)[0]}
    assert 'EVE' in {m['entity_id'] for m in find_mentions('EVE Energy annual', dictionary)[0]}


def test_issuer_self_reference_is_not_taken_from_subsidiary_words(dictionary):
    mentions, _ = find_mentions('子公司与上市公司', dictionary, issuer_id='CATL')
    assert all(m['method'] != 'issuer_self_reference' for m in mentions)


def test_alias_conflict_fails_loading():
    data = json.loads((ROOT / 'data/industry/dictionaries/battery_entities_v1.json').read_text(encoding='utf-8'))
    data['entities'][1]['aliases'].append('宁德时代')
    with pytest.raises(InputError):
        CanonicalDictionary(data, research_company_ids=COMPANIES)


def test_missing_research_company_fails_loading():
    data = json.loads((ROOT / 'data/industry/dictionaries/battery_entities_v1.json').read_text(encoding='utf-8'))
    data['entities'] = [e for e in data['entities'] if e['entity_id'] != 'GOTION']
    with pytest.raises(GateError):
        CanonicalDictionary(data, research_company_ids=COMPANIES)


# ---- T06 relation extraction ----------------------------------------------

def test_customer_list_yields_serves_with_issuer_direction(dictionary, rules):
    candidates, _ = extract('公司与奇瑞、吉利等客户深入合作。', dictionary, rules, issuer='CALB')
    pairs = {(c['relation_type'], c['subject_id'], c['object_id']) for c in candidates}
    assert ('SERVES', 'CALB', 'ORG_CHERY') in pairs and ('SERVES', 'CALB', 'ORG_GEELY') in pairs
    assert all(c['subject_id'] == 'CALB' for c in candidates)
    assert not any(c['relation_type'] == 'COOPERATES_WITH' for c in candidates)


def test_counterparty_investor_direction_is_reversed(dictionary, rules):
    candidates, _ = extract('公司向战略投资者大众中国定向增发股份。', dictionary, rules, issuer='GOTION')
    relation = next(c for c in candidates if c['relation_type'] == 'INVESTS_IN')
    assert (relation['subject_id'], relation['object_id']) == ('ORG_VW_CHINA', 'GOTION')


@pytest.mark.parametrize('text', ['公司尚未与奇瑞、吉利等客户开展合作。', '公司未与奇瑞签订供货协议。'])
def test_negated_statement_is_isolated(dictionary, rules, text):
    candidates, isolated = extract(text, dictionary, rules)
    assert not candidates
    assert isolated and all(i['isolation_reason'] == 'negated_statement' for i in isolated)


def test_planned_statement_keeps_planned_modality(dictionary, rules):
    candidates, _ = extract('公司计划推出钠离子电池。', dictionary, rules)
    assert candidates and {c['modality'] for c in candidates} == {'planned'}


def test_co_occurrence_alone_does_not_make_a_relation(dictionary, rules):
    candidates, _ = extract('宁德时代和比亚迪均披露了年度报告。', dictionary, rules)
    assert not candidates


def test_table_rows_and_cross_references_are_not_relation_statements(dictionary, rules):
    assert extract('公司与奇瑞、吉利等客户深入合作。', dictionary, rules, is_table=True) == ([], [])
    assert extract('具体内容详见公司于2023年5月11日披露的《关于收到大众汽车集团采购定点函的公告》。', dictionary, rules) == ([], [])


def test_technology_layout_is_not_production(dictionary, rules):
    candidates, _ = extract('公司推出大圆柱电池，还积极布局了固态电池、钠离子电池等前沿技术。', dictionary, rules, issuer='EVE')
    produced = {c['object_id'] for c in candidates if c['relation_type'] == 'PRODUCES'}
    assert 'PRD_LARGE_CYLINDRICAL' in produced
    assert not produced & {'PRD_SOLID', 'PRD_SODIUM'}


def test_issuer_only_subject_is_contextual_not_direct(dictionary, rules):
    source = fixture_source('CALB')
    candidates, _ = extract('公司与奇瑞等客户深入合作。', dictionary, rules, issuer='CALB')
    relations, _ = merge_candidates(candidates, {('fixture_doc', 'v1'): source}, run_id='fixture_r3')
    assert {r.inference_kind for r in relations} == {'contextual'}


def test_multi_evidence_merge_keeps_every_source(dictionary, rules):
    first, second = fixture_source('CALB', 'doc_a'), fixture_source('CALB', 'doc_b', '2024-08-29')
    rows = []
    for source, sid in ((first, 'sa'), (second, 'sb')):
        found, _ = extract_sentence_candidates(sentence('公司与奇瑞等客户深入合作。', sid, source.document_id), dictionary, rules, issuer_id='CALB', source=source, chunk={'chunk_id': 'c1', 'is_table': False})
        rows.extend(found)
    relations, evidence = merge_candidates(rows, {('doc_a', 'v1'): first, ('doc_b', 'v1'): second}, run_id='fixture_r3')
    assert len(relations) == 1
    relation = relations[0]
    assert len(relation.evidence_ids) == 2
    assert set(relation.evidence_document_versions) == {'doc_a', 'doc_b'}
    # Two filings by the same issuer are not independent cross-source support.
    assert relation.confidence_components['cross_source_support'] == 0.0
    assert relation.available_at.startswith('2024-03-16')


def test_extraction_is_deterministic(dictionary, rules):
    source = fixture_source('CALB')
    rows = extract('公司与奇瑞、吉利等客户深入合作。', dictionary, rules, issuer='CALB')[0]
    first = [r.to_dict() for r in merge_candidates(rows, {('fixture_doc', 'v1'): source}, run_id='fixture_r3')[0]]
    rows = extract('公司与奇瑞、吉利等客户深入合作。', dictionary, rules, issuer='CALB')[0]
    assert first == [r.to_dict() for r in merge_candidates(rows, {('fixture_doc', 'v1'): source}, run_id='fixture_r3')[0]]


def test_risk_requires_issuer_risk_section(dictionary):
    source = fixture_source('CATL')
    inside = [{'chunk_id': 'c1', 'text': '（四）可能面对的风险\n1、宏观经济与市场波动风险\n2、市场竞争加剧风险'}]
    outside = [{'chunk_id': 'c2', 'text': '十二、与金融工具相关的风险\n（1）信用风险\n市场竞争加剧风险'}]
    found = {c['object_id'] for c in extract_risk_candidates(inside, dictionary, issuer_id='CATL', source=source)}
    assert found == {'RSK_MACRO', 'RSK_COMPETITION'}
    assert extract_risk_candidates(outside, dictionary, issuer_id='CATL', source=source) == []


def test_market_ranking_competition_is_marked_inferred(dictionary):
    signals = []
    for company, text in (('CATL', '公司动力电池使用量排名全球第一。'), ('EVE', '公司动力电池装机量位列全球第八名。')):
        source = fixture_source(company, 'doc_' + company)
        signals += extract_share_signals(sentence(text, 's_' + company, source.document_id), dictionary, issuer_id=company, source=source, chunk={'chunk_id': 'c1'})
    sources = {('doc_CATL', 'v1'): fixture_source('CATL', 'doc_CATL'), ('doc_EVE', 'v1'): fixture_source('EVE', 'doc_EVE')}
    relations = infer_share_competition(signals, dictionary, sources, run_id='fixture_r3')
    assert len(relations) == 1
    relation = relations[0]
    assert relation.inference_kind == 'inferred' and relation.input_relation_ids
    with pytest.raises(InputError):
        replace(relation, review_status='auto_accepted')


def test_market_wide_statement_is_not_a_company_ranking(dictionary):
    source = fixture_source('EVE')
    text = '全球动力电池装机量TOP10中有6家中国企业，市场占有率已达63.5%。'
    assert extract_share_signals(sentence(text), dictionary, issuer_id='EVE', source=source, chunk={'chunk_id': 'c1'}) == []


# ---- LLM candidate isolation ----------------------------------------------

def llm_case(dictionary, **override):
    text = '宁德时代与奇瑞签署供货协议。'
    sentences = {'s1': {**sentence(text), 'document_version': 'v1'}}
    raw = {'subject_id': 'CATL', 'relation_type': 'SERVES', 'object_id': 'ORG_CHERY', 'evidence_sentence_id': 's1', 'evidence_text': text, 'confidence': 0.8}
    raw.update(override)
    return validate_llm_candidate(raw, dictionary, sentences)


def test_valid_llm_candidate_is_accepted_as_candidate_only(dictionary):
    record, problem = llm_case(dictionary)
    assert problem is None and record['rule_id'] == 'llm_candidate'


@pytest.mark.parametrize('override,reason', [
    ({'relation_type': 'supplier'}, 'illegal_relation_type'),
    ({'object_id': 'ORG_UNKNOWN'}, 'unknown_entity'),
    ({'evidence_sentence_id': 'forged'}, 'unknown_evidence_id'),
    ({'evidence_text': '宁德时代与奇瑞签署长期独家协议。'}, 'evidence_text_mismatch'),
    ({'object_id': 'ORG_GEELY'}, 'entity_not_in_evidence'),
    ({'relation_type': 'PRODUCES'}, 'entity_type_constraint'),
    ({'confidence': 1.7}, 'invalid_confidence'),
    ({'extra': 'x'}, 'schema_unknown_fields'),
])
def test_invalid_llm_output_is_isolated(dictionary, override, reason):
    record, problem = llm_case(dictionary, **override)
    assert record is None and problem == reason


def test_llm_output_missing_fields_is_isolated(dictionary):
    assert validate_llm_candidate({'subject_id': 'CATL'}, dictionary, {})[1] == 'schema_missing_fields'
    assert validate_llm_candidate('not json object', dictionary, {})[1] == 'not_an_object'


# ---- Relation and event contracts -----------------------------------------

def base_relation(**override):
    values = dict(relation_id='rel_fixture', subject_id='CATL', relation_type='SERVES', object_id='ORG_CHERY',
                  valid_from=None, valid_to=None, available_at='2024-03-16', evidence_ids=('e1',),
                  evidence_document_versions={'fixture_doc': 'v1'}, confidence=0.8, confidence_components={'x': 0.8},
                  extractor_version='fixture', review_status='candidate', review_record_ids=(), inference_kind='direct')
    values.update(override)
    return Relation(**values)


@pytest.mark.parametrize('override', [
    {'relation_type': 'supplier'}, {'modality': 'negated'}, {'subject_id': 'ORG_CHERY'},
    {'inference_kind': 'inferred'}, {'review_status': 'auto_accepted', 'modality': 'planned'},
    {'review_status': 'human_approved'}, {'review_status': 'auto_accepted', 'evidence_ids': ()},
])
def test_relation_contract_rejects_illegal_states(override):
    with pytest.raises(InputError):
        base_relation(**override)


def test_event_contract():
    common = dict(event_id='ev1', event_type='customer_cooperation', event_time='2023-06-15', time_precision='day',
                  available_at='2024-04-19T23:59:59+08:00', subject_ids=('EVE',), affected_ids=(), polarity='uncertain',
                  evidence_ids=('e1',), status='occurred')
    Event(**common)
    with pytest.raises(InputError):
        Event(**{**common, 'event_type': 'rumour'})
    with pytest.raises(InputError):
        Event(**{**common, 'evidence_ids': ()})
    with pytest.raises(InputError):
        Event(**{**common, 'event_time': '2025-01-01'})  # occurred after its own disclosure


def test_events_require_one_dated_clause_and_keep_plans(dictionary):
    source = fixture_source('EVE', published='2024-04-19')
    rows = [
        sentence('2023年6月15日，公司与奇瑞签订供货协议。', 's1'),
        sentence('2023年7月27日，公司拟在泰国投资建设生产基地。', 's2'),
        sentence('截至2023年12月31日止，公司总股本增加。', 's3'),
        sentence('公司与奇瑞签订供货协议。', 's4'),
    ]
    events, evidence = extract_events(rows, dictionary, issuer_by_document={'fixture_doc': 'EVE'}, sources_by_version={('fixture_doc', 'v1'): source}, chunks_by_id={'c1': {'chunk_id': 'c1', 'is_table': False}}, run_id='fixture_r3')
    by_date = {e.event_time[:10]: e for e in events}
    assert set(by_date) == {'2023-06-15', '2023-07-27'}
    assert by_date['2023-06-15'].status == 'occurred' and by_date['2023-07-27'].status == 'planned'
    assert all(e.polarity == 'uncertain' for e in events)
    assert {row['sentence_id'] for row in evidence} == {'s1', 's2'}


# ---- Review records --------------------------------------------------------

def test_model_review_cannot_be_recorded_as_human_approval():
    with pytest.raises(InputError):
        ReviewRecord('r1', 'rel_fixture', DIGEST, 'human_approved', 'model_review', 'model', '', '2024-06-30T12:00:00+08:00')


def review_file(tmp_path, records=()):
    path = tmp_path / 'reviews.json'
    path.write_text(json.dumps({'schema_version': '2.0.0', 'review_records': list(records)}), encoding='utf-8')
    return path


def test_review_applies_only_to_the_exact_reviewed_content(tmp_path):
    relation = base_relation()
    evidence = [{'evidence_id': 'e1', 'document_id': 'fixture_doc', 'document_version': 'v1', 'text': 'synthetic fixture'}]
    path = review_file(tmp_path)
    record = append_review(path, relation=relation, evidence_rows=evidence, label='human_approved', reviewer_type='human', reviewer_id='fixture_reviewer', comment='fixture')
    records = load_review_records(path)
    approved, log, unknown = apply_reviews([relation], {relation.relation_id: evidence}, records)
    assert approved[0].review_status == 'human_approved' and approved[0].review_record_ids == (record.review_record_id,)
    changed = [{**evidence[0], 'text': 'synthetic fixture, edited after review'}]
    reverted, log, _ = apply_reviews([relation], {relation.relation_id: changed}, records)
    assert reverted[0].review_status == 'candidate'
    assert log[0]['stale_review_ids'] == [record.review_record_id]


def test_model_review_never_changes_status(tmp_path):
    relation = base_relation()
    evidence = [{'evidence_id': 'e1', 'document_id': 'fixture_doc', 'document_version': 'v1', 'text': 'synthetic fixture'}]
    path = review_file(tmp_path)
    append_review(path, relation=relation, evidence_rows=evidence, label='model_supports', reviewer_type='model_review', reviewer_id='fixture_model', comment='fixture')
    result, log, _ = apply_reviews([relation], {relation.relation_id: evidence}, load_review_records(path))
    assert result[0].review_status == 'candidate' and log[0]['model_review_ids']


def test_forged_review_label_and_unknown_object_are_rejected(tmp_path):
    forged = {'review_record_id': 'r1', 'object_id': 'rel_fixture', 'input_hash': DIGEST, 'label': 'approved_by_script', 'reviewer_type': 'human', 'reviewer_id': 'x', 'comment': '', 'reviewed_at': '2024-06-30T12:00:00+08:00'}
    with pytest.raises(InputError):
        load_review_records(review_file(tmp_path, [forged]))
    relation = base_relation()
    stray = {**forged, 'label': 'human_approved', 'object_id': 'rel_not_extracted'}
    _, _, unknown = apply_reviews([relation], {relation.relation_id: []}, load_review_records(review_file(tmp_path, [stray])))
    assert unknown == ['rel_not_extracted']


def test_review_hash_covers_relation_and_evidence():
    relation = base_relation()
    evidence = [{'evidence_id': 'e1', 'document_id': 'fixture_doc', 'document_version': 'v1', 'text': 'a'}]
    base = review_input_hash(relation, evidence)
    assert review_input_hash(replace(relation, object_id='ORG_GEELY'), evidence) != base
    assert review_input_hash(relation, [{**evidence[0], 'text': 'b'}]) != base


def test_review_tool_has_no_bulk_approval_option():
    source = (ROOT / 'scripts/review_industry_relations.py').read_text(encoding='utf-8')
    import subprocess, sys
    result = subprocess.run([sys.executable, str(ROOT / 'scripts/review_industry_relations.py'), 'decide', '--config', 'x', '--run-id', 'x', '--all'], capture_output=True, text=True)
    assert result.returncode == 2 and 'unrecognized arguments' in result.stderr
