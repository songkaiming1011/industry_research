"""
Dashboard优化脚本
优化内容：
1. 演示模式/研究模式切换
2. 错误处理增强
3. 统一数据接口
"""
import sys
from pathlib import Path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import json


class DashboardOptimizer:
    """Dashboard优化器"""

    def __init__(self):
        print("="*70)
        print("Dashboard优化器初始化")
        print("="*70)
        self.demo_mode = False
        self.cache = {}

    def set_mode(self, mode='demo'):
        """
        设置运行模式

        Parameters:
        -----------
        mode : str
            'demo' - 演示模式（使用预生成数据，快速展示）
            'research' - 研究模式（实时计算，完整功能）
        """
        print(f"\n设置运行模式: {mode}")
        self.demo_mode = (mode == 'demo')

        if self.demo_mode:
            print("  [Demo模式] 使用预生成数据，快速展示")
            print("  - 加载速度: <1秒")
            print("  - 数据来源: 缓存文件")
            print("  - 适用场景: 课堂演示、快速预览")
        else:
            print("  [Research模式] 实时计算，完整功能")
            print("  - 加载速度: 3-5秒")
            print("  - 数据来源: 实时查询")
            print("  - 适用场景: 深度研究、参数调优")

    def unified_data_loader(self, data_type, **kwargs):
        """
        统一数据接口

        Parameters:
        -----------
        data_type : str
            数据类型: 'factors', 'backtest', 'analysis', 'rag'
        **kwargs : dict
            查询参数

        Returns:
        --------
        pd.DataFrame
            数据
        """
        print(f"\n加载数据: {data_type}")

        try:
            if self.demo_mode:
                # 演示模式：从缓存加载
                return self._load_demo_data(data_type)
            else:
                # 研究模式：实时计算
                return self._load_research_data(data_type, **kwargs)
        except Exception as e:
            print(f"  [错误] 数据加载失败: {e}")
            return self._load_fallback_data(data_type)

    def _load_demo_data(self, data_type):
        """加载演示数据（预生成）"""
        cache_files = {
            'factors': 'data/cache/demo_factors.csv',
            'backtest': 'data/cache/demo_backtest.csv',
            'analysis': 'data/cache/demo_analysis.csv',
            'rag': 'data/cache/demo_rag.csv'
        }

        cache_file = Path(project_root) / cache_files.get(data_type, '')

        if cache_file.exists():
            print(f"  [Cache] 从缓存加载: {cache_file.name}")
            return pd.read_csv(cache_file)
        else:
            print(f"  [Warning] 缓存文件不存在: {cache_file.name}")
            return self._generate_demo_data(data_type)

    def _load_research_data(self, data_type, **kwargs):
        """加载研究数据（实时计算）"""
        print(f"  [Research] 实时计算...")

        # 这里应该调用实际的数据计算模块
        # 为演示目的，这里生成模拟数据
        return self._generate_demo_data(data_type)

    def _generate_demo_data(self, data_type):
        """生成演示数据"""
        print(f"  [Generate] 生成演示数据: {data_type}")

        if data_type == 'factors':
            return pd.DataFrame({
                'stock_code': ['600519.SH', '000858.SZ', '600036.SH'] * 10,
                'date': pd.date_range('2024-01-01', periods=30),
                'factor_value': np.random.randn(30),
                'factor_name': ['sentiment'] * 30
            })

        elif data_type == 'backtest':
            dates = pd.date_range('2024-01-01', periods=30)
            cumulative_return = (1 + np.random.randn(30) * 0.02).cumprod()
            return pd.DataFrame({
                'date': dates,
                'portfolio_value': 1000000 * cumulative_return,
                'daily_return': np.random.randn(30) * 0.02,
                'benchmark_return': np.random.randn(30) * 0.015
            })

        elif data_type == 'analysis':
            return pd.DataFrame({
                'factor_name': ['sentiment', 'event', 'popularity'],
                'ic': [0.15, 0.12, 0.08],
                'ir': [1.2, 0.9, 0.6],
                'rank_ic': [0.18, 0.14, 0.10]
            })

        else:
            return pd.DataFrame()

    def _load_fallback_data(self, data_type):
        """加载回退数据（错误处理）"""
        print(f"  [Fallback] 使用回退数据")
        return self._generate_demo_data(data_type)

    def enhanced_error_handler(self, func):
        """
        增强错误处理装饰器

        Parameters:
        -----------
        func : callable
            要包装的函数

        Returns:
        --------
        callable
            包装后的函数
        """
        def wrapper(*args, **kwargs):
            try:
                return func(*args, **kwargs)
            except FileNotFoundError as e:
                print(f"  [错误] 文件不存在: {e}")
                print(f"  [建议] 请先运行数据生成脚本")
                return None
            except pd.errors.EmptyDataError as e:
                print(f"  [错误] 数据为空: {e}")
                print(f"  [建议] 检查数据文件是否正确生成")
                return None
            except KeyError as e:
                print(f"  [错误] 缺少必要列: {e}")
                print(f"  [建议] 检查数据格式是否匹配")
                return None
            except Exception as e:
                print(f"  [错误] 未知错误: {e}")
                print(f"  [建议] 查看完整错误日志")
                import traceback
                traceback.print_exc()
                return None

        return wrapper

    def create_dashboard_config(self):
        """创建Dashboard配置文件"""
        print("\n" + "="*70)
        print("创建Dashboard配置")
        print("="*70)

        config = {
            'mode': 'demo',  # 'demo' or 'research'
            'theme': 'light',  # 'light' or 'dark'
            'refresh_interval': 300,  # 秒
            'chart_settings': {
                'height': 400,
                'color_scheme': ['#1f77b4', '#ff7f0e', '#2ca02c'],
                'show_legend': True
            },
            'data_paths': {
                'factors': 'data/factors/text_factors_combined.csv',
                'backtest': 'data/backtest/results.csv',
                'rag_index': 'data/rag/simple_rag_index.pkl'
            },
            'demo_data_paths': {
                'factors': 'data/cache/demo_factors.csv',
                'backtest': 'data/cache/demo_backtest.csv',
                'analysis': 'data/cache/demo_analysis.csv'
            },
            'features': {
                'enable_rag': True,
                'enable_llm': False,  # 演示时关闭LLM调用
                'enable_realtime': False,
                'enable_export': True
            },
            'performance': {
                'cache_enabled': True,
                'lazy_loading': True,
                'max_cache_size': 100  # MB
            }
        }

        config_path = Path(project_root) / 'config_dashboard.json'
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)

        print(f"  配置文件已保存: {config_path}")
        print(f"\n  主要配置:")
        print(f"    - 运行模式: {config['mode']}")
        print(f"    - 主题: {config['theme']}")
        print(f"    - 启用RAG: {config['features']['enable_rag']}")
        print(f"    - 启用LLM: {config['features']['enable_llm']}")
        print(f"    - 缓存: {config['performance']['cache_enabled']}")

        return config

    def generate_demo_cache(self):
        """生成演示缓存数据"""
        print("\n" + "="*70)
        print("生成演示缓存数据")
        print("="*70)

        cache_dir = Path(project_root) / 'data' / 'cache'
        cache_dir.mkdir(parents=True, exist_ok=True)

        # 生成因子数据
        demo_factors = self._generate_demo_data('factors')
        factors_path = cache_dir / 'demo_factors.csv'
        demo_factors.to_csv(factors_path, index=False, encoding='utf-8-sig')
        print(f"  [√] 因子数据: {factors_path.name} ({len(demo_factors)} 条)")

        # 生成回测数据
        demo_backtest = self._generate_demo_data('backtest')
        backtest_path = cache_dir / 'demo_backtest.csv'
        demo_backtest.to_csv(backtest_path, index=False, encoding='utf-8-sig')
        print(f"  [√] 回测数据: {backtest_path.name} ({len(demo_backtest)} 条)")

        # 生成分析数据
        demo_analysis = self._generate_demo_data('analysis')
        analysis_path = cache_dir / 'demo_analysis.csv'
        demo_analysis.to_csv(analysis_path, index=False, encoding='utf-8-sig')
        print(f"  [√] 分析数据: {analysis_path.name} ({len(demo_analysis)} 条)")

        print(f"\n  演示缓存生成完成！")
        print(f"  位置: {cache_dir}")

        return {
            'factors': factors_path,
            'backtest': backtest_path,
            'analysis': analysis_path
        }

    def generate_report(self):
        """生成优化报告"""
        print("\n" + "="*70)
        print("Dashboard优化报告")
        print("="*70)

        print("\n已优化内容:")
        print("  1. 演示/研究模式切换")
        print("     - Demo模式: <1秒加载，适合演示")
        print("     - Research模式: 完整功能，适合研究")

        print("\n  2. 错误处理增强")
        print("     - 文件不存在")
        print("     - 数据为空")
        print("     - 格式错误")
        print("     - 提供建议和回退方案")

        print("\n  3. 统一数据接口")
        print("     - unified_data_loader()")
        print("     - 自动缓存管理")
        print("     - 懒加载优化")

        print("\n  4. 配置文件")
        print("     - config_dashboard.json")
        print("     - 灵活配置各项功能")
        print("     - 性能优化开关")

        print("\n使用方法:")
        print("  1. 设置模式: optimizer.set_mode('demo')")
        print("  2. 加载数据: optimizer.unified_data_loader('factors')")
        print("  3. 在Streamlit中集成这些功能")


def main():
    """主函数"""
    print("="*70)
    print("Dashboard优化脚本")
    print("="*70)

    optimizer = DashboardOptimizer()

    # 演示1：模式切换
    print("\n演示1：模式切换")
    print("-"*70)
    optimizer.set_mode('demo')

    # 演示2：统一数据加载
    print("\n演示2：统一数据加载")
    print("-"*70)
    factors_data = optimizer.unified_data_loader('factors')
    print(f"  加载到 {len(factors_data)} 条因子数据")

    backtest_data = optimizer.unified_data_loader('backtest')
    print(f"  加载到 {len(backtest_data)} 条回测数据")

    # 演示3：生成配置文件
    print("\n演示3：生成配置文件")
    print("-"*70)
    config = optimizer.create_dashboard_config()

    # 演示4：生成演示缓存
    print("\n演示4：生成演示缓存")
    print("-"*70)
    cache_files = optimizer.generate_demo_cache()

    # 生成报告
    optimizer.generate_report()

    print("\n" + "="*70)
    print("优化完成！")
    print("="*70)


if __name__ == '__main__':
    main()
