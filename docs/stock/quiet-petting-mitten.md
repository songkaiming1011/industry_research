# 多模态事件驱动股票组合系统 - 实施计划

## 背景

用户要求按照`docs/多模态事件驱动股票组合系统-完整项目方案.md`的详细规范，将当前股票策略系统（v1.0 RAG增强多因子模型）系统性升级为**市场状态识别、多模态事件驱动的投资组合决策系统**。

### 当前状态（v1.0）
- 静态多因子模型：20个量化因子 + 3个文本因子
- 基础RAG系统：TF-IDF向量化，本地检索
- 简单事件抽取：规则+LLM，基础事件标签
- IC加权或等权因子合成
- 均值-方差组合优化（Ledoit-Wolf协方差）
- Backtrader回测引擎，考虑交易成本
- 500条合成文档数据

### 目标状态（v2.0）
系统需要实现：
1. **点时数据规则** - 严格时间对齐，杜绝未来数据泄漏
2. **结构化事件抽取** - 事件类型、方向、强度、置信度、证据片段、时间衰减
3. **市场状态识别** - HMM 4状态模型（低/高波动 × 上行/下行/震荡）
4. **排序学习** - LightGBM Ranker进行横截面股票排序
5. **CVaR组合优化** - 尾部风险约束 + 行业中性 + 换手率约束
6. **Walk-forward验证** - 训练/验证/测试集分离，滚动窗口
7. **证据链RAG** - 保留来源、时间、证据片段以提高可解释性

### 代码库探索发现

#### 1. 模型与优化层
- ❌ **无ML模型**：ml/目录为空，无训练基础设施
- ❌ **无排序学习**：无LightGBM/XGBoost Ranker
- ❌ **无CVaR优化**：CVaR计算存在但仅用于风险度量
- ✅ **风险模型完备**：均值-方差、最小方差、最大夏普、风险平价优化器已实现
- ✅ **协方差估计**：Ledoit-Wolf收缩估计已实现
- ✅ **回测引擎**：基于Backtrader，包含交易成本

**当前因子合成方法**（`analysis/factor_combination.py`）：
- 等权重、IC加权、ICIR加权、排名加权
- 全部基于规则，无机器学习优化

#### 2. 数据层与因子
- ✅ **数据加载器**：`utils/data_loader.py`支持Tushare API多种数据类型
- ✅ **因子计算**：6类因子模块（价值、动量、成长、质量、技术、文本）
- ✅ **数据预处理**：`utils/preprocessor.py`支持异常值处理、标准化、中性化
- ❌ **无点时数据处理**：财务数据有`ann_date`、`f_ann_date`字段但**未使用**
- ❌ **无时间对齐验证**：数据按`trade_date`简单合并，存在前视偏差风险
- ❌ **无数据版本管理**：无data_manifest.json，无数据哈希和版本追踪

**关键缺陷**：
- 财务数据未使用公告日期，直接按报告期结束日期合并
- 无"截至日期"(as-of-date)概念
- 文本数据有`published_at`但无知识截止时间强制

#### 3. RAG与事件抽取
- ✅ **本地RAG**：TF-IDF + cosine similarity，零API成本
- ✅ **LLM因子提取器**：`nlp/llm_factor_extractor_optimized.py`
  - 情感因子（-1到1）
  - 事件因子（0-10）+ 事件类型分类
  - 热度因子（统计方法，无需LLM）
- ❌ **无结构化事件抽取**：当前事件标签简单，无详细证据片段
- ❌ **无事件时间衰减**：文本因子计算未考虑时间衰减权重
- ❌ **无混合检索**：仅TF-IDF，无BM25+向量+重排序
- ❌ **无证据链**：检索结果未保留完整来源、时间、证据跨度

**当前文本数据结构**（500条）：
```
document_id, stock_code, stock_name, title, content, 
doc_type, source, published_at, date, event_type
```

---

## 实施方案（Week 1-8）

### Week 1: 数据底座与点时数据管线

**目标**：建立严格的点时数据规则，防止未来数据泄漏

**任务**：
1. **数据字典与版本管理**
   - 创建`data_manifest.json`：记录每个数据文件的来源、行数、时间范围、哈希值、缺失率
   - 创建`data_dictionary.md`：统一字段定义
   - 统一时间字段：`security_id`, `trade_date`, `published_at`, `effective_at`, `source`, `data_version`, `run_id`

