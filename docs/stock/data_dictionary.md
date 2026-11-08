# 数据字典 - 多模态事件驱动股票组合系统

> **版本**: v2.0  
> **更新日期**: 2024-10-20  
> **用途**: 统一所有数据表的字段定义和时间语义

---

## 统一时间字段规范

所有数据表必须包含以下核心时间字段：

| 字段名 | 类型 | 说明 | 示例 |
|--------|------|------|------|
| `security_id` | string | 股票唯一标识（带交易所后缀） | "600519.SH" |
| `trade_date` | date | 交易日期（自然日） | "2024-03-15" |
| `published_at` | datetime | 数据发布时间（实际公告时间） | "2024-03-15 16:30:00" |
| `effective_at` | datetime | 数据生效时间（可用于交易的时间） | "2024-03-18 09:30:00" |
| `source` | string | 数据来源 | "tushare", "akshare", "manual" |
| `data_version` | string | 数据版本标识 | "v2.0_20240320" |
| `run_id` | string | 实验运行ID | "run_20240320_143052" |

### 时间字段语义

**点时数据规则**：
- `published_at`: 信息首次公开的时间（如财报公告日期、新闻发布时间）
- `effective_at`: 信息可以被用于交易决策的时间（通常为 `published_at` 后的下一个交易日开盘）
- `trade_date`: 交易发生的日期（仅日期，不含时分秒）

**关键原则**：
1. 任何特征计算时，只能使用 `effective_at <= 当前时间` 的数据
2. 财务数据必须使用 `f_ann_date`（实际公告日期）而非 `end_date`（报告期结束日期）
3. 文本数据的 `published_at` 必须早于 `effective_at`，中间至少间隔1个交易日

---

## 数据表定义

### 1. market_daily - 市场日线行情

**路径**: `data/raw/market_daily.parquet`

| 字段名 | 类型 | 说明 | 缺失值处理 |
|--------|------|------|-----------|
| security_id | string | 股票代码 | 不允许缺失 |
| trade_date | date | 交易日期 | 不允许缺失 |
| open | float | 开盘价 | 前值填充 |
| high | float | 最高价 | 前值填充 |
| low | float | 最低价 | 前值填充 |
| close | float | 收盘价 | 不允许缺失 |
| pre_close | float | 前收盘价 | 不允许缺失 |
| change | float | 涨跌额 | 计算得出 |
| pct_chg | float | 涨跌幅(%) | 计算得出 |
| vol | float | 成交量(手) | 填充0 |
| amount | float | 成交额(千元) | 填充0 |
| adj_factor | float | 复权因子 | 不允许缺失 |
| turnover_rate | float | 换手率(%) | 填充0 |
| total_mv | float | 总市值(万元) | 线性插值 |
| circ_mv | float | 流通市值(万元) | 线性插值 |
| published_at | datetime | 发布时间（当日16:00） | 自动生成 |
| effective_at | datetime | 生效时间（次日09:30） | 自动生成 |
| source | string | 数据源 | "tushare" |

**更新频率**: 每日
**回看窗口**: 最近3年
**数据源**: Tushare `daily` 接口

---

### 2. fundamentals - 财务基本面数据

**路径**: `data/raw/fundamentals.parquet`

| 字段名 | 类型 | 说明 | 缺失值处理 |
|--------|------|------|-----------|
| security_id | string | 股票代码 | 不允许缺失 |
| trade_date | date | 对齐的交易日期 | 不允许缺失 |
| end_date | date | 报告期结束日期 | 不允许缺失 |
| ann_date | date | 公告日期（Tushare原始） | 不允许缺失 |
| f_ann_date | date | **实际公告日期**（用于点时对齐） | 不允许缺失 |
| report_type | int | 报告类型(1-4季报) | 不允许缺失 |
| total_revenue | float | 营业总收入 | 填充0 |
| total_profit | float | 利润总额 | 填充0 |
| net_profit | float | 净利润 | 填充0 |
| eps | float | 基本每股收益 | 填充0 |
| roe | float | 净资产收益率(%) | 填充0 |
| roa | float | 总资产收益率(%) | 填充0 |
| gross_margin | float | 销售毛利率(%) | 填充0 |
| debt_to_assets | float | 资产负债率(%) | 填充0 |
| current_ratio | float | 流动比率 | 填充1 |
| published_at | datetime | 发布时间（f_ann_date 16:00） | 从f_ann_date生成 |
| effective_at | datetime | 生效时间（f_ann_date后下一交易日09:30） | 自动计算 |
| source | string | 数据源 | "tushare" |

