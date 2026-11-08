"""Package current source plus real development inputs and separately package runtime assets."""
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.local_inputs import collect_local_inputs
from industry_core.run_context import code_manifest, file_hash, load_research_config, read_json

OUT = ROOT / 'docs/协作完整开发包_20261105_v2'
PHASE = Path(__file__).parent
CONFIG = ROOT / 'docs/implementation_v2/offline_completion_20261029/verification_config.json'
RUN = ROOT / 'data/industry/runs/battery_offline_verify_001'


def jwrite(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(obj, stream, ensure_ascii=False, indent=2)


def eligible(path):
    return (path.is_file() and path.suffix not in {'.pyc', '.pyo', '.log', '.tmp', '.bak'}
            and (not path.name.startswith('.env') or path.name == '.env.example')
            and path.name not in {'config_local.py', 'credentials.json', 'id_rsa', 'id_ed25519'})


def files_under(folder):
    for parent, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in {'.git', '__pycache__', '.pytest_cache', '.ipynb_checkpoints'}
                   and not d.startswith('.venv')]
        for name in names:
            path = Path(parent) / name
            if eligible(path):
                yield path


def main():
    if OUT.exists():
        raise FileExistsError('Preserve existing packages; use a fresh folder')
    OUT.mkdir()
    baseline = code_manifest(ROOT)
    code = {row['path']: ROOT / row['path'] for row in baseline['files']}
    modules = ('analysis', 'app', 'backtest', 'factors', 'industry_core', 'industry_evaluation', 'industry_finance',
               'industry_reporting', 'industry_visualization', 'ingestion', 'knowledge', 'ml', 'models', 'nlp',
               'retrieval', 'risk_model', 'scripts', 'tests', 'utils', 'visualization', 'config')
    for name in modules:
        for path in files_under(ROOT / name):
            if path.suffix.lower() in {'.safetensors', '.pkl', '.pt', '.pth', '.onnx', '.h5', '.model'}:
                continue
            code[path.relative_to(ROOT).as_posix()] = path
    for path in ROOT.iterdir():
        if eligible(path) and (path.suffix in {'.py', '.json', '.ini', '.txt', '.sh', '.md'}
                               or path.name in {'.gitignore', '.gitattributes', '.env.example'}):
            code[path.relative_to(ROOT).as_posix()] = path
    for path in (ROOT / 'docs').glob('*.md'):
        code[path.relative_to(ROOT).as_posix()] = path
    for name in ('implementation_v2', 'audit_20261022', 'v1.0'):
        for parent, dirs, names in os.walk(ROOT / 'docs' / name):
            dirs[:] = [d for d in dirs if not (d in {'before', '__pycache__', '.pytest_cache', 'models', 'runs', 'data', 'sources'}
                         or d.startswith(('pytest', '.venv', 'before', 'test_')) or 'clean' in d.lower())]
            for filename in names:
                path = Path(parent) / filename
                if eligible(path) and (path.suffix in {'.md', '.py'} or path.suffix == '.json' and path.stat().st_size <= 2 * 1024**2):
                    code[path.relative_to(ROOT).as_posix()] = path
    for name in ('dictionaries', 'financials', 'annotations', 'labels', 'manifests', 'evaluation'):
        for path in files_under(ROOT / 'data/industry' / name):
            code[path.relative_to(ROOT).as_posix()] = path
    inputs = collect_local_inputs(load_research_config(CONFIG))
    assets = {}
    for row in inputs:
        relative = 'data/industry/' + row['path']
        path = ROOT / relative
        if file_hash(path) != row['sha256']:
            raise ValueError('A required input changed')
        if relative not in code:
            assets[relative] = path
    for path in RUN.rglob('*'):
        if path.is_file():
            assets[path.relative_to(ROOT).as_posix()] = path
    # Old annotation worklists contain whole corpora; they are runtime assets, not Git-sized inputs.
    for relative in list(code):
        if relative.startswith('data/') and code[relative].stat().st_size > 10 * 1024**2:
            assets[relative] = code.pop(relative)
    for row in baseline['files']:
        if file_hash(code[row['path']]) != row['sha256']:
            raise ValueError('Production source changed before packaging')
    old_zip = ROOT / 'docs/协作精简资料包_20261102/02_代码与依赖/stock_strategy_source_20261102.zip'
    required_examples = ['data/industry/dictionaries/battery_entities_v1.json',
                         'data/industry/financials/metric_catalog_v1.json',
                         'data/industry/evaluation/retrieval_dev_questions_v1.json']
    with zipfile.ZipFile(old_zip) as previous:
        old_names = set(previous.namelist())
    old_missing = [name for name in required_examples if name not in old_names]
    generated_dir = PHASE / 'generated_v2'
    generated_dir.mkdir()
    portable = read_json(CONFIG)
    portable['data_root'] = '../data/industry'
    portable_path = generated_dir / '协作本机验证配置.json'
    jwrite(portable_path, portable)
    code['docs/协作本机验证配置.json'] = portable_path
    checker = generated_dir / '校验协作文件.py'
    checker.write_text(CHECKER, encoding='utf-8')
    code['docs/校验协作文件.py'] = checker
    secret_pattern = re.compile(rb'(?:sk-[A-Za-z0-9_-]{24,}|AKIA[0-9A-Z]{16})')
    for name, path in code.items():
        if path.stat().st_size < 2 * 1024**2 and path.suffix in {'.py', '.json', '.md', '.txt', '.ini', '.env'}:
            if secret_pattern.search(path.read_bytes()):
                raise ValueError('Potential provider credential pattern needs review: ' + name)
    records = []
    for group, files in [('source', code), ('runtime', assets)]:
        for name, path in sorted(files.items()):
            records.append({'path': name, 'sha256': file_hash(path), 'bytes': path.stat().st_size, 'archive': group})
    project_manifest = generated_dir / '协作文件清单.json'
    jwrite(project_manifest, {'source_version': baseline['code_version'], 'run_id': 'battery_offline_verify_001',
                             'profile': 'verification', 'files': records,
                             'not_included': ['virtual environments', 'private env/credentials', 'all historical rebuild copies',
                                              'all legacy strategy datasets'],
                             'frozen_run_unchanged': True})
    code['docs/协作文件清单.json'] = project_manifest
    archives = []
    for group, files, archive_name in [('source', code, '01_完整源码文档与基础输入.zip'),
                                      ('runtime', assets, '02_原文模型与验证快照.zip')]:
        archive = OUT / archive_name
        print(json.dumps({'event': 'archive_start', 'group': group, 'files': len(files),
                          'input_bytes': sum(p.stat().st_size for p in files.values())}, ensure_ascii=False), flush=True)
        with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=1, allowZip64=True) as bundle:
            for i, (name, path) in enumerate(sorted(files.items()), 1):
                bundle.write(path, name)
                if i % 100 == 0:
                    print(json.dumps({'event': 'archive_progress', 'group': group, 'files': i}), flush=True)
        archives.append({'name': archive_name, 'bytes': archive.stat().st_size, 'sha256': file_hash(archive),
                         'files': len(files), 'group': group})
    checkout = OUT / '解压验证项目'
    checkout.mkdir()
    expected = {r['path']: r for r in records}
    for archive_row in archives:
        print(json.dumps({'event': 'extract_and_verify', 'archive': archive_row['name']}, ensure_ascii=False), flush=True)
        with zipfile.ZipFile(OUT / archive_row['name']) as bundle:
            for info in bundle.infolist():
                destination = (checkout / info.filename).resolve()
                if not destination.is_relative_to(checkout.resolve()):
                    raise ValueError('Unsafe archive path')
                bundle.extract(info, checkout)
                if info.filename in expected and file_hash(destination) != expected[info.filename]['sha256']:
                    raise ValueError('Extracted file differs: ' + info.filename)
    if code_manifest(checkout)['code_version'] != baseline['code_version']:
        raise ValueError('Extracted source identity differs')
    commands = [
        ('collection', ['-m', 'pytest', 'tests/industry', '--collect-only', '-q', '-p', 'no:cacheprovider']),
        ('smoke', ['-m', 'pytest', 'tests/industry/test_r6_retrieval.py::test_alias_and_chinese_name_target_the_same_company',
                   'tests/industry/test_r5_finance.py::test_catalog_has_six_first_batch_metrics_with_explicit_definitions',
                   'tests/industry/test_r5_finance.py::test_yoy_compares_same_period_last_year', '-q', '-p', 'no:cacheprovider']),
        ('hash_and_preflight', ['-X', 'utf8', 'docs/校验协作文件.py']),
    ]
    env = dict(os.environ)
    for key in list(env):
        if key == 'PYTHONPATH' or key.endswith(('_API_KEY', '_TOKEN', '_SECRET')):
            env.pop(key, None)
    env.update(PYTHONUTF8='1', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_DATASETS_OFFLINE='1')
    checks = []
    for name, args in commands:
        print(json.dumps({'event': 'check_start', 'check': name}), flush=True)
        process = subprocess.run([sys.executable, *args], cwd=checkout, env=env, text=True,
                                 encoding='utf-8', errors='replace', stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (OUT / (name + '.log')).write_text(process.stdout, encoding='utf-8')
        checks.append({'name': name, 'exit_code': process.returncode, 'command': [sys.executable, *args]})
        if process.returncode:
            jwrite(OUT / 'verification_failed.json', {'checks': checks, 'output_log': name + '.log'})
            raise RuntimeError('Extracted project check failed: ' + name)
    result = {'source_version': baseline['code_version'], 'archives': archives, 'checks': checks,
              'all_archived_files_extracted_and_hash_verified': True, 'extracted_source_matches_original': True,
              'source_files_in_original_manifest': len(baseline['files']), 'old_package_missing_examples': old_missing,
              'total_project_files': len(code) + len(assets), 'profile': 'verification',
              'not_full_regression': True, 'not_new_business_acceptance': True,
              'original_project_changed': code_manifest(ROOT)['code_version'] != baseline['code_version'],
              'network_downloads': False, 'cloud_calls': False, 'virtual_environment_included': False}
    if result['original_project_changed']:
        raise ValueError('Original source mutated')
    jwrite(OUT / '共享包校验结果.json', result)
    (OUT / 'README.md').write_text(README, encoding='utf-8')
    print(json.dumps({'event': 'completed', 'folder': str(OUT), 'archives': archives, 'checks': checks}, ensure_ascii=False), flush=True)


CHECKER = '''"""Verify this relocated collaboration copy without downloading or calling cloud models."""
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
'''


README = '''# 两人协作完整开发共享包（2026-11-05）

旧精简包适合阅读，没有带齐测试直接读取的词典/指标目录和运行资产。本包补齐当前行业V2开发需要的代码、文档、小型输入、33份原文、本地BGE及最新验证快照；不包含虚拟环境、私有密钥、全部历史重建副本或全部旧股票系统实盘数据。

## 怎么发给搭档

发送01、02两个zip及本README。两包解压到**同一个全新项目目录**，使该目录下直接出现app、industry_core、data、docs等，不要套成两个相互独立的项目。

- 01_完整源码文档与基础输入.zip：完整当前源码、测试、配置、当前设计/操作文档、词典/指标/审核/评估输入。
- 02_原文模型与验证快照.zip：真实研究原文、固定本地语义模型、battery_offline_verify_001完整只读快照。
- 解压验证项目/：本机从两个zip实际解压并检查的目录，可直接查看，也可仅传两个zip避免重复传输。
- 共享包校验结果.json：压缩包SHA-256、实际解压检查和测试命令；同名log保留原始输出。

## 搭档怎么使用

1. 解压两包到新目录，安装Python3.11并按requirements-industry.lock.txt建立自己的.venv-industry。不要复制另一台电脑的venv；本包不执行联网安装，安装依赖需使用你们获准的网络环境。
2. 在项目根目录运行：

```powershell
& .\\.venv-industry\\Scripts\\python.exe -X utf8 docs/校验协作文件.py
& .\\.venv-industry\\Scripts\\python.exe -m streamlit run app/industry_dashboard.py
```

3. 选择battery_offline_verify_001；研究数据目录指向本机data/industry，研究配置填本机docs/协作本机验证配置.json的绝对路径。该配置data_root为相对路径，可随整个项目搬迁；原始配置和冻结run未改。
4. 原始资料位于data/industry/sources，导航在docs/方向一_数据标注与人工核对操作指南_20261103.md。标注实际工作按最新指南，先新建独立工作输入配置，不把旧冻结记录覆盖。

自检检查所有清单文件与来源预检，不是完整业务验收。完成代码/标签修改后hash变化是正常的，需新版本和新run；自检用于第一次确认收到完整原样包。迁移后的旧快照仍verification，不能用只读正式审计升级身份；严格accept仅适用于按本机新配置新建的运行。

## 长期共同修改用Git

本包是一次性交付快照，后续应使用一个私有Git仓库作为共同修改入口。Git管理代码、正式文档、小型输入；大型原文/模型/快照按本包hash单独同步。每个任务新建分支，PR互查后合并，避免反复发整仓zip覆盖彼此工作。

当前原项目尚未初始化Git，也没有远程地址；本次没有创建远程仓库、上传文件或邀请任何人。建立仓库后再设置忽略规则，特别不要把02运行资产zip或本地data大目录整体提交。Git自身不会自动替你们同步被忽略的数据，双方用相同资产包和文件清单核对。

## 当前完成边界

本包沿用现有verification成果；真实财务0、批准关系0、gold及人工评价仍待做。神经重排和真实云端增强是设计目标，未因打包变为已实现。旧620回归是历史记录，本次只做解压文件完整性、测试收集、3个纯本地行为测试和来源预检，不宣称重跑全量或真人验收。

公开文件与模型的版权/使用说明保留，仅供双方本地研究协作；没有因此取得对外公开再分发权。密钥由本人环境配置，不在包中，不需发聊天。不要编辑冻结快照或原始文件。
'''


if __name__ == '__main__':
    main()
