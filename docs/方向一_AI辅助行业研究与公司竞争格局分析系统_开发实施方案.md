# 方向一：AI辅助行业研究与公司竞争格局分析系统
# 开发实施方案

> 本文档用于指导开发型 AI 或开发者在现有 `stock_strategy` 项目基础上，实现“AI 辅助行业研究与公司竞争格局分析系统”。
> 
> 目标是提供可以逐阶段执行、检查和回退的工程计划，而不是重复项目概念设计。

---

## 1. 开发目标

在保留当前多因子选股系统可运行状态的前提下，新增一个独立的行业研究子系统，实现以下主链路：

```text
行业与公司配置
→ 文档和财务数据接入
→ 文档解析、清洗和分块
→ 公司/产品/政策实体标准化
→ 竞争、供应链和政策关系抽取
→ 行业知识图谱构建
→ BM25 + 向量 + 实体/时间过滤的混合 RAG
→ 公司财务与经营指标比较
→ 带证据的研究问答
→ 事实校验与行业研究报告
→ Streamlit 交互展示
```

课程版最终应能围绕一个固定行业、5–10 家公司和一组可追溯公开资料完成 15 分钟演示。

### 1.1 第一阶段最小目标

不要一开始实现全部规划功能。第一阶段只要求完成：

```text
一个行业
→ 5 家公司
→ 20–30 份公开资料
→ 300 个左右文档片段
→ 6 个财务指标
→ 30 条关系候选
→ 产业链/竞争图谱
→ 混合检索
→ 10 个评估问题
→ 一页带引用研究卡片
```

第一阶段稳定后，再扩展到 50–100 份文档、更多公司、事件时间轴、云端报告生成和更复杂的图分析。

---

## 2. 给开发 AI 的上下文

开发 AI 开始编码前，必须先阅读：

1. `README.md`；
2. `app.py`；
3. `app/streamlit_dashboard.py`；
4. `nlp/rag_system.py`；
5. `nlp/strategy_explainer.py`；
6. `utils/data_loader.py`；
7. `visualization/report_generator.py`；
8. `requirements.txt`；
9. `docs/方向一_AI辅助行业研究与公司竞争格局分析系统_详细方案.md`。

开发 AI 必须先输出当前代码结构、可复用模块、潜在风险和拟修改文件清单，再开始编码。不能未经检查直接重写 `app.py`、`nlp/rag_system.py` 或现有回测模块。

### 2.1 当前项目的定位

当前仓库是股票多因子选股项目，已经包含：

- 股票行情和财务数据加载；
- 多类因子计算；
- RAG 原型；
- LLM 策略解释器；
- 风险模型和组合优化；
- Streamlit Dashboard；
- 测试和缓存结果。

方向一应作为独立的行业研究子系统加入，而不是删除现有多因子和回测功能。

### 2.2 现有代码的主要局限

开发 AI 必须考虑以下事实：

- 当前 RAG 主要围绕股票文本、`stock_code` 和 `date` 元数据设计；
- 当前 RAG 需要补充文档类型、来源、页码、段落、公司和行业字段；
- 当前 `StrategyExplainer` 的提示词主要解释持仓和调仓，不适合直接复用为行业研究问答；
- 当前 Dashboard 的部分页面存在模拟或固定数据，不能直接作为方向一的核心结果；
- 当前 `DataLoader` 主要服务行情和股票财务数据，不等于行业文档接入模块；
- 当前 API 密钥不能硬编码到新增模块或提交到仓库；
- 当前多因子、回测和风险模块不应因为方向一开发而失效。

---

## 3. 总体工程原则

### 3.1 模块隔离

方向一所有新增代码优先放入独立模块：

```text
ingestion/
knowledge/
retrieval/
industry_finance/
industry_reporting/
industry_visualization/
app/industry_dashboard.py
```

不要将行业研究逻辑全部写入一个 Streamlit 文件。

### 3.2 数据先于页面

