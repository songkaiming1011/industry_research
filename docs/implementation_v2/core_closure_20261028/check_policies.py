"""Real archived-policy behavior checks, without human quality scores."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from industry_core.run_view import RunView
from industry_core.run_context import read_json, load_research_config, file_hash
from industry_core.date_policy import instant
from industry_core.schemas import SourceDocument, Chunk, SearchRequest
from ingestion.document_processor import resolve_chunk_source
from retrieval.stages import load_engine


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    config = load_research_config(ROOT / 'config/industry/battery_core_verification.json')
    view = RunView(config['data_root'], args.run_id)
    sources = {s['document_id']: s for s in view.payload('processed/sources.json')}
    chunks = view.payload('processed/chunks.json')
    checks = []
    def check(name, value):
        checks.append({'check': name, 'passed': bool(value)})
    policies = {k: s for k, s in sources.items() if s['source_type'] == 'policy'}
    check('eight_distinct_policy_bodies_33_total', len(policies) == 8 and len(sources) == 33)
    check('no_standard_metadata_or_later_tax_page_in_corpus', 'POL_BATTERY_STANDARD_2025' not in sources
          and not any('fgk.chinatax.gov.cn' in s['source_url'] for s in sources.values()))
    for identity, source in policies.items():
        rows = [c for c in chunks if c['document_id'] == identity]
        check(identity + ':industry_background_no_issuer', source['company_ids'] == [])
        check(identity + ':source_hash', file_hash(Path(config['data_root']) / source['local_path']) == source['sha256'])
        check(identity + ':nonempty_actual_body_and_cutoff', rows and all(instant(c['available_at']) <= instant(view.context.research_cutoff) for c in rows))
        for side, chunk in (('first', rows[0]), ('last', rows[-1])):
            restored = resolve_chunk_source(Chunk.from_dict(chunk), SourceDocument.from_dict(source), view.context, data_root=config['data_root'])
            check(identity + ':exact_locator_roundtrip_' + side, restored == chunk['text'])
        if source['media_type'] == 'text/html':
            check(identity + ':scoped_article_excludes_site_footer', all('京ICP备' not in c['text'] and '版权所有' not in c['text'] for c in rows))
    registry = read_json(Path(config['data_root']) / 'sources/source_versions.json')['versions']
    before = read_json(OUT / 'network/source_versions.before.json')['versions']
    check('old_source_registry_entries_unchanged', all(registry.get(k) == v for k, v in before.items()))
    engine = load_engine(view, args.run_id, config)
    query = SearchRequest(query='新型储能并网和调度运用', source_types=('policy',), top_k=10)
    found = engine.search(query)
    evidence = found['text_evidence']
    check('policy_source_filter_real_retrieval_nonempty', bool(evidence))
    check('policy_source_filter_no_issuer_leak', all(e.source_ref.document_id in policies for e in evidence))
    check('policy_targets_not_financial_table', view.payload('processed/metrics.json') == [])
    check('candidate_policy_relations_not_human_approved', all(r['review_status'] != 'human_approved' for r in view.payload('processed/relations.json')))
    packet = view.payload('evaluation/question_answers.json')
    check('twenty_actual_scoped_question_answers', len(packet['records']) == 20)
    for row in packet['records']:
        if row['question']['question_id'] == 'acc_006':
            check('same_company_two_periods_not_rejected_for_company_count', '比较至少需要两家公司' not in row['answer']['missing_conditions'])
    result = {'passed': all(c['passed'] for c in checks), 'run_id': args.run_id, 'checks': checks,
              'policy_query_evidence': [e.to_dict() for e in evidence], 'human_semantic_evaluation': 'not_performed'}
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=1)
    print(json.dumps({'passed': result['passed'], 'checks': len(checks), 'failed': [c['check'] for c in checks if not c['passed']]}))
    return 0 if result['passed'] else 1


if __name__ == '__main__': raise SystemExit(main())
