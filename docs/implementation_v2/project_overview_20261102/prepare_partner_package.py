"""Create a compact reading/source package without copying private env files or large assets."""
import hashlib
import json
import os
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.run_context import code_manifest, file_hash, load_research_config
from industry_core.local_inputs import collect_local_inputs

PACKAGE = ROOT / 'docs/协作精简资料包_20261102'
PHASE = ROOT / 'docs/implementation_v2/offline_completion_20261029'
DOCUMENTS = [
    '方向一_项目全景与搭档接力说明_20261102.md',
    '方向一_AI辅助行业研究系统_推荐增强版完整设计方案_20261102.md',
    '方向一_AI辅助行业研究与公司竞争格局分析系统_完善修复与验收完整方案_V2.md',
]


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def main():
    if PACKAGE.exists():
        raise FileExistsError('Use a new package directory')
    before = code_manifest(ROOT)
    if before['code_version'] != 'sha256:0df301981dcbb2939c6af62c116486d8be83e0d1f35cdf7db83431a6104ce27e':
        raise ValueError('Current source differs from the expected verified source')
    config_source = PHASE / 'verification_config.json'
    inputs = collect_local_inputs(load_research_config(config_source))
    PACKAGE.mkdir()
    for name in ('01_必读文档', '02_代码与依赖', '03_运行材料与参考成果', '04_核对证据'):
        (PACKAGE / name).mkdir()
    mapping = {ROOT / 'docs' / name: PACKAGE / '01_必读文档' / name for name in DOCUMENTS}
    copies = []
    for source, target in mapping.items():
        original = source.read_text(encoding='utf-8')
        def adapt(match):
            label, raw = match.groups()
            if re.match(r'https?://|#', raw):
                return match.group(0)
            destination = (source.parent / raw.split('#')[0]).resolve()
            if destination in mapping:
                local = os.path.relpath(mapping[destination], target.parent).replace('\\', '/')
                return f'[{label}]({local})'
            if not destination.is_relative_to(ROOT):
                raise ValueError('Unexpected non-project document reference')
            reference = destination.relative_to(ROOT).as_posix()
            return f'{label}（原项目路径：`{reference}`）'
        adapted = re.sub(r'\[([^\]]*)\]\(([^)]+)\)', adapt, original)
        with target.open('x', encoding='utf-8') as stream:
            stream.write(adapted)
        copies.append({'source': source.relative_to(ROOT).as_posix(), 'packaged': target.relative_to(PACKAGE).as_posix(),
                       'source_sha256': file_hash(source), 'packaged_sha256': file_hash(target),
                       'change': 'Local hyperlinks adapted; unbundled references shown as original project paths.'})
    archive = PACKAGE / '02_代码与依赖/stock_strategy_source_20261102.zip'
    source_records = list(before['files'])
    for row in source_records:
        if Path(row['path']).name.startswith('.env') and row['path'] != '.env.example':
            raise ValueError('Private environment file is not allowed in the source archive')
        if file_hash(ROOT / row['path']) != row['sha256']:
            raise ValueError('Source changed during packaging')
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as bundle:
        for row in source_records:
            bundle.write(ROOT / row['path'], row['path'])
    write_json(PACKAGE / '02_代码与依赖/source_manifest.json', before)
    for name in ('requirements-industry.lock.txt', 'requirements-industry.txt'):
        (PACKAGE / '02_代码与依赖' / name).write_bytes((ROOT / name).read_bytes())
    runtime = PACKAGE / '03_运行材料与参考成果'
    (runtime / 'verification_config_原机参考.json').write_bytes(config_source.read_bytes())
    for export in sorted((PHASE / 'delivery/exports').iterdir()):
        if export.is_file():
            (runtime / export.name).write_bytes(export.read_bytes())
    assets = []
    for entry in inputs:
        relative = entry['path']
        source = ROOT / 'data/industry' / relative
        assets.append({**entry, 'original_project_path': source.relative_to(ROOT).as_posix(),
                       'bytes': source.stat().st_size, 'included': False})
    run_folder = ROOT / 'data/industry/runs/battery_offline_verify_001'
    run_entries = [{'path': p.relative_to(run_folder).as_posix(), 'sha256': file_hash(p), 'bytes': p.stat().st_size}
                   for p in sorted(run_folder.rglob('*')) if p.is_file()]
    write_json(runtime / '运行资产复制清单.json', {
        'purpose': 'Reference list only; large assets are not included in this compact package.',
        'run_id': 'battery_offline_verify_001', 'profile': 'verification', 'cutoff_confirmed': False,
        'input_root_in_original_project': 'data/industry', 'input_assets': assets,
        'input_total_bytes': sum(r['bytes'] for r in assets),
        'run_directory_in_original_project': run_folder.relative_to(ROOT).as_posix(),
        'run_files': run_entries, 'run_total_bytes': sum(r['bytes'] for r in run_entries),
        'preserve_relative_structure': True, 'do_not_edit_frozen_snapshot': True,
    })
    evidence_sources = [PHASE / 'batch_result.json', PHASE / 'audit_minimal.json', PHASE / 'audit_full.json',
                        Path(__file__).with_name('current_evidence.json')]
    for source in evidence_sources:
        (PACKAGE / '04_核对证据' / source.name).write_bytes(source.read_bytes())
    with (PACKAGE / 'README.md').open('x', encoding='utf-8') as stream:
        stream.write(README)
    if code_manifest(ROOT)['code_version'] != before['code_version']:
        raise ValueError('Source changed during packaging')
    with zipfile.ZipFile(archive) as bundle:
        if bundle.testzip() is not None or set(bundle.namelist()) != {r['path'] for r in source_records}:
            raise ValueError('Archive inventory or CRC mismatch')
        for row in source_records:
            if hashlib.sha256(bundle.read(row['path'])).hexdigest() != row['sha256']:
                raise ValueError('Archived source hash mismatch')
    missing_links, link_count = [], 0
    for document in PACKAGE.rglob('*.md'):
        text = document.read_text(encoding='utf-8')
        for target in re.findall(r'\[[^\]]*\]\(([^)]+)\)', text):
            if re.match(r'https?://|#', target):
                continue
            link_count += 1
            if not (document.parent / target.split('#')[0]).exists():
                missing_links.append({'file': document.relative_to(PACKAGE).as_posix(), 'target': target})
    if missing_links:
        raise ValueError('Broken package-local links')
    files = [{'path': p.relative_to(PACKAGE).as_posix(), 'sha256': file_hash(p), 'bytes': p.stat().st_size}
             for p in sorted(PACKAGE.rglob('*')) if p.is_file()]
    write_json(PACKAGE / 'PACKAGE_MANIFEST.json', {
        'package_version': '20261102-v1', 'source_version': before['code_version'],
        'documents': copies, 'files': files, 'archive_source_files': len(source_records),
        'archive_verified': True, 'package_local_links_checked': link_count, 'broken_links': [],
        'total_bytes_before_this_manifest': sum(r['bytes'] for r in files),
        'large_runtime_assets_included': False, 'private_env_files_included': False,
        'business_code_modified': False, 'regression_rerun': False,
        'model_downloaded': False, 'cloud_called': False,
    })
    print(json.dumps({'package': str(PACKAGE), 'files': len(files) + 1, 'source_files_in_zip': len(source_records),
                      'bytes_before_manifest': sum(r['bytes'] for r in files), 'local_links_checked': link_count,
                      'runtime_inputs_to_copy': len(assets), 'source_unchanged': True}, ensure_ascii=False))


