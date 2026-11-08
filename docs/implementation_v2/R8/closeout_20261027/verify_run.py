"""R8 收尾只读核查；不替代 R10 validate，不修改运行目录。"""
from __future__ import annotations

import base64
from collections import Counter
from datetime import datetime
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import socket
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from industry_core.date_policy import SHANGHAI, instant, publication_available
from industry_core.run_context import canonical_bytes, code_manifest, file_hash, read_json, within
from industry_core.schemas import Claim
from industry_core.snapshot_store import SnapshotStore
from industry_reporting.claim_validator import CanonicalStore, ClaimValidator, summarize
from industry_reporting.report_render import export_bundle


def deny_network(*args, **kwargs):
    raise OSError('R8 closeout: network disabled')


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.ids, self.links, self.resources = [], set(), [], []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append(tag)
        if 'id' in attrs:
            self.ids.add(attrs['id'])
        if 'href' in attrs:
            self.links.append(attrs['href'])
            if tag == 'link':
                self.resources.append(attrs['href'])
        for key in ('src', 'srcset'):
            if key in attrs:
                self.resources.append(attrs[key])


def main():
    socket.socket.connect = deny_network
    socket.create_connection = deny_network
    run_id = sys.argv[1] if len(sys.argv) > 1 else 'battery_r8_verify_002'
    output = Path(__file__).resolve().parent / f'verification_{run_id}.json'
    if output.exists():
        raise RuntimeError('Choose a fresh evidence directory; do not overwrite results')
    checks = []
    details = {}

    def check(name, condition, actual):
        checks.append({'name': name, 'passed': bool(condition), 'actual': actual})

    try:
        root = ROOT / 'data/industry'
        store = SnapshotStore(root)
        folder = store._staging(run_id)
        log = ROOT / f'docs/implementation_v2/R8/build_report_stage_{run_id.rsplit("_", 1)[1]}.log'
        exits = re.findall(r'^exit=(\d+)\s*$', log.read_text(encoding='utf-8', errors='replace'), re.M)
        check('build_process_exit', bool(exits) and exits[-1] == '0', exits)
        context, manifest = store._verify(folder, run_id)
        before = file_hash(folder / 'artifact_manifest.json')
        check('all_registered_artifact_hashes_and_binding', True, len(manifest['artifacts']))
        check('unpublished_building_run', context.run_status == 'building' and not (store.runs / run_id).exists(), context.run_status)

        def payload(name):
            return read_json(folder / name)['payload']

        expected = ['ingest', 'parse', 'extract', 'review', 'graph', 'finance', 'index', 'qa', 'report']
        logs = sorted(folder.glob('logs/build_*.json'))
        for index, path in enumerate(logs, 1):
            events = read_json(path)['payload']['events']
            check(path.name, events == [{'stage': name, 'status': 'succeeded'} for name in expected[:index]], events)
        check('nine_stage_logs_no_validate', len(logs) == 9 and not (folder / 'evaluation/acceptance.json').exists(), len(logs))
        frozen = payload('logs/source_manifest.json')
        current = code_manifest(ROOT)
        check('final_code_matches_run', frozen == current and frozen['code_version'] == context.code_version, context.code_version)
        report = payload('reports/report.json')
        summary = payload('logs/report_summary.json')
        check('report_binding_and_draft', report['run_id'] == run_id and report['state'] == 'draft', {'report_id': report['report_id'], 'state': report['state']})
        files, export_manifest = export_bundle(report)
        check('summary_matches_report_and_exports', all(summary[k] == v for k, v in export_manifest.items()) and summary['statistics'] == report['statistics'], summary)
        export_paths = sorted(folder.glob('reports/exports/*.json'))
        check('three_exports', len(export_paths) == len(files) == 3, [p.name for p in export_paths])
        exports = []
        for path in export_paths:
            obj = read_json(path)['payload']
            data = base64.b64decode(obj['content_base64'], validate=True)
            name = obj['name']
            import hashlib
            digest = hashlib.sha256(data).hexdigest()
            check('export:' + name, name in files and data == files[name][1] and obj['media_type'] == files[name][0]
                  and digest == obj['sha256'] == summary['files'][name]['sha256'] and bool(data)
                  and obj['report_id'] == report['report_id'] and report['report_id'].encode() in data and run_id.encode() in data,
                  {'name': name, 'sha256': digest, 'bytes': len(data)})
            exports.append({'name': name, 'sha256': digest, 'bytes': len(data)})
        md = next(data.decode() for name, (_, data) in files.items() if name.endswith('.md') and not name.endswith('_card.md'))
        definitions = re.findall(r'\[\^(\d+)\]:', md)
        used = set(re.findall(r'\[\^(\d+)\](?!:)', md))
        check('markdown_footnotes', bool(used) and used == set(definitions) and len(definitions) == len(set(definitions)), sorted(used))
        page = Page()
        page.feed(next(data.decode() for name, (_, data) in files.items() if name.endswith('.html')))
        check('html_offline_tables_and_anchors', 'script' not in page.tags and not page.resources and page.tags.count('table') >= 6
              and all(link[1:] in page.ids for link in page.links if link.startswith('#')), {'tables': page.tags.count('table'), 'svg': page.tags.count('svg'), 'resources': page.resources})

        sources = payload('processed/sources.json')
        chunks = payload('processed/chunks.json')
        chunk_map = {c['chunk_id']: c for c in chunks}
        source_map = {(s['document_id'], s['document_version']): s for s in sources}
        for source in sources:
            check('source_hash:' + source['document_id'], file_hash(within(root, source['local_path'])) == source['sha256'], source['sha256'])
        canonical = CanonicalStore(run_id=run_id, cutoff=context.research_cutoff, chunks=chunks, sources=sources)
        validator = ClaimValidator(canonical)
        claims = [Claim.from_dict(c) for s in report['sections'] for c in s['claims']]
        events = {e['event_id']: e for e in payload('processed/events.json')}
        event_evidence = {e['evidence_id']: e for e in payload('processed/event_evidence.json')}
        cited = set()
        evidence_rows = []
        event_quotes = []
        for section in report['sections']:
            for c in section['claims']:
                claim = Claim.from_dict(c)
                checked = validator.validate(claim)
                check('claim:' + claim.claim_id, checked.to_dict() == c and checked.check_status == 'passed', checked.to_dict())
                for eid in claim.evidence_ids:
                    chunk = canonical.chunk_for_evidence(eid)
                    check('claim_quote:' + claim.claim_id, chunk is not None and validator.check_quote(eid, claim.text)['status'] == 'passed', eid)
                    if chunk:
                        cited.add(chunk['chunk_id'])
            for evidence in section['evidence']:
                chunk = chunk_map[evidence['chunk_id']]
                source = source_map[(chunk['document_id'], chunk['document_version'])]
                locator = {'type': chunk['locator_type'], 'chunk_id': chunk['chunk_id'], 'paragraph_ids': chunk['paragraph_ids'][:20],
                           'physical_page_start': chunk['page_start'], 'physical_page_end': chunk['page_end']}
                check('displayed_evidence:' + evidence['evidence_id'], evidence['evidence_id'] == 'ev_' + chunk['chunk_id']
                      and evidence['document_id'] == chunk['document_id'] and evidence['document_version'] == chunk['document_version']
                      and evidence['locator'] == locator and evidence['published_at'] == source['published_at']
                      and evidence['available_at'] == chunk['available_at'] and evidence['source_url'] == (source['original_url'] or source['source_url'])
                      and evidence['quote'] in ' '.join(chunk['text'].split()), evidence)
                cited.add(chunk['chunk_id'])
                evidence_rows.append(evidence)
            if section['section_id'] == 'events_policy':
                for fact in section['facts']:
                    event = events[fact['event_id']]
                    check('event_fact:' + fact['event_id'], all(fact[k] == event[k] for k in
                          ('event_type', 'event_time', 'status', 'subject_ids', 'review_status', 'polarity'))
                          and instant(event['available_at']) <= instant(context.research_cutoff), fact)
                    for row in fact['evidence']:
                        original = event_evidence[row['evidence_id']]
                        chunk = chunk_map[row['chunk_id']]
                        check('event_quote:' + row['evidence_id'], row['evidence_id'] in event['evidence_ids']
                              and original['run_id'] == run_id and original['event_id'] == fact['event_id']
                              and row['chunk_id'] == original['chunk_id'] and row['document_id'] == original['document_id'] == chunk['document_id']
                              and original['document_version'] == chunk['document_version']
                              and row['quote'] in ' '.join(original['text'].split())
                              and ' '.join(original['text'].split()) in ' '.join(chunk['text'].split()), row)
                        cited.add(chunk['chunk_id'])
                        event_quotes.append(row)
        check('claim_statistics', summarize(claims) == report['statistics']['all_claims']
              and summarize([c for c in claims if c.claim_type == 'metric']) == report['statistics']['key_number_claims'], report['statistics'])

        import pymupdf
        documents, pages = {}, {}
        try:
            for cid in sorted(cited):
                chunk = chunk_map[cid]
                source = source_map[(chunk['document_id'], chunk['document_version'])]
                check('cutoff:' + cid, chunk['run_id'] == run_id and instant(chunk['available_at']) <= instant(context.research_cutoff)
                      and publication_available(source['published_at'], source['date_precision']) <= instant(chunk['available_at']), chunk['available_at'])
                key = (source['document_id'], source['document_version'])
                if key not in documents:
                    documents[key] = pymupdf.open(within(root, source['local_path']))
                restored = []
                for part in chunk['locator']['parts']:
                    page_key = (*key, part['physical_page'])
                    if page_key not in pages:
                        pages[page_key] = {int(b[5]): b for b in documents[key][part['physical_page'] - 1].get_text('blocks', sort=True) if b[6] == 0}
                    block = pages[page_key][part['block_id']]
                    if list(block[:4]) != part['bbox']:
                        raise ValueError('PDF block coordinates differ')
                    restored.append(block[4].strip()[part['char_start']:part['char_end']])
                text = '\n'.join(restored)
                check('original_pdf_locator:' + cid, text == chunk['text'] and hashlib.sha256(text.encode()).hexdigest() == chunk['content_hash'],
                      {'document_id': chunk['document_id'], 'physical_pages': sorted({p['physical_page'] for p in chunk['locator']['parts']})})
        finally:
            for document in documents.values():
                document.close()
        risk = next(s for s in report['sections'] if s['section_id'] == 'risks')
        risks = [c['text'] for c in risk['claims']]
        risk_by_evidence = {eid: c['text'] for c in risk['claims'] for eid in c['evidence_ids']}
        for row in risk['evidence']:
            check('exported_risk_matches_checked_claim:' + row['evidence_id'], row['quote'] == risk_by_evidence.get(row['evidence_id']),
                  {'quote': row['quote'], 'checked_claim': risk_by_evidence.get(row['evidence_id'])})
        for text in risks:
            check('concrete_risk_excerpt', bool(re.match(r'\s*(?:[（(]?[一二三四五六七八九十\d]{1,3}[)）、.]|[①-⑩])?\s*[一-鿿]{2,12}风险[：:\s]', text))
                  and '是否存在' not in text and len(text) > 40 and '应对措施' not in text[:15], text)
        check('distinct_risks', bool(risks) and len({t[:40] for t in risks}) == len(risks), risks)
        check('run_manifest_unchanged_by_audit', file_hash(folder / 'artifact_manifest.json') == before, before)
        details = {'run_id': run_id, 'report_id': report['report_id'], 'research_cutoff': context.research_cutoff,
                   'profile': context.acceptance_profile, 'sources': len(sources), 'chunks': len(chunks),
                   'metrics': len(payload('processed/metrics.json')), 'claims': len(claims), 'claim_types': dict(Counter(c.claim_type for c in claims)),
                   'displayed_text_evidence': len(evidence_rows), 'all_cited_unique_chunks': len(cited), 'cited_pdf_pages': len(pages),
                   'event_quote_references': len(event_quotes),
                   'risks': risks, 'exports': exports, 'statistics': report['statistics'], 'code_version': context.code_version}
    except Exception as exc:
        check('audit_execution', False, type(exc).__name__)
    result = {'checked_at': datetime.now(SHANGHAI).isoformat(), 'scope': 'R8 closeout; not R10 acceptance',
              'network': 'disabled', 'checks': checks, 'details': details, 'passed': bool(checks) and all(c['passed'] for c in checks)}
    with output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(json.dumps({'passed': result['passed'], 'checks': len(checks), 'failures': [c['name'] for c in checks if not c['passed']], 'output': str(output)}, ensure_ascii=False))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