先建立统一数据结构和可重复的数据处理脚本，再开发图表和页面。页面不得在函数内部随机生成行业关系、财务指标、检索结果或报告数字。

### 3.3 程序事实、模型输出和 LLM 文本分离

所有结果必须标识来源：

- `computed`：程序计算结果；
- `retrieved`：检索得到的证据；
- `extracted`：模型抽取结果；
- `llm_generated`：大模型组织的语言；
- `manual_verified`：人工审核结果；
- `cached_demo`：演示缓存结果。

### 3.4 可复现

每次研究任务生成一个 `run_id`，所有中间结果和最终页面都关联到该编号。至少记录行业、公司、数据截止日期、索引版本、模型版本、提示词版本和生成时间。

### 3.5 云端模型可关闭

系统的本地解析、BM25、向量检索、图谱查询、财务计算和事实校验必须能独立运行。云端 LLM 只用于复杂实体消歧、低频关系抽取、研究问答和报告语言组织，并且必须有缓存和离线回退。

### 3.6 先完成主链路，再增加增强功能

优先级顺序为：

1. 文档和数据可读取；
2. 证据可定位；
3. 图谱可展示；
4. 公司指标可比较；
5. RAG 可返回证据；
6. 报告可校验；
7. 云端 LLM 增强问答和报告；
8. 复杂图分析和高级视觉效果。

---

## 4. 推荐目录结构

在当前项目基础上新增：

```text
stock_strategy/
├── app.py                              # 保留当前多因子入口
├── app/
│   ├── streamlit_dashboard.py          # 当前多因子页面
│   └── industry_dashboard.py            # 方向一入口
├── ingestion/
│   ├── __init__.py
│   ├── manifest_loader.py
│   ├── pdf_parser.py
│   ├── html_parser.py
│   ├── table_parser.py
│   ├── cleaner.py
│   └── chunker.py
├── knowledge/
│   ├── __init__.py
│   ├── entity_dictionary.py
│   ├── entity_linker.py
│   ├── relation_patterns.py
│   ├── relation_extractor.py
│   ├── event_extractor.py
│   ├── graph_builder.py
│   └── graph_queries.py
├── retrieval/
│   ├── __init__.py
│   ├── bm25_index.py
│   ├── vector_index.py
│   ├── hybrid_retriever.py
│   ├── reranker.py
│   └── citation_builder.py
├── industry_finance/
│   ├── __init__.py
│   ├── metric_loader.py
│   ├── metric_calculator.py
│   ├── peer_comparison.py
│   ├── competitive_score.py
│   └── data_quality.py
├── industry_reporting/
│   ├── __init__.py
│   ├── report_schema.py
│   ├── report_generator.py
│   ├── fact_checker.py
│   └── export.py
├── industry_visualization/
│   ├── __init__.py
│   ├── industry_map.py
│   ├── competition_graph.py
│   ├── company_compare.py
│   ├── event_timeline.py
│   └── evidence_cards.py
├── data/
│   └── industry/
│       ├── manifest.csv
│       ├── documents/
│       ├── financials/
│       ├── dictionaries/
│       ├── annotations/
│       ├── processed/
│       └── snapshots/
└── tests/
    ├── test_industry_ingestion.py
    ├── test_industry_entities.py
    ├── test_industry_retrieval.py
    ├── test_industry_graph.py
    ├── test_industry_finance.py
    ├── test_industry_reporting.py
    └── test_industry_dashboard_data.py
```

可以先创建目录和空的 `__init__.py`，再逐个实现模块。不要一次生成大量未测试的空壳代码。

---

## 5. 数据合同设计

### 5.1 文档 manifest

文件：`data/industry/manifest.csv`

至少包含：

```text
document_id,title,source_type,source_name,publish_date,
as_of_date,company_ids,industry_id,file_path,url,license_note,checksum
```

约束：

- `document_id` 唯一；
- `publish_date` 和 `as_of_date` 使用 ISO 日期；
- `as_of_date` 不得晚于研究任务截止日期；
- `file_path` 或 `url` 至少有一个；
- `source_type` 只能使用配置中的枚举值；
- 文件哈希用于去重；
- 数据来源和使用说明必须保留。

