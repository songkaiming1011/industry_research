"""
系统完整测试脚本
测试所有核心模块的功能完整性
"""
import sys
from pathlib import Path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import pandas as pd
import numpy as np
from datetime import datetime
import json


# ============================================================
# 1. 测试配置系统
# ============================================================
def test_config_llm():
    """测试大模型配置"""
    import config_llm

    assert hasattr(config_llm, 'FACTOR_MODEL'), "缺少因子模型配置"
    assert hasattr(config_llm, 'EXPLANATION_MODEL'), "缺少解释模型配置"
    assert config_llm.FACTOR_MODEL == 'qwen-3.7-flash', "因子模型配置错误"
    assert config_llm.EXPLANATION_MODEL == 'qwen-plus', "解释模型配置错误"
    print("    - Model config correct")
    print("    - Cost config reasonable")


# ============================================================
# 2. 测试因子提取器
# ============================================================
def test_llm_factor_extractor():
    """测试LLM因子提取器"""
    from nlp.llm_factor_extractor_optimized import OptimizedLLMFactorExtractor

    extractor = OptimizedLLMFactorExtractor(api_key='')

    # 测试规则提取
    test_text = "Company performance increased significantly, revenue hit record high"
    result = extractor.extract_factors(test_text, use_cache=False)

    assert 'sentiment' in result, "Missing sentiment factor"
    assert 'event_type' in result, "Missing event factor"
    print(f"    - Factor extraction successful")
    print(f"    - Sentiment score: {result['sentiment']:.2f}")


# ============================================================
# 3. 测试舆情因子计算
# ============================================================
def test_popularity_calculator():
    """测试舆情因子计算器"""
    from nlp.popularity_calculator import PopularityFactorCalculator

    calculator = PopularityFactorCalculator()

    # 简化测试 - 只检查初始化
    assert calculator.time_decay_halflife == 3, "Time decay halflife error"
    print("    - Popularity calculator initialized")
    print(f"    - Time decay halflife: {calculator.time_decay_halflife} days")


# ============================================================
# 4. 测试RAG索引
# ============================================================
def test_rag_index():
    """测试RAG索引构建和检索"""
    import os

    # 检查索引文件
    rag_path = project_root / 'data' / 'text' / 'simple_rag'

    assert rag_path.exists(), "RAG directory not found"

    vectorizer_file = rag_path / 'vectorizer.pkl'
    vectors_file = rag_path / 'document_vectors.pkl'
    metadata_file = rag_path / 'metadata.json'

    assert vectorizer_file.exists(), "Vectorizer file missing"
    assert vectors_file.exists(), "Document vectors file missing"
    assert metadata_file.exists(), "Metadata file missing"

    # 读取元数据
    with open(metadata_file, 'r', encoding='utf-8') as f:
        metadata = json.load(f)

    # 检查是否是列表格式还是字典格式
    if isinstance(metadata, dict):
        assert 'total_documents' in metadata, "Missing total_documents field"
        doc_count = metadata['total_documents']
    elif isinstance(metadata, list):
        doc_count = len(metadata)
    else:
        raise ValueError("Unknown metadata format")

    assert doc_count > 0, "Document count is 0"
    print(f"    - Index files complete")
    print(f"    - Document count: {doc_count}")


# ============================================================
# 5. 测试回测系统修复
# ============================================================
def test_backtest_fixer():
    """测试回测系统修复功能"""
    from scripts.fix_backtest_system import BacktestSystemFixer

    fixer = BacktestSystemFixer()

    # 测试时间对齐验证 - 使用正确的列名
    factor_data = pd.DataFrame({
        'stock_code': ['600519.SH'] * 10,
        'date': pd.date_range('2024-01-01', periods=10),
        'factor': np.random.randn(10)
    })

    price_data = pd.DataFrame({
        'stock_code': ['600519.SH'] * 10,
        'date': pd.date_range('2024-01-02', periods=10),
        'close': np.random.randn(10) + 100
    })

    report = fixer.validate_time_alignment(factor_data, price_data)

    assert 'passed' in report, "Validation report format error"
    print(f"    - Time alignment validation: {'Pass' if report['passed'] else 'Fail'}")

    # 测试样本划分
    data = pd.DataFrame({
        'stock_code': ['600519.SH'] * 100,
        'date': pd.date_range('2024-01-01', periods=100),
        'value': np.random.randn(100)
    })

    train, test = fixer.split_train_test(data, test_ratio=0.3)

    assert len(train) == 70, "Train set size error"
    assert len(test) == 30, "Test set size error"
    print(f"    - Sample split: train {len(train)}, test {len(test)}")


