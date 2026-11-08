"""Offline reference discovery only; never registers a new external source."""
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from industry_core.date_policy import instant
from industry_core.run_context import read_json

run = ROOT / 'data/industry/runs/battery_followup_verify_006'
context = read_json(run / 'run.json')
sentences = read_json(run / 'processed/evidence_sentences.json')['payload']
chunks = {c['chunk_id']: c for c in read_json(run / 'processed/chunks.json')['payload']}
titles = re.compile(r'《[^》\n]{3,100}》|GB\s*(?:/T\s*)?\d{3,6}(?:[.\-—]\d{1,4})?')
keywords = ('新能源', '动力电池', '蓄电池', '锂', '储能', '碳', '再生', '回收', '能源')
candidates = {}
for sentence in sentences:
    if instant(chunks[sentence['chunk_id']]['available_at']) > instant(context['research_cutoff']):
        continue
    for match in titles.finditer(sentence['text']):
        title = match.group()
        if not any(k in (title if title.startswith('《') else sentence['text']) for k in keywords):
            continue
        key = ''.join(title.split())
        entry = candidates.setdefault(key, {'reference_text': title, 'official_source_url': None,
            'official_publication_date': None, 'official_version': None,
            'status': 'candidate_only_official_source_not_collected', 'issuer_evidence': []})
        if len(entry['issuer_evidence']) < 2:
            entry['issuer_evidence'].append(sentence)
result = {'source_run': context['run_id'], 'research_cutoff': context['research_cutoff'], 'cutoff_confirmed': False,
          'network_access_executed': False, 'sources_registered': 0,
          'limitation': 'Issuer references do not establish official publication time, authoritative version or licence.',
          'candidates': [candidates[k] for k in sorted(candidates)]}
with (OUT / 'policy_source_candidates.json').open('x', encoding='utf-8') as stream:
    json.dump(result, stream, ensure_ascii=False, indent=1)
print(json.dumps({'candidates': len(candidates), 'network_access_executed': False, 'sources_registered': 0}))
