"""
Week 8 Day 1-2: LLM策略解释器
使用大模型生成自然语言的策略解释
"""
import pandas as pd
import numpy as np
import os
from datetime import datetime


class StrategyExplainer:
    """
    策略解释器

    功能：
    1. 解释选股逻辑
    2. 解释持仓组合
    3. 解释调仓决策
    4. 生成投资建议
    """

    def __init__(self, api_key=None, base_url=None):
        """
        初始化策略解释器

        Parameters:
        -----------
        api_key : str
            LLM API密钥（通义千问）
        base_url : str
            API基础URL
        """
        self.api_key = api_key
        self.base_url = base_url or "https://dashscope.aliyuncs.com/compatible-mode/v1"
        self.client = None

        print("[StrategyExplainer] 策略解释器初始化")

        if api_key:
            self._initialize_client()
        else:
            print("  [Warning] API密钥未设置，将使用模拟模式")

    def _initialize_client(self):
        """初始化LLM客户端"""
        try:
            from openai import OpenAI

            self.client = OpenAI(
                api_key=self.api_key,
                base_url=self.base_url
            )
            print("  [OK] LLM客户端初始化成功")

        except ImportError:
            print("  [Error] openai包未安装")
            print("  请运行: pip install openai")
        except Exception as e:
            print(f"  [Error] 客户端初始化失败: {str(e)}")

    def explain_holdings(
        self,
        holdings_df,
        factor_scores_df=None,
        model="qwen-plus",
        language="zh"
    ):
        """
        解释当前持仓组合

        Parameters:
        -----------
        holdings_df : pd.DataFrame
            持仓数据，包含 stock_code, weight, return等
        factor_scores_df : pd.DataFrame, optional
            因子得分数据
        model : str
            LLM模型
        language : str
            语言 (zh/en)

        Returns:
        --------
        str
            自然语言解释
        """
        if self.client is None:
            return self._mock_explanation(holdings_df, "holdings")

        # 构建prompt
        holdings_text = self._format_holdings(holdings_df)
        factor_text = self._format_factors(factor_scores_df) if factor_scores_df is not None else "暂无因子数据"

        if language == "zh":
            prompt = f"""
请作为专业的量化投资顾问，解释以下持仓组合的选股逻辑：

【当前持仓】
{holdings_text}

【因子得分】
{factor_text}

请从以下角度分析：
1. 为什么选择这些股票？每只股票的主要优势是什么？
2. 整体组合的风险收益特征如何？
3. 行业分布和风格特征如何？

要求：
- 使用专业但易懂的语言
- 突出关键信息和亮点
- 不超过300字
- 给出具体的数字和事实
"""
        else:
            prompt = f"""
As a professional quantitative investment advisor, explain the stock selection logic for the following portfolio:

【Current Holdings】
{holdings_text}

【Factor Scores】
{factor_text}

Please analyze from the following perspectives:
1. Why were these stocks selected? What are the main advantages of each?
2. What are the risk-return characteristics of the overall portfolio?
3. What are the industry distribution and style characteristics?

Requirements:
- Use professional but accessible language
- Highlight key insights
- Keep under 300 words
- Provide specific numbers and facts
"""

        try:
            response = self.client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": "你是专业的量化投资分析师。" if language == "zh" else "You are a professional quantitative investment analyst."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=800
            )

            explanation = response.choices[0].message.content.strip()
            return explanation

        except Exception as e:
            print(f"  [Error] LLM调用失败: {str(e)}")
            return self._mock_explanation(holdings_df, "holdings")

    def explain_rebalancing(
        self,
        old_holdings,
        new_holdings,
        reason="定期调仓",
        model="qwen-plus"
    ):
        """
        解释调仓决策

        Parameters:
        -----------
        old_holdings : pd.DataFrame
            调仓前持仓
        new_holdings : pd.DataFrame
            调仓后持仓
        reason : str
            调仓原因
        model : str
            LLM模型

        Returns:
        --------
        str
            调仓解释
        """
        if self.client is None:
            return self._mock_explanation(new_holdings, "rebalancing")

        # 找出变化
        old_stocks = set(old_holdings['stock_code'].tolist())
        new_stocks = set(new_holdings['stock_code'].tolist())

        added = new_stocks - old_stocks
        removed = old_stocks - new_stocks
        kept = old_stocks & new_stocks

        prompt = f"""
请解释本次调仓决策：

【调仓原因】
{reason}

【持仓变化】
- 新增: {', '.join(added) if added else '无'}
- 移除: {', '.join(removed) if removed else '无'}
- 保持: {', '.join(kept) if kept else '无'}

【新持仓列表】
{self._format_holdings(new_holdings)}

请说明：
1. 为什么新增这些股票？
2. 为什么移除那些股票？
3. 本次调仓的预期效果是什么？

要求简洁明了，不超过200字。
"""

        try:
            response = self.client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": "你是量化策略分析师。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=600
            )

            explanation = response.choices[0].message.content.strip()
            return explanation

        except Exception as e:
            print(f"  [Error] LLM调用失败: {str(e)}")
            return self._mock_explanation(new_holdings, "rebalancing")

    def generate_investment_advice(
        self,
        holdings_df,
        market_condition="normal",
        risk_level="moderate",
        model="qwen-plus"
    ):
        """
        生成投资建议

        Parameters:
        -----------
        holdings_df : pd.DataFrame
            当前持仓
        market_condition : str
            市场状况 (bull/bear/normal)
        risk_level : str
            风险偏好 (conservative/moderate/aggressive)
        model : str
            LLM模型

        Returns:
        --------
        str
            投资建议
        """
        if self.client is None:
            return self._mock_advice()

        market_desc = {
            'bull': '牛市上涨',
            'bear': '熊市下跌',
            'normal': '震荡整理'
        }

        risk_desc = {
            'conservative': '保守型',
            'moderate': '稳健型',
            'aggressive': '激进型'
        }

        prompt = f"""
基于当前市场环境和投资者风险偏好，提供投资建议：

【市场状况】{market_desc.get(market_condition, '正常')}

【风险偏好】{risk_desc.get(risk_level, '稳健')}

【当前持仓】
{self._format_holdings(holdings_df)}

请提供：
1. 当前持仓的适应性评估
2. 是否需要调整，如何调整
3. 风险提示
4. 后续关注点

要求：
- 给出可操作的建议
- 考虑市场环境和风险偏好
- 不超过250字
"""

        try:
            response = self.client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": "你是资深的投资顾问。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=700
            )

            advice = response.choices[0].message.content.strip()
            return advice

        except Exception as e:
            print(f"  [Error] LLM调用失败: {str(e)}")
            return self._mock_advice()

    def _format_holdings(self, holdings_df):
        """格式化持仓数据"""
        if holdings_df is None or len(holdings_df) == 0:
            return "暂无持仓"

        text = []
        for idx, row in holdings_df.head(10).iterrows():
            stock = row.get('stock_code', 'N/A')
            weight = row.get('weight', 0) * 100
            ret = row.get('return', 0) * 100

            text.append(f"{stock}: 权重{weight:.1f}%, 收益{ret:+.2f}%")

        return "\n".join(text)

    def _format_factors(self, factor_scores_df):
        """格式化因子得分"""
        if factor_scores_df is None or len(factor_scores_df) == 0:
            return "暂无因子数据"

        # 简化显示前5只
        text = []
        for idx, row in factor_scores_df.head(5).iterrows():
            stock = row.get('stock_code', 'N/A')

            factors = []
            for col in row.index:
                if 'factor' in col or 'score' in col:
                    factors.append(f"{col}={row[col]:.2f}")

            if len(factors) > 0:
                text.append(f"{stock}: {', '.join(factors[:3])}")

        return "\n".join(text)

    def _mock_explanation(self, holdings_df, mode="holdings"):
        """生成模拟解释（不调用API）"""
        if mode == "holdings":
            return f"""
【持仓组合解释】（模拟模式）

本次选股基于多因子模型，综合考虑了价值、成长、质量和动量四大维度。

当前持仓共{len(holdings_df)}只股票，主要特征：

1. **选股逻辑**：优先选择估值合理、业绩增长稳定的优质个股
2. **风险特征**：组合整体波动率适中，夏普比率良好
3. **行业分布**：相对均衡，避免行业集中风险

注：这是模拟解释。配置API后可获得基于实际数据的智能解释。
"""
        else:
            return f"""
【调仓决策】（模拟模式）

本次调仓基于因子得分更新和风险控制需要。

主要调整：
- 新增高质量成长股，把握市场机会
- 减持估值偏高个股，控制回撤风险

预期效果：提升组合收益，优化风险收益比。

注：这是模拟解释。配置API后可获得智能分析。
"""

    def _mock_advice(self):
        """生成模拟建议"""
        return """
【投资建议】（模拟模式）

1. **持仓评估**：当前组合质量良好，符合风险偏好
2. **调整建议**：可考虑适度增加防御性品种
3. **风险提示**：关注市场波动，保持适度分散
4. **后续关注**：密切跟踪宏观经济和政策变化

注：这是模拟建议。配置API后可获得个性化智能建议。
"""


if __name__ == '__main__':
    print("="*70)
    print("Strategy Explainer - Ready")
    print("="*70)
    print("\nUsage:")
    print("  1. Register Qwen API: https://dashscope.console.aliyun.com/")
    print("  2. Set API key in config.py")
    print("  3. Run: python tests/test_week8_day1-2.py")
