"""Verify this relocated collaboration copy without downloading or calling cloud models."""
import json
import sys
from pathlib import Path
import hashlib
import socket

def deny_network(*args, **kwargs):
    raise OSError('Collaboration verification is offline')
socket.socket.connect = deny_network
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from industry_core.run_context import load_research_config, code_manifest
from industry_core.pipeline import preflight

manifest = json.loads((ROOT / 'docs/协作文件清单.json').read_text(encoding='utf-8'))
for entry in manifest['files']:
    path = (ROOT / entry['path']).resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():
        raise SystemExit('Missing or invalid file: ' + entry['path'])
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != entry['sha256']:
        raise SystemExit('File hash mismatch: ' + entry['path'])
config = load_research_config(ROOT / 'docs/协作本机验证配置.json')
result = preflight(config)
print(json.dumps({'files_verified': len(manifest['files']), 'preflight': result,
                  'same_source': code_manifest(ROOT)['code_version'] == manifest['source_version'],
                  'note': 'Preflight is not full acceptance; this command never rewrites frozen snapshots.'}, ensure_ascii=False))
