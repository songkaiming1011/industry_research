"""Read current task inputs and implementation presence; never create human decisions."""
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.run_context import load_research_config, read_json
from industry_core.run_view import RunView


def main():
    config = load_research_config(ROOT / 'docs/协作本机验证配置.json')
    view = RunView(config['data_root'], 'battery_offline_verify_001')
    graph = view.payload('graphs/graph.json')
    relations = view.payload('processed/relations.json')
    report = view.payload('reports/report.json')
    proposed = ['retrieval/reranker_provider.py', 'industry_reporting/evidence_bundle.py',
                'industry_core/enhancement_session.py', 'industry_reporting/enhanced_report.py',
                'industry_evaluation/enhancement.py']
    result = {'basis_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip(),
              'run_id': view.context.run_id, 'profile': view.context.acceptance_profile,
              'run_status': view.context.run_status, 'sources': len(view.payload('processed/sources.json')),
              'chunks': len(view.payload('processed/chunks.json')), 'graph_nodes': len(graph['nodes']),
              'relations': len(relations), 'relation_statuses': dict(Counter(r['review_status'] for r in relations)),
              'events': len(view.payload('processed/events.json')), 'metrics_in_snapshot': len(view.payload('processed/metrics.json')),
              'report_state': report['state'], 'proposed_files_present': {p: (ROOT / p).is_file() for p in proposed},
              'live_metric_counts': {}, 'question_sets': {}}
    for relative in ('financials/battery_metrics_v1.json', 'financials/human_handoff_20261030/metrics.json'):
        result['live_metric_counts'][relative] = len(read_json(Path(config['data_root']) / relative)['metrics'])
    for split in ('development', 'acceptance'):
        path = Path(config['data_root']) / 'labels/offline_completion_20261029' / (split + '_questions.json')
        rows = read_json(path)['questions']
        result['question_sets'][split] = {'questions': len(rows), 'label_statuses': dict(Counter(r.get('label_status', 'unlabeled') for r in rows))}
    catalog = read_json(Path(config['data_root']) / config['metric_catalog'])
    result['first_batch_metric_codes'] = [r['metric_code'] for r in catalog['metrics'] if r['first_batch']]
    result['not_performed'] = ['new business build', 'test rerun', 'human annotation', 'online call', 'model download']
    output = Path(__file__).parent / 'current_task_basis.json'
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
