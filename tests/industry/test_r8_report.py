"""R8 report contracts (T19, T21). Values and chunks are synthetic_fixture; no company data."""
import html
import json
import re
from html.parser import HTMLParser

import pytest

from industry_reporting.report_builder import ReportBuilder, report_digest, report_to_dict
from industry_reporting.report_render import export_bundle, research_card, to_html, to_markdown
from tests.industry.test_r5_finance import fact
from tests.industry.test_r7_qa import ALL_CHUNKS, build

COMPANIES = ('CATL', 'BYD', 'CALB', 'EVE', 'GOTION')
FIRST_BATCH = (('revenue', '4000'), ('net_profit_parent', '400'), ('rd_expense', '180'), ('operating_cash_flow', '900'))


def six_metric_facts(*, quality='verified', wrong=None):
    rows = []
    for i, company in enumerate(COMPANIES):
        for code, value in FIRST_BATCH:
            rows.append(fact(company, code, str(int(value) + i), year=2023, cumulative=4, available='2024-03-16', quality=quality))
        rows.append(fact(company, 'operating_cost', str(3000 + i), year=2023, cumulative=4, available='2024-03-16', quality=quality))
        rows.append(fact(company, 'total_liabilities', str(6000 + i), year=2023, balance=4, available='2024-03-16', quality=quality))
        rows.append(fact(company, 'total_assets', str(9000 + i), year=2023, balance=4, available='2024-03-16', quality=quality))
    return rows


def graph(edges=()):
    nodes = [{'entity_id': c, 'name': c, 'entity_type': 'company', 'is_research_company': True, 'aliases': [c], 'codes': {}, 'position': [0, 0],
              'relation_counts': {}, 'relation_state': 'no_relations'} for c in COMPANIES]
    nodes.append({'entity_id': 'ORG_CUSTOMER', 'name': 'ORG_CUSTOMER', 'entity_type': 'company', 'is_research_company': False, 'aliases': [], 'codes': {},
                  'position': [0, 0], 'relation_counts': {}, 'relation_state': 'no_relations'})
    insufficient = {'status': 'insufficient', 'values': {}, 'projection': 'undirected', 'note': 'fixture'}
    return {'graph_version': 'fixture', 'research_cutoff': '2024-12-31T23:59:59.999999+08:00', 'research_company_ids': list(COMPANIES),
            'layout': {}, 'nodes': nodes, 'edges': list(edges), 'excluded': {}, 'centrality': {'accepted': insufficient, 'all_shown': insufficient}}


EDGE = {'relation_id': 'rel_serve', 'subject_id': 'CATL', 'relation_type': 'SERVES', 'object_id': 'ORG_CUSTOMER', 'review_status': 'human_approved',
        'available_at': '2024-03-16T23:59:59.999999+08:00', 'inference_kind': 'direct', 'modality': 'asserted', 'symmetric': False, 'evidence': [],
        'confidence': 0.9, 'valid_from': None, 'valid_to': None}
RELATIONS = [{'relation_id': 'rel_serve', 'subject_id': 'CATL', 'relation_type': 'SERVES', 'object_id': 'ORG_CUSTOMER', 'review_status': 'human_approved',
              'available_at': '2024-03-16', 'evidence_ids': []}]


def make_report(*, facts=(), edges=(), relations=()):
    qa = build(facts=list(facts), relations=list(relations))
    builder = ReportBuilder(context=qa.context, qa_engine=qa, graph_artifact=graph(edges))
    return report_to_dict(builder.build(periods=['2023']))


@pytest.fixture(scope='module')
def empty_report():
    return make_report()


@pytest.fixture(scope='module')
def full_report():
    return make_report(facts=six_metric_facts(), edges=[EDGE], relations=RELATIONS)


# ---------- statistics / state ----------