2. **点时数据对齐器**
   - 创建`utils/pit_data_aligner.py`：FinancialDataAligner类
   - 实现`merge_asof()`时序连接
   - 使用`f_ann_date`（实际公告日期）而非`end_date`（报告期）
   - 添加T+1缓冲（公告日期后一个交易日才能使用）

3. **数据加载器升级**
   - 修改`utils/data_loader.py`：添加`as_of_date`参数
   - 实现历史数据快照加载
   - 创建`utils/trading_calendar.py`：交易日历管理

4. **数据质量检查**
   - 创建`utils/data_validator.py`：点时数据验证器
   - 检测未来数据泄漏
   - 验证时间戳完整性
   - 创建单元测试`tests/test_pit_data.py`

**产出文件**：
- `data/data_manifest.json`
- `docs/data_dictionary.md`
- `utils/pit_data_aligner.py`
- `utils/trading_calendar.py`
- `utils/data_validator.py`
- `tests/test_pit_data.py`

---

### Week 2: 量化因子重构

**目标**：为所有因子添加时间戳和点时验证

**任务**：
1. **因子注册表**
   - 创建`factors/factor_registry.py`：统一因子元数据管理
   - 记录：因子名称、类别、计算方法、回看窗口、更新频率

2. **因子计算升级**
   - 为6个因子模块添加`as_of_date`参数
   - 添加时间戳验证装饰器`@validate_pit`
   - 输出增加字段：`factor_date`, `data_as_of_date`, `lookback_start`

3. **因子质量分析**
   - 增强`factors/factor_analyzer.py`
   - 添加因子覆盖率、缺失率统计
   - 行业中性化IC分析
   - 因子相关性热力图

**产出文件**：
- `factors/factor_registry.py`
- 修改6个因子模块：`value_factors.py`, `momentum_factors.py`, `growth_factors.py`, `quality_factors.py`, `technical_factors.py`
- 增强`factors/factor_analyzer.py`
- `docs/factor_quality_report.md`

---

### Week 3: 金融文本治理与事件抽取

**目标**：实现结构化事件抽取，保留证据片段

**任务**：
1. **文本数据治理**
   - 创建`nlp/text_cleaner.py`：文本去重、编码统一
   - 创建`nlp/company_mapper.py`：公司名称到股票代码映射
   - 时间对齐：确保`published_at`早于`effective_date`

2. **结构化事件抽取器**
   - 创建`nlp/event_extractor.py`：EventExtractor类
   - 事件schema：
     ```python
     {
       "event_id": "evt_000001",
       "security_id": "600519.SH",
       "event_type": "业绩增长",
       "direction": 1,  # 1=利好, -1=利空, 0=中性
       "magnitude": 0.72,  # 0-1事件强度
       "confidence": 0.91,  # 0-1置信度
       "published_at": "2024-03-28 18:20:00",
       "evidence_span": "归母净利润同比增长...",
       "source": "annual_report",
       "model": "event_extractor_v1"
     }
     ```
   - 事件类型：业绩增长/下滑、订单/合同、股东增减持、诉讼/处罚、并购重组、政策影响、分红回购

3. **时间衰减因子**
   - 创建`nlp/event_decay.py`：指数衰减权重计算
   - 半衰期可配置（默认3-7天）

4. **人工标注验证集**
   - 标注60-100条事件样本（最低40-60条）
   - 保存为`data/text/event_annotations.csv`
   - 字段：`document_id`, `event_type`, `direction`, `evidence_span`

**产出文件**：
- `nlp/text_cleaner.py`
- `nlp/company_mapper.py`
- `nlp/event_extractor.py`
- `nlp/event_decay.py`
- `data/text/events.parquet`
- `data/text/event_annotations.csv`
- `docs/event_annotation_guide.md`

---

### Week 4: 混合RAG与市场状态识别

**目标**：实现BM25+向量+重排序的混合检索，训练HMM状态模型