### 5.2 文档片段

文件：`data/industry/processed/document_chunks.parquet`

字段：

```text
chunk_id
document_id
text
title_path
page
paragraph_no
publish_date
as_of_date
company_ids
entity_ids
source_type
source_quality
char_count
content_hash
embedding_version
```

片段要求：

- 默认长度 300–800 个中文字符；
- 不跨越明显的章节、公司或报告期边界；
- 表格片段必须携带表头、单位和报告期；
- 每个片段可以回溯到文档和页码；
- 重复片段按 `content_hash` 去重。

### 5.3 公司主表

文件：`data/industry/financials/companies.csv`

```text
company_id,company_name,stock_code,aliases,industry_id,
company_type,description,source_count
```

### 5.4 财务指标表

文件：`data/industry/financials/financial_metrics.csv`

```text
company_id,metric_name,value,unit,currency,period,period_type,
source_document_id,source_page,quality_flag
```

禁止在页面中自动猜测缺失指标。缺失、冲突或不可比数据必须保留状态。

### 5.5 实体、关系和审核表

实体表：

```text
entity_id,entity_name,entity_type,aliases,industry_id,source_count
```

关系表：

```text
relation_id,subject_id,relation_type,object_id,valid_date,
confidence,evidence_chunk_id,extractor,review_status
```

人工审核表：

```text
item_id,item_type,prediction,review_label,reviewer,
review_note,review_time
```

### 5.6 研究运行表

文件：`data/industry/processed/runs.parquet`

```text
run_id,industry_id,company_ids,as_of_date,document_version,
embedding_version,llm_model,prompt_version,created_at,mode
```

---

## 6. 混合模型实施规范

### 6.1 三层分工

| 层次 | 组件 | 任务 | 结果权限 |
|---|---|---|---|
| 确定性程序 | 规则、词典、Pandas、SQLite、NetworkX | 数据清洗、指标计算、图谱查询、事实校验 | 可以产生最终数值和统计结果 |
| 本地模型 | Embedding、FAISS、BM25、可选本地分类模型 | 语义检索、文档分类、候选召回 | 产生候选，不直接生成最终研究结论 |
| 云端 LLM | 兼容 OpenAI API 的课程模型或本地生成式模型 | 关系候选抽取、复杂问答、报告语言组织 | 只能基于证据输出，不能修改主数据 |

### 6.2 路由规则

```text
确定性问题
→ 规则/数据库/公式

普通语义检索
→ 本地 Embedding + FAISS/BM25

关系候选冲突或本地置信度不足
→ 云端 LLM JSON 抽取

研究问答
→ 本地混合检索准备证据
→ 云端 LLM 组织回答
→ 数字和引用事实校验

报告生成
→ 程序生成结构化数据
→ LLM 组织段落
→ 事实校验
```

### 6.3 云端调用约束

云端请求只允许包含：

- 用户问题；
- 研究截止日期；
- Top-K 证据片段；
- 已计算的结构化指标；
- 图谱摘要；
- 输出格式和约束。

不应将整个原始文档库无筛选上传到云端。云端返回必须包含：

```text
answer
claim_list
citation_ids
uncertainty
follow_up_questions
```

所有结果写入 `llm_cache`，至少保存 `run_id`、查询、模型名、提示词版本、证据 ID、响应时间和校验状态。

### 6.4 三种运行模式

- `research_full`：本地处理和云端模型均启用；
- `demo_hybrid`：平时读取缓存，用户主动提问时调用云端模型；
- `offline`：关闭云端模型，使用本地检索、图谱和缓存回答。

---

## 7. 分阶段开发计划

### 阶段 0：基线冻结与环境检查

**目标：** 保证原有多因子项目不被破坏。

任务：

1. 运行当前测试或最小启动命令；
2. 记录当前 Dashboard 可以正常打开的页面；
3. 检查工作区是否存在未提交修改；
4. 固定当前依赖版本和 Python 版本；
5. 建立方向一独立数据目录；
6. 建立方向一开发日志。

