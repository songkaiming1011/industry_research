"""Inventory and screen an explicit Git baseline without reading environment secrets."""
import hashlib
import json
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
MODULES = {'analysis', 'app', 'backtest', 'config', 'factors', 'industry_core',
           'industry_evaluation', 'industry_finance', 'industry_reporting',
           'industry_visualization', 'ingestion', 'knowledge', 'ml', 'models',
           'nlp', 'notebooks', 'retrieval', 'risk_model', 'scripts', 'tests', 'utils', 'visualization'}
TEXT = {'.py', '.sh', '.yaml', '.yml', '.json', '.ini', '.txt', '.md', '.toml',
        '.html', '.css', '.js', '.ipynb', '.csv', '.bat', '.ps1', '.cmd'}
PATTERNS = {
    'provider_key': re.compile(r'\bsk-[A-Za-z0-9_-]{24,}\b'),
    'aws_access_key': re.compile(r'\bAKIA[0-9A-Z]{16}\b'),
    'github_token': re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b'),
    'private_key': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
    'literal_credential': re.compile(r'''(?i)["']?(?:api_key|qwen_api_key|tushare_token|access_token|password|client_secret)["']?\s*[:=]\s*["']([A-Za-z0-9_+/=-]{24,})["']'''),
}


def select():
    selected = []
    omitted = []
    for parent, dirs, names in os.walk(ROOT):
        relative = Path(parent).relative_to(ROOT)
        parts = relative.parts
        dirs[:] = [d for d in dirs if not d.startswith(('.venv', '.git'))
                   and d not in {'__pycache__', '.pytest_cache', '.ipynb_checkpoints', 'node_modules'}]
        if not parts:
            dirs[:] = [d for d in dirs if d in MODULES | {'docs', 'data'}]
        elif parts[0] == 'data':
            if len(parts) == 1:
                dirs[:] = [d for d in dirs if d == 'industry']
            elif len(parts) == 2:
                dirs[:] = [d for d in dirs if d in {'annotations', 'dictionaries', 'evaluation', 'financials', 'labels', 'manifests'}]
        elif parts[0] == 'docs':
            dirs[:] = [d for d in dirs if not (
                d.startswith(('协作', 'pytest', 'test_', 'before', '.'))
                or d in {'models', 'runs', 'data', 'sources', 'chrome_profile', 'Default', 'before', 'clone_check', 'relocation_check', 'remote_clone'}
                or 'clean' in d.lower() or d == 'generated_v2')]
        for name in names:
            path = Path(parent) / name
            rel = path.relative_to(ROOT).as_posix()
            if path.parent == OUT and name in {'inventory.json', 'stage_paths.txt'}:
                continue
            if path.is_symlink():
                raise ValueError('Review symlink before staging: ' + rel)
            allowed = (path.suffix.lower() in TEXT or name in {'.env.example', '.gitignore', '.gitattributes'})
            if name.startswith('.env') and name != '.env.example' or name in {'config_local.py', 'credentials.json'}:
                allowed = False
            if not parts and name.startswith('tmp_'):
                allowed = False
            if parts and parts[0] == 'docs':
                allowed = path.suffix.lower() in {'.md', '.py', '.json', '.txt'} and path.stat().st_size <= 2 * 1024**2
                if rel == 'docs/implementation_v2/human_handoff_20261030/tasks.json':
                    allowed = True
            if path.stat().st_size > 10 * 1024**2:
                allowed = False
            if allowed:
                selected.append(rel)
            else:
                omitted.append({'path': rel, 'bytes': path.stat().st_size})
    return sorted(selected), omitted


def main():
    selected, omitted = select()
    findings = []
    rows = []
    for rel in selected:
        data = (ROOT / rel).read_bytes()
        rows.append({'path': rel, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()})
        value = data.decode('utf-8-sig', errors='replace')
        for number, line in enumerate(value.splitlines(), 1):
            for kind, pattern in PATTERNS.items():
                if pattern.search(line):
                    findings.append({'path': rel, 'line': number, 'kind': kind})
    result = {'selected_count': len(rows), 'selected_bytes': sum(r['bytes'] for r in rows),
              'files': rows, 'omitted_in_traversed_directories': omitted,
              'secret_candidates': findings,
              'scan_limit': 'Pattern screening only; not proof of absence of every possible secret.'}
    (OUT / 'inventory.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    (OUT / 'stage_paths.txt').write_text('\n'.join(selected) + '\n', encoding='utf-8')
    print(json.dumps({'selected_count': len(rows), 'selected_bytes': result['selected_bytes'],
                      'secret_candidates': findings, 'omitted_count': len(omitted)}, ensure_ascii=False))
    if findings:
        raise SystemExit(2)


if __name__ == '__main__':
    main()
