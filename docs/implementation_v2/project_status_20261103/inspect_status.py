"""Read-only status evidence: current source and selected published run artifacts."""
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.run_context import code_manifest, file_hash, read_json


def main():
    output = Path(__file__).with_name('current_status.json')
    if output.exists():
        raise FileExistsError('Preserve existing status evidence')
    run = ROOT / 'data/industry/runs/battery_offline_verify_001'
    context = read_json(run / 'run.json')
    manifest = read_json(run / 'artifact_manifest.json')
    if file_hash(run / 'run.json') != manifest['context_sha256']:
        raise ValueError('Frozen context changed')
    checked = []
    def payload(path):
        if file_hash(run / path) != manifest['artifacts'][path]['sha256']:
            raise ValueError('Selected artifact changed')
        envelope = read_json(run / path)
        if envelope['run_id'] != context['run_id']:
            raise ValueError('Cross-run artifact')
        checked.append(path)
        return envelope['payload']
    sources = payload('processed/sources.json')
    chunks = payload('processed/chunks.json')
    relations = payload('processed/relations.json')
    events = payload('processed/events.json')
    facts = payload('processed/metrics.json')
    graph = payload('graphs/graph.json')
    report = payload('reports/report.json')
    acceptance = payload('evaluation/acceptance.json')
    stages = payload('logs/build_010.json')['events']
    source = code_manifest(ROOT)['code_version']
    result = {
        'checked_at': datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(),
        'scope': 'read_only_source_identity_and_selected_artifact_hashes_not_full_regression',
        'code_version': source, 'source_matches_run': source == context['code_version'],
        'run_id': context['run_id'], 'profile': context['acceptance_profile'],
        'run_status': context['run_status'], 'research_cutoff': context['research_cutoff'],
        'cutoff_confirmation': 'not_confirmed_per_user_decision',
        'sources': len(sources), 'source_types': dict(Counter(r['source_type'] for r in sources)),
        'chunks': len(chunks), 'nodes': len(graph['nodes']), 'edges': len(graph['edges']),
        'relations': len(relations), 'human_approved_relations': sum(r['review_status'] == 'human_approved' for r in relations),
        'events': len(events), 'metric_facts': len(facts),
        'verified_metric_facts': sum(r.get('quality_status') == 'verified' for r in facts),
        'report_id': report['report_id'], 'report_state': report['state'],
        'acceptance_passed_for_frozen_profile': acceptance['passed'],
        'stages': stages, 'artifact_count': len(manifest['artifacts']), 'checked_artifacts': checked,
        'new_reranker_provider_exists': (ROOT / 'retrieval/reranker_provider.py').exists(),
        'new_evidence_bundle_module_exists': (ROOT / 'industry_reporting/evidence_bundle.py').exists(),
        'new_enhanced_report_module_exists': (ROOT / 'industry_reporting/enhanced_report.py').exists(),
        'regression_rerun': False, 'cloud_called': False, 'models_downloaded': False,
        'human_reviews_created': False, 'business_code_changed': False,
    }
    assert result['source_matches_run']
    assert len(stages) == 10 and all(r['status'] == 'succeeded' for r in stages)
    with output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(json.dumps({k: result[k] for k in ('source_matches_run', 'sources', 'chunks', 'relations', 'events', 'metric_facts', 'report_state')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