验收：

- 原有 `app.py` 可以启动；
- 当前测试结果有记录；
- 新增模块不修改旧模块行为；
- `data/industry/` 与旧数据目录分离。

### 阶段 1：数据合同和样例数据

**目标：** 先让系统能读取一批最小行业数据。

任务：

1. 确定一个行业和 5 家公司；
2. 建立公司主表和别名词典；
3. 整理 20–30 份公开资料；
4. 编写 `manifest.csv`；
5. 准备 6 个财务指标；
6. 编写数据校验脚本。

建议实现文件：

```text
ingestion/manifest_loader.py
industry_finance/metric_loader.py
industry_finance/data_quality.py
scripts/build_industry_dataset.py
```

验收命令示例：

```bash
python scripts/build_industry_dataset.py --industry battery --validate
```

验收结果：

- 所有文档均有 `document_id`、来源和日期；
- 公司实体可以被唯一识别；
- 指标表能读取并报告缺失值；
- 运行脚本重复执行结果一致。

### 阶段 2：文档解析、清洗和分块

**目标：** 将原始资料转换为可追溯的文档片段。

任务：

1. 实现文本型 PDF 解析；
2. 实现 HTML 和 CSV 读取；
3. 清除页眉页脚和重复目录；
4. 保存页码、章节和段落；
5. 切分研究片段和证据句；
6. 对片段去重；
7. 生成质量报告。

建议实现文件：

```text
ingestion/pdf_parser.py
ingestion/html_parser.py
ingestion/table_parser.py
ingestion/cleaner.py
ingestion/chunker.py
scripts/build_document_chunks.py
```

验收：

- 任意片段可以回到原文档页码；
- 表格片段包含单位和报告期；
- 文档日期过滤正确；
- 乱码、空片段和重复片段有统计。

### 阶段 3：实体识别与关系候选抽取

**目标：** 构建可审核的实体和关系数据。

任务：

1. 实现公司和产品词典；
2. 实现别名标准化；
3. 实现规则关系模式；
4. 实现结构化 JSON 关系抽取接口；
5. 合并重复关系；
6. 保存证据片段和置信度；
7. 人工审核 30 条核心关系。

建议实现文件：

```text
knowledge/entity_dictionary.py
knowledge/entity_linker.py
knowledge/relation_patterns.py
knowledge/relation_extractor.py
knowledge/event_extractor.py
scripts/extract_industry_relations.py
```

验收：

- 每条关系包含主体、关系、客体和证据；
- 所有实体能映射到标准 ID 或标记为待审核；
- 云端模型关闭时规则抽取仍可执行；
- LLM 输出不符合 JSON Schema 时不会写入主关系表。

### 阶段 4：知识图谱

**目标：** 将关系候选转换为可查询和可视化图谱。

任务：

1. 使用 NetworkX 构建图；
2. 支持按行业、公司和关系类型过滤；
3. 实现上下游和竞争关系查询；
4. 计算度中心性和 PageRank；
5. 保存图谱快照；
6. 准备 PyVis 或 Plotly 展示数据。

建议实现文件：

```text
knowledge/graph_builder.py
knowledge/graph_queries.py
industry_visualization/industry_map.py
industry_visualization/competition_graph.py
```

验收：

- 能从行业节点展开产业链；
- 能点击公司查看关系；
- 能点击边查看证据；
- 候选、已审核和拒绝关系视觉状态不同；
- 图谱在固定数据上重复运行结果一致。

### 阶段 5：混合 RAG

**目标：** 实现方向一的核心检索能力。

任务：

1. 将当前 RAG 的向量索引逻辑抽象为通用索引接口；
2. 扩展文档元数据；
3. 加入 BM25 或 SQLite FTS5；
4. 实现实体和日期过滤；
5. 实现来源质量和时间重排；
6. 生成证据卡片；
7. 保存检索日志。

建议实现文件：

