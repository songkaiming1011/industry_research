"""Read-only evidence for the partner overview; no model loading or network."""
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.run_context import code_manifest, read_json, file_hash
from industry_core.run_view import RunView


def main():
    output = Path(__file__).with_name('current_evidence.json')
    if output.exists():
        raise FileExistsError('Preserve previous evidence; use a new output location')
    source = code_manifest(ROOT)
    view = RunView(ROOT / 'data/industry', 'battery_offline_verify_001')
    payload = view.payload
    relations = payload('processed/relations.json')
    sources = payload('processed/sources.json')
    graph = payload('graphs/graph.json')
    report = payload('reports/report.json')
    extraction = payload('evaluation/extraction.json')
    stages = payload('logs/build_010.json')['events']
    phase = ROOT / 'docs/implementation_v2/offline_completion_20261029'
    audits = {name: read_json(phase / f'audit_{name}.json') for name in ('minimal', 'full')}
    expected = 'sha256:0df301981dcbb2939c6af62c116486d8be83e0d1f35cdf7db83431a6104ce27e'
    result = {
        'checked_at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
        'scope': 'read_only_code_and_snapshot_integrity_not_new_regression_or_human_acceptance',
        'code_version': source['code_version'],
        'code_matches_latest_verified': source['code_version'] == expected == view.context.code_version,
        'snapshot_digest': view.digest,
        'run_context': view.context.to_dict(),
        'artifact_count': len(view.manifest['artifacts']),
        'stages': stages,
        'acceptance_passed': payload('evaluation/acceptance.json')['passed'],
        'counts': {
            'sources': len(sources), 'source_types': dict(Counter(s['source_type'] for s in sources)),
            'chunks': len(payload('processed/chunks.json')),
            'sentences': len(payload('processed/evidence_sentences.json')),
            'graph_nodes': len(graph['nodes']), 'graph_edges': len(graph['edges']),
            'relation_statuses': dict(Counter(r['review_status'] for r in relations)),
            'relation_types': dict(Counter(r['relation_type'] for r in relations)),
            'inferred_relations': sum(r['inference_kind'] == 'inferred' for r in relations),
            'events': len(payload('processed/events.json')),
            'metric_facts': len(payload('processed/metrics.json')),
            'mapping_occurrences': len(payload('processed/entity_mapping_candidates.json')),
        },
        'report': {k: report[k] for k in ('report_id', 'state', 'acceptance_profile')},
        'extraction_status': extraction.get('status'),
        'extraction_summary_keys': list(extraction),
        'historical_profile_audits': {name: {'passed': value['passed'], 'gaps': value['gaps']} for name, value in audits.items()},
        'historical_batch_result': read_json(phase / 'batch_result.json'),
        'historical_handoff_verification': read_json(ROOT / 'docs/implementation_v2/human_handoff_20261030/verification.json'),
        'documents_referenced': [],
        'network_executed': False, 'regression_rerun': False, 'production_modified': False,
    }
    for relative in (
        'docs/方向一_AI辅助行业研究与公司竞争格局分析系统_详细方案.md',
        'docs/方向一_AI辅助行业研究与公司竞争格局分析系统_开发实施方案.md',
        'docs/方向一_AI辅助行业研究与公司竞争格局分析系统_完善修复与验收完整方案_V2.md',
        'docs/方向一_R1-R10未完成事项与后续执行方案_20261028.md',
        'docs/方向一_无需人工剩余开发核对_20261029.md',
        'docs/implementation_v2/README.md',
    ):
        result['documents_referenced'].append({'path': relative, 'sha256': file_hash(ROOT / relative)})
    assert result['code_matches_latest_verified']
    assert len(stages) == 10 and all(s['status'] == 'succeeded' for s in stages)
    assert result['acceptance_passed'] and result['counts']['sources'] == 33
    with output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(json.dumps({k: result[k] for k in ('code_matches_latest_verified', 'artifact_count', 'counts', 'report')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