def test_no_checks_never_shows_100_percent(empty_report):
    key = empty_report['statistics']['key_number_claims']
    assert key['claims'] == 0 and key['check_coverage'] is None and key['checked_pass_rate'] is None
    assert empty_report['state'] == 'draft' and empty_report['state_reason'] == '没有关键财务数字 Claim'
    md = to_markdown(empty_report)
    key_line = next(line for line in md.splitlines() if line.startswith('- 关键财务数字'))
    assert '检查覆盖率 N/A' in key_line and '已检查通过率 N/A' in key_line and '100' not in key_line
    # Any 100% shown elsewhere must come from Claims that were actually checked.
    total = empty_report['statistics']['all_claims']
    if total['checked_pass_rate'] == 1.0:
        assert total['claims'] > 0 and total['check_coverage'] is not None


def test_seven_sections_with_insufficient_shown(empty_report):
    sections = {s['section_id']: s for s in empty_report['sections']}
    assert list(sections) == ['overview', 'industry_chain', 'competition', 'company_comparison', 'events_policy', 'risks', 'pending']
    assert sections['industry_chain']['status'] == 'insufficient' and sections['competition']['status'] == 'insufficient'
    assert sections['company_comparison']['status'] == 'insufficient'
    assert any(p['section_id'] == 'company_comparison' for p in empty_report['pending_items'])


def test_six_metrics_shown_even_when_missing(empty_report):
    comparison = next(s for s in empty_report['sections'] if s['section_id'] == 'company_comparison')
    assert [f['metric_code'] for f in comparison['facts']] == ['revenue', 'net_profit_parent', 'rd_expense', 'operating_cash_flow', 'gross_margin', 'debt_to_asset_ratio']
    assert all(r['status'] != 'computed' and r['reason'] for f in comparison['facts'] for r in f['rows'])


def test_verified_six_metrics_produce_accepted_report(full_report):
    key = full_report['statistics']['key_number_claims']
    assert key['claims'] == 30 and key['check_coverage'] == 1.0 and key['checked_pass_rate'] == 1.0
    assert full_report['state'] == 'accepted'
    comparison = next(s for s in full_report['sections'] if s['section_id'] == 'company_comparison')
    margin = next(f for f in comparison['facts'] if f['metric_code'] == 'gross_margin')
    assert all(r['expression'] == '(revenue - operating_cost) / revenue' and len(r['inputs']) == 2 for r in margin['rows'])
    assert all(i['source_locator'] and i['source_document_id'] for f in comparison['facts'] for r in f['rows'] for i in r['inputs'])


def test_unverified_inputs_keep_report_in_draft():
    report = make_report(facts=six_metric_facts(quality='unverified'))
    assert report['state'] == 'draft' and report['statistics']['key_number_claims']['insufficient'] == 30


def test_wrong_financial_value_cannot_enter_accepted_report(monkeypatch):
    import industry_reporting.report_builder as rb
    original = rb._claim

    def tampered(run_id, claim_type, text, **slots):
        if claim_type == 'metric' and slots.get('metric_code') == 'revenue' and slots['subject_ids'] == ('CATL',):
            slots['stated_value'] = '999999'
        return original(run_id, claim_type, text, **slots)
    monkeypatch.setattr(rb, '_claim', tampered)
    report = make_report(facts=six_metric_facts())
    assert report['state'] == 'draft' and report['statistics']['key_number_claims']['failed'] == 1
    assert any(p.get('status') == 'failed' for p in report['pending_items'])


def test_reviewed_relation_is_used_and_candidates_are_only_counted(full_report):
    chain = next(s for s in full_report['sections'] if s['section_id'] == 'industry_chain')
    assert chain['status'] == 'structured' and [c['check_status'] for c in chain['claims']] == ['passed']
    candidate = dict(EDGE, relation_id='rel_candidate', review_status='candidate')
    report = make_report(edges=[candidate])
    chain = next(s for s in report['sections'] if s['section_id'] == 'industry_chain')
    assert chain['status'] == 'insufficient' and '1 条候选关系' in chain['body'][0] and not chain['claims']


def test_excerpt_never_cuts_a_number_into_a_new_value():
    from industry_reporting.claim_validator import numbers_in
    from industry_reporting.report_builder import _excerpt
    text = '募集资金总额为人民币' + 'x' * 140 + '500,000.00 万元'
    cut = _excerpt(text, 155)
    assert all(v in {'500000.00'} for v, _ in numbers_in(cut)) or not numbers_in(cut)
    assert not cut.endswith(('500,000.0', '500,00', '500,0'))


