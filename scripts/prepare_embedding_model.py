"""Preparation step (network allowed): fetch a pinned embedding model revision and record hashes.

Build/query never call this; they load only from the local directory and fail if files differ.
Only data files are fetched: safetensors weights, tokenizer and configs (no pickle weights, no custom code).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FILES = ('config.json', 'config_sentence_transformers.json', 'modules.json', 'sentence_bert_config.json',
         '1_Pooling/config.json', 'model.safetensors', 'special_tokens_map.json', 'tokenizer.json',
         'tokenizer_config.json', 'vocab.txt', 'README.md')


def _get(url, timeout=60, size=None, attempts=8):
    """Download with HTTP Range resume; the caller still checks size and hash."""
    import http.client
    data = b''
    for attempt in range(attempts):
        headers = {'User-Agent': 'stock-strategy-model-prep'}
        if data:
            headers['Range'] = f'bytes={len(data)}-'
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as response:
                if data and response.status != 206:
                    data = b''
                while True:
                    block = response.read(1 << 20)
                    if not block:
                        break
                    data += block
            if size is None or len(data) >= size:
                return data
        except (http.client.IncompleteRead, OSError) as exc:
            print(f'  retry {attempt + 1}/{attempts} after {len(data)} bytes: {type(exc).__name__}', flush=True)
    raise SystemExit(f'Download did not complete: {url}')


def _git_blob_sha1(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--model-id', required=True)
    parser.add_argument('--revision', required=True, help='Pinned commit SHA')
    parser.add_argument('--endpoint', required=True, help='Hub endpoint, e.g. https://huggingface.co')
    parser.add_argument('--output', required=True, help='Directory under data/industry/models')
    args = parser.parse_args(argv)
    endpoint = args.endpoint.rstrip('/')
    output = Path(args.output).resolve()
    info = json.loads(_get(f'{endpoint}/api/models/{args.model_id}/revision/{args.revision}'))
    if info.get('sha') != args.revision:
        raise SystemExit('Endpoint did not resolve the pinned revision')
    tree = {row['path']: row for row in json.loads(_get(f'{endpoint}/api/models/{args.model_id}/tree/{args.revision}?recursive=true')) if row['type'] == 'file'}
    licenses = sorted(tag.split(':', 1)[1] for tag in info.get('tags', ()) if tag.startswith('license:'))
    records = {}
    for name in FILES:
        if name not in tree:
            raise SystemExit(f'{name} is missing from the pinned revision')
        entry = tree[name]
        data = _get(f'{endpoint}/{args.model_id}/resolve/{args.revision}/{name}', timeout=120, size=entry['size'])
        if len(data) != entry['size']:
            raise SystemExit(f'{name}: size mismatch')
        sha256 = hashlib.sha256(data).hexdigest()
        lfs = (entry.get('lfs') or {}).get('oid')
        if lfs is not None and sha256 != lfs:
            raise SystemExit(f'{name}: sha256 differs from the published LFS object id')
        if lfs is None and _git_blob_sha1(data) != entry['oid']:
            raise SystemExit(f'{name}: content differs from the published git blob id')
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        records[name] = {'sha256': sha256, 'size': len(data), 'verified_against': 'lfs_sha256' if lfs else 'git_blob_sha1'}
        print(f'{name}: {len(data)} bytes verified', flush=True)
    manifest = {
        'schema_version': '2.0.0', 'model_id': args.model_id, 'revision': args.revision, 'licenses': licenses,
        'library': 'sentence-transformers', 'source_endpoint': endpoint,
        'prepared_at': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'files': records,
        'integrity_note': 'Hashes were checked against object IDs published by the same endpoint.',
    }
    (output / 'model_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True), encoding='utf-8')
    print(json.dumps({'status': 'prepared', 'output': str(output), 'files': len(records), 'licenses': licenses}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
