# AI辅助行业研究与公司竞争格局分析系统

面向行业研究学习与两人课程设计，将年报、半年披露和政策资料组织为可追溯的证据，支持产业链梳理、公司比较、关系与事件查询、证据问答和研究报告导出。

当前研究行业为**动力电池**，覆盖宁德时代、比亚迪、中创新航、亿纬锂能和国轩高科。目标是让研究结论能够回到原文、财务数字能够回到公式、研究结果能够绑定固定的数据与代码版本。

## 主要功能

| 页面 | 功能 | 当前边界 |
|---|---|---|
| 研究任务首页 | 选择运行、查看研究范围与验收状态 | verification 与正式验收身份分开显示 |
| 行业全景 | 查看产业链、实体及关联资料 | 候选内容不等于人工确认事实 |
| 竞争网络 | 查看公司关系，选择关系下钻原文 | 已有候选关系，人工审核已完成 |
| 公司比较 | 指标原值、增长、公式、口径与评分 | 计算组件已有，真实财务输入已核实；缺失不补零 |
| 事件与政策 | 时间、类型、主体筛选及来源定位 | 区分计划与已发生，不确定影响如实标注 |
| 证据问答 | 混合检索、程序事实、引用检查与不足提示 | 机器检查通过不等于回答充分；已接入GLM大模型API |
| 研究报告 | 七章报告、研究卡、Markdown及离线HTML导出 | 本地已生成7份报告 |

## 架构与技术

```text
真实原文及来源清单
    ↓
解析、分块、定位与截止日过滤
    ↓
实体／关系／事件候选 ── 人工审核
    ↓                         ↓
多关系图谱              财务事实与程序计算
    └──────────┬──────────────┘
               ↓
        BM25 + 本地BGE混合检索
               ↓
      问答、Claim校验、报告与七页工作台
```

- **运行底座**：Python 3.11、不可变数据合同、研究截止硬过滤、十阶段流水线、SHA-256输入与产物绑定、不可覆盖快照。
- **检索**：Sentence Transformers、本地 `BAAI/bge-small-zh-v1.5`、BM25、NumPy/SciPy混合排序。当前主检索路径不是FAISS，字符TF-IDF不能视为语义模型。
- **图谱与展示**：NetworkX、Plotly、Streamlit；图谱查询与页面使用同一运行范围。
- **问答与报告**：统一ClaimValidator、程序财务计算、httpx云端兼容客户端、缓存与回退、Markdown/Jinja2导出。
- **测试与评估**：pytest、Streamlit AppTest、逐题评估记录、反例与验收门禁。

## 快速启动

首次加入的搭档请按[硬盘交接与首次协作完整指南](docs/方向一_硬盘资产交接与首次协作完整指南_20261108.md)准备，逐项检查环境、固定资产、可迁移配置和个人分支push权限。硬盘资产与Git源码互补，不用旧源码包覆盖克隆结果。

### 1. 准备环境

在仓库根目录使用Python 3.11，为自己创建独立环境。安装锁定依赖需要网络，不自动更改锁文件。

```powershell
py -3.11 -m venv .venv-industry
& .\.venv-industry\Scripts\python.exe -m pip install -r requirements-industry.lock.txt
& .\.venv-industry\Scripts\python.exe -m pip check
```

### 2. 补齐外置资产

Git包含源码、测试、必要小型输入和文档；模型、原文、索引、运行目录及大工作包不进入普通Git。

向项目所有者取得 `协作完整开发包_20261105_v2` 中的 **02_原文模型与验证快照.zip**，在仓库根目录解压，保留内部 `data/industry/...` 路径。不要用包01的旧源码覆盖Git克隆结果。文件身份见[外置资产清单](docs/协作外置资产清单.json)。

### 3. 启动行业工作台

```powershell
& .\.venv-industry\Scripts\python.exe -m streamlit run app/industry_dashboard.py
```

按终端提示打开页面。侧栏填写本机实际路径：

- 数据根目录：`<仓库目录>\data\industry`。
- 研究配置：`<仓库目录>\docs\协作本机验证配置.json`。
- 查看运行：`battery_offline_verify_001`，身份为verification。

可迁移配置中的data_root相对于配置文件解析。已有快照用于查看，正式构建使用新的run_id及实际冻结输入，不改写历史快照的配置或哈希。

## 代码目录

```text
app/industry_dashboard.py    行业系统启动入口
app/industry_workbench.py    七页工作台及交互
industry_core/              合同、时间、输入、运行、快照、页面服务与验收
ingestion/                  资料接入与解析
knowledge/                  实体、关系、事件、图谱查询与审核
industry_finance/           指标目录、财务计算、可比性与评分
retrieval/                  本地模型、BM25、混合检索
industry_reporting/         问答、Claim检查、云端客户端、缓存与报告
industry_evaluation/        检索、抽取、回答及其他评估
industry_visualization/     产业链、关系网络与比较图
config/industry/            研究配置、问题与冻结验收规则
data/industry/              小型输入与本地外置研究资产
scripts/                    流水线、审核、评估与隔离回归入口
tests/industry/             行业系统测试
docs/                       设计、修复、任务分工与实施证据
```

## 测试与验收

准备所需本地资产后执行行业离线测试：

```powershell
& .\.venv-industry\Scripts\python.exe -m pytest tests/industry -m "not online" -q -p no:cacheprovider
```

2026-11-08建仓时，从暂存Git树导出的独立副本成功**收集582项行业测试，3项本地冒烟测试通过**。这不是582项全部通过，也未重跑历史全量回归。详细范围见[建仓检查记录](docs/implementation_v2/git_baseline_20261108/本地Git基线建立记录.md)。

完整业务验收以[V2方案](docs/方向一_AI辅助行业研究与公司竞争格局分析系统_完善修复与验收完整方案_V2.md)、[冻结门禁](config/industry/acceptance_v2.json)和对应实际运行报告为准。未标注不估算质量，分母为0显示N/A，必要失败返回非零；AI自评不能替代人工审核。