```text
retrieval/bm25_index.py
retrieval/vector_index.py
retrieval/reranker.py
retrieval/hybrid_retriever.py
retrieval/citation_builder.py
scripts/build_industry_retrieval_index.py
```

推荐接口：

```python
class HybridRetriever:
    def search(
        self,
        query: str,
        top_k: int = 5,
        company_ids: list[str] | None = None,
        source_types: list[str] | None = None,
        as_of_date: str | None = None,
    ) -> list[dict]:
        """返回带文本、来源、页码、分数和匹配原因的证据。"""
```

验收：

- 对 10 个问题能够返回相关证据；
- 每条证据有来源和页码；
- 能按公司、文档类型和日期过滤；
- 云端模型关闭时检索仍然正常；
- 记录 BM25、向量、实体和综合分数。

### 阶段 6：公司财务和竞争比较

**目标：** 将结构化财务和经营数据转化为可解释比较结果。

任务：

1. 统一单位、币种和报告期；
2. 计算同比、环比和行业分位数；
3. 处理缺失和冲突状态；
4. 实现公司横向比较表；
5. 实现竞争位置研究评分；
6. 保留指标来源和计算公式。

建议实现文件：

```text
industry_finance/metric_calculator.py
industry_finance/peer_comparison.py
industry_finance/competitive_score.py
industry_finance/data_quality.py
```

验收：

- 至少 6 个指标可以在 5 家公司间比较；
- 数字与原始数据一致；
- 报告期和单位显示清楚；
- 缺失值不被模型填充；
- 研究评分能展开到子指标。

### 阶段 7：研究问答和事实校验

**目标：** 让用户看到“结论—依据—证据—不确定性”的完整结果。

任务：

1. 识别问题类型；
2. 调用混合 RAG；
3. 查询图谱和指标库；
4. 在证据充足时调用云端 LLM；
5. 校验引用 ID；
6. 校验回答中的数字和报告期；
7. 输出待核查问题。

建议实现文件：

```text
retrieval/citation_builder.py
industry_reporting/fact_checker.py
industry_reporting/report_schema.py
knowledge/graph_queries.py
```

验收：

- 研究问答至少覆盖事实、比较、关系、风险四类问题；
- 回答中的关键结论有证据；
- 没有证据时明确显示“资料不足”；
- 云端模型关闭时可使用缓存或模板回答；
- 引用错误不会静默通过。

### 阶段 8：报告生成

**目标：** 生成一页研究卡片和完整 Markdown/HTML 报告。

任务：

1. 定义报告结构；
2. 程序填充财务数字、图谱摘要和事件数据；
3. LLM 只组织文字；
4. 运行事实校验；
5. 输出证据脚注和待核查清单；
6. 导出 Markdown、HTML，PDF 作为可选项。

建议实现文件：

```text
industry_reporting/report_schema.py
industry_reporting/report_generator.py
industry_reporting/fact_checker.py
industry_reporting/export.py
```

验收：

- 报告包含行业概览、产业链、竞争格局、公司比较和风险；
- 关键数字能追溯到指标或原文；
- 报告显示事实校验状态和证据覆盖率；
- LLM 关闭时仍能生成模板报告。

### 阶段 9：行业研究 Dashboard

**目标：** 将主链路变成可操作的演示产品。

建议页面：

1. 研究任务首页；
2. 行业全景和产业链；
3. 竞争关系网络；
4. 公司横向比较；
5. 事件与政策时间轴；
6. 证据问答；
7. 研究报告生成。

建议文件：

```text
app/industry_dashboard.py
industry_visualization/industry_map.py
industry_visualization/competition_graph.py
industry_visualization/company_compare.py
industry_visualization/event_timeline.py
industry_visualization/evidence_cards.py
```

验收：

- 页面读取同一个 `run_id`；
- 图谱节点、公司指标和证据卡可以联动；
- 不使用随机数生成核心图表；
- 页面能显示数据日期、来源和模型状态；
- 离线模式可以完成主演示路径。