**任务**：
1. **混合RAG系统**
   - 创建`nlp/hybrid_retriever.py`：HybridRetriever类
   - BM25检索：使用rank-bm25库
   - 向量检索：sentence-transformers + Faiss
   - 重排序：cross-encoder或规则
   - 过滤器：公司代码、日期范围、文档类型
   - 检索结果保留：`document_id`, `score_bm25`, `score_vector`, `score_final`, `evidence_span`, `source`, `published_at`

2. **市场状态特征工程**
   - 创建`analysis/regime_features.py`
   - 特征：基准指数收益、20日/60日波动率、上涨股票比例、成交额变化、行业轮动强度、流动性、资产相关性

3. **HMM状态识别**
   - 创建`analysis/regime_detector.py`：MarketRegimeDetector类
   - 使用hmmlearn训练4状态HMM
   - 状态解释：状态0=低波上行、状态1=高波上行、状态2=低波震荡、状态3=高波下行
   - 输出：`regimes.parquet`包含每日状态、转移概率、持续时间

4. **可视化**
   - 状态时间序列图
   - 状态转移矩阵热力图
   - 各状态下因子IC对比

**产出文件**：
- `nlp/hybrid_retriever.py`
- `analysis/regime_features.py`
- `analysis/regime_detector.py`
- `data/processed/regimes.parquet`
- `results/regime_analysis.html`

---

### Week 5: 排序学习与预测校准

**目标**：使用LightGBM Ranker替代简单因子加权

**任务**：
1. **标签生成**
   - 创建`ml/label_generator.py`
   - 计算未来5日、20日收益率
   - 横截面排名作为标签（而非原始收益）

2. **特征工程**
   - 创建`ml/feature_engineer.py`
   - 特征包括：
     - 量化因子（20个）
     - 文本事件因子（情感、事件强度、热度）
     - 市场状态特征
     - 行业、市值分组
     - 交叉特征
     - 缺失率、文本覆盖率

3. **排序模型训练**
   - 创建`ml/ranker.py`：StockRanker类
   - LightGBM with `objective='lambdarank'` 或 `'rank:pairwise'`
   - 时间滚动切分：训练期2019-2021，验证期2022，测试期2023
   - 或Walk-forward：训练24个月，测试下一月，滚动

4. **模型评估**
   - Rank IC、ICIR、NDCG@K
   - 特征重要性分析（SHAP）
   - 与基线对比：等权、IC加权、线性模型

5. **预测校准**
   - 创建`ml/calibration.py`
   - 预测区间和置信度估计

**产出文件**：
- `ml/label_generator.py`
- `ml/feature_engineer.py`
- `ml/ranker.py`
- `ml/train_ranker.py`
- `ml/calibration.py`
- `models/ranker_lgb_v1.pkl`
- `results/ranker_evaluation.html`

---

### Week 6: CVaR优化与执行模拟

**目标**：添加CVaR风险约束和交易成本模拟

**任务**：
1. **CVaR优化器**
   - 修改`risk_model/portfolio_optimizer.py`
   - 添加`optimize_cvar()`方法
   - Rockafellar-Uryasev formulation：
     ```python
     min: VaR + (1/(1-α)) * E[max(0, -r - VaR)]
     约束：
       sum(w) = 1
       0 <= w_i <= max_weight
       行业偏离 <= threshold
       换手率 <= threshold
     ```
   - 使用CVXPY + OSQP求解

2. **约束管理器**
   - 创建`risk_model/constraints.py`：ConstraintManager类
   - 行业中性：|w_industry - benchmark_industry| <= δ
   - 单票上限：w_i <= max_weight
   - 换手率：sum(|w_new - w_old|) <= turnover_limit
   - 流动性：w_i * portfolio_value <= ADV * liquidity_factor

3. **交易执行模拟器**
   - 创建`backtest/execution_simulator.py`：ExecutionSimulator类
   - 交易成本：
     - 手续费：0.03%
     - 印花税：0.1%（仅卖出）
     - 滑点：0.01%
     - 冲击成本：impact = α * (trade_size / ADV)^β
   - 停牌、涨跌停处理
   - 最小交易单位（100股）

4. **风险分解**
   - 增强`risk_model/risk_analyzer.py`
   - 风险归因：因子、事件、行业、个股

**产出文件**：
- 修改`risk_model/portfolio_optimizer.py`（添加CVaR方法）
- `risk_model/constraints.py`
- `backtest/execution_simulator.py`
- `results/portfolio_optimization_report.html`