@pytest.mark.parametrize('text, expected', [
    ('3、原材料价格波动风险 受供需关系的周期性影响，锂电池上游原材料价格波动较大，产品成本受到一定影响。应对措施：通过长协采购降低成本。', True),
    ('是否存在终止上市交易的风险 （如有）和应对措施 否', False),
    ('主要控股参股公司情况说明 九、公司控制的结构化主体情况 □适用不适用 十、公司面临的风险和应对措施', False),
    ('十、与金融工具相关的风险 本公司的主要金融工具包括货币资金、应收账款、应收票据、其他应收款，相关风险包括市场风险和信用风险导致的波动。', False),
])
def test_risk_paragraph_filter(text, expected):
    from industry_reporting.qa_engine import is_risk_paragraph
    assert is_risk_paragraph(text) is expected


def test_risk_excerpt_starts_at_the_named_risk():
    from industry_reporting.qa_engine import is_risk_paragraph, risk_excerpt
    text = ('主要控股参股公司情况说明 九、公司控制的结构化主体情况 □适用不适用 十、公司面临的风险和应对措施 '
            '1、汇率波动风险 公司产品出口销售以及部分材料、设备进口采购以美元结算，汇率波动可能影响公司经营业绩。')
    assert is_risk_paragraph(text)
    assert risk_excerpt(text).startswith('1、汇率波动风险')
    assert not is_risk_paragraph('（3）市场风险 ①利率风险 本集团的利率风险主要产生于长期银行借款。浮动利率的金融负债使本集团面临现金流量利率风险，可能造成波动和影响。')


def test_risk_excerpt_recognizes_chinese_numbered_analysis_heading():
    from industry_reporting.qa_engine import is_risk_paragraph, risk_excerpt
    text = ('主要控股参股公司情况说明 十、公司面临的风险和应对措施 '
            '（一）市场波动风险 风险分析：全球政治经济环境仍存在不确定性，海外市场发展节奏阶段性放缓，国际市场竞争将会加剧。 '
            '应对策略：加强跟踪研究分析，强化海外市场风险管理，针对不同区域采取不同的开拓策略。')
    assert is_risk_paragraph(text)
    assert risk_excerpt(text).startswith('（一）市场波动风险 风险分析：')


@pytest.fixture
def headed_risk_report(monkeypatch):
    import tests.industry.test_r7_qa as qa_fixtures
    text = ('主要控股参股公司情况说明 九、公司控制的结构化主体情况 □适用不适用 十、公司面临的风险和应对措施 '
            '1、汇率波动风险 公司产品出口销售以及部分材料、设备进口采购以美元结算，汇率波动可能影响公司经营业绩。'
            '公司通过合理安排结算周期与外汇风险管理降低不确定性。')
    chunk = {**qa_fixtures.RISK_CHUNK, 'text': text}
    monkeypatch.setattr(qa_fixtures, 'ALL_CHUNKS', [*qa_fixtures.CHUNKS, chunk])
    return make_report()


def test_report_risk_evidence_uses_the_checked_excerpt(headed_risk_report):
    risks = next(s for s in headed_risk_report['sections'] if s['section_id'] == 'risks')
    assert len(risks['claims']) == len(risks['evidence']) == 1
    claim = risks['claims'][0]
    assert claim['check_status'] == 'passed' and claim['text'].startswith('1、汇率波动风险')
    assert risks['evidence'][0]['quote'] == claim['text']


@pytest.mark.parametrize('format', ['markdown', 'html', 'card'])
def test_risk_exports_start_with_checked_risk_item(headed_risk_report, format):
    if format == 'markdown':
        text = to_markdown(headed_risk_report).split('## 6. 风险')[1].split('## 7.')[0]
    elif format == 'html':
        text = to_html(headed_risk_report).split('<h2>6. 风险')[1].split('<h2>7.')[0]
    else:
        text = research_card(headed_risk_report)
    assert '1、汇率波动风险 公司产品出口销售' in text
    assert '主要控股参股公司情况说明' not in text and '公司控制的结构化主体情况' not in text


