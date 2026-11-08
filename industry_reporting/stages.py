"""V2 qa stage and run-scoped QA engine construction."""
from __future__ import annotations

from pathlib import Path

from industry_core.run_context import read_json, within
from industry_core.schemas import MetricFact

from .claim_validator import CanonicalStore
from .llm_cache import LLMCache
from .llm_client import OpenAICompatibleClient, settings_from_config
from .qa_engine import ResearchQAEngine

REPO = Path(__file__).resolve().parents[1]
QA_QUESTIONS = REPO / 'config/industry/qa_questions_v1.json'


def _payload(store, run_id, relative):
    if hasattr(store, 'read_payload'):
        return store.read_payload(run_id, relative)
    return read_json(store._staging(run_id) / relative)['payload']


def build_qa_engine(store, run_id, config, *, requested_mode=None, cache_dir=None, context=None):
    from industry_finance.calculations import Calculator, FactIndex
    from industry_finance.metric_catalog import MetricCatalog
    from retrieval.stages import _dictionary, load_engine
    context = context or (store.context if hasattr(store, 'read_payload') else store.building_context(run_id))
    search = load_engine(store, run_id, config, context=context)
    catalog = MetricCatalog.load(within(config['data_root'], config['metric_catalog']))
    facts = [MetricFact.from_dict(m) for m in _payload(store, run_id, 'processed/metrics.json')]
    calculator = Calculator(FactIndex(facts, catalog, cutoff=context.research_cutoff))
    validator_store = CanonicalStore(run_id=run_id, cutoff=context.research_cutoff, chunks=search.chunks,
                                     sources=_payload(store, run_id, 'processed/sources.json'),
                                     relations=_payload(store, run_id, 'processed/relations.json'),
                                     relation_evidence=_payload(store, run_id, 'processed/relation_evidence.json'),
                                     calculator=calculator, dictionary=_dictionary(config, context))
    settings = settings_from_config(config)
    client = OpenAICompatibleClient(settings) if settings else None
    # LLM results live outside the immutable snapshot and reference the run_id.
    cache = LLMCache(cache_dir or Path(config['data_root']) / 'llm_cache' / run_id) if client else None
    return ResearchQAEngine(context=context, search_engine=search, validator_store=validator_store, calculator=calculator,
                            llm_client=client, llm_cache=cache, requested_mode=requested_mode or context.build_mode)


def qa_stage(context, config, store):
    """Answer the frozen QA question set offline; necessary failures raise."""
    engine = build_qa_engine(store, context.run_id, config, requested_mode='offline')
    questions = read_json(QA_QUESTIONS)['questions']
    answers = [engine.answer(q['question']).to_dict() | {'question_id': q['question_id']} for q in questions]
    store.write_artifact(context.run_id, 'qa/answers.json', {'question_set': read_json(QA_QUESTIONS)['question_set_version'], 'answers': answers}, artifact_type='qa_answers')
    store.write_artifact(context.run_id, 'logs/qa_summary.json', {
        'questions': len(answers), 'by_status': _count(a['answer_status'] for a in answers), 'by_intent': _count(a['intent'] for a in answers),
        'effective_modes': _count(a['execution']['effective_mode'] for a in answers),
        'claims': _count(c['check_status'] for a in answers for c in a['claims']),
        'p95_total_ms': sorted(a['timings_ms']['total'] for a in answers)[max(0, int(len(answers) * 0.95) - 1)] if answers else None,
    }, artifact_type='qa_summary')
    return {'status': 'succeeded'}


def build_report(store, run_id, config):
    from .report_builder import ReportBuilder, report_to_dict
    qa = build_qa_engine(store, run_id, config, requested_mode='offline')
    builder = ReportBuilder(context=qa.context, qa_engine=qa, graph_artifact=_payload(store, run_id, 'graphs/graph.json'),
                            events=_payload(store, run_id, 'processed/reviewed_events.json' if
                                            (store.has('processed/reviewed_events.json') if hasattr(store, 'has') else
                                             (store._staging(run_id) / 'processed/reviewed_events.json').is_file()) else 'processed/events.json'),
                            event_evidence=_payload(store, run_id, 'processed/event_evidence.json'),
                            score_tables=_payload(store, run_id, 'processed/research_scores.json')['periods'])
    return report_to_dict(builder.build())


def report_stage(context, config, store):
    """Structured report + MD/HTML/card from the same object; exports are registered artifacts."""
    import base64
    from .report_render import export_bundle
    report = build_report(store, context.run_id, config)
    files, manifest = export_bundle(report)
    store.write_artifact(context.run_id, 'reports/report.json', report, artifact_type='report')
    for name, (media, data) in files.items():
        store.write_artifact(context.run_id, f'reports/exports/{name}.json', {'report_id': report['report_id'], 'name': name, 'media_type': media,
                                                                            'sha256': manifest['files'][name]['sha256'], 'content_base64': base64.b64encode(data).decode('ascii')},
                             artifact_type='report_export')
    store.write_artifact(context.run_id, 'logs/report_summary.json', {**manifest, 'state': report['state'], 'state_reason': report['state_reason'],
                                                                      'statistics': report['statistics'], 'pending_items': len(report['pending_items'])},
                         artifact_type='report_summary')
    return {'status': 'succeeded'}


def _count(values):
    out = {}
    for value in values:
        out[value] = out.get(value, 0) + 1
    return dict(sorted(out.items()))
