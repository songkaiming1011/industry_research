"""Run new policy/report code over a historical snapshot; this is not a new pipeline run."""
import json
from pathlib import Path
import socket
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
def offline(*args, **kwargs):
    raise RuntimeError('Offline verification')
socket.socket.connect = offline
from industry_core.run_context import canonical_bytes, code_manifest, digest_bytes, load_research_config, within
from industry_core.run_view import RunView, run_digest
from industry_core.schemas import SourceDocument
from knowledge.entity_dictionary import CanonicalDictionary
from knowledge.event_extractor import extract_events
from knowledge.source_context import policy_candidates
from industry_reporting.stages import build_qa_engine
from industry_reporting.report_builder import ReportBuilder, report_to_dict
from industry_reporting.report_render import export_bundle

OUT = Path(__file__).parent / 'preview_real'


def main():
    if OUT.exists():
        raise RuntimeError('Use a fresh preview directory')
    config = load_research_config(ROOT / 'config/industry/battery_core_verification.json')
    view = RunView(config['data_root'], 'battery_core_verify_002')
    dictionary = CanonicalDictionary.load(within(config['data_root'], config['dictionary']), research_company_ids=view.context.company_ids)
    sources = {(s['document_id'], s['document_version']): SourceDocument.from_dict(s) for s in view.payload('processed/sources.json')}
    chunks = {c['chunk_id']: c for c in view.payload('processed/chunks.json')}
    sentences = view.payload('processed/evidence_sentences.json')
    issuer = {s.document_id: (s.company_ids[0] if s.source_type in {'annual_report', 'interim_disclosure'} else None) for s in sources.values()}
    events, evidence = extract_events(sentences, dictionary, issuer_by_document=issuer, sources_by_version=sources, chunks_by_id=chunks, run_id=view.context.run_id)
    policy_ids = {s.document_id for s in sources.values() if s.source_type == 'policy'}
    effects = []
    for sentence in sentences:
        if sentence['document_id'] in policy_ids:
            effects.extend(policy_candidates(sentence, dictionary, sources[(sentence['document_id'], sentence['document_version'])], chunks[sentence['chunk_id']])[0])
    engine = build_qa_engine(view, view.context.run_id, config, requested_mode='offline')
    builder = ReportBuilder(context=view.context, qa_engine=engine, graph_artifact=view.payload('graphs/graph.json'), events=events and [e.to_dict() for e in events], event_evidence=evidence)
    report = report_to_dict(builder.build())
    files, manifest = export_bundle(report)
    failed = [c for s in report['sections'] for c in s['claims'] if c['check_status'] == 'failed']
    result = {'scope': 'new_code_preview_of_old_snapshot_not_full_rebuild', 'run_id': view.context.run_id,
              'snapshot_source': view.context.code_version, 'execution_source': code_manifest(ROOT)['code_version'],
              'events': len(events), 'independent_policy_evidence': sum(e['document_id'] in policy_ids for e in evidence),
              'explicit_policy_effect_candidates': len(effects), 'failed_claims': len(failed),
              'policy_background_documents': sum(f.get('kind') == 'policy_background' for s in report['sections'] for f in s['facts']),
              'snapshot_unchanged': run_digest(view.data_root, view.context.run_id) == view.digest,
              'report_id': report['report_id'], 'profile': view.context.acceptance_profile, 'export_manifest': manifest}
    OUT.mkdir()
    for name, payload in [('result.json', result), ('events.json', [e.to_dict() for e in events]),
                          ('event_evidence.json', evidence), ('policy_effect_candidates.json', effects), ('report.json', report)]:
        with (OUT / name).open('x', encoding='utf-8') as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=1)
    for name, (_, content) in files.items():
        with (OUT / name).open('xb') as stream:
            stream.write(content)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if not failed and result['snapshot_unchanged'] and result['policy_background_documents'] == 8 else 1


if __name__ == '__main__':
    raise SystemExit(main())