README = '''# 两人协作精简资料包

日期：2026-11-02。适用项目：AI辅助行业研究与公司竞争格局分析系统。

两人共同完成课设：前期你承担较多方案设计和基础架构，后续共同分工开发、核对、评估和课堂展示。本包用于共同理解项目与准备开发。

**先读文档，再运行和分工。当前已验证的是verification；推荐增强版是后续目标，尚未实施神经重排或完成真实云端实测。**

## 1. 推荐阅读顺序

| 顺序 | 文档 | 重点看什么 |
|---|---|---|
| 第一步，必读 | [两人协作与课堂展示说明](01_必读文档/方向一_项目全景与搭档接力说明_20261102.md) | 先读1–5节的目的、当前进度、剩余任务与签收条件；再读6–8节的课堂效果、PPT与分工；第9节看代码与启动 |
| 第二步，必读 | [推荐增强版完整设计方案](01_必读文档/方向一_AI辅助行业研究系统_推荐增强版完整设计方案_20261102.md) | 先读1–6节理解目标与范围；重点读7–11节的重排/云端/校验，15–19节实验验收实施，20–22节课堂与交付；其余开发时查阅 |
| 第三步，开发前必读 | [V2修复与验收完整方案](01_必读文档/方向一_AI辅助行业研究与公司竞争格局分析系统_完善修复与验收完整方案_V2.md) | §4合同/日期/快照、§5相关模块与七页、§8测试及门禁、人工任务边界；R1–R10按负责模块查阅，不把目标当完成声明 |
| 第四步，配合看代码 | [源码包](02_代码与依赖/stock_strategy_source_20261102.zip) | 解压到新目录后按下方路径阅读；源码包不是含数据、模型、完整历史docs的可直接运行整仓库 |
| 第五步，按需核查 | [当前核对](04_核对证据/current_evidence.json)、[最后离线批次](04_核对证据/batch_result.json) | 区分真实已实现和方案目标；minimal/full审计失败是如实保留的缺口 |

若先快速沟通，只读第一份文档即可开始讨论分工；正式改代码前仍需阅读增强版对应章节和V2约束。旧阶段报告不必一开始全部读完。

## 2. 包内有什么

```text
README.md                         阅读顺序和使用说明
01_必读文档/                     三份核心文档
02_代码与依赖/                   源码zip、源码哈希清单、行业依赖与锁文件
03_运行材料与参考成果/           原机参考配置、运行资产复制清单、三份草稿成果
04_核对证据/                     当前核对、历史批次与minimal/full审计
PACKAGE_MANIFEST.json             文件哈希、文档来源与打包检查结果
```

三份文档是当前版本的独立副本：包内相互引用保留可点击链接；未随包提供的历史资料和代码链接改成“原项目路径”，不伪装为包内已有文件。源文件与包内副本哈希分别保存在manifest中。后续修改应回到主项目，再明确更新包版本，不把多份副本当平行开发入口。

源码zip是当前源码/运行配置文件的快照，文件内容逐项哈希核对。包含旧系统源码以保留共仓结构；不包含虚拟环境、私有.env、原始行业资料、本地模型、大量历史日志/运行目录及完整历史docs。保留.env.example空示例。不要在任何源码、配置或聊天中填写密钥。

## 3. 当前状态，先建立共同认识

- 已有真实PDF/HTML/CSV解析、图谱、财务算法、BGE/BM25检索、问答校验、七页、报告导出与十阶段verification发布。
- 最新验证运行：battery_offline_verify_001，33来源、16,127片段、110候选关系、65事件；实际财务事实/已审关系/gold仍为0，报告为草稿。
- 历史最后冻结源码隔离回归620通过、4online未执行；本次打包未重跑该回归。
- 推荐增强版的Cross-Encoder、真实云端实验、有限报告增强、消融/人评是待实施目标。
- 截止2025-08-30尚未确认，只作验证；minimal/full未通过。原指定demo_run_002保留，不能把最新验证运行误称为自动替换后的指定demo。

## 4. 阅读代码的顺序

先解压源码zip到一个新目录，后续命令在解压根目录执行：

1. app/industry_dashboard.py → app/industry_workbench.py：七页和会话。
2. industry_core/schemas.py、date_policy.py：数据、状态和截止。
3. industry_core/pipeline.py、snapshot_store.py、run_view.py：构建、产物和发布。
4. ingestion/document_processor.py、knowledge/stages.py、industry_finance/calculations.py：来源到结构化事实。
5. retrieval/search_engine.py、embedding_provider.py、stages.py：实际检索和模型加载。
6. industry_reporting/qa_engine.py、claim_validator.py、llm_client.py、llm_cache.py：问答、校验与现有云端基础。
7. report_builder.py、report_render.py、industry_evaluation/、run_validator.py：报告、实验与验收。

其中report_builder.py/report_render.py位于industry_reporting，run_validator.py位于industry_core。同目录旧类不一定是当前主链，沿pipeline handlers与页面imports定位。不要重写另一套问答或财务逻辑。

## 5. 要在另一台电脑运行，还需复制什么

**本包是精简介绍与源码包，不是独立运行完整包。** 原始PDF/HTML、本地BGE权重和完整快照体积较大，本包提供精确引用清单，不复制这些文件，也未自动推定其对外分享许可。

查看[运行资产复制清单](03_运行材料与参考成果/运行资产复制清单.json)：

1. 从原项目复制input_assets列出的本地输入，保持相对data/industry的目录结构，包含原文、词典、财务目录、审核/评估引用和模型文件。
2. 复制run_directory_in_original_project整个运行目录，按run_files核对哈希；不要只拿report.json或processed的一部分。
3. 若需要查看完整历史依据，另按文档中的“原项目路径”取对应docs材料；本包没有复制全部历史审计。
4. 建立本机研究配置副本，将data_root指向本机data/industry。包内[参考配置](03_运行材料与参考成果/verification_config_原机参考.json)是原机路径，不能原样当跨机器配置；不修改被冻结run.json。

行业依赖见[锁文件](02_代码与依赖/requirements-industry.lock.txt)。在新环境按锁安装；安装联网、模型下载、资料补采与云端调用遵循已约定授权范围，不因拿到包就自动执行。原机器可直接使用已有.venv-industry，不复制虚拟环境跨机器使用。

环境和资产齐备后：

```powershell
$IndustryPython = '.\\.venv-industry\\Scripts\\python.exe'
& $IndustryPython -m pip check
& $IndustryPython -m streamlit run app/industry_dashboard.py
```

页面选择battery_offline_verify_001，侧栏研究配置填本机对应配置路径。页面默认的旧battery_r6_verification.json不自动匹配新33来源运行。

原项目已完整可用时，直接在原项目启动即可，本包用于阅读和源码核对；不必重新安装、重建或下载。

## 6. 参考成果与分工讨论

03目录中的MD、HTML和研究卡来自同一验证报告report_d84dc8353d1ef2e7af55。可以离线打开HTML直观了解输出，但它们是verification草稿，不是增强版成果或正式研究结论。

首次共同讨论建议确认：目标profile和课程期限；双方负责的公司/资料与开发模块；开发/验收标签如何独立；先做重排还是云端；谁制作实验/PPT、谁操作演示；每个任务的交付与互查条件。文档中的分工仍是建议，不代表双方已协商完成。

未完成的财务核对、实际审核、gold、真人报告/浏览器与课堂彩排不能由AI假填。新增下载、真实云端预算和冻结阈值等需要确认；代码/资料变更用新run，不覆盖旧快照。完整课设应按基础验收、增强验收、实际课堂交付分别说明。
'''


if __name__ == '__main__':
    main()