def test_free_number_check_compares_values_not_strings():
    from tests.industry.test_r7_qa import claim, validator
    chunk = {**ALL_CHUNKS[0], 'chunk_id': 'c_money', 'text': '公司募集资金总额为人民币500,000.00万元。'}
    from industry_core.schemas import Claim  # noqa: F401
    from industry_finance.calculations import Calculator, FactIndex
    from industry_reporting.claim_validator import CanonicalStore, ClaimValidator
    from tests.industry.test_r5_finance import CATALOG
    from tests.industry.test_r6_retrieval import DICTIONARY, SOURCES, context
    ctx = context('2024-12-31')
    v = ClaimValidator(CanonicalStore(run_id='r6_fixture', cutoff=ctx.research_cutoff, chunks=[chunk], sources=SOURCES,
                                      calculator=Calculator(FactIndex([], CATALOG, cutoff=ctx.research_cutoff)), dictionary=DICTIONARY))
    assert v.validate(claim(text='募集资金总额 500000.0 万元', evidence_ids=('ev_c_money',))).check_status == 'passed'
    assert v.validate(claim(text='募集资金总额 600000 万元', evidence_ids=('ev_c_money',))).check_status == 'failed'
    assert validator  # imported fixture helper stays available


# ---------- cutoff / run ----------

def test_all_report_evidence_is_in_run_and_before_cutoff(full_report):
    from industry_core.date_policy import instant
    cutoff = instant(full_report['research_cutoff'])
    chunk_ids = {c['chunk_id'] for c in ALL_CHUNKS}
    evidence = [e for s in full_report['sections'] for e in s['evidence']]
    assert evidence and all(e['chunk_id'] in chunk_ids and instant(e['available_at']) <= cutoff for e in evidence)
    assert 'c_catl_future' not in {e['chunk_id'] for e in evidence}
    assert all(c['run_id'] == full_report['run_id'] for s in full_report['sections'] for c in s['claims'])


def test_report_is_deterministic_for_same_inputs():
    facts = six_metric_facts()
    a, b = make_report(facts=facts), make_report(facts=facts)
    assert a['report_id'] == b['report_id'] and report_digest(a) == report_digest(b)
    # Different inputs (new metric IDs) must give a different report.
    assert make_report(facts=six_metric_facts())['report_id'] != a['report_id']


# ---------- exports ----------

class _Collector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.srcs, self.ids, self.hrefs = [], [], set(), []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append(tag)
        if 'src' in attrs:
            self.srcs.append(attrs['src'])
        if 'id' in attrs:
            self.ids.add(attrs['id'])
        if 'href' in attrs:
            self.hrefs.append(attrs['href'])


def test_html_is_offline_escaped_and_has_tables_chart_and_footnotes(full_report):
    page = to_html(full_report)
    parser = _Collector()
    parser.feed(page)
    assert 'script' not in parser.tags and not parser.srcs and not any(h.startswith('http') for h in parser.hrefs)
    assert parser.tags.count('table') >= 6 and 'svg' in parser.tags and '毛利率' in page
    internal = [h[1:] for h in parser.hrefs if h.startswith('#')]
    assert internal and all(target in parser.ids for target in internal)


def test_html_escapes_external_text():
    report = make_report()
    report['sections'][0]['body'] = ['<script>alert(1)</script>']
    page = to_html(report)
    assert '<script>alert(1)</script>' not in page and html.escape('<script>alert(1)</script>') in page


