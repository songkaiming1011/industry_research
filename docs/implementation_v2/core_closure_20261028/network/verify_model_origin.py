"""Compare existing local bytes with official metadata for the pinned revision; no model writes."""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from industry_core.date_policy import SHANGHAI
from industry_core.run_context import read_json, file_hash

model = ROOT / 'data/industry/models/bge-small-zh-v1.5'
local = read_json(model / 'model_manifest.json')
official = read_json(OUT / 'hf_revision.json')
if official['id'] != local['model_id'] or official['sha'] != local['revision']:
    raise RuntimeError('Official model identity/revision mismatch')
files = {r['rfilename']: r for r in official['siblings']}
records = []
for name, expected in local['files'].items():
    content = (model / name).read_bytes()
    entry = files[name]
    if entry.get('lfs'):
        algorithm, actual, wanted = 'sha256', hashlib.sha256(content).hexdigest(), entry['lfs']['sha256']
    else:
        algorithm = 'git_blob_sha1'
        actual = hashlib.sha1(b'blob ' + str(len(content)).encode('ascii') + b'\0' + content).hexdigest()
        wanted = entry['blobId']
    records.append({'file': name, 'algorithm': algorithm, 'local_object_hash': actual, 'official_object_hash': wanted,
                    'local_sha256': hashlib.sha256(content).hexdigest(),
                    'matches': actual == wanted and len(content) == entry['size'] and hashlib.sha256(content).hexdigest() == expected['sha256']})
result = {'schema_version': '2.0.0', 'model_id': local['model_id'], 'revision': local['revision'],
          'verified_at': datetime.now(SHANGHAI).isoformat(), 'source_endpoint': 'https://huggingface.co',
          'metadata_url': 'https://huggingface.co/api/models/' + local['model_id'] + '/revision/' + local['revision'] + '?blobs=true',
          'metadata_sha256': file_hash(OUT / 'hf_revision.json'), 'local_manifest_sha256': file_hash(model / 'model_manifest.json'),
          'recorded_license': official.get('cardData', {}).get('license'), 'files': records,
          'passed': all(r['matches'] for r in records), 'weights_downloaded': False, 'model_files_modified': False}
with (OUT / 'model_origin_verification.json').open('x', encoding='utf-8') as stream:
    json.dump(result, stream, ensure_ascii=False, indent=1)
print(json.dumps({'passed': result['passed'], 'files': len(records), 'revision': result['revision'], 'weights_downloaded': False}))
if not result['passed']: raise SystemExit(1)
