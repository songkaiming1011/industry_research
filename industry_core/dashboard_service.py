"""Run-bound dashboard queries; no UI, source writes or implicit model calls."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from .date_policy import instant, publication_available, tightened_cutoff
from .errors import GateError, InputError, IntegrityError
from .run_context import file_hash, load_research_config, read_json, within
from .schemas import MetricFact


class DashboardData:
    def __init__(self, view, *, companies, cutoff, periods):
        if not companies or set(companies) - set(view.context.company_ids):
            raise InputError('Select companies within the run scope')
        if not periods or set(periods) - set(view.context.report_periods):
            raise InputError('Select periods within the run scope')
        self.view = view
        self.context = replace(view.context, company_ids=tuple(companies), report_periods=tuple(periods),
                               research_cutoff=tightened_cutoff(view.context.research_cutoff, cutoff).isoformat())
        self.companies, self.periods = tuple(companies), tuple(periods)
        self.cutoff = self.context.research_cutoff
        self._chunks = self._sources = None

    @property
    def chunks(self):
        if self._chunks is None:
            self._chunks = {c['chunk_id']: c for c in self.view.payload('processed/chunks.json')}
        return self._chunks

    @property
    def sources(self):
        if self._sources is None:
            self._sources = {(s['document_id'], s['document_version']): s for s in self.view.payload('processed/sources.json')}
        return self._sources

    def available_chunk(self, chunk_id):
        chunk = self.chunks.get(chunk_id)
        return chunk is not None and instant(chunk['available_at']) <= instant(self.cutoff)

    def graph(self):
        from knowledge.graph_queries import IndustryGraph
        artifact = deepcopy(self.view.payload('graphs/graph.json'))
        for edge in artifact['edges']:
            edge['evidence'] = [q for q in edge['evidence'] if self.available_chunk(q['chunk_id'])]
        artifact['edges'] = [e for e in artifact['edges'] if e['evidence'] and instant(e['available_at']) <= instant(self.cutoff)]
        artifact['research_cutoff'] = self.cutoff
        artifact['research_company_ids'] = list(self.companies)
        if self.cutoff != self.view.context.research_cutoff:
            artifact['centrality'] = {k: {'status': 'insufficient', 'values': {}, 'note': '截止收紧后未重算中心性'} for k in artifact['centrality']}
        return IndustryGraph(artifact)

    def events(self, *, types=(), subjects=(), start=None, end=None):
        from knowledge.source_context import event_scope
        evidence = {e['evidence_id']: e for e in self.view.payload('processed/event_evidence.json') if self.available_chunk(e['chunk_id'])}
        entity_types = {e['entity_id']: e['entity_type'] for e in self.view.payload('processed/entities.json')}
        rows = []
        for event in self.view.payload('processed/reviewed_events.json' if self.view.has('processed/reviewed_events.json') else 'processed/events.json'):
            if event['review_status'] == 'rejected':
                continue
            in_scope, note = event_scope(event, evidence, self.sources, self.companies, entity_types)
            if instant(event['available_at']) > instant(self.cutoff) or not in_scope:
                continue
            if types and event['event_type'] not in types or subjects and not (set(event['subject_ids']) | set(event.get('affected_ids', ()))) & set(subjects):
                continue
            day = (event.get('event_time') or '')[:10]
            if start and day < start or end and day > end:
                continue
            refs = [eid for eid in event['evidence_ids'] if eid in evidence]
            if refs:
                if any(evidence[eid].get('date_basis') == 'source_publication_not_enactment_or_effective_date' for eid in refs):
                    note += '；此时间为来源公开可用日期，不是成文/生效日期'
                rows.append({**event, 'evidence_ids': refs, 'scope_note': note})
        return sorted(rows, key=lambda e: (e.get('event_time') or '', e['event_id'])), evidence

    def config(self, path):
        config = load_research_config(path)
        if Path(config['data_root']).resolve() != self.view.data_root:
            raise InputError('研究配置的数据目录与所选运行不一致')
        ctx = self.view.context
        for field in ('industry_id', 'company_ids', 'research_cutoff', 'comparison_scope', 'embedding_model_id', 'embedding_revision'):
            left, right = config[field], getattr(ctx, field)
            if field == 'company_ids':
                left, right = tuple(left), tuple(right)
            if left != right:
                raise InputError(f'研究配置与运行冻结字段不一致：{field}')
        if file_hash(within(config['data_root'], config['dictionary'])) != ctx.dictionary_hash:
            raise IntegrityError('Entity dictionary differs from the frozen run')
        catalog_hash = self.view.payload('processed/metric_catalog.json')['catalog_sha256']
        if file_hash(within(config['data_root'], config['metric_catalog'])) != catalog_hash:
            raise IntegrityError('Metric catalog differs from the frozen run')
        return config

    def calculator(self, config):
        from industry_finance.metric_catalog import MetricCatalog
        from industry_finance.calculations import Calculator, FactIndex
        catalog = MetricCatalog.load(within(config['data_root'], config['metric_catalog']))
        facts = [MetricFact.from_dict(m) for m in self.view.payload('processed/metrics.json')]
        return Calculator(FactIndex(facts, catalog, cutoff=self.cutoff))

    def scores(self, calculator, period):
        from industry_finance.competitive_score import research_scores
        from industry_finance.stages import SCORE_CONFIG
        saved = self.view.payload('processed/research_scores.json')
        if file_hash(SCORE_CONFIG) != saved['score_config_sha256']:
            raise IntegrityError('Score configuration differs from the frozen run')
        return research_scores(calculator, read_json(SCORE_CONFIG), company_ids=self.companies, period=period,
                               scope=self.context.comparison_scope, currency='CNY')

    def qa(self, config, mode):
        from industry_reporting.stages import build_qa_engine
        return build_qa_engine(self.view, self.context.run_id, config, requested_mode=mode, context=self.context)

    def report(self, engine, calculator):
        from industry_reporting.report_builder import ReportBuilder, report_to_dict
        events, evidence = self.events()
        scores = [self.scores(calculator, period) for period in self.periods]
        builder = ReportBuilder(context=self.context, qa_engine=engine, graph_artifact=self.graph().artifact,
                                events=events, event_evidence=evidence.values(), score_tables=scores)
        return report_to_dict(builder.build(companies=self.companies, periods=self.periods))


def selected_object(figure, selection):
    """Resolve official Plotly point indices against the actual trace, never arbitrary client IDs."""
    points = selection.get('selection', {}).get('points', [])
    for point in reversed(points):
        curve = point.get('curve_number', point.get('curveNumber'))
        index = point.get('point_index', point.get('pointIndex'))
        if not isinstance(curve, int) or not isinstance(index, int) or not 0 <= curve < len(figure.data):
            continue
        trace = figure.data[curve]
        if trace.customdata is not None and 0 <= index < len(trace.customdata):
            return ('relation' if trace.name == 'relations' else 'entity'), trace.customdata[index]
    return None
