"""Run R6 exit probes and three baselines on one run's index; writes raw per-query results.

No relevance labels are invented: the dev question set is reported as not evaluated until labeled.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from industry_core.run_context import load_research_config, read_json  # noqa: E402
from industry_core.schemas import SearchRequest  # noqa: E402
from industry_core.snapshot_store import SnapshotStore  # noqa: E402
from retrieval.search_engine import evaluate  # noqa: E402
from retrieval.stages import load_engine  # noqa: E402

BASELINES = {'bm25': ('bm25',), 'semantic': ('semantic',),
             'hybrid': ('bm25', 'semantic', 'entity_match', 'source_quality', 'time_relevance')}


def _row(result):
    return [{'chunk_id': e.chunk_id, 'document_id': e.source_ref.document_id, 'pages': [e.source_ref.locator.get('physical_page_start'), e.source_ref.locator.get('physical_page_end')],
             'available_at': e.source_ref.available_at, 'match_reason': e.match_reason, 'score_details': dict(e.score_details),
             'text': e.text_or_value[:160]} for e in result['text_evidence']]


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--questions', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    config = load_research_config(args.config)
    store = SnapshotStore(config['data_root'])
    started = time.perf_counter()
    engine = load_engine(store, args.run_id, config)
    load_seconds = time.perf_counter() - started
    chunks = {c['chunk_id']: c for c in engine.chunks}
    probes = {}

    def run(name, request, **kwargs):
        result = engine.search(request, **kwargs)
        probes[name] = {'request': request.to_dict(), 'evidence_status': result['evidence_status'], 'log': result['log'], 'results': _row(result)}
        return result

    alias = {q: run(f'alias:{q}', SearchRequest(query=q, top_k=5)) for q in ('宁德时代 主要产品', 'CATL 主要产品', '300750 主要产品')}
    cutoff_probe = run('cutoff:2024-06-30', SearchRequest(query='宁德时代 年度报告 营业收入', cutoff='2024-06-30', top_k=10))
    combined = run('filters:combined', SearchRequest(query='储能电池 出货量', company_ids=('EVE', 'GOTION'), source_types=('interim_disclosure',), cutoff='2024-12-31', top_k=10))
    no_answer = run('no_answer', SearchRequest(query='火星基地 量子引擎 中标', top_k=5))
    checks = {
        'alias_same_company': all(r['log']['understanding']['research_companies'] == ['CATL'] and r['text_evidence']
                                  and all('CATL' in chunks[e.chunk_id]['company_ids'] for e in r['text_evidence']) for r in alias.values()),
        'cutoff_no_late_disclosure': all(e.source_ref.available_at <= '2024-06-30T23:59:59.999999+08:00' for e in cutoff_probe['text_evidence']),
        'combined_filters': all(set(chunks[e.chunk_id]['company_ids']) & {'EVE', 'GOTION'} and e.source_ref.available_at <= '2024-12-31T23:59:59.999999+08:00'
                                and engine.sources[(chunks[e.chunk_id]['document_id'], chunks[e.chunk_id]['document_version'])]['source_type'] == 'interim_disclosure'
                                for e in combined['text_evidence']) and bool(combined['text_evidence']),
        'components_present': all({'bm25_raw', 'bm25_norm', 'semantic_cosine', 'semantic_norm', 'entity_match', 'source_quality', 'time_relevance', 'final_score'}
                                  <= set(e.score_details) for r in alias.values() for e in r['text_evidence']),
        'no_answer_not_sufficient': no_answer['evidence_status'] != 'relevant_candidates',
        'semantic_active': engine.provider.is_semantic,
    }
    questions = read_json(args.questions)['questions']
    baselines, latency = {}, {}
    for name, components in BASELINES.items():
        timings, rows = [], []
        for question in questions:
            request = SearchRequest(query=question['query'], company_ids=tuple(question.get('company_ids', ())), top_k=5)
            t = time.perf_counter()
            result = engine.search(request, components=components)
            timings.append(time.perf_counter() - t)
            rows.append({'question_id': question['question_id'], 'query': question['query'], 'evidence_status': result['evidence_status'], 'results': _row(result)})
        timings.sort()
        latency[name] = {'n': len(timings), 'median_ms': round(statistics.median(timings) * 1000, 1), 'p95_ms': round(timings[max(0, int(len(timings) * 0.95) - 1)] * 1000, 1), 'max_ms': round(timings[-1] * 1000, 1)}
        baselines[name] = {'evaluation': evaluate(engine, questions, components=components), 'per_question': rows}
    report = {'run_id': args.run_id, 'provider': engine.provider.descriptor, 'chunks': len(engine.chunks), 'engine_load_seconds': round(load_seconds, 2),
              'checks': checks, 'latency': latency, 'probes': probes, 'baselines': baselines}
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    print(json.dumps({'checks': checks, 'latency': latency, 'engine_load_seconds': report['engine_load_seconds'],
                      'evaluation_status': {k: v['evaluation']['status'] for k, v in baselines.items()}}, ensure_ascii=False))
    return 0 if all(checks.values()) else 1


if __name__ == '__main__':
    sys.exit(main())
