"""V2 research QA: routed intents, program-built facts, Claims, one validator, explicit modes.

Local facts and retrieval always run. The LLM may only reword over the same evidence and
facts; its claims pass the same validator, and any failure falls back to the local answer.
"""
from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field

from industry_core.schemas import Claim, ExecutionContext, MetricRequest, SearchRequest

from .claim_validator import VALIDATOR_VERSION, ClaimValidator, numbers_in, summarize
from .llm_cache import cache_key, evidence_digest
from .llm_client import PROMPT_VERSION, LLMError, build_messages

QA_VERSION = 'research-qa-v2.2-comparison'
LOCAL_TEMPLATE_VERSION = 'qa-local-template-v2.2-comparison'
# Specific intents are matched before generic wording such as "有哪些".
INTENT_RULES = (
    ('risk', ('风险', '隐患', '不确定性', '挑战', '威胁')),
    ('comparison', ('对比', '比较', '相比', '差异', '谁更', '孰高', '高于', '低于')),
    ('relation', ('客户', '供应商', '供应', '竞争对手', '竞争', '合作', '合作伙伴', '投资', '上游', '下游', '关系')),
)
METRIC_TERMS = {
    'revenue': ('营业收入', '营收', '收入'), 'net_profit_parent': ('归母净利润', '归属于母公司', '净利润'),
    'gross_margin': ('毛利率',), 'rd_expense': ('研发费用', '研发投入'), 'operating_cash_flow': ('经营现金流', '经营活动现金流', '经营活动产生的现金流量'),
    'debt_to_asset_ratio': ('资产负债率', '负债率'), 'net_margin_parent': ('净利率',), 'rd_intensity': ('研发费用率',),
}
RELATION_TERMS = {'SERVES': ('客户',), 'SUPPLIES': ('供应商', '供应', '上游'), 'COMPETES_WITH': ('竞争',), 'COOPERATES_WITH': ('合作',),
                  'INVESTS_IN': ('投资',), 'PRODUCES': ('产品',), 'LOCATED_IN': ('工厂', '基地', '海外')}
PERIOD = re.compile(r'(20\d{2})\s*(?:年)?\s*(?:(上半年|半年度|H1)|(?:第?([一二三四1-4])季度|Q([1-4])))?')
CN_NUM = {'一': '1', '二': '2', '三': '3', '四': '4'}
RISK_CUES = ('风险', '不确定', '波动', '下滑', '受限', '加剧', '影响', '挑战', '应对措施')


# A named risk (e.g. 原材料价格波动风险) followed by an explanation, not a checklist answer or a heading.
NAMED_RISK = re.compile(r'[一-鿿]{2,12}风险[：:\s]*(?:(?:风险分析|风险描述|风险说明)[：:\s]*)?(?:[一-鿿，、（）()“”]{12,})')
RISK_CHECKLIST = re.compile(r'是否存在[^。]{0,30}风险')


ACCOUNTING_NOTE_TERMS = ('金融工具', '金融负债', '金融资产', '衍生金融')
RISK_ITEM_START = re.compile(r'(?:[（(]?[一二三四五六七八九十\d]{1,3}[)）、.]|[①-⑩])?\s*[一-鿿]{2,12}风险')


def is_risk_paragraph(text):
    compact = ' '.join(text.split())
    if RISK_CHECKLIST.search(compact) and len(compact) < 120:
        return False
    if any(t in compact for t in ACCOUNTING_NOTE_TERMS) and '应对措施' not in compact:
        # Financial-statement notes on instrument risk are boilerplate, not business risk disclosure.
        return False
    return bool(NAMED_RISK.search(compact)) and sum(c in compact for c in RISK_CUES) >= 2


def risk_excerpt(text, limit=160):
    """Quote from the first named risk item, so the excerpt states the risk itself."""
    from .report_builder import _excerpt
    compact = ' '.join(text.split())
    match = NAMED_RISK.search(compact)
    if not match:
        return _excerpt(compact, limit)
    start = match.start()
    item = None
    for candidate in RISK_ITEM_START.finditer(compact, max(0, start - 6), match.end()):
        item = candidate
        break
    return _excerpt(compact[item.start() if item else start:], limit)


