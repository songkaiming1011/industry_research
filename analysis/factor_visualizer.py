# analysis/factor_visualizer.py
# 股票多因子选股策略 - 因子可视化

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from matplotlib import rcParams

# 设置中文字体
rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'Arial']
rcParams['axes.unicode_minus'] = False


class FactorVisualizer:
    """
    因子可视化类

    功能：
    1. IC时序图
    2. 分层收益图
    3. 因子相关性热力图
    4. 因子分布图
    """

    def __init__(self):
        """初始化可视化器"""
        self.fig_count = 0
        print("[FactorVisualizer] 因子可视化器初始化完成")

    def plot_ic_series(self, ic_series, title='IC Time Series', save_path=None):
        """
        绘制IC时间序列图

        Parameters:
        -----------
        ic_series : pd.Series
            IC时间序列
        title : str
            图表标题
        save_path : str
            保存路径（可选）
        """
        fig, axes = plt.subplots(2, 1, figsize=(12, 8))

        # 子图1: IC时序图
        axes[0].plot(ic_series.index, ic_series.values, linewidth=1, alpha=0.7)
        axes[0].axhline(y=0, color='red', linestyle='--', linewidth=1)
        axes[0].axhline(y=ic_series.mean(), color='green', linestyle='--',
                       linewidth=1.5, label=f'Mean: {ic_series.mean():.4f}')
        axes[0].set_title(title, fontsize=14, fontweight='bold')
        axes[0].set_ylabel('IC', fontsize=12)
        axes[0].legend()
        axes[0].grid(True, alpha=0.3)

        # 子图2: IC分布直方图
        axes[1].hist(ic_series.values, bins=30, alpha=0.7, edgecolor='black')
        axes[1].axvline(x=ic_series.mean(), color='red', linestyle='--',
                       linewidth=2, label=f'Mean: {ic_series.mean():.4f}')
        axes[1].axvline(x=0, color='black', linestyle='-', linewidth=1)
        axes[1].set_title('IC Distribution', fontsize=14, fontweight='bold')
        axes[1].set_xlabel('IC', fontsize=12)
        axes[1].set_ylabel('Frequency', fontsize=12)
        axes[1].legend()
        axes[1].grid(True, alpha=0.3)

        plt.tight_layout()

        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            print(f"[FactorVisualizer] IC图表已保存: {save_path}")

        plt.show()

    def plot_layered_returns(self, group_returns, title='Layered Returns', save_path=None):
        """
        绘制分层收益柱状图

        Parameters:
        -----------
        group_returns : pd.Series or dict
            各组收益率
        title : str
            图表标题
        save_path : str
            保存路径
        """
        if isinstance(group_returns, dict):
            group_returns = pd.Series(group_returns)

        fig, ax = plt.subplots(figsize=(10, 6))

        groups = group_returns.index
        returns = group_returns.values * 100  # 转换为百分比

        colors = ['red' if r < 0 else 'green' for r in returns]
        bars = ax.bar(groups, returns, color=colors, alpha=0.7, edgecolor='black')

        # 在柱子上显示数值
        for bar, value in zip(bars, returns):
            height = bar.get_height()
            ax.text(bar.get_x() + bar.get_width()/2., height,
                   f'{value:.2f}%',
                   ha='center', va='bottom' if height > 0 else 'top',
                   fontsize=10)

        ax.set_title(title, fontsize=14, fontweight='bold')
        ax.set_xlabel('Group', fontsize=12)
        ax.set_ylabel('Average Return (%)', fontsize=12)
        ax.axhline(y=0, color='black', linestyle='--', linewidth=1)
        ax.grid(True, alpha=0.3, axis='y')

        plt.tight_layout()

        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            print(f"[FactorVisualizer] 分层收益图已保存: {save_path}")

        plt.show()

    def plot_correlation_heatmap(self, corr_matrix, title='Factor Correlation', save_path=None):
        """
        绘制因子相关性热力图

        Parameters:
        -----------
        corr_matrix : pd.DataFrame
            相关性矩阵
        title : str
            图表标题
        save_path : str
            保存路径
        """
        fig, ax = plt.subplots(figsize=(10, 8))

        sns.heatmap(
            corr_matrix,
            annot=True,
            fmt='.2f',
            cmap='RdYlGn',
            center=0,
            square=True,
            linewidths=1,
            cbar_kws={"shrink": 0.8},
            ax=ax
        )

        ax.set_title(title, fontsize=14, fontweight='bold')

        plt.tight_layout()

        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            print(f"[FactorVisualizer] 相关性热力图已保存: {save_path}")

        plt.show()

    def plot_factor_distribution(self, factor_values, title='Factor Distribution', save_path=None):
        """
        绘制因子分布图

        Parameters:
        -----------
        factor_values : pd.Series
            因子值
        title : str
            图表标题
        save_path : str
            保存路径
        """
        fig, axes = plt.subplots(1, 2, figsize=(14, 5))

        # 子图1: 直方图
        axes[0].hist(factor_values.dropna(), bins=50, alpha=0.7, edgecolor='black')
        axes[0].axvline(x=factor_values.mean(), color='red', linestyle='--',
                       linewidth=2, label=f'Mean: {factor_values.mean():.4f}')
        axes[0].axvline(x=factor_values.median(), color='blue', linestyle='--',
                       linewidth=2, label=f'Median: {factor_values.median():.4f}')
        axes[0].set_title('Histogram', fontsize=12)
        axes[0].set_xlabel('Factor Value', fontsize=10)
        axes[0].set_ylabel('Frequency', fontsize=10)
        axes[0].legend()
        axes[0].grid(True, alpha=0.3)

        # 子图2: 箱线图
        axes[1].boxplot(factor_values.dropna(), vert=True)
        axes[1].set_title('Box Plot', fontsize=12)
        axes[1].set_ylabel('Factor Value', fontsize=10)
        axes[1].grid(True, alpha=0.3)

        fig.suptitle(title, fontsize=14, fontweight='bold')
        plt.tight_layout()

        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            print(f"[FactorVisualizer] 因子分布图已保存: {save_path}")

        plt.show()

    def plot_factor_summary(self, ic_series, group_returns, factor_name='Factor', save_path=None):
        """
        绘制因子综合评估图

        Parameters:
        -----------
        ic_series : pd.Series
            IC时间序列
        group_returns : pd.Series
            分层收益
        factor_name : str
            因子名称
        save_path : str
            保存路径
        """
        fig = plt.figure(figsize=(16, 10))
        gs = fig.add_gridspec(3, 2, hspace=0.3, wspace=0.3)

        # 图1: IC时序
        ax1 = fig.add_subplot(gs[0, :])
        ax1.plot(ic_series.index, ic_series.values, linewidth=1.5)
        ax1.axhline(y=0, color='red', linestyle='--', linewidth=1)
        ax1.axhline(y=ic_series.mean(), color='green', linestyle='--',
                   linewidth=1.5, label=f'Mean: {ic_series.mean():.4f}')
        ax1.set_title(f'{factor_name} - IC Time Series', fontsize=12, fontweight='bold')
        ax1.set_ylabel('IC')
        ax1.legend()
        ax1.grid(True, alpha=0.3)

        # 图2: IC分布
        ax2 = fig.add_subplot(gs[1, 0])
        ax2.hist(ic_series.values, bins=30, alpha=0.7, edgecolor='black')
        ax2.axvline(x=ic_series.mean(), color='red', linestyle='--', linewidth=2)
        ax2.set_title('IC Distribution', fontsize=12)
        ax2.set_xlabel('IC')
        ax2.set_ylabel('Frequency')
        ax2.grid(True, alpha=0.3)

        # 图3: 分层收益
        ax3 = fig.add_subplot(gs[1, 1])
        returns_pct = group_returns * 100
        colors = ['red' if r < 0 else 'green' for r in returns_pct]
        ax3.bar(group_returns.index, returns_pct, color=colors, alpha=0.7, edgecolor='black')
        ax3.axhline(y=0, color='black', linestyle='--', linewidth=1)
        ax3.set_title('Layered Returns', fontsize=12)
        ax3.set_xlabel('Group')
        ax3.set_ylabel('Return (%)')
        ax3.grid(True, alpha=0.3, axis='y')

        # 图4: 统计信息
        ax4 = fig.add_subplot(gs[2, :])
        ax4.axis('off')

        stats_text = f"""
        Factor Evaluation Summary: {factor_name}

        IC Statistics:
          - IC Mean:        {ic_series.mean():.4f}
          - IC Std:         {ic_series.std():.4f}
          - ICIR:           {ic_series.mean() / ic_series.std():.4f}
          - IC > 0 Ratio:   {(ic_series > 0).sum() / len(ic_series) * 100:.1f}%

        Layered Returns:
          - Group 1 (Low):  {group_returns.iloc[0]*100:.2f}%
          - Group 5 (High): {group_returns.iloc[-1]*100:.2f}%
          - Long-Short:     {(group_returns.iloc[-1] - group_returns.iloc[0])*100:.2f}%
          - Monotonic:      {'Yes' if all(group_returns.diff().dropna() > 0) else 'No'}
        """

        ax4.text(0.1, 0.5, stats_text, fontsize=11, family='monospace',
                verticalalignment='center')

        if save_path:
            plt.savefig(save_path, dpi=300, bbox_inches='tight')
            print(f"[FactorVisualizer] 综合评估图已保存: {save_path}")

        plt.show()


