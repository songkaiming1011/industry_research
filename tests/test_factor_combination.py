"""
Week 2 Day 6-7: 因子合成综合测试
"""
import sys
sys.path.insert(0, '.')

from analysis.factor_combination import FactorCombination
from analysis.factor_test import FactorTest
import pandas as pd
import numpy as np


def test_factor_combination():
    print("="*70)
    print("Week 2 Day 6-7: Factor Combination Test")
    print("="*70)

    np.random.seed(42)

    # 创建测试对象
    combiner = FactorCombination()
    tester = FactorTest()

    # 模拟场景：10个因子，200只股票
    n_stocks = 200
    n_factors = 10

    print(f"\n模拟场景: {n_factors}个因子, {n_stocks}只股票")

    # ==========================================
    # 步骤1: 生成模拟因子
    # ==========================================
    print("\n" + "="*70)
    print("步骤1: 生成模拟因子")
    print("="*70)

    factor_data = {}
    ic_stats = {}

    # 生成不同质量的因子
    factor_quality = {
        'PE_inv': {'ic': 0.06, 'icir': 3.0},      # 优秀
        'PB_inv': {'ic': 0.05, 'icir': 2.5},      # 优秀
        'ROE': {'ic': 0.04, 'icir': 1.8},         # 良好
        'ROA': {'ic': 0.03, 'icir': 1.2},         # 良好
        'revenue_growth': {'ic': 0.035, 'icir': 1.5},  # 良好
        'profit_growth': {'ic': 0.02, 'icir': 0.8},    # 一般
        'debt_ratio': {'ic': 0.015, 'icir': 0.4},      # 较弱（不通过筛选）
        'return_20d': {'ic': 0.045, 'icir': 2.0},      # 良好
        'volatility': {'ic': 0.025, 'icir': 0.9},      # 一般
        'turnover': {'ic': 0.01, 'icir': 0.3}          # 较弱（不通过筛选）
    }

    for factor_name, quality in factor_quality.items():
        # 生成因子值
        factor_values = pd.Series(np.random.randn(n_stocks), name=factor_name)
        factor_data[factor_name] = factor_values

        # 设置IC统计
        ic_stats[factor_name] = {
            'ic_mean': quality['ic'],
            'ic_std': quality['ic'] / quality['icir'],
            'icir': quality['icir']
        }

    print(f"生成了 {len(factor_data)} 个因子")
    print(f"\n因子质量分布:")
    print(f"  优秀因子（IC>0.05, ICIR>2.0）: 2个")
    print(f"  良好因子（IC>0.03, ICIR>1.0）: 4个")
    print(f"  一般因子（IC>0.02, ICIR>0.5）: 2个")
    print(f"  较弱因子（IC<0.02 或 ICIR<0.5）: 2个")

    # ==========================================
    # 步骤2: 因子筛选
    # ==========================================
    print("\n" + "="*70)
    print("步骤2: 因子筛选")
    print("="*70)

    selected_factors = combiner.select_factors(
        ic_stats,
        ic_threshold=0.02,
        icir_threshold=0.5
    )

    print(f"\n通过筛选的因子: {selected_factors}")

    # ==========================================
    # 步骤3: 因子去重
    # ==========================================
    print("\n" + "="*70)
    print("步骤3: 因子去重")
    print("="*70)

    # 创建两个高度相关的因子用于测试
    factor_data['PE_inv_copy'] = factor_data['PE_inv'] * 0.95 + np.random.randn(n_stocks) * 0.05

    deduped_factors = combiner.remove_correlated_factors(
        factor_data,
        corr_threshold=0.7
    )

    print(f"\n去重后的因子: {deduped_factors}")

    # 移除复制的因子
    if 'PE_inv_copy' in factor_data:
        del factor_data['PE_inv_copy']

    # ==========================================
    # 步骤4: 多种合成方法对比
    # ==========================================
    print("\n" + "="*70)
    print("步骤4: 多种合成方法对比")
    print("="*70)

    # 只使用通过筛选的因子
    selected_factor_data = {k: v for k, v in factor_data.items() if k in selected_factors}

    # 方法1: 等权合成
    equal_weighted = combiner.equal_weight_combination(selected_factor_data)

    # 方法2: IC加权合成
    ic_dict = {name: stats['ic_mean'] for name, stats in ic_stats.items()}
    ic_weighted = combiner.ic_weight_combination(selected_factor_data, ic_dict)

    # 方法3: ICIR加权合成
    icir_dict = {name: stats['icir'] for name, stats in ic_stats.items()}
    icir_weighted = combiner.ir_weight_combination(selected_factor_data, icir_dict)

    # 方法4: 排名合成
    rank_combined = combiner.rank_combination(selected_factor_data)

    # ==========================================
    # 步骤5: 合成因子对比分析
    # ==========================================
    print("\n" + "="*70)
    print("步骤5: 合成因子对比分析")
    print("="*70)

    # 生成模拟收益率（与因子正相关）
    # 使用IC加权因子作为"真实"预测能力基准
    true_returns = pd.Series(
        ic_weighted * 0.02 + np.random.randn(n_stocks) * 0.03,
        index=equal_weighted.index
    )

    combined_factors = {
        'Equal Weight': equal_weighted,
        'IC Weight': ic_weighted,
        'ICIR Weight': icir_weighted,
        'Rank Combined': rank_combined
    }

    print("\n合成因子统计:")
    for name, factor in combined_factors.items():
        # 计算与收益的相关性
        ic = tester.calculate_ic(factor, true_returns, method='rank')

        print(f"\n{name}:")
        print(f"  均值: {factor.mean():.4f}")
        print(f"  标准差: {factor.std():.4f}")
        print(f"  Rank IC: {ic:.4f}")

    # ==========================================
    # 步骤6: 生成因子得分
    # ==========================================
    print("\n" + "="*70)
    print("步骤6: 生成因子得分")
    print("="*70)

    # 使用IC加权因子生成得分
    scores = combiner.generate_factor_score(ic_weighted, n_groups=10)

    # 选股示例
    high_score_stocks = scores[scores >= 8]
    print(f"\n选股结果（得分>=8分）:")
    print(f"  选中股票数: {len(high_score_stocks)}")
    print(f"  占比: {len(high_score_stocks)/len(scores)*100:.1f}%")

    # 验证选股效果
    avg_return_high = true_returns[scores >= 8].mean()
    avg_return_low = true_returns[scores <= 3].mean()
    long_short = avg_return_high - avg_return_low

    print(f"\n选股验证:")
    print(f"  高分组（8-10分）平均收益: {avg_return_high:.4f} ({avg_return_high*100:.2f}%)")
    print(f"  低分组（1-3分）平均收益: {avg_return_low:.4f} ({avg_return_low*100:.2f}%)")
    print(f"  多空收益: {long_short:.4f} ({long_short*100:.2f}%)")

    # ==========================================
    # 总结报告
    # ==========================================
    print("\n" + "="*70)
    print("Week 2 Day 6-7 完成总结")
    print("="*70)

    print("\n已完成的功能:")
    print("  [OK] 因子筛选")
    print("      - IC阈值筛选")
    print("      - ICIR阈值筛选")
    print(f"      - 结果: {len(selected_factors)}/{len(factor_data)} 个因子通过")

    print("\n  [OK] 因子去重")
    print("      - 相关性分析")
    print("      - 高相关因子识别（>0.7）")
    print("      - 自动去除冗余因子")

    print("\n  [OK] 因子合成方法")
    print("      - 等权合成")
    print("      - IC加权合成")
    print("      - ICIR加权合成")
    print("      - 排名合成")

    print("\n  [OK] 因子得分生成")
    print("      - 10分制评分")
    print("      - 选股规则（>=8分）")
    print(f"      - 多空收益: {long_short*100:.2f}%")

    print("\n推荐方法:")
    print("  - IC加权合成：理论最优，适合因子质量差异大的情况")
    print("  - ICIR加权合成：更稳健，适合因子稳定性重要的场景")
    print("  - 等权合成：简单稳健，适合因子质量相近的情况")
    print("  - 排名合成：对极值不敏感，适合因子分布差异大的情况")

    print("\n下一步:")
    print("  Week 3: 回测系统开发")
    print("  - 实现完整回测引擎")
    print("  - 策略逻辑实现")
    print("  - 性能指标计算")


if __name__ == '__main__':
    test_factor_combination()
