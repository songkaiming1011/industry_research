"""
Week 8 Day 1-2: LLM策略解释测试
"""
import sys
sys.path.insert(0, '.')

import pandas as pd
import numpy as np
import os


def run_strategy_explainer():
    """测试策略解释器"""
    print("="*70)
    print("Week 8 Day 1-2: LLM Strategy Explainer Test")
    print("="*70)

    # 初始化解释器
    from nlp.strategy_explainer import StrategyExplainer

    # 检查API密钥
    api_key = None
    if os.path.exists('config.py'):
        try:
            from config import QWEN_API_KEY
            api_key = QWEN_API_KEY
            print("[OK] Qwen API key loaded")
        except:
            print("[Info] Qwen API key not found, using mock mode")

    explainer = StrategyExplainer(api_key=api_key)

    # 准备测试数据
    print("\n准备测试数据...")

    # 模拟持仓
    holdings = pd.DataFrame({
        'stock_code': ['600519.SH', '000858.SZ', '600036.SH', '601318.SH', '000333.SZ'],
        'weight': [0.25, 0.20, 0.20, 0.20, 0.15],
        'return': [0.15, 0.12, 0.08, 0.10, 0.18]
    })

    # 模拟因子得分
    factor_scores = pd.DataFrame({
        'stock_code': ['600519.SH', '000858.SZ', '600036.SH', '601318.SH', '000333.SZ'],
        'value_factor': [8.5, 7.2, 6.8, 7.5, 8.0],
        'growth_factor': [9.0, 8.5, 7.0, 7.8, 9.2],
        'quality_factor': [9.5, 8.8, 8.2, 8.5, 8.0],
        'sentiment_factor': [0.8, 0.6, 0.5, 0.7, 0.9]
    })

    print("[OK] Test data prepared")

    # 测试1：解释持仓
    print("\n" + "="*70)
    print("Test 1: Explain Holdings")
    print("="*70)

    explanation = explainer.explain_holdings(
        holdings_df=holdings,
        factor_scores_df=factor_scores
    )

    print("\n【持仓解释】")
    print(explanation)

    # 测试2：解释调仓
    print("\n" + "="*70)
    print("Test 2: Explain Rebalancing")
    print("="*70)

    # 模拟调仓前持仓
    old_holdings = holdings.copy()

    # 模拟调仓后持仓（替换一只股票）
    new_holdings = holdings.copy()
    new_holdings.loc[4, 'stock_code'] = '600887.SH'

    rebal_explanation = explainer.explain_rebalancing(
        old_holdings=old_holdings,
        new_holdings=new_holdings,
        reason="因子得分更新，优化组合配置"
    )

    print("\n【调仓解释】")
    print(rebal_explanation)

    # 测试3：投资建议
    print("\n" + "="*70)
    print("Test 3: Investment Advice")
    print("="*70)

    advice = explainer.generate_investment_advice(
        holdings_df=holdings,
        market_condition="normal",
        risk_level="moderate"
    )

    print("\n【投资建议】")
    print(advice)

    # 保存结果
    print("\n" + "="*70)
    print("Saving results...")
    print("="*70)

    os.makedirs('results/week8', exist_ok=True)

    with open('results/week8/strategy_explanations.txt', 'w', encoding='utf-8') as f:
        f.write("=" * 70 + "\n")
        f.write("Week 8 Day 1-2: Strategy Explanations\n")
        f.write("=" * 70 + "\n\n")

        f.write("【持仓解释】\n")
        f.write(explanation + "\n\n")

        f.write("【调仓解释】\n")
        f.write(rebal_explanation + "\n\n")

        f.write("【投资建议】\n")
        f.write(advice + "\n")

    print("[OK] Results saved: results/week8/strategy_explanations.txt")

    return True


def test_strategy_explainer(monkeypatch):
    import config
    monkeypatch.delenv('QWEN_API_KEY', raising=False)
    monkeypatch.setattr(config, 'QWEN_API_KEY', '')
    assert run_strategy_explainer(), 'Mock strategy explanation failed'
    from pathlib import Path
    text = Path('results/week8/strategy_explanations.txt').read_text(encoding='utf-8')
    assert '模拟模式' in text
    assert '【持仓解释】' in text and '【调仓解释】' in text and '【投资建议】' in text


def main():
    """主函数"""
    success = run_strategy_explainer()

    print("\n" + "="*70)
    print("Week 8 Day 1-2 Summary")
    print("="*70)

    if success:
        print("\nCompleted tasks:")
        print("  [OK] LLM strategy explainer implementation")
        print("      - Holdings explanation")
        print("      - Rebalancing explanation")
        print("      - Investment advice generation")

        print("\n  [OK] Testing")
        print("      - Mock mode (no API)")
        print("      - Real API mode (if configured)")

        print("\nGenerated files:")
        print("  - nlp/strategy_explainer.py")
        print("  - results/week8/strategy_explanations.txt")

        print("\nKey features:")
        print("  1. Natural language explanations")
        print("  2. Multi-perspective analysis")
        print("  3. Actionable insights")
        print("  4. Mock mode for testing")

        print("\nNext steps:")
        print("  Week 8 Day 3-4: Streamlit Dashboard")
        print("  - Interactive UI")
        print("  - Real-time visualization")
        print("  - Integrated all features")

    else:
        print("\n[Error] Test failed")


if __name__ == '__main__':
    main()