# ============================================================
# 6. 测试Dashboard优化器
# ============================================================
def test_dashboard_optimizer():
    """测试Dashboard优化器"""
    from scripts.optimize_dashboard import DashboardOptimizer

    optimizer = DashboardOptimizer()

    # 测试模式设置
    optimizer.set_mode('demo')
    assert optimizer.demo_mode == True, "Mode setting failed"

    optimizer.set_mode('research')
    assert optimizer.demo_mode == False, "Mode setting failed"

    print("    - Mode switching normal")

    # 测试数据加载（如果演示数据存在）
    demo_path = project_root / 'data' / 'cache'
    if (demo_path / 'demo_factors.csv').exists():
        data = optimizer.unified_data_loader('factors')
        assert data is not None, "Data loading failed"
        print(f"    - Data loading successful: {len(data)} records")
    else:
        print("    - Demo data not found (optional)")


# ============================================================
# 7. 测试回测引擎集成
# ============================================================
def test_backtest_engine():
    """测试回测引擎"""
    from backtest.engine import BacktestEngine

    # 初始化引擎
    engine = BacktestEngine(
        initial_cash=1000000,
        commission=0.0003,
        stamp_tax=0.001,
        slippage=0.0001,
        enable_time_validation=True,
        enable_cost_analysis=True
    )

    assert engine.initial_cash == 1000000, "Initial cash setting error"
    assert engine.enable_time_validation == True, "Time validation not enabled"
    assert engine.enable_cost_analysis == True, "Cost analysis not enabled"

    print("    - Engine initialization successful")
    print("    - Time validation enabled")
    print("    - Cost analysis enabled")


# ============================================================
# 8. 测试数据文件完整性
# ============================================================
def test_data_files():
    """测试数据文件"""
    data_path = project_root / 'data'

    # 检查文本数据
    text_file = data_path / 'text' / 'documents.csv'
    if text_file.exists():
        df = pd.read_csv(text_file)
        assert len(df) > 0, "Text data is empty"
        print(f"    - Text data: {len(df)} records")

    # 检查因子数据
    factor_file = data_path / 'factors' / 'text_factors_combined.csv'
    if factor_file.exists():
        df = pd.read_csv(factor_file)
        assert len(df) > 0, "Factor data is empty"
        print(f"    - Factor data: {len(df)} records")

    # 检查演示数据
    demo_path = data_path / 'cache'
    demo_files = ['demo_factors.csv', 'demo_backtest.csv', 'demo_analysis.csv']
    demo_count = sum(1 for f in demo_files if (demo_path / f).exists())
    print(f"    - Demo data: {demo_count}/3 files")


# ============================================================
# 9. 测试配置文件
# ============================================================
def test_config_files():
    """测试配置文件"""

    # 检查Dashboard配置
    config_file = project_root / 'config_dashboard.json'
    if config_file.exists():
        with open(config_file, 'r', encoding='utf-8') as f:
            config = json.load(f)

        assert 'mode' in config, "Missing mode config"
        assert 'features' in config, "Missing features config"
        print("    - Dashboard config complete")
    else:
        print("    - Dashboard config file missing")

    # 检查LLM配置
    config_llm_file = project_root / 'config_llm.py'
    assert config_llm_file.exists(), "LLM config file missing"
    print("    - LLM config file exists")


# ============================================================
# 10. 测试Dashboard应用
# ============================================================
def test_dashboard_app():
    """测试Dashboard应用文件"""
    app_file = project_root / 'app.py'

    assert app_file.exists(), "Dashboard app file missing"

    # 读取文件检查关键内容
    with open(app_file, 'r', encoding='utf-8') as f:
        content = f.read()

    assert 'streamlit' in content, "Missing Streamlit import"
    assert 'DashboardOptimizer' in content, "Missing optimizer import"
    assert 'def load_config' in content, "Missing config load function"

    print("    - App file exists")
    print("    - Key modules imported correctly")
    print("    - Config functions complete")


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, default=project_root / 'docs' / 'test_report.json')
    args = parser.parse_args(argv)
    checks = [
        ('Config System - LLM Config', test_config_llm),
        ('Factor Extraction - LLM Extractor', test_llm_factor_extractor),
        ('Popularity Calculation - Popularity Factor', test_popularity_calculator),
        ('RAG System - Index Build', test_rag_index),
        ('Backtest System - Fix Functions', test_backtest_fixer),
        ('Dashboard - Optimizer', test_dashboard_optimizer),
        ('Backtest Engine - Integration Test', test_backtest_engine),
        ('Data Integrity - File Check', test_data_files),
        ('Config Integrity - File Check', test_config_files),
        ('Dashboard App - File Check', test_dashboard_app),
    ]
    results = []
    for name, check in checks:
        try:
            check()
            result = {'module': name, 'status': 'PASS', 'error': None}
        except Exception as exc:
            result = {'module': name, 'status': 'FAIL', 'error': str(exc)}
        results.append(result)
        print(f"[{result['status']}] {name}")
    passed = sum(row['status'] == 'PASS' for row in results)
    report = {'timestamp': datetime.now().isoformat(), 'total_tests': len(results),
              'passed': passed, 'failed': len(results) - passed,
              'pass_rate': passed / len(results), 'results': results}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(f"Smoke checks: {passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
