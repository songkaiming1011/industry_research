"""Restricted scan: emit findings by path and kind, never credential values."""
import json
import argparse
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.run_context import code_manifest, read_json
from industry_core.state_policy import forbid_secrets


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-id', default='battery_followup_verify_005')
    parser.add_argument('--output', default='credential_scan.json')
    args = parser.parse_args()
    out = Path(__file__).parent
    before = {r['path']: r['sha256'] for r in read_json(out / 'baseline_source_manifest.json')['files']}
    current = code_manifest(ROOT)
    paths = {ROOT / r['path'] for r in current['files'] if before.get(r['path']) != r['sha256']}
    for folder in (out, ROOT / 'data/industry/runs' / args.run_id, ROOT / 'data/industry/evaluation/human_work_core002_20261028'):
        paths.update(p for p in folder.rglob('*') if p.is_file() and p.suffix in {'.py', '.json', '.log', '.md', '.txt', '.html'})
    values = [v.encode('utf-8') for name in ('QWEN_API_KEY', 'OPENAI_API_KEY', 'TUSHARE_TOKEN', 'DEEPSEEK_API_KEY')
              if (v := os.environ.get(name)) and len(v) >= 16]
    findings = []
    for path in sorted(paths):
        blob = path.read_bytes()
        kinds = []
        if any(v in blob for v in values): kinds.append('configured_credential_value')
        if re.search(rb'\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}', blob): kinds.append('provider_key_pattern')
        # Token vocabularies may contain ordinary words named password or token.
        if path.suffix == '.json' and 'models' not in path.relative_to(ROOT).parts:
            try: forbid_secrets(read_json(path))
            except Exception: kinds.append('sensitive_json_field_or_invalid_json')
        if kinds: findings.append({'path': path.relative_to(ROOT).as_posix(), 'kinds': kinds})
    result = {'passed': not findings, 'files_scanned': len(paths), 'findings': findings,
              'scope': 'Changed source, follow-up evidence, final run and generated worklist; configured values and known key patterns, no general security-certification claim.'}
    with (out / args.output).open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=1)
    print(json.dumps({'passed': result['passed'], 'files_scanned': len(paths), 'findings': len(findings)}))
    return 0 if result['passed'] else 1


if __name__ == '__main__': raise SystemExit(main())