if __name__ == '__main__':
    # 测试代码
    print("="*70)
    print("因子可视化测试")
    print("="*70)

    np.random.seed(42)

    # 创建可视化器
    visualizer = FactorVisualizer()

    # 测试数据
    dates = pd.date_range('2023-01-01', periods=50, freq='D')
    ic_series = pd.Series(np.random.randn(50) * 0.05 + 0.03, index=dates)
    group_returns = pd.Series([0.005, 0.010, 0.015, 0.020, 0.025], index=[1, 2, 3, 4, 5])

    print("\n测试1: IC时序图")
    # visualizer.plot_ic_series(ic_series)

    print("\n测试2: 分层收益图")
    # visualizer.plot_layered_returns(group_returns)

    print("\n测试3: 相关性热力图")
    corr_data = np.random.randn(5, 5)
    corr_data = (corr_data + corr_data.T) / 2  # 对称矩阵
    np.fill_diagonal(corr_data, 1)  # 对角线为1
    corr_matrix = pd.DataFrame(
        corr_data,
        columns=['Factor1', 'Factor2', 'Factor3', 'Factor4', 'Factor5'],
        index=['Factor1', 'Factor2', 'Factor3', 'Factor4', 'Factor5']
    )
    # visualizer.plot_correlation_heatmap(corr_matrix)

    print("\n测试完成（图表显示已注释，避免阻塞）")
    print("="*70)