---

### Week 7: 样本外回测与压力测试

**目标**：运行Walk-forward回测和消融实验

**任务**：
1. **对照实验**
   - Baseline-A：量化因子等权或IC加权
   - Baseline-B：量化因子 + 文本事件因子
   - Enhanced-C：Baseline-B + 市场状态动态权重
   - Enhanced-D：Enhanced-C + 排序学习 + CVaR优化

2. **Walk-forward回测**
   - 创建`backtest/walk_forward.py`
   - 滚动窗口：训练24个月，测试1个月
   - 每月/每季度重训练模型

3. **消融实验**
   - 创建`analysis/ablation.py`
   - 去掉文本因子
   - 去掉市场状态
   - 去掉排序学习
   - 去掉CVaR约束

4. **压力测试**
   - 创建`analysis/stress_test.py`
   - 增大交易成本
   - 文本数据延迟/缺失
   - 错误状态识别

5. **置信区间**
   - Bootstrap重采样
   - 计算指标的95%置信区间

**产出文件**：
- `backtest/walk_forward.py`
- `analysis/ablation.py`
- `analysis/stress_test.py`
- `results/backtest_comparison.csv`
- `results/backtest_report.html`

---

### Week 8: Dashboard与报告

**目标**：完善可视化Dashboard，生成答辩材料

**任务**：
1. **Streamlit Dashboard升级**
   - 读取最新`run_id`的结果
   - 新增页面：
     - 市场状态分析
     - 事件证据展示
     - 模型排名结果
     - 组合风险分解
     - Walk-forward回测

2. **策略解释生成**
   - 创建`nlp/strategy_explainer.py`
   - 基于RAG检索相关证据
   - LLM生成带引用的解释
   - 格式：事实（数值）+ 证据（文本）+ 解释（LLM）

3. **HTML/PDF报告**
   - 创建`scripts/generate_report.py`
   - 包含：数据来源、实验配置、结果对比、风险归因、证据链

4. **答辩材料**
   - PPT：18页，技术架构、核心创新、实验结果
   - 演示脚本：15分钟逐字稿
   - Q&A文档：常见问题和答案

**产出文件**：
- 修改`app.py`（新增页面）
- `nlp/strategy_explainer.py`
- `scripts/generate_report.py`
- `results/final_report.html`
- `docs/答辩PPT.pptx`
- `docs/演示脚本.md`
- `docs/Q&A.md`

---

## 关键文件清单

### 新建文件（~30个）
```
数据层：
- data/data_manifest.json
- docs/data_dictionary.md
- utils/pit_data_aligner.py
- utils/trading_calendar.py
- utils/data_validator.py
- tests/test_pit_data.py

因子层：
- factors/factor_registry.py

文本层：
- nlp/text_cleaner.py
- nlp/company_mapper.py
- nlp/event_extractor.py
- nlp/event_decay.py
- nlp/hybrid_retriever.py
- nlp/strategy_explainer.py
- data/text/events.parquet
- data/text/event_annotations.csv
- docs/event_annotation_guide.md

市场状态：
- analysis/regime_features.py
- analysis/regime_detector.py
- data/processed/regimes.parquet

机器学习：
- ml/label_generator.py
- ml/feature_engineer.py
- ml/ranker.py
- ml/train_ranker.py
- ml/calibration.py

风险优化：
- risk_model/constraints.py
- backtest/execution_simulator.py

回测分析：
- backtest/walk_forward.py
- analysis/ablation.py
- analysis/stress_test.py

报告生成：
- scripts/generate_report.py
```

### 修改文件（~8个）
```
- utils/data_loader.py（添加as_of_date参数）
- factors/*.py（6个因子模块添加时间戳）
- factors/factor_analyzer.py（增强）
- risk_model/portfolio_optimizer.py（添加CVaR方法）
- risk_model/risk_analyzer.py（风险归因）
- app.py（Dashboard新增页面）
- requirements.txt（添加依赖）
```

---

## 依赖包更新

