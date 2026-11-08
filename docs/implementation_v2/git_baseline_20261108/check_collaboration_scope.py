"""Audit tracked source coverage and the current reading route; no runtime writes."""
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
tracked = set(subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode('utf-8').strip('\0').split('\0'))
modules = ['analysis', 'app', 'backtest', 'config', 'factors', 'industry_core',
           'industry_evaluation', 'industry_finance', 'industry_reporting',
           'industry_visualization', 'ingestion', 'knowledge', 'ml', 'models',
           'nlp', 'retrieval', 'risk_model', 'scripts', 'tests', 'utils', 'visualization']
source_files = []
missing = []
for module in modules:
    for parent, dirs, names in os.walk(ROOT / module):
        dirs[:] = [d for d in dirs if d not in {'__pycache__', '.pytest_cache'}]
        for name in names:
            path = Path(parent) / name
            if path.suffix.lower() not in {'.py', '.sh', '.bat', '.cmd', '.ps1', '.json', '.yaml', '.yml', '.toml', '.ini'}:
                continue
            relative = path.relative_to(ROOT).as_posix()
            source_files.append(relative)
            if relative not in tracked:
                missing.append(relative)
route = ['README.md', 'docs/GIT协作启动说明.md',
         'docs/方向一_项目进展与功能架构说明_20261103.md',
         'docs/方向一_AI辅助行业研究系统_推荐增强版完整设计方案_20261102.md',
         'docs/方向一_推荐增强版剩余任务与双人分工执行清单_20261103.md',
         'docs/方向一_增强版双人并行开发与Git协作方案_20261108.md',
         'docs/方向一_数据标注详细步骤规则与存放规范_20261105.md']
documents = []
for relative in route:
    path = ROOT / relative
    text = path.read_text(encoding='utf-8-sig')
    untracked_links = []
    for target in re.findall(r'\]\(([^)]+)\)', text):
        if '://' in target:
            continue
        resolved = (path.parent / target.split('#')[0]).resolve()
        link = resolved.relative_to(ROOT).as_posix()
        if link not in tracked:
            untracked_links.append({'path': link, 'exists_locally': resolved.exists()})
    documents.append({'path': relative, 'tracked': relative in tracked,
                      'untracked_local_links': untracked_links})
assets = json.loads((ROOT / 'docs/协作外置资产清单.json').read_text(encoding='utf-8'))
from collections import Counter
result = {'source_and_config_files_checked': len(source_files), 'untracked_source_or_config': missing,
          'reading_documents': documents, 'external_asset_count': len(assets['files']),
          'external_groups': dict(Counter(row['path'].split('/')[2] for row in assets['files'])),
          'scope': 'Current business/test modules and reading route; generated copies are not source modules.'}
(OUT / 'collaboration_scope.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(result, ensure_ascii=False))
if missing or any(not row['tracked'] for row in documents):
    raise SystemExit(1)