### 阶段 10：评估、快照和答辩准备

**目标：** 确保结果可验证、可复现和现场稳定。

任务：

1. 建立 20–30 个研究问题评估集；
2. 对检索、实体、关系和报告进行抽样评估；
3. 固化 `demo_run_001`；
4. 保存云端回答缓存；
5. 测试离线回退；
6. 录制 15 分钟演示流程；
7. 准备一份失败案例。

验收：

- 网络断开时仍能完成图谱、公司比较、证据卡和报告展示；
- 现场演示不依赖实时爬虫；
- 失败案例能说明系统边界；
- 所有报告和图表来源一致。

---

## 8. 关键接口设计

### 8.1 文档处理接口

```python
class DocumentProcessor:
    def process(self, document_path: str, metadata: dict) -> list[dict]:
        """返回带页码、章节和来源信息的文档片段。"""
```

### 8.2 实体对齐接口

```python
class EntityLinker:
    def link(self, mentions: list[dict], industry_id: str) -> list[dict]:
        """返回标准实体、置信度、匹配原因和审核状态。"""
```

### 8.3 关系抽取接口

```python
class RelationExtractor:
    def extract(self, chunks: list[dict], mode: str = "hybrid") -> list[dict]:
        """返回带 evidence_chunk_id 的关系候选。"""
```

### 8.4 图谱查询接口

```python
class IndustryGraph:
    def neighbors(self, entity_id: str, relation_types=None) -> list[dict]:
        ...

    def find_paths(self, source_id: str, target_id: str, max_hops: int = 3) -> list[list[dict]]:
        ...
```

### 8.5 报告接口

```python
class IndustryReportGenerator:
    def generate_card(self, run_id: str, sections: list[str]) -> dict:
        """返回标题、结论、图表、引用和校验状态。"""
```

---

## 9. 测试与质量门禁

### 9.1 单元测试

必须覆盖：

- 日期截止过滤；
- 文档去重；
- PDF 分页和片段定位；
- 公司别名对齐；
- 关系类型合法性；
- 指标单位转换；
- 同比/环比计算；
- 混合检索排序；
- 引用 ID 校验；
- 报告数字一致性；
- 云端模型异常回退。

### 9.2 集成测试

至少测试完整链路：

```text
manifest
→ 文档片段
→ 实体
→ 关系
→ 图谱
→ 检索
→ 问答
→ 报告
```

测试输入固定，输出应包含相同的实体、关系数量、证据 ID 和运行编号。

### 9.3 质量门禁

每个阶段合并前必须满足：

- 原有项目启动不受影响；
- 新增测试通过；
- 不提交真实 API 密钥；
- 不把随机模拟数据当作正式结果；
- 新增文件具有类型注释和基本文档；
- 失败时返回可解释错误而不是静默空结果；
- 所有外部数据都有来源和日期。

---

## 10. 15 分钟演示实施顺序

固定一个行业和一组公司，推荐流程：

```text
0–2 分钟：创建研究任务，显示数据日期、公司数、文档数和 run_id
2–5 分钟：产业链全景，点击上游/制造/下游节点
5–7 分钟：竞争网络，点击公司和关系，查看原文证据
7–9 分钟：公司比较，切换收入增长率、毛利率、研发和现金流
9–11 分钟：输入研究问题，展示混合 RAG 证据问答
11–13 分钟：生成一页研究卡片，显示引用和事实校验
13–15 分钟：展示架构、混合模型分工和离线回退
```

必须准备两个版本：

- `demo_hybrid`：主动提问时调用云端模型；
- `offline`：读取缓存回答和固定图谱，确保现场可完成。

---

## 11. 开发 AI 的执行规约

开发 AI 每次执行任务时必须遵循：

