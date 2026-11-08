"""Restricted credential scan; emit counts/paths only, never credential values."""
import ast
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.run_context import read_json
from industry_core.state_policy import forbid_secrets, SECRET_FIELDS

out = Path(__file__).parent
changes = read_json(out / 'changes_final.json')
paths = {ROOT / r['path'] for r in changes['changed'] + changes['added']}
paths.update(ROOT / p for p in ('config.py', 'config_llm.py'))
folders = [out, ROOT / 'data/industry/runs/demo_run_002']
paths.update(p for folder in folders for p in folder.rglob('*') if p.is_file() and p.suffix in {'.py', '.json', '.log', '.md', '.html', '.txt'})
for folder in [ROOT / 'data/industry/llm_cache/demo_run_002', out / 'final_clean_data/llm_cache/r10_clean_real_002']:
    if folder.exists():
        paths.update(p for p in folder.rglob('*') if p.is_file())
values = [v.encode('utf-8') for name in ('QWEN_API_KEY', 'TUSHARE_TOKEN', 'OPENAI_API_KEY', 'DEEPSEEK_API_KEY')
          if (v := os.environ.get(name)) and len(v) >= 16]
findings, json_checked, python_checked = [], 0, 0
for path in sorted(paths):
    blob = path.read_bytes()
    kinds = []
    if any(v in blob for v in values):
        kinds.append('configured_credential_value')
    if re.search(rb'\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}', blob):
        kinds.append('provider_key_pattern')
    # A tokenizer vocabulary can legitimately have words named 'password' or 'token'.
    if path.suffix == '.json' and 'models' not in path.relative_to(ROOT).parts:
        try:
            forbid_secrets(read_json(path))
        except Exception:
            kinds.append('sensitive_json_field_contract')
        json_checked += 1
    if path.suffix == '.py' and (path in {ROOT / r['path'] for r in changes['changed'] + changes['added']} or path.parent == ROOT):
        python_checked += 1
        for node in ast.walk(ast.parse(blob.decode('utf-8-sig'))):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) and node.value.value:
                    if any(isinstance(t, ast.Name) and t.id.lower() in SECRET_FIELDS for t in targets):
                        kinds.append('literal_credential_assignment')
    if kinds:
        findings.append({'path': path.relative_to(ROOT).as_posix(), 'kinds': sorted(set(kinds))})
result = {'passed': not findings, 'files_scanned': len(paths), 'json_contracts_checked': json_checked, 'python_literal_checks': python_checked,
          'configured_values_checked': len(values), 'findings': findings,
          'scope': 'R10 changed sources, root credential configuration, R10 textual outputs including clean snapshots, final demo snapshot/cache; no values emitted'}
with (out / 'credential_check_final.json').open('x', encoding='utf-8') as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
print(json.dumps(result, ensure_ascii=False))
raise SystemExit(0 if result['passed'] else 1)
