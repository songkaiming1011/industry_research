"""R6 retrieval contracts (T13-T15). Chunks here are synthetic_fixture text, not company disclosures."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from industry_core.errors import GateError, InputError
from industry_core.schemas import RunContext, SearchRequest
from knowledge.entity_dictionary import CanonicalDictionary
from retrieval.embedding_provider import LexicalFallbackProvider, SentenceTransformerProvider, provider_from_config, verify_model_directory
from retrieval.legacy_filters import company_set, match_filters
from retrieval.search_engine import SearchEngine, evaluate, tokenize
from retrieval.stages import chunk_entity_map

ROOT = Path(__file__).resolve().parents[2]
COMPANIES = ('CATL', 'BYD', 'CALB', 'EVE', 'GOTION')
DICTIONARY = CanonicalDictionary.load(ROOT / 'data/industry/dictionaries/battery_entities_v1.json', research_company_ids=COMPANIES)
MODEL_DIR = ROOT / 'data/industry/models/bge-small-zh-v1.5'
MODEL_ID, REVISION = 'BAAI/bge-small-zh-v1.5', '7999e1d3359715c523056ef9478215996d62a620'
DIGEST = '0' * 64


def context(cutoff='2024-12-31', weights=None):
    return RunContext(run_id='r6_fixture', schema_version='2.0.0', industry_id='battery', company_ids=COMPANIES, research_cutoff=cutoff,
                      timezone='Asia/Shanghai', report_periods=('2023',), comparison_scope='consolidated_group', build_mode='offline',
                      document_manifest_hash=DIGEST, financial_data_hash=DIGEST, dictionary_hash=DIGEST, reviewed_relations_hash=DIGEST,
                      code_version='sha256:' + DIGEST, parser_version='fixture', chunker_version='fixture', embedding_model_id='lexical_fallback',
                      embedding_revision='fixture', embedding_files_hash=DIGEST,
                      retrieval_config=weights or {'bm25': 0.35, 'semantic': 0.35, 'entity_match': 0.15, 'source_quality': 0.10, 'time_relevance': 0.05},
                      prompt_version='fixture', report_template_version='fixture', configured_model=None,
                      created_at='2025-01-01T00:00:00+08:00', run_status='building', acceptance_profile='verification', acceptance_config_hash=DIGEST)


def source(document_id, company, published, source_type='annual_report'):
    return {'document_id': document_id, 'document_version': 'v1', 'title': 'synthetic_fixture ' + document_id, 'source_url': 'https://example.invalid/' + document_id,
            'original_url': '', 'published_at': published, 'date_precision': 'day', 'provenance_kind': 'synthetic_fixture',
            'source_type': source_type, 'company_ids': [company]}


def chunk(chunk_id, document_id, company, text, available, quality=1.0):
    return {'chunk_id': chunk_id, 'document_id': document_id, 'document_version': 'v1', 'text': text, 'company_ids': [company],
            'available_at': available + 'T23:59:59.999999+08:00', 'locator_type': 'pdf', 'page_start': 3, 'page_end': 3,
            'paragraph_ids': ['p_' + chunk_id], 'source_quality': quality}


SOURCES = [source('catl_2023', 'CATL', '2024-03-16'), source('byd_2023', 'BYD', '2024-03-27'), source('catl_2024', 'CATL', '2025-03-15'),
           source('eve_h1', 'EVE', '2024-08-29', 'interim_disclosure')]
CHUNKS = [
    chunk('c_catl_product', 'catl_2023', 'CATL', '宁德时代主要产品为动力电池系统、储能系统和电池材料及回收。', '2024-03-16'),
    chunk('c_catl_revenue', 'catl_2023', 'CATL', '本公司报告期内营业收入同比增长，动力电池系统销量提升。', '2024-03-16'),
    chunk('c_byd_product', 'byd_2023', 'BYD', '比亚迪主要从事以新能源汽车为主的汽车业务及二次充电电池业务。', '2024-03-27'),
    chunk('c_catl_future', 'catl_2024', 'CATL', '宁德时代主要产品为动力电池系统和储能系统，年度营业收入下降。', '2025-03-15'),
    chunk('c_eve_storage', 'eve_h1', 'EVE', '亿纬锂能储能电池出货量同比增长，储能业务客户持续拓展。', '2024-08-29', quality=0.8),
    chunk('c_board', 'byd_2023', 'BYD', '董事会决议公告：审议通过关于召开股东大会的议案。', '2024-03-27'),
]


def engine(*, provider=None, cutoff='2024-12-31', weights=None, chunks=CHUNKS):
    provider = provider or LexicalFallbackProvider()
    vectors = provider.fit_encode([c['text'] for c in chunks])
    return SearchEngine(context=context(cutoff, weights), chunks=chunks, sources=SOURCES, dictionary=DICTIONARY, provider=provider,
                        chunk_vectors=vectors, chunk_entities=chunk_entity_map(chunks, DICTIONARY))


def ids(result):
    return [e.chunk_id for e in result['text_evidence']]


# ---------- T13 alias / filters ----------

def test_alias_and_chinese_name_target_the_same_company():
    search = engine()
    for query in ('宁德时代的主要产品', 'CATL的主要产品', '300750 主要产品'):
        result = search.search(SearchRequest(query=query))
        assert result['log']['understanding']['research_companies'] == ['CATL'], query
        assert ids(result)[0] == 'c_catl_product', query
        assert all('CATL' in e.text_or_value or e.chunk_id.startswith('c_catl') for e in result['text_evidence'])


def test_company_name_filters_but_topic_drives_relevance():
    cover = chunk('c_cover', 'catl_2023', 'CATL', '股票简称 宁德时代 股票代码 300750 公司的中文名称 宁德时代新能源科技股份有限公司 宁德时代', '2024-03-16')
    search = engine(chunks=[cover, *CHUNKS])
    result = search.search(SearchRequest(query='宁德时代的主要产品'))
    assert result['log']['understanding']['topic_text'] == '的主要产品'
    assert ids(result)[0] == 'c_catl_product'
    assert 'c_byd_product' not in ids(result)


def test_period_after_cutoff_is_reported_not_answered():
    result = engine(cutoff='2024-12-31').search(SearchRequest(query='宁德时代2026年第一季度营业收入'))
    assert result['evidence_status'] == 'requested_period_after_cutoff'
    assert engine(cutoff='2024-12-31').search(SearchRequest(query='宁德时代2023年营业收入'))['evidence_status'] != 'requested_period_after_cutoff'


def test_alias_expansion_lists_canonical_aliases():
    understanding = engine().understand('CATL的主要产品')
    assert understanding['entities'] == {'CATL': 'exact_alias'}
    assert '宁德时代' in understanding['alias_expansion']


def test_late_disclosure_is_not_recalled_before_cutoff():
    result = engine(cutoff='2024-12-31').search(SearchRequest(query='宁德时代主要产品 营业收入'))
    assert 'c_catl_future' not in ids(result)
    later = engine(cutoff='2025-06-30').search(SearchRequest(query='宁德时代主要产品 营业收入'))
    assert 'c_catl_future' in ids(later)


def test_query_cutoff_can_tighten_but_not_extend():
    search = engine(cutoff='2024-12-31')
    tightened = search.search(SearchRequest(query='储能电池出货量', cutoff='2024-06-30'))
    assert 'c_eve_storage' not in ids(tightened)
    with pytest.raises(InputError):
        search.search(SearchRequest(query='储能电池出货量', cutoff='2025-06-30'))


def test_date_company_and_source_filters_apply_together():
    search = engine(cutoff='2024-12-31')
    result = search.search(SearchRequest(query='主要产品 储能 营业收入', company_ids=('CATL', 'EVE'), source_types=('interim_disclosure',)))
    assert ids(result) == ['c_eve_storage']
    log = result['log']['filters']
    assert log['company_ids'] == ['CATL', 'EVE'] and log['source_types'] == ['interim_disclosure'] and log['cutoff'].startswith('2024-12-31')


def test_company_filter_is_id_set_not_substring():
    assert company_set('["CATL_HK"]') == {'CATL_HK'}
    assert not match_filters({'company_ids': '["CATL_HK"]', 'publish_date': '2024-01-01'}, {'company_ids': ['CATL']})
    assert match_filters({'company_ids': "['CATL', 'BYD']", 'publish_date': '2024-01-01'}, {'company_ids': ['BYD']})


def test_legacy_filter_uses_publication_date_and_rejects_unknown():
    assert not match_filters({'publish_date': '2025-03-15', 'as_of_date': '2024-12-31'}, {'as_of_date': '2024-12-31'})
    assert not match_filters({'publish_date': None, 'as_of_date': '2023-12-31'}, {'as_of_date': '2024-12-31'})


def test_request_companies_cannot_exceed_frozen_scope():
    with pytest.raises(InputError):
        engine().search(SearchRequest(query='主要产品', company_ids=('TESLA',)))


# ---------- T15 scores ----------

def test_component_scores_are_preserved_and_recomputable():
    search = engine()
    result = search.search(SearchRequest(query='宁德时代主要产品'))
    weights = result['log']['weights']
    for evidence in result['text_evidence']:
        d = evidence.score_details
        assert d['bm25_raw'] > 0 or d['semantic_cosine'] > 0
        recomputed = (weights['bm25'] * d['bm25_norm'] + weights['semantic'] * d['semantic_norm'] + weights['entity_match'] * d['entity_match']
                      + weights['source_quality'] * d['source_quality'] + weights['time_relevance'] * d['time_relevance'])
        assert recomputed == pytest.approx(d['final_score'])
    top = result['text_evidence'][0].score_details
    assert top['bm25_norm'] == 1.0 and top['entity_match'] == 1.0


def test_zero_relevance_is_not_lifted_by_source_quality():
    result = engine().search(SearchRequest(query='火星基地 量子引擎'))
    assert result['text_evidence'] == [] and result['evidence_status'] == 'no_relevant_evidence'


def test_time_score_uses_frozen_cutoff_not_today():
    a = engine(cutoff='2024-12-31').search(SearchRequest(query='宁德时代主要产品'))
    b = engine(cutoff='2024-12-31').search(SearchRequest(query='宁德时代主要产品'))
    assert [e.score_details for e in a['text_evidence']] == [e.score_details for e in b['text_evidence']]
    assert a['text_evidence'][0].score_details['time_relevance'] < 1.0


def test_single_candidate_and_ties_are_defined_and_stable():
    single = engine(chunks=CHUNKS[:1]).search(SearchRequest(query='宁德时代主要产品'))
    assert single['text_evidence'][0].score_details['bm25_norm'] == 1.0
    twins = [dict(CHUNKS[0], chunk_id='c_b'), dict(CHUNKS[0], chunk_id='c_a')]
    result = engine(chunks=twins).search(SearchRequest(query='宁德时代主要产品'))
    assert ids(result) == ['c_a', 'c_b']


def test_weights_must_sum_to_one():
    with pytest.raises(InputError):
        engine(weights={'bm25': 0.9, 'semantic': 0.9})


def test_evidence_contract_carries_locator_and_unchecked_status():
    evidence = engine().search(SearchRequest(query='宁德时代主要产品'))['text_evidence'][0]
    assert evidence.source_ref.locator['physical_page_start'] == 3
    assert evidence.verification_status == 'not_checked' and evidence.evidence_kind == 'chunk'
    assert evidence.run_id == 'r6_fixture'


def test_component_ablation_for_baselines():
    search = engine()
    bm25_only = search.search(SearchRequest(query='宁德时代主要产品'), components=('bm25',))
    assert all(e.score_details['semantic_cosine'] == 0 and e.score_details['source_quality'] == 0 for e in bm25_only['text_evidence'])
    assert bm25_only['log']['components'] == ['bm25']


def test_tokenizer_folds_traditional_and_case():
    assert tokenize('寧德時代 CATL') == tokenize('宁德时代 catl')


def test_legacy_hybrid_keeps_raw_components_and_does_not_lift_zero(tmp_path):
    import pandas as pd
    from retrieval.bm25_index import BM25Index
    from retrieval.hybrid_retriever import HybridRetriever
    from retrieval.vector_index import VectorIndex
    frame = pd.DataFrame([{'chunk_id': c['chunk_id'], 'text': c['text'], 'document_id': c['document_id'], 'company_ids': json.dumps(c['company_ids']),
                           'source_type': 'annual_report', 'publish_date': c['available_at'][:10], 'source_quality': 1.0} for c in CHUNKS])
    bm25, vector = BM25Index(), VectorIndex()
    bm25.build_index(frame)
    vector.build_index(frame)
    retriever = HybridRetriever(bm25, vector, log_dir=str(tmp_path))
    results = retriever.search('宁德时代主要产品', top_k=5, as_of_date='2024-12-31')
    assert 'c_catl_future' not in [r['chunk_id'] for r in results]
    assert any(r['score_details']['bm25_raw'] > 0 for r in results) and any(r['score_details']['vector_raw'] > 0 for r in results)
    lowest_positive = [r for r in results if r['score_details']['bm25_raw'] > 0][-1]
    assert lowest_positive['score_details']['bm25_score'] > 0
    assert all(r['score'] == 0 for r in retriever.search('火星基地', top_k=5))


# ---------- T14 embedding provider ----------

def test_fallback_is_explicit_and_never_semantic():
    provider, info = provider_from_config({'embedding_model_id': 'lexical_fallback', 'model_directory': None}, profile_requires_semantic=False)
    assert provider.kind == 'lexical_fallback' and provider.is_semantic is False and info['fallback_reason']
    assert engine().search(SearchRequest(query='宁德时代'))['log']['is_semantic'] is False


def test_profile_requiring_semantic_rejects_fallback():
    with pytest.raises(GateError):
        provider_from_config({'embedding_model_id': 'lexical_fallback', 'model_directory': None}, profile_requires_semantic=True)


def test_missing_or_changed_model_files_are_rejected(tmp_path):
    with pytest.raises(GateError):
        verify_model_directory(tmp_path, model_id=MODEL_ID, revision=REVISION)
    (tmp_path / 'weights.safetensors').write_bytes(b'synthetic')
    manifest = {'model_id': MODEL_ID, 'revision': REVISION, 'files': {'weights.safetensors': {'sha256': hashlib.sha256(b'other').hexdigest(), 'size': 9}}}
    (tmp_path / 'model_manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(GateError):
        verify_model_directory(tmp_path, model_id=MODEL_ID, revision=REVISION)
    manifest['files']['weights.safetensors']['sha256'] = hashlib.sha256(b'synthetic').hexdigest()
    (tmp_path / 'model_manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(GateError):
        verify_model_directory(tmp_path, model_id=MODEL_ID, revision='other_revision')
    (tmp_path / 'extra.bin').write_bytes(b'x')
    with pytest.raises(GateError):
        verify_model_directory(tmp_path, model_id=MODEL_ID, revision=REVISION)


def test_offline_load_does_not_download(tmp_path, monkeypatch):
    import socket
    def refuse(*args, **kwargs):
        raise AssertionError('network access attempted')
    monkeypatch.setattr(socket.socket, 'connect', refuse)
    with pytest.raises(GateError):
        SentenceTransformerProvider(tmp_path, model_id=MODEL_ID, revision=REVISION)


needs_model = pytest.mark.skipif(not (MODEL_DIR / 'model_manifest.json').is_file(), reason='local semantic model not prepared')


@pytest.fixture(scope='module')
def semantic():
    return SentenceTransformerProvider(MODEL_DIR, model_id=MODEL_ID, revision=REVISION, query_instruction='为这个句子生成表示以用于检索相关文章：')


@needs_model
def test_semantic_model_loads_offline_with_recorded_version(semantic, monkeypatch):
    import socket
    monkeypatch.setattr(socket.socket, 'connect', lambda *a, **k: (_ for _ in ()).throw(AssertionError('network')))
    assert semantic.descriptor['model_id'] == MODEL_ID and semantic.descriptor['revision'] == REVISION
    assert semantic.descriptor['is_semantic'] is True and semantic.descriptor['licenses'] == ['mit']
    vectors = semantic.encode_queries(['储能业务'])
    assert vectors.shape == (1, semantic.descriptor['parameters']['dimension'])
    assert np.linalg.norm(vectors[0]) == pytest.approx(1.0, abs=1e-5)


@needs_model
def test_semantic_branch_finds_paraphrase_without_shared_keywords(semantic):
    search = engine(provider=semantic)
    result = search.search(SearchRequest(query='哪家企业在拓展大规模储电产品的销售', top_k=3), components=('semantic',))
    assert ids(result)[0] == 'c_eve_storage'
    assert result['log']['is_semantic'] is True


@needs_model
def test_semantic_encoding_is_deterministic(semantic):
    a = semantic.fit_encode([c['text'] for c in CHUNKS])
    b = semantic.fit_encode([c['text'] for c in CHUNKS])
    assert np.array_equal(a, b)


# ---------- pipeline ----------

def _project(tmp_path):
    from industry_core.run_context import file_hash
    from industry_core.schemas import SCHEMA_VERSION
    html = tmp_path / 'sources/fixture.html'
    html.parent.mkdir(parents=True)
    html.write_text('<p>synthetic_fixture：宁德时代主要产品为动力电池系统和储能系统。</p><p>synthetic_fixture：董事会决议公告。</p>', encoding='utf-8')
    doc = {'document_id': 'fixture_doc', 'document_version': 'v1', 'parent_document_id': None, 'source_document_key': 'synthetic_fixture_r6',
           'title': 'synthetic_fixture', 'source_type': 'annual_report', 'source_name': 'synthetic_fixture', 'source_url': 'https://example.invalid/r6',
           'original_url': '', 'published_at': '2024-03-20', 'date_precision': 'day', 'collected_at': '2024-07-01T12:00:00+08:00',
           'company_ids': ['CATL'], 'industry_id': 'battery', 'local_path': 'sources/fixture.html', 'media_type': 'text/html',
           'sha256': file_hash(html), 'source_status': 'validated', 'authenticity_status': 'verified', 'license_note': 'synthetic_fixture',
           'content_period_start': '2023-01-01', 'content_period_end': '2023-12-31', 'provenance_kind': 'synthetic_fixture'}
    data = json.loads((ROOT / 'config/industry/battery_research.json').read_text(encoding='utf-8'))
    data.update(research_cutoff='2024-06-30', data_root=str(tmp_path), company_ids=['CATL'], acceptance_profile='verification', report_periods=['2023'])
    dictionary = json.loads((ROOT / 'data/industry/dictionaries/battery_entities_v1.json').read_text(encoding='utf-8'))
    dictionary['entities'] = [e for e in dictionary['entities'] if e['entity_id'] not in {'BYD', 'CALB', 'EVE', 'GOTION'}]
    catalog = json.loads((ROOT / 'data/industry/financials/metric_catalog_v1.json').read_text(encoding='utf-8'))
    for field, payload in (('metrics', {'schema_version': SCHEMA_VERSION, 'metrics': []}), ('metric_catalog', catalog),
                           ('reviewed_relations', {'schema_version': SCHEMA_VERSION, 'review_records': []}), ('dictionary', dictionary),
                           ('manifest', {'schema_version': SCHEMA_VERSION, 'documents': [doc]})):
        path = tmp_path / data[field]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding='utf-8')
    (tmp_path / 'research.json').write_text(json.dumps(data), encoding='utf-8')
    return tmp_path / 'research.json'


def test_index_stage_and_run_scoped_engine(tmp_path):
    from industry_core.pipeline import build as run_build
    from industry_core.run_context import load_research_config
    from industry_core.snapshot_store import SnapshotStore
    from retrieval.stages import load_engine
    config = load_research_config(_project(tmp_path))
    result = run_build(config, run_id='r6_fixture_run', stage='index')
    assert result['status'] == 'stage_succeeded' and result['published_snapshot'] is False
    stage = tmp_path / 'runs/.staging/r6_fixture_run'
    retrieval = json.loads((stage / 'indices/retrieval_config.json').read_text(encoding='utf-8'))['payload']
    assert retrieval['effective_mode'] == 'lexical_fallback' and retrieval['provider']['is_semantic'] is False
    assert retrieval['fallback_reason'] and retrieval['vectors']['stored'] is False
    search = load_engine(SnapshotStore(tmp_path), 'r6_fixture_run', config)
    found = search.search(SearchRequest(query='CATL 主要产品'))
    assert found['text_evidence'] and '主要产品' in found['text_evidence'][0].text_or_value
    assert found['text_evidence'][0].source_ref.document_id == 'fixture_doc'


# ---------- evaluation ----------

def test_evaluation_reports_unlabeled_questions_as_not_evaluated():
    questions = json.loads((ROOT / 'data/industry/evaluation/retrieval_dev_questions_v1.json').read_text(encoding='utf-8'))['questions']
    report = evaluate(engine(), questions)
    assert report['status'] == 'not_evaluated_no_human_labels' and report['recall_at_k'] is None and report['n_labeled'] == 0


def test_evaluation_metrics_on_labeled_fixture():
    questions = [{'question_id': 'q1', 'query': '宁德时代主要产品', 'label_status': 'human_labeled', 'relevant_chunk_ids': ['c_catl_product']},
                 {'question_id': 'q2', 'query': '储能电池出货量', 'label_status': 'human_labeled', 'relevant_chunk_ids': ['c_board']},
                 {'question_id': 'q3', 'query': '火星基地 量子引擎', 'label_status': 'human_labeled_no_answer'}]
    report = evaluate(engine(), questions)
    assert report['n_labeled'] == 2 and report['recall_at_k'] == 0.5 and report['mrr_at_k'] == 0.5
    assert report['no_answer_false_rate'] == 0.0
