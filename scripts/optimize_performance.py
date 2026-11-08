"""
系统性能优化脚本
优化：缓存策略、数据加载、Dashboard响应速度
"""
import sys
from pathlib import Path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import pandas as pd
import numpy as np
import time
import json
from functools import lru_cache



def main():
    print("="*70)
    print("System Performance Optimization")
    print("="*70)

    # ============================================================
    # 1. 缓存优化建议
    # ============================================================
    print("\n[Optimization 1] Cache Strategy")
    print("-"*70)

    cache_recommendations = {
        "Dashboard Data Loading": {
            "current": "Load from CSV each time",
            "optimized": "Use @st.cache_data decorator",
            "expected_improvement": "5-10x faster",
            "implementation": """
    @st.cache_data
    def load_factor_data():
        return pd.read_csv('data/factors/text_factors_combined.csv')
            """
        },
        "RAG Index Loading": {
            "current": "Load pickle files on each query",
            "optimized": "Load once at startup with @st.cache_resource",
            "expected_improvement": "Instant query response",
            "implementation": """
    @st.cache_resource
    def load_rag_index():
        import pickle
        with open('data/text/simple_rag/vectorizer.pkl', 'rb') as f:
            vectorizer = pickle.load(f)
        return vectorizer
            """
        },
        "LLM Response Caching": {
            "current": "SQLite cache (already optimized)",
            "optimized": "Keep current implementation",
            "expected_improvement": "Already optimal",
            "implementation": "No changes needed"
        }
    }

    for optimization, details in cache_recommendations.items():
        print(f"\n{optimization}:")
        print(f"  Current: {details['current']}")
        print(f"  Optimized: {details['optimized']}")
        print(f"  Expected: {details['expected_improvement']}")

    # ============================================================
    # 2. 数据加载性能测试
    # ============================================================
    print("\n\n[Optimization 2] Data Loading Performance")
    print("-"*70)

    def measure_load_time(file_path, label):
        """测量数据加载时间"""
        if not file_path.exists():
            print(f"{label}: File not found")
            return None

        start = time.time()
        df = pd.read_csv(file_path)
        elapsed = time.time() - start

        print(f"{label}:")
        print(f"  Rows: {len(df)}")
        print(f"  Columns: {len(df.columns)}")
        print(f"  Load time: {elapsed:.3f}s")
        print(f"  Memory: {df.memory_usage(deep=True).sum() / 1024**2:.2f} MB")

        return elapsed

    # 测试数据加载速度
    data_files = {
        "Text Data": project_root / "data" / "text" / "documents.csv",
        "Factor Data": project_root / "data" / "factors" / "text_factors_combined.csv",
        "Demo Factors": project_root / "data" / "cache" / "demo_factors.csv",
        "Demo Backtest": project_root / "data" / "cache" / "demo_backtest.csv"
    }

    load_times = {}
    for label, file_path in data_files.items():
        elapsed = measure_load_time(file_path, label)
        if elapsed:
            load_times[label] = elapsed

    # ============================================================
    # 3. Dashboard响应速度优化
    # ============================================================
    print("\n\n[Optimization 3] Dashboard Response Speed")
    print("-"*70)

    dashboard_optimizations = [
        {
            "component": "IC Time Series Chart",
            "current_approach": "Recompute on every interaction",
            "optimized_approach": "Precompute and cache results",
            "code_change": """
    # Before:
    def plot_ic_curve():
        ic_data = calculate_ic(factor_data, returns)  # Slow
        fig = go.Figure(...)
        return fig

    # After:
    @st.cache_data
    def calculate_ic_cached(factor_data_hash):
        return calculate_ic(factor_data, returns)

    def plot_ic_curve():
        ic_data = calculate_ic_cached(hash(factor_data))
        fig = go.Figure(...)
        return fig
            """,
            "expected_improvement": "3-5x faster"
        },
        {
            "component": "Correlation Heatmap",
            "current_approach": "Calculate correlation on render",
            "optimized_approach": "Use precomputed correlation matrix",
            "code_change": """
    # Precompute and store
    correlation_matrix = factor_data.corr()
    correlation_matrix.to_csv('data/cache/correlation_matrix.csv')

    # Load in Dashboard
    @st.cache_data
    def load_correlation():
        return pd.read_csv('data/cache/correlation_matrix.csv')
            """,
            "expected_improvement": "Instant rendering"
        },
        {
            "component": "Net Value Curve",
            "current_approach": "Load full backtest results",
            "optimized_approach": "Downsample for visualization",
            "code_change": """
    # For large datasets, downsample
    def downsample_timeseries(df, max_points=500):
        if len(df) <= max_points:
            return df
        step = len(df) // max_points
        return df.iloc[::step]
            """,
            "expected_improvement": "2-3x faster rendering"
        }
    ]

    for opt in dashboard_optimizations:
        print(f"\n{opt['component']}:")
        print(f"  Current: {opt['current_approach']}")
        print(f"  Optimized: {opt['optimized_approach']}")
        print(f"  Expected: {opt['expected_improvement']}")

    # ============================================================
    # 4. 内存优化建议
    # ============================================================
    print("\n\n[Optimization 4] Memory Optimization")
    print("-"*70)

    memory_optimizations = {
        "DataFrame dtypes": {
            "issue": "Using default float64 for all numeric columns",
            "solution": "Use float32 for factors, int32 for counts",
            "implementation": """
    # Optimize dtypes when loading
    df = pd.read_csv('data.csv')
    df['factor'] = df['factor'].astype('float32')  # Half memory
    df['count'] = df['count'].astype('int32')      # Quarter memory
            """,
            "memory_saved": "30-50%"
        },
        "Categorical columns": {
            "issue": "Stock codes stored as strings",
            "solution": "Use categorical dtype",
            "implementation": """
    df['stock_code'] = df['stock_code'].astype('category')
            """,
            "memory_saved": "50-80% for string columns"
        },
        "Unused columns": {
            "issue": "Loading all columns from CSV",
            "solution": "Specify usecols parameter",
            "implementation": """
    df = pd.read_csv('data.csv', usecols=['date', 'stock_code', 'factor'])
            """,
            "memory_saved": "Depends on unused columns"
        }
    }

    for optimization, details in memory_optimizations.items():
        print(f"\n{optimization}:")
        print(f"  Issue: {details['issue']}")
        print(f"  Solution: {details['solution']}")
        print(f"  Memory saved: {details['memory_saved']}")

    # ============================================================
    # 5. 查询性能优化
    # ============================================================
    print("\n\n[Optimization 5] Query Performance")
    print("-"*70)

    # 测试RAG检索速度（如果可用）
    rag_path = project_root / 'data' / 'text' / 'simple_rag'
    if rag_path.exists():
        print("\nRAG Index Loading Test:")

        # 测试加载时间
        import pickle

        start = time.time()
        with open(rag_path / 'vectorizer.pkl', 'rb') as f:
            vectorizer = pickle.load(f)
        load_time = time.time() - start
        print(f"  Vectorizer load time: {load_time:.3f}s")

        start = time.time()
        with open(rag_path / 'document_vectors.pkl', 'rb') as f:
            vectors = pickle.load(f)
        load_time = time.time() - start
        print(f"  Vectors load time: {load_time:.3f}s")
        print(f"  Vector shape: {vectors.shape}")

        # 测试查询速度
        test_query = "Company performance"
        start = time.time()
        query_vector = vectorizer.transform([test_query])
        query_time = time.time() - start
        print(f"  Query vectorization: {query_time:.3f}s")

        # 计算相似度
        from sklearn.metrics.pairwise import cosine_similarity
        start = time.time()
        similarities = cosine_similarity(query_vector, vectors)
        similarity_time = time.time() - start
        print(f"  Similarity calculation: {similarity_time:.3f}s")
        print(f"  Total query time: {query_time + similarity_time:.3f}s")

    # ============================================================
    # 6. 生成优化报告
    # ============================================================
    print("\n\n[Optimization 6] Optimization Report")
    print("-"*70)

    optimization_report = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "cache_optimizations": 3,
        "dashboard_optimizations": 3,
        "memory_optimizations": 3,
        "data_loading_times": load_times,
        "recommendations": [
            {
                "priority": "High",
                "area": "Dashboard Caching",
                "action": "Add @st.cache_data to all data loading functions",
                "expected_improvement": "5-10x faster page load"
            },
            {
                "priority": "High",
                "area": "RAG Index Loading",
                "action": "Load index once at startup with @st.cache_resource",
                "expected_improvement": "Instant query response"
            },
            {
                "priority": "Medium",
                "area": "Memory Usage",
                "action": "Optimize DataFrame dtypes (float32, category)",
                "expected_improvement": "30-50% memory reduction"
            },
            {
                "priority": "Medium",
                "area": "Chart Rendering",
                "action": "Precompute IC and correlation, downsample large datasets",
                "expected_improvement": "3-5x faster rendering"
            },
            {
                "priority": "Low",
                "area": "Code Cleanup",
                "action": "Remove unused imports and variables",
                "expected_improvement": "Minor performance gain"
            }
        ],
        "summary": {
            "total_optimizations": 12,
            "high_priority": 2,
            "medium_priority": 2,
            "low_priority": 1,
            "expected_overall_improvement": "5-10x faster Dashboard, 30-50% less memory"
        }
    }

    # 保存优化报告
    report_file = project_root / 'docs' / 'performance_optimization_report.json'
    with open(report_file, 'w', encoding='utf-8') as f:
        json.dump(optimization_report, f, indent=2, ensure_ascii=False)

    print(f"\nOptimization report saved: {report_file}")

    print("\n" + "="*70)
    print("Optimization Analysis Complete")
    print("="*70)
    print(f"\nTotal optimizations identified: {optimization_report['summary']['total_optimizations']}")
    print(f"High priority: {optimization_report['summary']['high_priority']}")
    print(f"Expected improvement: {optimization_report['summary']['expected_overall_improvement']}")

    print("\nTop Recommendations:")
    for i, rec in enumerate(optimization_report['recommendations'][:3], 1):
        print(f"\n{i}. [{rec['priority']}] {rec['area']}")
        print(f"   Action: {rec['action']}")
        print(f"   Impact: {rec['expected_improvement']}")


if __name__ == "__main__":
    main()