1. 先检查现有文件和测试，不假设目录为空；
2. 先说明本次修改的文件和原因；
3. 一次只完成一个阶段或一个可验证模块；
4. 不删除当前多因子、回测和风险模块；
5. 不把行业研究数据写入旧的股票策略数据文件；
6. 不在代码中硬编码 API 密钥；
7. 不把 LLM 输出直接写入主图谱或财务表；
8. 每个关系必须保存证据片段；
9. 每个关键数字必须保存来源或计算公式；
10. 完成修改后运行对应测试；
11. 汇报已完成、未完成、测试结果和已知限制；
12. 不在没有数据来源的情况下生成看似真实的行业结论。

推荐每次任务采用以下汇报格式：

```text
本次目标：
已检查文件：
修改文件：
实现内容：
测试命令：
测试结果：
未完成事项：
风险和下一步：
```

---

## 12. 可直接发送给开发 AI 的首条指令

可以将下面的内容直接发给另一个开发型 AI：

```text
你正在现有 stock_strategy 项目上实现“AI辅助行业研究与公司竞争格局分析系统”。

请先阅读并理解：
- README.md
- app.py
- app/streamlit_dashboard.py
- nlp/rag_system.py
- nlp/strategy_explainer.py
- utils/data_loader.py
- visualization/report_generator.py
- requirements.txt
- docs/方向一_AI辅助行业研究与公司竞争格局分析系统_详细方案.md
- docs/方向一_AI辅助行业研究与公司竞争格局分析系统_开发实施方案.md

工作要求：
1. 保留当前多因子选股系统可运行，不删除或破坏旧模块；
2. 方向一采用独立数据目录 data/industry/ 和独立 Dashboard 入口；
3. 使用“确定性程序 + 本地检索模型 + 可选云端 LLM”的混合架构；
4. 本地完成文档解析、BM25/向量检索、知识图谱、财务计算和事实校验；
5. 云端 LLM 只做复杂实体消歧、关系候选抽取、研究问答和报告语言组织；
6. LLM 不得直接修改财务数据、主关系图谱或原始文档；
7. 每条关系和关键结论必须保留 evidence_chunk_id；
8. 所有研究结果绑定 run_id、数据截止日期和模型版本；
9. 支持 demo_hybrid 和 offline 两种演示模式；
10. 不使用没有来源的随机模拟数据作为正式展示结果。

现在不要立即修改所有文件。第一步请只完成：
A. 检查当前代码结构和依赖；
B. 输出可复用模块、风险和拟新增文件；
C. 给出阶段 1 的最小实现计划；
D. 等待确认后再编码。
每个阶段完成后，必须运行测试并报告修改文件、测试结果和未完成事项。
```

---

## 13. 最终完成判定

当以下条件全部满足时，才认为方向一开发完成：

- 当前多因子项目仍可正常启动；
- 方向一有独立 Dashboard 入口；
- 有一个行业和至少 5 家公司；
- 有 50 份以内可追溯资料的最小稳定版本；
- 文档片段能够回到页码或段落；
- 实体和关系具备标准 ID；
- 关系包含置信度、来源和审核状态；
- 竞争图谱可筛选、点击和下钻；
- 至少 6 个财务指标可以横向比较；
- 混合 RAG 可以按公司、来源和日期过滤；
- 问答结果包含证据卡和不确定性提示；
- 报告数字通过事实校验；
- 云端模型关闭时核心页面仍可运行；
- `demo_run_001` 可以离线完成 15 分钟主路径；
- 有检索、抽取或报告质量评估结果；
- 没有硬编码 API 密钥和无来源核心结论。

---

## 14. 方案使用说明

本文档应与以下方案文档配合使用：

- `docs/方向一_AI辅助行业研究与公司竞争格局分析系统_详细方案.md`：确定项目目标、功能和展示效果；
- `docs/方向一_AI辅助行业研究与公司竞争格局分析系统_开发实施方案.md`：确定代码实施顺序、接口、测试和验收；
- `README.md`：了解现有 stock_strategy 项目；
- `docs/投研与投资课程设计方向对比方案.md`：了解方向选择依据。

开发 AI 应优先执行本文档的阶段 0–2，确认数据合同和最小数据集稳定后，再进入图谱、RAG、报告和 Dashboard 开发。