def test_exports_agree_with_report_object(full_report):
    md, page, card = to_markdown(full_report), to_html(full_report), research_card(full_report)
    for text in (md, page, card):
        assert full_report['report_id'] in text and full_report['run_id'] in text
    catl_revenue = next(r for s in full_report['sections'] if s['section_id'] == 'company_comparison' for f in s['facts'] if f['metric_code'] == 'revenue'
                        for r in f['rows'] if r['company_id'] == 'CATL')
    assert '4,000.00 亿元' in md and '4,000.00 亿元' in page
    footnote_ids = re.findall(r'\[\^(\d+)\]:', md)
    used = set(re.findall(r'\[\^(\d+)\](?!:)', md))
    assert used and used <= set(footnote_ids)
    assert catl_revenue['inputs'][0]['metric_id'] in md


def test_footnotes_locate_evidence(full_report):
    md = to_markdown(full_report)
    first = next(e for s in full_report['sections'] for e in s['evidence'])
    assert f'chunk `{first["chunk_id"]}`' in md and '第 3 页' in md and first['document_id'] in md


def test_research_card_has_conclusions_comparisons_sources_and_pending(full_report, empty_report):
    card = research_card(full_report)
    comparisons = card.split('## 实际比较')[1].split('##')[0]
    assert comparisons.count('\n- ') >= 2 and '排名' in comparisons
    assert '## 结论' in card and '## 来源' in card and '待核查' in card
    assert '资料不足：可比较的指标 0 项' in research_card(empty_report)


def test_export_bundle_files_match_manifest_hashes(full_report):
    import hashlib
    files, manifest = export_bundle(full_report)
    assert set(files) == {f'{full_report["report_id"]}.md', f'{full_report["report_id"]}.html', f'{full_report["report_id"]}_card.md'}
    for name, (_, data) in files.items():
        assert data and hashlib.sha256(data).hexdigest() == manifest['files'][name]['sha256']


# ---------- pipeline ----------

def test_report_stage_registers_report_and_exports(tmp_path):
    import base64
    import hashlib
    from industry_core.pipeline import build as run_build
    from industry_core.run_context import load_research_config
    from tests.industry.test_r6_retrieval import _project
    config = load_research_config(_project(tmp_path))
    result = run_build(config, run_id='r8_fixture_run', stage='report')
    assert result['status'] == 'stage_succeeded'
    stage = tmp_path / 'runs/.staging/r8_fixture_run'
    report = json.loads((stage / 'reports/report.json').read_text(encoding='utf-8'))['payload']
    assert report['run_id'] == 'r8_fixture_run' and report['state'] == 'draft'
    exports = sorted((stage / 'reports/exports').glob('*.json'))
    assert len(exports) == 3
    for path in exports:
        payload = json.loads(path.read_text(encoding='utf-8'))['payload']
        data = base64.b64decode(payload['content_base64'])
        assert payload['report_id'] == report['report_id'] and hashlib.sha256(data).hexdigest() == payload['sha256'] and report['report_id'].encode() in data


# ---------- legacy generator (historical audit checks) ----------

def test_legacy_pass_rate_is_na_without_checks_and_exporter_prints_na(tmp_path):
    from industry_reporting.export import ReportExporter
    from industry_reporting.report_generator import ReportGenerator
    from industry_reporting.report_schema import ReportSection, ResearchReport
    generator = ReportGenerator(None, None, None, None)
    assert generator._calculate_fact_check_pass_rate([ReportSection(title='x', content='y')]) is None
    report = ResearchReport(title='<b>t</b>', industry='i', companies=['CATL'], as_of_date='2023-12-31', sections=[ReportSection(title='x', content='<i>y</i>')],
                            summary='s', evidence_coverage=None, fact_check_pass_rate=None)
    path = ReportExporter(output_dir=str(tmp_path)).export_html(report, 'r.html')
    page = open(path, encoding='utf-8').read()
    assert 'N/A' in page and '<b>t</b>' not in page and '<i>y</i>' not in page


def test_legacy_retriever_receives_report_cutoff():
    from industry_reporting.report_generator import ReportGenerator
    calls = []

    class Spy:
        def search(self, query, **kwargs):
            calls.append(kwargs)
            return []
    generator = ReportGenerator(None, None, Spy(), None)
    generator._as_of_date = '2023-12-31'
    generator.retriever.search('风险', top_k=3)
    assert calls == [{'top_k': 3, 'as_of_date': '2023-12-31'}]
