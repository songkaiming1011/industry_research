"""V2 structured research report built from one run's canonical objects.

Every section carries its program facts, Claims (validated by the single validator) and
evidence. Missing data stays visible as an insufficient section; nothing is filled in.
A report is 'accepted' only if every key-number Claim exists and passed.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime

from industry_core.date_policy import SHANGHAI
from industry_core.run_context import canonical_bytes, digest_bytes
from industry_core.schemas import Claim, MetricRequest, SearchRequest, plain

from .claim_validator import VALIDATOR_VERSION, summarize

REPORT_VERSION = 'research-report-v2'
TEMPLATE_VERSION = 'battery-report-template-v2-policy'
SECTIONS = (('overview', '行业概览'), ('industry_chain', '产业链'), ('competition', '竞争格局'), ('company_comparison', '公司比较'),
            ('events_policy', '事件与政策'), ('risks', '风险'), ('pending', '待核查项'))
RISK_QUERY = '面临的风险 应对措施'
OVERVIEW_QUERY = '行业发展情况 市场规模 装机量'


def _excerpt(text, limit=160):
    """Cut at a boundary so a number is never truncated into a different value."""
    text = ' '.join(text.split())
    if len(text) <= limit:
        return text
    cut = limit
    while cut > 0 and (text[cut - 1].isdigit() or text[cut - 1] in ',.') and (text[cut].isdigit() or text[cut] in ',.'):
        cut -= 1
    return text[:cut].rstrip(',.')


def _claim(run_id, claim_type, text, **slots):
    key = f'{claim_type}|{text}|{",".join(slots.get("evidence_ids", ()))}|{",".join(slots.get("input_fact_ids", ()))}'
    defaults = dict(subject_ids=(), metric_code=None, stated_value=None, unit=None, currency=None, period=None, scope=None,
                    evidence_ids=(), formula_id=None, input_fact_ids=())
    defaults.update(slots)
    return Claim(claim_id='claim_' + hashlib.sha256(key.encode('utf-8')).hexdigest()[:16], run_id=run_id, claim_type=claim_type, text=text, **defaults)


def _evidence_row(evidence):
    ref = evidence.source_ref
    return {'evidence_id': evidence.evidence_id, 'chunk_id': evidence.chunk_id, 'document_id': ref.document_id, 'document_version': ref.version,
            'title': ref.title, 'source_url': ref.source_url, 'locator': plain(ref.locator), 'published_at': ref.published_at,
            'available_at': ref.available_at, 'relevance': round(evidence.score_details['final_score'], 4), 'match_reason': evidence.match_reason,
            'quote': ' '.join(evidence.text_or_value.split())[:240]}


class ReportBuilder:
    def __init__(self, *, context, qa_engine, graph_artifact, events=(), event_evidence=(), financial_comparisons=None, score_tables=()):
        from knowledge.graph_queries import IndustryGraph
        self.context = context
        self.qa = qa_engine
        self.search = qa_engine.search
        self.validator = qa_engine.validator
        self.calculator = qa_engine.calculator
        self.graph = IndustryGraph(graph_artifact)
        self.graph_artifact = graph_artifact
        self.events = list(events)
        self.event_evidence = {e['evidence_id']: e for e in event_evidence}
        self.score_tables = list(score_tables)

    # ---------- helpers ----------
    def _text_section(self, query, companies, claim_type, *, filter_risk=False, top_k=4):
        result = self.search.search(SearchRequest(query=query, company_ids=tuple(companies), top_k=60 if filter_risk else top_k))
        evidence = result['text_evidence']
        if filter_risk:
            from .qa_engine import is_risk_paragraph, risk_excerpt
            # The same risk text repeats across a company's annual and half-year reports; keep distinct items.
            kept, seen = [], set()
            for item in evidence:
                if not is_risk_paragraph(item.text_or_value):
                    continue
                key = risk_excerpt(item.text_or_value, 40)
                if key in seen:
                    continue
                seen.add(key)
                kept.append(item)
            evidence = kept[:top_k]
        elif result['evidence_status'] != 'relevant_candidates':
            evidence = []
        claims = []
        for item in evidence:
            subjects = tuple(sorted(set(companies) & set(self.validator.store.chunks[item.chunk_id]['company_ids'])))
            if filter_risk:
                from .qa_engine import risk_excerpt
                text = risk_excerpt(item.text_or_value)
            else:
                text = _excerpt(item.text_or_value)
            claims.append(_claim(self.context.run_id, claim_type, text, subject_ids=subjects, evidence_ids=(item.evidence_id,)))
        return evidence, claims, result['log']

    def _section(self, key, title, *, status, body, facts=(), claims=(), evidence=(), notes=()):
        checked = [self.validator.validate(c) for c in claims]
        risk_quotes = {eid: c.text for c in checked if c.claim_type == 'risk' for eid in c.evidence_ids}
        evidence_rows = [dict(e) if isinstance(e, dict) else _evidence_row(e) for e in evidence]
        for row in evidence_rows:
            if row['evidence_id'] in risk_quotes:
                # Exports must show the checked risk item rather than the chunk's preceding headings.
                row['quote'] = risk_quotes[row['evidence_id']]
        return {'section_id': key, 'title': title, 'status': status, 'body': list(body), 'facts': list(facts),
                'claims': checked, 'evidence': evidence_rows, 'notes': list(notes), 'check_summary': summarize(checked)}

    # ---------- sections ----------
    def overview(self, companies):
        evidence, claims, _ = self._text_section(OVERVIEW_QUERY, companies, 'text_fact')
        if not evidence:
            return self._section('overview', '行业概览', status='insufficient', body=['资料不足：没有检索到行业发展情况的相关段落。'])
        body = ['以下为研究公司年报/半年报中关于行业发展情况的原文摘录，按检索相关性排序，未经语言改写：']
        return self._section('overview', '行业概览', status='evidence_quotes', body=body, claims=claims, evidence=evidence,
                             notes=['摘录本身已核对来源与截止日；是否完整概括行业需人工判断'])

    def industry_chain(self, companies):
        views = {'accepted': self.graph.industry_chain(company_ids=companies, review_statuses={'human_approved', 'auto_accepted'}),
                 'candidates': self.graph.industry_chain(company_ids=companies)}
        facts, claims, body = [], [], []
        accepted = views['accepted']
        for layer in ('upstream', 'products', 'downstream'):
            facts.append({'layer': layer, 'accepted_nodes': [n['entity_id'] for n in accepted[layer]['nodes']], 'accepted_status': accepted[layer]['status'],
                          'candidate_nodes': [n['entity_id'] for n in views['candidates'][layer]['nodes']]})
        for edge in accepted['edges']:
            claims.append(_claim(self.context.run_id, 'relation', f'{edge["subject_id"]} {edge["relation_type"]} {edge["object_id"]}',
                                 subject_ids=(edge['subject_id'],), input_fact_ids=(edge['relation_id'],)))
        candidate_count = len(views['candidates']['edges'])
        if not accepted['edges']:
            body.append(f'资料不足：当前快照没有已审核的产业链关系。图谱中有 {candidate_count} 条候选关系，尚未经人工审核，不作为报告结论。')
            status = 'insufficient'
        else:
            body.append(f'已审核产业链关系 {len(accepted["edges"])} 条（另有候选 {candidate_count - len(accepted["edges"])} 条未纳入）。')
            status = 'structured'
        body.append('方向规则：' + accepted['direction_rule'])
        return self._section('industry_chain', '产业链', status=status, body=body, facts=facts, claims=claims,
                             notes=['产业链只采用已审核关系；候选关系仅计数'])

    def competition(self, companies):
        accepted = self.graph.filtered_edges(company_ids=companies, relation_types={'COMPETES_WITH'}, review_statuses={'human_approved', 'auto_accepted'})
        candidates = self.graph.filtered_edges(company_ids=companies, relation_types={'COMPETES_WITH'})
        centrality = self.graph_artifact['centrality']
        facts = [{'view': name, 'status': view['status'], 'projection': view.get('projection'), 'note': view.get('note'),
                  'values': {c: view['values'].get(c) for c in companies} if view['status'] == 'computed' else None}
                 for name, view in centrality.items()]
        claims = [_claim(self.context.run_id, 'relation', f'{e["subject_id"]} COMPETES_WITH {e["object_id"]}', subject_ids=(e['subject_id'],),
                         input_fact_ids=(e['relation_id'],)) for e in accepted]
        body = []
        if accepted:
            body.append(f'已审核竞争关系 {len(accepted)} 条。')
        else:
            inferred = sum(e['inference_kind'] == 'inferred' for e in candidates)
            body.append(f'资料不足：没有已审核的竞争关系；候选 {len(candidates)} 条，其中程序推断 {inferred} 条（依据各公司自述的市场排名），不作为结论。')
        body.append('中心性指标是图结构线索，不代表市场份额或投资价值；“accepted”视图只含已审核关系。')
        return self._section('competition', '竞争格局', status='structured' if accepted else 'insufficient', body=body, facts=facts, claims=claims)

    def company_comparison(self, companies, periods):
        from industry_finance.calculations import compare_companies
        catalog = self.calculator.catalog
        facts, claims, common = [], [], []
        for period in periods:
            for code in catalog.first_batch():
                meta = catalog.metric(code)
                currency = 'CNY' if catalog.unit_system(code).get('requires_currency') else None
                table = compare_companies(self.calculator, MetricRequest(company_ids=tuple(companies), metric_code=code, period=period,
                                                                         scope=self.context.comparison_scope, currency=currency))
                rows = []
                for row in table['rows']:
                    cell = {k: row[k] for k in ('company_id', 'status', 'value', 'unit', 'currency', 'reason', 'formula_id', 'expression', 'inputs_verified')}
                    cell['inputs'] = [{k: i[k] for k in ('metric_id', 'value', 'unit', 'source_document_id', 'source_document_version', 'source_locator', 'quality_status')}
                                      for i in row['inputs']]
                    rows.append(cell)
                    if row['status'] == 'computed':
                        claims.append(_claim(self.context.run_id, 'metric', f'{row["company_id"]} {period} {meta["name"]}', subject_ids=(row['company_id'],),
                                             metric_code=code, stated_value=row['value'], unit=row['unit'], currency=row['currency'], period=period,
                                             scope=self.context.comparison_scope, formula_id=row['formula_id'],
                                             input_fact_ids=tuple(sorted(i['metric_id'] for i in row['inputs']))))
                if all(r['status'] == 'computed' for r in table['rows']):
                    common.append(code)
                facts.append({'metric_code': code, 'name': meta['name'], 'definition': meta['definition'], 'period': period,
                              'scope': self.context.comparison_scope, 'direction': meta['direction'], 'rows': rows,
                              'ranking': table['ranking'], 'ranking_reason': table['ranking_reason']})
        common = sorted(set(common))
        expected = len(catalog.first_batch())
        if len(common) >= expected:
            status, body = 'structured', [f'第一批 {expected} 项指标在 {len(companies)} 家公司均有可比值。']
        else:
            status = 'insufficient' if not claims else 'partial'
            registered = sum(len(v) for v in self.calculator.index._by_key.values())
            body = [f'第一批 {expected} 项指标中，{len(common)} 项在全部公司有可比值；其余单元格按原因列出，未补数。',
                    f'截止日前可用的已登记财务事实 {registered} 条。']
        score_notes = [f'{s["period"]} 研究评分：' + ('排名 ' + ' > '.join(r['company_id'] for r in s['ranking']) if s['ranking'] else f'不排名（{s["ranking_reason"]}）') for s in self.score_tables]
        return self._section('company_comparison', '公司比较', status=status, body=body, facts=facts, claims=claims,
                             notes=score_notes + [f'口径：{self.context.comparison_scope}；比较的是集团合并口径，不等同电池业务'])

    def events_policy(self, companies):
        from industry_core.date_policy import instant
        from knowledge.source_context import event_scope, PUBLIC_POLICY_TYPES
        cutoff = instant(self.context.research_cutoff)
        source_map = self.qa.store.sources
        entity_types = {e['entity_id']: e['entity_type'] for e in self.graph.artifact['nodes']}
        rows = [e for e in self.events if event_scope(e, self.event_evidence, source_map, companies, entity_types)[0]]
        rows = [e for e in rows if instant(e['available_at']) <= cutoff and e['review_status'] != 'rejected']
        rows.sort(key=lambda e: (e.get('event_time') or '', e['event_id']), reverse=True)
        facts, claims, evidence_rows = [], [], []
        for event in rows[:12]:
            quotes = [self.event_evidence[i] for i in event['evidence_ids'] if i in self.event_evidence]
            facts.append({'event_id': event['event_id'], 'event_type': event['event_type'], 'event_time': event.get('event_time'),
                          'date_basis': next((q['date_basis'] for q in quotes if 'date_basis' in q), 'explicit_sentence_date'),
                          'status': event['status'], 'subject_ids': event['subject_ids'], 'review_status': event['review_status'],
                          'polarity': event['polarity'], 'evidence': [{'evidence_id': q['evidence_id'], 'chunk_id': q['chunk_id'],
                                                                      'document_id': q['document_id'], 'quote': _excerpt(q['text'])} for q in quotes[:2]]})
            for quote in quotes[:1]:
                claims.append(_claim(self.context.run_id, 'text_fact', _excerpt(quote['text']),
                                     subject_ids=() if quote.get('date_basis') == 'source_publication_not_enactment_or_effective_date' else tuple(event['subject_ids']),
                                     evidence_ids=('ev_' + quote['chunk_id'],)))
        status = 'candidate_events' if rows else 'insufficient'
        body = [f'截止日前可用的规则抽取事件 {len(rows)} 条（展示最近 12 条）；审核状态逐条列示，影响方向标为不确定。' if rows else '资料不足：没有截止日前可用的事件。']
        independent_policy = any(s['source_type'] in PUBLIC_POLICY_TYPES for s in source_map.values())
        for key, source in sorted(source_map.items()):
            if source['source_type'] not in PUBLIC_POLICY_TYPES or source['date_precision'] == 'unknown' or not source['published_at']:
                continue
            from industry_core.date_policy import publication_available
            if publication_available(source['published_at'], source['date_precision']) > cutoff:
                continue
            chunks = sorted((c for c in self.qa.store.chunks.values() if (c['document_id'], c['document_version']) == key
                             and instant(c['available_at']) <= cutoff and not c.get('is_table')), key=lambda c: c['chunk_id'])
            if not chunks:
                continue
            chunk = next((c for c in chunks if any(t in c['text'] for t in ('动力电池', '新能源汽车', '新型储能', '锂离子电池'))), chunks[0])
            quote = _excerpt(chunk['text'])
            facts.append({'kind': 'policy_background', 'document_id': key[0], 'document_version': key[1], 'title': source['title'],
                          'published_at': source['published_at'], 'locator': chunk['locator'], 'quote': quote,
                          'date_basis': 'public_availability_only', 'impact': 'uncertain_not_assigned_to_companies'})
            claims.append(_claim(self.context.run_id, 'text_fact', quote, evidence_ids=('ev_' + chunk['chunk_id'],)))
            evidence_rows.append({'evidence_id': 'ev_' + chunk['chunk_id'], 'chunk_id': chunk['chunk_id'],
                                  'document_id': key[0], 'document_version': key[1], 'title': source['title'],
                                  'source_url': source['source_url'], 'locator': chunk['locator'], 'published_at': source['published_at'],
                                  'available_at': chunk['available_at'], 'relevance': None,
                                  'match_reason': 'direct_policy_body_selection_not_retrieval', 'quote': quote})
        if any(f.get('kind') == 'policy_background' for f in facts):
            body.append('以下政策正文摘录为行业背景；公开日期不等于成文或生效日期，不构成对全部公司的影响判断。')
            if status == 'insufficient':
                status = 'policy_background'
        return self._section('events_policy', '事件与政策', status=status, body=body, facts=facts, claims=claims, evidence=evidence_rows,
                             notes=['独立政策来源与公司披露分开；未据此推断全部公司受到影响' if independent_policy else '政策类资料尚未采集，政策事件只来自公司公告中的提及'])

    def risks(self, companies):
        evidence, claims, _ = self._text_section(RISK_QUERY, companies, 'risk', filter_risk=True)
        if not evidence:
            return self._section('risks', '风险', status='insufficient', body=['资料不足：没有检索到包含风险表述的段落。'])
        return self._section('risks', '风险', status='evidence_quotes', body=['以下为公司披露的风险段落原文摘录：'], claims=claims, evidence=evidence)

    # ---------- report ----------
    def build(self, *, companies=None, periods=None, title=None):
        companies = list(companies or self.context.company_ids)
        periods = list(periods or [p for p in self.context.report_periods if not p.endswith('H1')])
        started = datetime.now(SHANGHAI)
        sections = [self.overview(companies), self.industry_chain(companies), self.competition(companies),
                    self.company_comparison(companies, periods), self.events_policy(companies), self.risks(companies)]
        all_claims = [c for s in sections for c in s['claims']]
        pending = []
        for section in sections:
            if section['status'] in {'insufficient', 'partial'}:
                pending.append({'section_id': section['section_id'], 'item': section['body'][0]})
            for claim in section['claims']:
                if claim.check_status != 'passed':
                    pending.append({'section_id': section['section_id'], 'claim_id': claim.claim_id, 'status': claim.check_status,
                                    'item': '; '.join(claim.issues) or claim.text})
        pending_section = {'section_id': 'pending', 'title': '待核查项', 'status': 'list', 'body': [f'共 {len(pending)} 项'], 'facts': pending,
                           'claims': [], 'evidence': [], 'notes': [], 'check_summary': summarize([])}
        sections.append(pending_section)
        key_numbers = [c for c in all_claims if c.claim_type == 'metric']
        key_summary = summarize(key_numbers)
        accepted = bool(key_numbers) and key_summary['check_coverage'] == 1.0 and key_summary['checked_pass_rate'] == 1.0 \
            and all(s['status'] not in {'insufficient', 'partial'} for s in sections if s['section_id'] == 'company_comparison')
        body = {'run_id': self.context.run_id, 'title': title or '动力电池行业竞争格局研究报告', 'industry_id': self.context.industry_id,
                'acceptance_profile': self.context.acceptance_profile,
                'company_ids': companies, 'periods': periods, 'research_cutoff': self.context.research_cutoff,
                'comparison_scope': self.context.comparison_scope, 'sections': sections}
        report_id = 'report_' + digest_bytes(canonical_bytes(plain({**body, 'sections': [{k: v for k, v in s.items() if k != 'claims'} | {'claims': [c.to_dict() for c in s['claims']]} for s in sections]})))[:20]
        return {**body, 'report_id': report_id, 'report_version': REPORT_VERSION, 'template_version': TEMPLATE_VERSION,
                'validator_version': VALIDATOR_VERSION, 'state': 'accepted' if accepted else 'draft',
                'state_reason': None if accepted else ('没有关键财务数字 Claim' if not key_numbers else '关键数字检查未全部通过或公司比较不完整'),
                'execution': {'run_id': self.context.run_id, 'requested_mode': self.qa.requested_mode, 'effective_mode': 'local_template',
                              'requested_model': None, 'effective_model': None, 'cache_hit': False, 'fallback_reason': None},
                'statistics': {'all_claims': summarize(all_claims), 'key_number_claims': key_summary,
                               'sections': {s['section_id']: s['status'] for s in sections}},
                'pending_items': pending, 'generated_at': started.isoformat(timespec='seconds')}


def report_to_dict(report):
    data = dict(report)
    data['sections'] = [{**s, 'claims': [c.to_dict() for c in s['claims']]} for s in report['sections']]
    return plain(data)


def report_digest(report_dict):
    """Business digest: excludes generated_at so reruns with the same inputs compare equal."""
    return digest_bytes(canonical_bytes({k: v for k, v in report_dict.items() if k != 'generated_at'}))