def route(question):
    """Return (primary intent, all matched intents). Comparison needs metrics or two companies."""
    matched = [name for name, cues in INTENT_RULES if any(c in question for c in cues)]
    metrics = [code for code, terms in METRIC_TERMS.items() if any(t in question for t in terms)]
    if metrics and 'metric' not in matched:
        matched.append('metric')
    primary = matched[0] if matched else 'fact'
    if primary == 'comparison' and not metrics:
        primary = 'comparison_text'
    return primary, matched, metrics


def parse_periods(question):
    periods = []
    for year, half, cn_quarter, quarter in PERIOD.findall(question):
        q = quarter or CN_NUM.get(cn_quarter, cn_quarter)
        periods.append(f'{year}H1' if half else (f'{year}Q{q}' if q else year))
    return periods


@dataclass
class QuestionAnswer:
    run_id: str
    question: str
    intent: str
    matched_intents: list
    answer: str
    claims: list
    evidence: list
    facts: list
    answer_status: str
    uncertainties: list
    missing_conditions: list
    follow_up_questions: list
    execution: dict
    check_summary: dict
    timings_ms: dict
    retrieval_log: dict = field(default_factory=dict)
    versions: dict = field(default_factory=dict)

    def to_dict(self):
        from industry_core.schemas import plain
        data = dict(self.__dict__)
        data['claims'] = [c.to_dict() for c in self.claims]
        data['evidence'] = [e.to_dict() for e in self.evidence]
        return plain(data)


