"""
Week 7 Day 5: LLM因子提取测试
"""
import sys
sys.path.insert(0, '.')

import os


def run_llm_factor_extraction():
    """测试LLM因子提取"""
    print("="*70)
    print("Week 7 Day 5: LLM Factor Extraction Test")
    print("="*70)

    # 加载文本数据
    import pandas as pd

    text_path = 'data/text/financial_reports.csv'
    if not os.path.exists(text_path):
        print("\n[Error] Text data not found")
        print("Please run: python tests/test_week7_day1-2.py first")
        return False

    df_texts = pd.read_csv(text_path, encoding='utf-8-sig')
    print(f"\n[OK] Loaded {len(df_texts)} text records")

    # 初始化LLM提取器
    from nlp.llm_factor_extractor import LLMFactorExtractor

    # 检查API密钥
    api_key = None
    if os.path.exists('config.py'):
        try:
            from config import QWEN_API_KEY
            api_key = QWEN_API_KEY
            print("[OK] Qwen API key loaded from config.py")
        except:
            print("[Warning] Qwen API key not found in config.py")

    if api_key is None:
        api_key = os.environ.get('QWEN_API_KEY')
        if api_key:
            print("[OK] Qwen API key loaded from environment")

    # 初始化提取器
    extractor = LLMFactorExtractor(api_key=api_key)

    # 选择模式
    if api_key:
        print("\n[Mode] Real API mode")
        print("  Using Qwen API for factor extraction")
        print("  This will consume API quota")

        # 限制测试数量
        test_samples = min(10, len(df_texts))
        print(f"  Testing with {test_samples} samples")

        # 提取因子
        df_factors = extractor.batch_extract_factors(
            text_dataset=df_texts,
            rag_system=None,
            max_samples=test_samples
        )

    else:
        print("\n[Mode] Mock mode (no API)")
        print("  Generating simulated factors")
        print("  No API calls, free to test")

        # 生成模拟因子
        df_factors = extractor.generate_mock_factors(
            text_dataset=df_texts
        )

    # 查看结果
    if len(df_factors) > 0:
        print("\n" + "="*70)
        print("Factor Preview")
        print("="*70)
        print(df_factors.head(10).to_string())

        print("\n" + "="*70)
        print("Factor Statistics")
        print("="*70)
        print(df_factors[['sentiment_factor', 'event_factor', 'popularity_factor']].describe())

        return True
    else:
        print("\n[Error] No factors extracted")
        return False


def test_llm_factor_extraction(tmp_path, monkeypatch):
    import config
    import pandas as pd
    monkeypatch.chdir(tmp_path)
    text_dir = tmp_path / 'data' / 'text'
    text_dir.mkdir(parents=True)
    pd.DataFrame([
        {'stock_code': 'SYNTHETIC_A', 'date': '20230101', 'content': 'Synthetic fixture growth', 'source': 'synthetic_fixture'},
        {'stock_code': 'SYNTHETIC_B', 'date': '20230102', 'content': 'Synthetic fixture risk', 'source': 'synthetic_fixture'},
    ]).to_csv(text_dir / 'financial_reports.csv', index=False)
    monkeypatch.delenv('QWEN_API_KEY', raising=False)
    monkeypatch.setattr(config, 'QWEN_API_KEY', '')
    assert run_llm_factor_extraction(), 'Mock factor extraction returned failure'
    factors = pd.read_csv(tmp_path / 'data' / 'factors' / 'text_factors.csv')
    assert set(factors['stock_code']) == {'SYNTHETIC_A', 'SYNTHETIC_B'}
    assert len(factors) == 2
    assert factors['sentiment_factor'].between(-1, 1).all()
    assert factors['event_factor'].between(0, 10).all()
    assert factors['popularity_factor'].between(0, 1).all()


def main():
    """主函数"""
    success = run_llm_factor_extraction()

    print("\n" + "="*70)
    print("Week 7 Day 5 Summary")
    print("="*70)

    if success:
        print("\nCompleted tasks:")
        print("  [OK] LLM factor extractor implementation")
        print("      - Sentiment factor extraction")
        print("      - Event factor extraction")
        print("      - Popularity factor extraction")

        print("\n  [OK] Batch processing")
        print("      - API mode (with Qwen API)")
        print("      - Mock mode (without API)")

        print("\nGenerated files:")
        print("  - nlp/llm_factor_extractor.py")
        print("  - data/factors/text_factors.csv")

        print("\nAPI Setup (optional):")
        print("  1. Visit: https://dashscope.console.aliyun.com/")
        print("  2. Register and get API key")
        print("  3. Add to config.py:")
        print("     QWEN_API_KEY = 'your_api_key'")

        print("\nNext steps:")
        print("  Week 7 Day 6-7: Factor integration and backtest")
        print("  - Merge quantitative + text factors")
        print("  - Factor validation")
        print("  - Complete backtest comparison")

    else:
        print("\n[Warning] Test failed")
        print("Please check error messages above")


if __name__ == '__main__':
    main()