**更新频率**: 季度（3/6/9/12月）
**回看窗口**: 最近5年
**数据源**: Tushare `fina_indicator` 接口

**关键注意**：
- 必须使用 `f_ann_date` 而非 `end_date` 进行时间对齐
- `effective_at` = `f_ann_date` 后的下一个交易日 + T+1缓冲

---

### 3. universe - 股票池与状态

**路径**: `data/raw/universe.parquet`

| 字段名 | 类型 | 说明 | 缺失值处理 |
|--------|------|------|-----------|
| security_id | string | 股票代码 | 不允许缺失 |
| trade_date | date | 交易日期 | 不允许缺失 |
| is_hs300 | bool | 是否为沪深300成分股 | 默认False |
| list_date | date | 上市日期 | 不允许缺失 |
| delist_date | date | 退市日期 | 允许缺失 |
| is_st | bool | 是否ST/\*ST | 默认False |
| is_suspended | bool | 是否停牌 | 默认False |
| industry_sw_l1 | string | 申万一级行业 | "未知" |
| industry_sw_l2 | string | 申万二级行业 | "未知" |
| market_cap_group | string | 市值分组(large/mid/small) | "mid" |
| published_at | datetime | 发布时间 | 自动生成 |
| effective_at | datetime | 生效时间 | 自动生成 |
| source | string | 数据源 | "tushare" |

**更新频率**: 每日
**回看窗口**: 最近3年
**数据源**: Tushare `stock_basic`, `index_weight`, `suspend_d` 接口

---

### 4. documents - 文本文档

**路径**: `data/text/documents.parquet`

| 字段名 | 类型 | 说明 | 缺失值处理 |
|--------|------|------|-----------|
| document_id | string | 文档唯一ID | 不允许缺失 |
| security_id | string | 关联股票代码 | 不允许缺失 |
| title | string | 文档标题 | 空字符串 |
| content | string | 文档正文 | 不允许缺失 |
| doc_type | string | 文档类型(news/announcement/report) | 不允许缺失 |
| source | string | 来源(东方财富/新浪财经/tushare) | 不允许缺失 |
| source_url | string | 原文URL | 空字符串 |
| published_at | datetime | 发布时间 | 不允许缺失 |
| effective_at | datetime | 生效时间（published_at后下一交易日） | 自动计算 |
| content_hash | string | 内容MD5哈希（用于去重） | 自动生成 |
| word_count | int | 字数 | 自动计算 |
| data_version | string | 数据版本 | "v2.0" |

**更新频率**: 实时/每日
**回看窗口**: 最近2年
**数据源**: Tushare `news`, `anns`, Akshare新闻接口

---

### 5. events - 金融事件

**路径**: `data/text/events.parquet`

| 字段名 | 类型 | 说明 | 缺失值处理 |
|--------|------|------|-----------|
| event_id | string | 事件唯一ID | 不允许缺失 |
| document_id | string | 关联文档ID | 不允许缺失 |
| security_id | string | 关联股票代码 | 不允许缺失 |
| event_type | string | 事件类型（8大类） | 不允许缺失 |
| direction | int | 方向(1=利好/-1=利空/0=中性) | 默认0 |
| magnitude | float | 事件强度(0-1) | 默认0.5 |
| confidence | float | 置信度(0-1) | 默认0.8 |
| evidence_span | string | 证据片段（原文摘录） | 空字符串 |
| published_at | datetime | 事件发布时间 | 从document继承 |
| effective_at | datetime | 事件生效时间 | 从document继承 |
| source | string | 数据源 | 从document继承 |
| model | string | 抽取模型版本 | "event_extractor_v1" |
| extraction_time | datetime | 抽取时间戳 | 自动生成 |

**事件类型定义**：
1. `业绩增长` - 营收、利润大幅增长
2. `业绩下滑` - 营收、利润下滑
3. `订单合同` - 重大订单、合同签订
4. `股东变动` - 增持、减持、回购
5. `诉讼处罚` - 诉讼、处罚、调查
6. `并购重组` - 并购、重组、资产注入
7. `政策影响` - 政策、行业监管变化
8. `分红回购` - 分红、回购预案

**更新频率**: 每日
**数据源**: 从documents表抽取

---

### 6. features - 因子特征

**路径**: `data/processed/features.parquet`