class ResearchQAEngine:
    def __init__(self, *, context, search_engine, validator_store, calculator=None, llm_client=None, llm_cache=None,
                 requested_mode='offline'):
        self.context = context
        self.search = search_engine
        self.store = validator_store
        self.validator = ClaimValidator(validator_store)
        self.calculator = calculator
        self.llm = llm_client
        self.cache = llm_cache
        self.requested_mode = requested_mode

    # ---------- public ----------
    def answer(self, question, *, company_ids=(), user_action=False, top_k=5):
        started = time.perf_counter()
        intent, matched, metric_codes = route(question)
        understanding = self.search.understand(question)
        companies = list(company_ids) or understanding['research_companies']
        periods = parse_periods(question)
        missing, facts, claims, uncertainties = [], [], [], []
        retrieval_query = understanding['topic_text'] if intent in {'metric', 'comparison'} and understanding['topic_text'] else question
        result = self.search.search(SearchRequest(query=retrieval_query if retrieval_query.strip() else question,
                                                  company_ids=tuple(companies), top_k=top_k))
        evidence = list(result['text_evidence'])
        t_retrieval = time.perf_counter()
        after_cutoff = result['evidence_status'] == 'requested_period_after_cutoff'
        if intent in {'metric', 'comparison'} and not after_cutoff:
            transforms = tuple(kind for word, kind in (('同比', 'yoy'), ('环比', 'qoq')) if word in question) or ('level',)
            claims, facts, missing, uncertainties = self._metric_answer(metric_codes, companies, periods, intent, transforms=transforms)
            if transforms == ('level',) and re.search(r'增加多少|减少多少|相差|差额|差异|高出|低于|变化多少|增长多少|增长率|增长幅度|百分比', question):
                extra_claims, extra_facts, extra_missing = self._comparison_answer(question, metric_codes, companies, periods)
                claims.extend(extra_claims)
                facts.extend(extra_facts)
                missing.extend(extra_missing)
                uncertainties.extend(r['reason'] for f in extra_facts for r in f['rows'] if r['status'] != 'computed')
        elif intent == 'relation':
            claims, facts, missing, uncertainties = self._relation_answer(question, companies, result)
        elif intent == 'risk':
            # Risk answers need paragraphs that state a risk; search wider, then keep only those.
            wide = self.search.search(SearchRequest(query=question + ' 面临的风险 应对措施', company_ids=tuple(companies), top_k=40))
            evidence = [e for e in wide['text_evidence'] if is_risk_paragraph(e.text_or_value)][:top_k]
            result = {**result, 'evidence_status': wide['evidence_status'] if evidence else 'no_relevant_evidence', 'log': wide['log']}
            if not evidence:
                uncertainties.append('检索结果中没有包含风险表述的段落')
        # Weak matches are not shown as answers.
        if result['evidence_status'] != 'relevant_candidates':
            evidence = [] if intent != 'risk' else evidence
        if intent in {'fact', 'risk', 'comparison_text'} or (intent == 'relation' and not facts):
            claims += self._text_claims(evidence, companies, 'risk' if intent == 'risk' else 'text_fact')
        if after_cutoff:
            missing.append('所问期间晚于研究截止日，资料不可能已披露')
        if not companies and intent == 'relation':
            missing.append('未识别到研究范围内的公司')
        claims = [self.validator.validate(c) for c in claims]
        local_answer = self._render(intent, claims, facts, missing, uncertainties, result['evidence_status'])
        t_local = time.perf_counter()
        answer, final_claims, execution, follow_up = self._maybe_llm(question, intent, evidence, facts, claims, local_answer, user_action)
        status = self._status(final_claims, missing, result['evidence_status'], intent, facts)
        return QuestionAnswer(
            run_id=self.context.run_id, question=question, intent=intent, matched_intents=matched, answer=answer,
            claims=final_claims, evidence=evidence, facts=facts, answer_status=status, uncertainties=uncertainties,
            missing_conditions=missing, follow_up_questions=follow_up, execution=execution, check_summary=summarize(final_claims),
            timings_ms={'retrieval': round((t_retrieval - started) * 1000, 1), 'local_answer': round((t_local - t_retrieval) * 1000, 1),
                        'total': round((time.perf_counter() - started) * 1000, 1)},
            retrieval_log=result['log'],
            versions={'qa': QA_VERSION, 'validator': VALIDATOR_VERSION, 'prompt': PROMPT_VERSION, 'local_template': LOCAL_TEMPLATE_VERSION})

    # ---------- intents ----------
    def _claim(self, claim_type, text, *, subjects=(), evidence_ids=(), metric_code=None, value=None, unit=None, currency=None,
               period=None, scope=None, formula_id=None, inputs=()):
        digest = hashlib.sha256(f'{claim_type}|{text}|{",".join(evidence_ids)}|{",".join(inputs)}'.encode('utf-8')).hexdigest()[:16]
        return Claim(claim_id=f'claim_{digest}', run_id=self.context.run_id, claim_type=claim_type, text=text,
                     subject_ids=tuple(subjects), metric_code=metric_code, stated_value=value, unit=unit, currency=currency,
                     period=period, scope=scope, evidence_ids=tuple(evidence_ids), formula_id=formula_id, input_fact_ids=tuple(inputs))

    def _metric_answer(self, metric_codes, companies, periods, intent, *, transforms=('level',)):
        claims, facts, missing, notes = [], [], [], []
        if self.calculator is None:
            return claims, facts, ['本运行没有加载财务数据'], notes
        if not metric_codes:
            missing.append('未识别要比较的财务指标')
        if not companies:
            missing.append('未识别公司')
        if intent == 'comparison' and len(companies) < 2 and len(set(periods)) < 2 and transforms == ('level',):
            missing.append('比较至少需要两家公司')
        if not periods:
            periods = [p for p in self.context.report_periods if not p.endswith('H1')][-1:]
            notes.append(f'问题未指明期间，按研究配置的最近年度 {periods[0]} 计算' if periods else '问题未指明期间')
        if missing or not periods:
            return claims, facts, missing, notes
        from industry_finance.calculations import compare_companies
        scope = self.context.comparison_scope
        for code, transform in ((code, transform) for code in metric_codes for transform in transforms):
            meta = self.calculator.catalog.metric(code)
            currency = 'CNY' if transform == 'level' and self.calculator.catalog.unit_system(code).get('requires_currency') else None
            name = meta['name'] + {'level': '', 'yoy': '同比变化', 'qoq': '环比变化'}[transform]
            for period in periods:
                table = compare_companies(self.calculator, MetricRequest(company_ids=tuple(companies), metric_code=code,
                                                                         period=period, scope=scope, currency=currency), transform=transform)
                fact_id = f'fact_{code}_{period}' + ('' if transform == 'level' else '_' + transform)
                rows = [{k: r[k] for k in ('company_id', 'status', 'value', 'unit', 'currency', 'reason', 'formula_id', 'inputs_verified')} for r in table['rows']]
                for row, original in zip(rows, table['rows']):
                    row.update({k: original[k] for k in ('expression', 'inputs', 'base_period', 'current_value', 'base_value', 'change') if k in original})
                facts.append({'fact_id': fact_id, 'metric_code': code, 'name': name, 'period': period, 'scope': scope, 'transform': transform,
                              'rows': rows, 'ranking': table['ranking'] if len(companies) > 1 else None,
                              'ranking_reason': table['ranking_reason'] if len(companies) > 1 else '单公司展示，不作横向排名'})
                for row in table['rows']:
                    if row['status'] != 'computed':
                        continue
                    claims.append(self._claim('metric', f'{row["company_id"]} {period} {name} = {row["value"]} {row["unit"]}',
                                              subjects=(row['company_id'],), metric_code=code, value=row['value'], unit=row['unit'],
                                              currency=row['currency'], period=period, scope=scope, formula_id=row['formula_id'],
                                              inputs=tuple(sorted(i['metric_id'] for i in row['inputs']))))
                if not any(r['status'] == 'computed' for r in table['rows']):
                    notes.append(f'{name} {period}：没有可用的同口径计算结果，原因见各行')
        return claims, facts, missing, notes

    def _comparison_answer(self, question, codes, companies, periods):
        from industry_finance.calculations import comparison_delta
        if self.calculator is None:
            return [], [], ['本运行没有加载财务数据']
        periods = list(dict.fromkeys(periods))
        if len(companies) == 1 and len(periods) == 2:
            current, base = periods
            hint = re.search(r'(?:以|相较于?|相比于?|较|比)\s*' + PERIOD.pattern, question)
            if hint:
                base = parse_periods(hint.group(0))[0]
                current = next(p for p in periods if p != base)
            current_company = base_company = companies[0]
        elif len(companies) == 2 and len(periods) == 1:
            dictionary = self.store.dictionary
            def position(company):
                aliases = dictionary.aliases_of(company) if dictionary else (company,)
                return min((question.find(a) for a in aliases if a in question), default=len(question))
            current_company, base_company = sorted(companies, key=position)
            current = base = periods[0]
        else:
            return [], [], ['差额比较需要同公司两个明确期间，或两家公司同一明确期间；请明确比较两端']
        claims, facts = [], []
        for code in codes:
            row = comparison_delta(self.calculator, current_company, code, self.context.comparison_scope, current,
                                   base_company_id=base_company, base_period=base,
                                   relative=bool(re.search(r'增长率|增长幅度|百分比', question)))
            name = self.calculator.catalog.metric(code)['name'] + '变化（本期减基期）'
            facts.append({'fact_id': f'comparison_{code}_{current_company}_{current}_{base_company}_{base}',
                          'metric_code': code, 'name': name, 'period': row['period'], 'scope': self.context.comparison_scope,
                          'transform': 'comparison', 'rows': [row], 'ranking': None, 'ranking_reason': '两端比较不作排名'})
            if row['status'] == 'computed':
                subjects = tuple(dict.fromkeys((current_company, base_company)))
                claims.append(self._claim('metric', f'{current_company} {current} 相对 {base_company} {base} {name} = {row["value"]} {row["unit"]}',
                                          subjects=subjects, metric_code=code, value=row['value'], unit=row['unit'], currency=row['currency'],
                                          period=row['period'], scope=self.context.comparison_scope, formula_id=row['formula_id'],
                                          inputs=tuple(sorted(i['metric_id'] for i in row['inputs']))))
        return claims, facts, []

    def _relation_answer(self, question, companies, result):
        wanted = {t for t, cues in RELATION_TERMS.items() if any(c in question for c in cues)}
        claims, facts, notes = [], [], []
        rows = [r for r in result['relation_evidence'] if not wanted or r['relation_type'] in wanted]
        for row in rows:
            facts.append({'fact_id': row['relation_id'], **row})
            claims.append(self._claim('relation', f'{row["subject_id"]} {row["relation_type"]} {row["object_id"]}',
                                      subjects=(row['subject_id'],), inputs=(row['relation_id'],)))
        if not rows:
            notes.append('图谱中没有已审核的相关关系；以下仅为原文检索片段，未形成正式关系' if result['text_evidence'] else '图谱中没有已审核的相关关系')
        return claims, facts, [], notes

    def _text_claims(self, evidence, companies, claim_type):
        claims = []
        for item in evidence[:3]:
            text = ' '.join(item.text_or_value.split())
            from .report_builder import _excerpt
            snippet = risk_excerpt(text, 120) if claim_type == 'risk' else _excerpt(text, 120)
            subjects = tuple(sorted(set(companies) & set(self.store.chunks[item.chunk_id]['company_ids']))) if companies else ()
            claims.append(self._claim(claim_type, snippet, subjects=subjects, evidence_ids=(item.evidence_id,)))
        return claims

    # ---------- rendering / status ----------
    def _render(self, intent, claims, facts, missing, notes, evidence_status):
        lines = []
        if missing:
            lines.append('无法完整回答：' + '；'.join(missing) + '。')
        for fact in facts:
            if 'metric_code' in fact:
                lines.append(f'{fact["name"]}（{fact["period"]}，{fact["scope"]}）：')
                for row in fact['rows']:
                    value = f'{row["value"]} {row["unit"]}' if row['status'] == 'computed' else f'不可用（{row["status"]}：{row["reason"]}）'
                    lines.append(f'- {row["company_id"]}：{value}')
                    if fact.get('transform') == 'comparison':
                        lines.append(f'  基期：{row["base_company_id"]} {row["base_period"]}；公式：{row.get("expression") or "不可计算"}；输入：' + ', '.join(i['metric_id'] for i in row['inputs']))
                lines.append('  ' + ('排名：' + ' > '.join(r['company_id'] for r in fact['ranking']) if fact['ranking'] else f'不排名：{fact["ranking_reason"]}'))
            else:
                lines.append(f'- {fact["subject_id"]} {fact["relation_type"]} {fact["object_id"]}（{fact["review_status"]}）')
        text_claims = [c for c in claims if c.claim_type in {'text_fact', 'risk'}]
        if text_claims:
            lines.append('相关原文片段（检索相关性排序，是否回答问题需阅读原文判断）：' if intent != 'risk' else '包含风险表述的原文段落：')
            for i, claim in enumerate(text_claims, 1):
                lines.append(f'[{i}] {claim.text}…（{claim.evidence_ids[0]}，校验：{claim.check_status}）')
        elif intent not in {'metric', 'comparison'} and not facts:
            lines.append({'no_relevant_evidence': '资料不足：没有检索到相关内容。', 'weak_matches_only': '资料不足：只有弱相关片段，未展示。',
                          'requested_period_after_cutoff': '资料不足：所问期间晚于研究截止日。'}.get(evidence_status, '资料不足。'))
        lines += [f'注：{n}' for n in notes]
        return '\n'.join(lines)

    def _status(self, claims, missing, evidence_status, intent, facts):
        if missing:
            return 'missing_conditions'
        if evidence_status == 'requested_period_after_cutoff':
            return 'period_after_cutoff'
        if not claims:
            return 'insufficient'
        statuses = {c.check_status for c in claims}
        if 'failed' in statuses:
            return 'check_failed'
        structured = [c for c in claims if c.claim_type in {'metric', 'relation'}]
        if not structured:
            # Quotes exist and predate the cutoff; whether they answer the question is not machine-checked.
            return 'evidence_retrieved_unconfirmed'
        if {c.check_status for c in structured} <= {'passed'}:
            if any(r['status'] != 'computed' for f in facts if 'metric_code' in f for r in f['rows']):
                return 'partially_supported'
            return 'answered_checked'
        return 'partially_supported'

    # ---------- modes ----------
    def _execution(self, effective, model=None, cache_hit=False, reason=None, **extra):
        ctx = ExecutionContext(run_id=self.context.run_id, requested_mode=self.requested_mode, effective_mode=effective,
                               requested_model=self.llm.settings.model if self.llm else None, effective_model=model,
                               cache_hit=cache_hit, fallback_reason=reason)
        return {**ctx.to_dict(), **extra}

    def _maybe_llm(self, question, intent, evidence, facts, claims, local_answer, user_action):
        local = (local_answer, claims, None, [])
        if self.requested_mode == 'offline' or self.llm is None:
            reason = None if self.requested_mode == 'offline' else 'no model configured'
            return local[0], local[1], self._execution('local_template', reason=reason, generation='local_template'), []
        if self.requested_mode == 'demo_hybrid' and not user_action:
            return local[0], local[1], self._execution('local_template', reason='demo_hybrid requires an explicit user action', generation='local_template'), []
        rows = [{'id': e.evidence_id, 'text': e.text_or_value[:800]} for e in evidence]
        fact_rows = [{'fact_id': f['fact_id'], **{k: v for k, v in f.items() if k != 'fact_id'}} for f in facts]
        settings = self.llm.settings
        key, components = cache_key(run_id=self.context.run_id, query=question, intent=intent, filters=sorted(self.search.understand(question)['research_companies']),
                                    evidence_digest=evidence_digest(rows), model_id=settings.model, model_revision=settings.base_url,
                                    prompt_version=PROMPT_VERSION, generation_parameters=settings.generation_parameters(),
                                    generation_mode='cloud', validator_version=VALIDATOR_VERSION)
        if self.cache is not None:
            hit = self.cache.get(key, components)
            if hit is not None:
                answer, llm_claims, ok, _ = self._accept(hit['response'], rows, fact_rows, claims)
                if ok:
                    return answer, llm_claims, self._execution('cached', model=settings.model, cache_hit=True, cache_key=key,
                                                               generation=hit['generation']['mode'], generated_at=hit['stored_at']), hit['response']['follow_up_questions']
        if self.requested_mode == 'offline' or not self.llm.available():
            return local[0], local[1], self._execution('local_template', reason=f'credential {settings.api_key_env} not set; no validated cache entry', generation='local_template'), []
        started = time.perf_counter()
        try:
            response, meta = self.llm.complete(build_messages(question, intent, rows, fact_rows))
        except LLMError as exc:
            return local[0], local[1], self._execution('local_template', reason=f'model call failed: {exc}', generation='local_template',
                                                       attempts=getattr(exc, 'attempts', [])), []
        answer, llm_claims, ok, reason = self._accept(response, rows, fact_rows, claims)
        seconds = round(time.perf_counter() - started, 3)
        if not ok:
            return local[0], local[1], self._execution('local_template', reason=f'model output rejected: {reason}', generation='local_template',
                                                       llm_seconds=seconds, attempts=meta['attempts']), []
        if self.cache is not None:
            self.cache.put(key, components, response, {'mode': 'cloud', 'model': settings.model, **meta}, validated=True)
        return answer, llm_claims, self._execution('cloud', model=settings.model, cache_key=key, generation='cloud', llm_seconds=seconds,
                                                   model_reported=meta['model_reported'], response_id=meta['response_id'],
                                                   usage=meta['usage'], attempts=meta['attempts']), response['follow_up_questions']

    def _accept(self, response, rows, fact_rows, local_claims):
        """Model claims must cite only supplied IDs and pass the validator; metric text must quote program values."""
        allowed_evidence = {r['id'] for r in rows}
        allowed_facts = {f['fact_id'] for f in fact_rows}
        cited = set(response['citation_ids'])
        for claim in response['claims']:
            cited |= set(claim['citation_ids'])
            if set(claim['fact_ids']) - allowed_facts:
                return None, None, False, 'claim cites a fact ID that was not supplied'
        if cited - allowed_evidence:
            return None, None, False, 'citation outside the supplied evidence'
        metric_values = {format(c.stated_value.normalize(), 'f') for c in local_claims if c.claim_type == 'metric' and c.stated_value is not None}
        built = []
        for claim in response['claims']:
            claim_type = 'interpretation' if claim['claim_type'] == 'interpretation' else ('risk' if claim['claim_type'] == 'risk' else 'text_fact')
            if claim['claim_type'] in {'metric', 'relation'}:
                claim_type = 'text_fact'
            built.append(self.validator.validate(self._claim(claim_type, claim['text'], evidence_ids=tuple(claim['citation_ids']))))
        failed = [c for c in built if c.check_status == 'failed']
        if failed:
            return None, None, False, '; '.join(failed[0].issues)[:200]
        evidence_text = ' '.join(r['text'] for r in rows).replace(',', '')
        for number, _unit in numbers_in(response['answer']):
            if number not in metric_values and number not in evidence_text:
                return None, None, False, f'answer contains a number not in facts or evidence: {number}'
        # Program metric/relation claims are kept as the canonical checked set.
        canonical = [c for c in local_claims if c.claim_type in {'metric', 'relation'}]
        return response['answer'], canonical + built, True, None
