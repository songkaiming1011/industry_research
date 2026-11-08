"""Record process-cold and warm timings, corpus size, raw samples and p95."""
import argparse
import json
import math
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from industry_core.run_context import load_research_config, read_json
from industry_core.run_view import RunView
from industry_core.dashboard_service import DashboardData
from industry_core.schemas import SearchRequest


def sample(config, run_id, count):
    started = time.perf_counter()
    view = RunView(config['data_root'], run_id)
    data = DashboardData(view, companies=view.context.company_ids, periods=view.context.report_periods, cutoff=view.context.research_cutoff)
    data.config(config['config_path'])
    qa = data.qa(config, 'offline')
    initialization = time.perf_counter() - started
    questions = ['宁德时代主要产品有哪些？', '比亚迪有哪些风险？', '火星量子引擎合同编号是什么？', '宁德时代与比亚迪营业收入对比']
    rows = []
    for i in range(count):
        q = questions[i % len(questions)]
        t = time.perf_counter()
        found = qa.search.search(SearchRequest(query=q, top_k=5))
        search_seconds = time.perf_counter() - t
        t = time.perf_counter()
        answer = qa.answer(q)
        qa_seconds = time.perf_counter() - t
        t = time.perf_counter()
        report = data.report(qa, qa.calculator)
        report_seconds = time.perf_counter() - t
        rows.append({'sample': i + 1, 'question': q, 'search_seconds': search_seconds, 'qa_seconds': qa_seconds,
                     'report_seconds': report_seconds, 'evidence_ids': [e.evidence_id for e in found['text_evidence']],
                     'answer_status': answer.answer_status, 'execution': answer.to_dict()['execution'], 'report_id': report['report_id']})
    return {'initialization_seconds': initialization, 'samples': rows, 'documents': len(data.sources), 'chunks': len(data.chunks),
            'run_id': run_id, 'profile': view.context.acceptance_profile, 'model': view.context.embedding_model_id}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--config', required=True)
    p.add_argument('--run-id', required=True)
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--samples', type=int, default=20)
    p.add_argument('--cold-samples', type=int, default=3)
    p.add_argument('--worker', action='store_true')
    args = p.parse_args(argv)
    if args.samples < 1 or args.cold_samples < 1 or args.output.exists():
        p.error('Use positive sample counts and a fresh output path')
    config = load_research_config(args.config)
    # Both branches prohibit network access while still allowing local model inference.
    from unittest.mock import patch
    with patch('socket.socket.connect', side_effect=OSError('offline benchmark')):
        if args.worker:
            result = sample(config, args.run_id, 1)
        else:
            cold = []
            args.output.parent.mkdir(parents=True, exist_ok=True)
            for i in range(args.cold_samples):
                path = args.output.with_name(args.output.stem + f'.cold{i+1}.json')
                command = [sys.executable, '-X', 'utf8', __file__, '--worker', '--config', args.config, '--run-id', args.run_id, '--output', str(path)]
                started = time.perf_counter()
                run = subprocess.run(command, capture_output=True, text=True)
                if run.returncode:
                    with path.with_suffix('.failure.log').open('x', encoding='utf-8') as f:
                        f.write(run.stdout + '\n' + run.stderr)
                    print(json.dumps({'status': 'failed', 'cold_sample': i+1, 'exit_code': run.returncode}))
                    return run.returncode
                cold.append({'process_wall_seconds': time.perf_counter() - started, **read_json(path)})
            warm = sample(config, args.run_id, args.samples)
            stats = {}
            for key, budget in [('search_seconds', 1), ('qa_seconds', 3), ('report_seconds', 10)]:
                values = sorted(r[key] for r in warm['samples'])
                p95 = values[math.ceil(.95 * len(values)) - 1]
                stats[key] = {'n': len(values), 'p95_seconds': p95, 'median_seconds': statistics.median(values),
                              'budget_seconds': budget, 'within_budget': p95 <= budget}
            result = {'run_id': args.run_id, 'machine': {'platform': platform.platform(), 'processor': platform.processor(), 'logical_cpus': os.cpu_count(),
                                                       'python': sys.version, 'python_executable': sys.executable},
                      'cold_definition': 'Fresh Python process; OS disk cache not cleared.', 'cold': cold, 'warm': warm, 'warm_statistics': stats,
                      'reference_budget_scope': 'Approximately 50 documents / 300-800 chunks; measured corpus differs, no reference-scale acceptance claimed.'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    print(json.dumps({'status': 'measurements_saved', 'run_id': args.run_id, 'output': str(args.output)}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