在`requirements.txt`中添加：
```python
# Week 4-5: 机器学习和RAG
lightgbm>=4.0.0
xgboost>=2.0.0
shap>=0.42.0
rank-bm25>=0.2.2
sentence-transformers>=2.2.2
faiss-cpu>=1.7.4

# Week 4: 市场状态识别
hmmlearn>=0.3.0
ruptures>=1.1.0  # 变点检测（可选）

# Week 6: CVaR优化（已有cvxpy）
cvxpy>=1.3.0  # 取消注释

# Week 7-8: 可视化增强
plotly>=5.14.0
kaleido>=0.2.1  # 图表导出
```

---

## 验证计划

### 1. 点时数据验证
```python
# tests/test_pit_data.py
def test_no_future_leakage():
    """确保所有因子数据晚于计算日期"""
    pass

def test_announcement_date_alignment():
    """财务数据使用公告日期而非报告期"""
    pass

def test_text_knowledge_cutoff():
    """文本数据published_at早于effective_date"""
    pass
```

### 2. 事件抽取验证
```python
# 人工验证60-100条事件样本
# 计算准确率、召回率、F1-score
```

### 3. 排序模型验证
```python
# 样本外测试期（2023）
# 指标：Rank IC, ICIR, NDCG@10, NDCG@20
# 对比基线：等权、IC加权、线性模型
```

### 4. 组合优化验证
```python
# 检查约束满足：
# - 权重和 = 1
# - 单票权重 <= max_weight
# - 行业偏离 <= threshold
# - 换手率 <= threshold
```

### 5. 回测验证
```python
# Walk-forward回测（2019-2023）
# 指标：年化收益、夏普、Sortino、Calmar、最大回撤、CVaR、换手率、交易成本
# 分市场状态分析
# Bootstrap置信区间
```

### 6. 端到端测试
```bash
# 运行完整pipeline
python scripts/run_full_pipeline.py --config config_v2.json

# 检查输出：
# - data/processed/features_v2.parquet
# - data/processed/regimes.parquet
# - models/ranker_lgb_v1.pkl
# - results/backtest_v2.csv
# - results/final_report.html
```

---

## 风险与回退方案

### 数据问题
- **风险**：Tushare API限流或数据缺失
- **回退**：使用本地CSV/Parquet快照

### 文本质量不足
- **风险**：文本数据稀疏或噪音大
- **回退**：先使用公告和财报，降低新闻范围

### 标注时间不足
- **风险**：人工标注60-100条样本耗时
- **回退**：采用规则词典+结构化LLM弱监督，缩减为40-60条抽查

### 过拟合
- **风险**：排序模型在训练集过拟合
- **回退**：减少特征、滚动验证、限制调参、报告置信区间

### 优化不可行
- **风险**：CVaR优化求解失败
- **回退**：放宽约束，回退到最小方差或风险平价

### LLM错误
- **风险**：LLM输出格式错误或幻觉
- **回退**：结构化JSON输出、数值校验、证据引用、模板回退

---

## 时间估算

- Week 1: 数据底座（20-25小时）
- Week 2: 因子重构（15-20小时）
- Week 3: 事件抽取（20-25小时）
- Week 4: RAG + 状态识别（25-30小时）
- Week 5: 排序学习（25-30小时）
- Week 6: CVaR优化（20-25小时）
- Week 7: 回测分析（20-25小时）
- Week 8: Dashboard + 答辩（15-20小时）

**总计**：约160-200小时（6-8周全职）

---

## 成功标准

### 技术层面
- ✅ 通过点时数据泄漏测试
- ✅ 事件抽取F1 > 0.7（在60-100条验证集上）
- ✅ RAG检索Top-3相关率 > 0.8（在20-30个查询上）
- ✅ 排序模型Rank IC > 0.05，ICIR > 1.0
- ✅ 组合满足所有约束（权重和、行业中性、换手率）
- ✅ Walk-forward回测无数据泄漏

### 研究层面
- ✅ 完成4组对照实验（Baseline A/B, Enhanced C/D）
- ✅ 完成3组消融实验（去文本、去状态、去CVaR）
- ✅ 报告不同市场状态下表现
- ✅ 同时报告收益、风险、换手、成本、样本外稳定性
- ✅ 提供Bootstrap置信区间

### 答辩层面
- ✅ 15分钟内演示完整数据流
- ✅ 解释市场状态、事件因子、排序模型、CVaR优化
- ✅ 说明项目局限、数据问题、回退方案
- ✅ 区分程序事实、模型预测、LLM解释