| 字段名 | 类型 | 说明 | 缺失值处理 |
|--------|------|------|-----------|
| security_id | string | 股票代码 | 不允许缺失 |
| trade_date | date | 交易日期 | 不允许缺失 |
| factor_date | date | 因子计算日期 | 不允许缺失 |
| data_as_of_date | date | 数据截止日期 | 不允许缺失 |
| lookback_start | date | 回看窗口起始日期 | 不允许缺失 |
| [因子名称] | float | 各类因子值 | 按因子类型处理 |
| missing_ratio | float | 该股票数据缺失率 | 自动计算 |
| text_coverage | float | 文本数据覆盖率 | 自动计算 |
| feature_version | string | 特征版本 | "v2.0" |
| run_id | string | 实验运行ID | 自动生成 |

**更新频率**: 每日
**数据源**: 从market_daily, fundamentals, events计算

---

### 7. regimes - 市场状态

**路径**: `data/processed/regimes.parquet`

| 字段名 | 类型 | 说明 | 缺失值处理 |
|--------|------|------|-----------|
| trade_date | date | 交易日期 | 不允许缺失 |
| regime_state | int | 状态编号(0-3) | 不允许缺失 |
| regime_prob_0 | float | 状态0概率 | 不允许缺失 |
| regime_prob_1 | float | 状态1概率 | 不允许缺失 |
| regime_prob_2 | float | 状态2概率 | 不允许缺失 |
| regime_prob_3 | float | 状态3概率 | 不允许缺失 |
| regime_duration | int | 当前状态持续天数 | 自动计算 |
| benchmark_return | float | 基准指数收益率 | 不允许缺失 |
| volatility_20d | float | 20日波动率 | 不允许缺失 |
| volatility_60d | float | 60日波动率 | 不允许缺失 |
| model_version | string | 模型版本 | "hmm_v1" |

**状态定义**：
- 状态0: 低波动上行
- 状态1: 高波动上行
- 状态2: 低波动震荡
- 状态3: 高波动下行

**更新频率**: 每日
**数据源**: HMM模型训练

---

### 8. portfolio_runs - 组合运行记录

**路径**: `data/processed/portfolio_runs.parquet`

| 字段名 | 类型 | 说明 | 缺失值处理 |
|--------|------|------|-----------|
| run_id | string | 运行ID | 不允许缺失 |
| rebalance_date | date | 调仓日期 | 不允许缺失 |
| security_id | string | 股票代码 | 不允许缺失 |
| weight | float | 权重 | 不允许缺失 |
| predicted_return | float | 预测收益率 | 不允许缺失 |
| predicted_rank | int | 预测排名 | 不允许缺失 |
| industry | string | 行业 | 不允许缺失 |
| trade_action | string | 交易动作(buy/sell/hold) | 不允许缺失 |
| trade_shares | int | 交易股数 | 默认0 |
| trade_cost | float | 交易成本 | 默认0 |
| risk_contribution | float | 风险贡献度 | 自动计算 |
| optimization_method | string | 优化方法 | "cvar" |

**更新频率**: 调仓周期（如20日）
**数据源**: 组合优化器输出

---

## 数据质量标准

### 完整性
- 核心字段（security_id, trade_date, published_at, effective_at）缺失率 = 0%
- 数值字段缺失率 < 5%
- 文本字段缺失率 < 10%

### 一致性
- `effective_at` >= `published_at`
- `effective_at` 必须为交易日
- `security_id` 格式验证：6位数字 + "." + 交易所代码(SH/SZ)

### 时效性
- 日线数据延迟 < 1个交易日
- 财务数据延迟 < 3个交易日
- 文本数据延迟 < 1天

### 准确性
- 价格数据无异常跳变（日涨跌幅 < ±20%除涨跌停）
- 财务数据无负值（除特殊情况）
- 文本内容无乱码

---

## 数据版本控制

### 版本命名规范
格式：`v{major}.{minor}_{date}`

示例：`v2.0_20240320`

### 版本变更日志

| 版本 | 日期 | 变更内容 |
|------|------|---------|
| v2.0_20240320 | 2024-03-20 | 引入点时数据规则，添加effective_at字段 |
| v1.0_20240101 | 2024-01-01 | 初始版本 |

---

## 附录：字段映射表

### Tushare API 字段映射

| Tushare字段 | 系统字段 | 说明 |
|------------|---------|------|
| ts_code | security_id | 需要转换格式 |
| trade_date | trade_date | 直接映射 |
| ann_date | published_at | 转为datetime |
| f_ann_date | effective_at | 转为datetime + 交易日对齐 |

---

**文档维护者**：股票策略开发团队  
**最后审核**：2024-10-20
