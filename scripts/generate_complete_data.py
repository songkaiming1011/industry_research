"""
完整数据生成脚本
Day 1 核心任务：生成真实可信的数据
"""
import sys
sys.path.insert(0, '.')

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from pathlib import Path

from config_llm import *
from nlp.llm_factor_extractor_optimized import OptimizedLLMFactorExtractor
from nlp.popularity_calculator import PopularityFactorCalculator


class CompleteDataGenerator:
    """完整数据生成器"""

    def __init__(self):
        print("="*70)
        print("完整数据生成器初始化")
        print("="*70)

        self.data_dir = Path('data')
        self.raw_dir = self.data_dir / 'raw'
        self.text_dir = self.data_dir / 'text'
        self.factors_dir = self.data_dir / 'factors'

        # 创建目录
        for d in [self.raw_dir, self.text_dir, self.factors_dir]:
            d.mkdir(parents=True, exist_ok=True)

        print(f"  数据目录: {self.data_dir}")

    def generate_text_data(self, n_texts=500, stocks=None, date_range=None):
        """
        生成真实风格的文本数据

        Parameters:
        -----------
        n_texts : int
            文本数量
        stocks : list
            股票列表
        date_range : tuple
            日期范围 (start, end)

        Returns:
        --------
        pd.DataFrame
            文本数据
        """
        print("\n" + "="*70)
        print("生成文本数据")
        print("="*70)

        if stocks is None:
            stocks = [
                '600519.SH', '000858.SZ', '600036.SH', '601318.SH', '000333.SZ',
                '600276.SH', '000568.SZ', '600887.SH', '600309.SH', '000661.SZ',
                '601012.SH', '603288.SH', '600809.SH', '000596.SZ', '600585.SH',
                '600999.SH', '000895.SZ', '600779.SH', '000869.SZ', '601888.SH'
            ]

        if date_range is None:
            end_date = datetime.now()
            start_date = end_date - timedelta(days=730)  # 2年
            date_range = (start_date, end_date)

        print(f"  股票数量: {len(stocks)}")
        print(f"  日期范围: {date_range[0].date()} 至 {date_range[1].date()}")
        print(f"  目标文本数: {n_texts}")

        # 文本模板
        templates = {
            '业绩增长': [
                "{stock_name}发布{year}年{season}季度报告，净利润同比增长{growth}%，营收增长{revenue_growth}%，超出市场预期。",
                "{stock_name}业绩持续向好，{year}年前{season}季度净利润同比增长{growth}%，主营业务收入稳步提升。",
                "{stock_name}发布业绩预告，预计{year}年{season}季度净利润同比增长{growth}%至{growth_max}%。"
            ],
            '业绩下滑': [
                "{stock_name}发布业绩公告，{year}年{season}季度净利润同比下降{decline}%，低于市场预期。",
                "受行业周期影响，{stock_name}{year}年{season}季度业绩承压，净利润同比下滑{decline}%。",
                "{stock_name}发布业绩预警，预计{year}年{season}季度净利润同比下降{decline}%至{decline_max}%。"
            ],
            '新品发布': [
                "{stock_name}召开新品发布会，推出{product}系列产品，预计将贡献新的业绩增长点。",
                "{stock_name}发布{product}新品，市场反响热烈，预计将进一步提升市场份额。",
                "{stock_name}最新产品{product}正式上市，定位高端市场，引领行业创新。"
            ],
            '合作签约': [
                "{stock_name}与{partner}签订战略合作协议，合作金额达{amount}亿元，双方将在{field}领域深度合作。",
                "{stock_name}公告称，已与{partner}达成合作意向，将共同开拓{field}市场。",
                "{stock_name}与{partner}签署合作备忘录，双方将在{field}领域开展战略合作。"
            ],
            '订单获得': [
                "{stock_name}公告，成功中标{project}项目，中标金额{amount}亿元，预计将贡献{year}年业绩。",
                "{stock_name}获得{project}订单，订单金额{amount}亿元，订单将在未来{months}个月内交付。",
                "{stock_name}与{client}签订{project}合同，合同金额{amount}亿元。"
            ],
            '市场扩张': [
                "{stock_name}加速市场扩张，{year}年计划新开{stores}家门店，覆盖{region}市场。",
                "{stock_name}发布市场战略，将重点开拓{region}市场，预计市场份额将提升{share}个百分点。",
                "{stock_name}{year}年新增{stores}个销售网点，市场布局进一步完善。"
            ],
            '风险事件': [
                "{stock_name}发布公告，因{reason}被监管部门处罚{fine}万元。",
                "{stock_name}涉及{reason}诉讼，涉案金额{amount}万元，可能对公司业绩产生一定影响。",
                "{stock_name}因{reason}收到监管函，公司表示将积极整改。"
            ]
        }

        # 股票名称映射（简化）
        stock_names = {
            '600519.SH': '贵州茅台', '000858.SZ': '五粮液', '600036.SH': '招商银行',
            '601318.SH': '中国平安', '000333.SZ': '美的集团', '600276.SH': '恒瑞医药',
            '000568.SZ': '泸州老窖', '600887.SH': '伊利股份', '600309.SH': '万华化学',
            '000661.SZ': '长春高新', '601012.SH': '隆基绿能', '603288.SH': '海天味业',
            '600809.SH': '山西汾酒', '000596.SZ': '古井贡酒', '600585.SH': '海螺水泥',
            '600999.SH': '招商证券', '000895.SZ': '双汇发展', '600779.SH': '水井坊',
            '000869.SZ': '张裕A', '601888.SH': '中国中免'
        }

        # 生成文本
        np.random.seed(42)
        texts = []

        for i in range(n_texts):
            # 随机选择
            stock_code = np.random.choice(stocks)
            stock_name = stock_names.get(stock_code, stock_code)
            event_type = np.random.choice(list(templates.keys()))
            template = np.random.choice(templates[event_type])

            # 随机日期
            days_ago = np.random.randint(0, (date_range[1] - date_range[0]).days)
            date = date_range[1] - timedelta(days=days_ago)

            # 填充模板
            content = template.format(
                stock_name=stock_name,
                year=date.year,
                season=np.random.choice(['一', '二', '三', '四']),
                growth=np.random.randint(15, 50),
                growth_max=np.random.randint(50, 80),
                revenue_growth=np.random.randint(10, 40),
                decline=np.random.randint(10, 40),
                decline_max=np.random.randint(40, 60),
                product=np.random.choice(['高端系列', '旗舰款', '创新产品']),
                partner=np.random.choice(['华为', '腾讯', '阿里巴巴', '京东']),
                field=np.random.choice(['数字化转型', '智能制造', '新能源', '人工智能']),
                amount=np.random.randint(1, 50),
                project=np.random.choice(['智能工厂建设', '数字化平台', '新能源项目']),
                client=np.random.choice(['中国移动', '国家电网', '中国石化']),
                months=np.random.randint(3, 24),
                stores=np.random.randint(50, 500),
                region=np.random.choice(['华东', '华南', '西部', '东北']),
                share=np.random.randint(1, 5),
                reason=np.random.choice(['信息披露不规范', '内控缺陷', '违规操作']),
                fine=np.random.randint(10, 500)
            )

            texts.append({
                'document_id': f'doc_{i+1:05d}',
                'stock_code': stock_code,
                'stock_name': stock_name,
                'title': f'{stock_name}{event_type}',
                'content': content,
                'doc_type': '新闻',
                'source': np.random.choice(['新浪财经', '东方财富', '证券时报', '财联社']),
                'published_at': date,
                'date': date.date(),
                'event_type': event_type
            })

        df_texts = pd.DataFrame(texts)

        # 保存
        output_path = self.text_dir / 'documents.csv'
        df_texts.to_csv(output_path, index=False, encoding='utf-8-sig')

        print(f"\n  [OK] 生成完成: {len(df_texts)} 条")
        print(f"  保存至: {output_path}")
        print(f"\n  事件类型分布:")
        print(df_texts['event_type'].value_counts())

        return df_texts

    def extract_text_factors(self, text_data, max_samples=None):
        """
        提取文本因子

        Parameters:
        -----------
        text_data : pd.DataFrame
            文本数据
        max_samples : int, optional
            最大样本数

        Returns:
        --------
        pd.DataFrame
            文本因子数据
        """
        print("\n" + "="*70)
        print("提取文本因子")
        print("="*70)

        # 初始化提取器
        extractor = OptimizedLLMFactorExtractor()

        # 批量提取
        text_factors = extractor.batch_extract_factors(
            text_data,
            max_samples=max_samples,
            save_path=str(self.factors_dir / 'text_factors_sentiment_event.csv')
        )

        return text_factors

    def calculate_popularity_factors(self, text_data, stock_dates):
        """
        计算舆情因子

        Parameters:
        -----------
        text_data : pd.DataFrame
            文本数据
        stock_dates : pd.DataFrame
            股票-日期对

        Returns:
        --------
        pd.DataFrame
            舆情因子数据
        """
        print("\n" + "="*70)
        print("计算舆情因子")
        print("="*70)

        # 初始化计算器
        calculator = PopularityFactorCalculator(time_decay_halflife=3)

        # 批量计算
        popularity_factors = calculator.batch_calculate_popularity(
            text_data,
            stock_dates,
            window_days=7
        )

        # 保存
        output_path = self.factors_dir / 'text_factors_popularity.csv'
        popularity_factors.to_csv(output_path, index=False, encoding='utf-8-sig')

        print(f"\n  保存至: {output_path}")

        return popularity_factors

    def generate_all(self, n_texts=500, extract_factors=True):
        """
        生成所有数据

        Parameters:
        -----------
        n_texts : int
            文本数量
        extract_factors : bool
            是否提取因子
        """
        print("\n" + "="*70)
        print("开始生成完整数据")
        print("="*70)

        start_time = datetime.now()

        # 1. 生成文本数据
        text_data = self.generate_text_data(n_texts=n_texts)

        # 2. 提取文本因子（情感+事件）
        if extract_factors:
            text_factors_se = self.extract_text_factors(text_data, max_samples=n_texts)

            # 3. 计算舆情因子
            # 生成股票-日期对
            stock_dates = text_data[['stock_code', 'date']].drop_duplicates()
            popularity_factors = self.calculate_popularity_factors(text_data, stock_dates)

            # 4. 合并所有文本因子
            text_factors_combined = pd.merge(
                text_factors_se,
                popularity_factors,
                on=['stock_code', 'date'],
                how='left'
            )

            # 保存合并结果
            output_path = self.factors_dir / 'text_factors_combined.csv'
            text_factors_combined.to_csv(output_path, index=False, encoding='utf-8-sig')

            print(f"\n合并文本因子保存至: {output_path}")
            print(f"\n文本因子预览:")
            print(text_factors_combined.head())

        # 完成
        elapsed = (datetime.now() - start_time).total_seconds()

        print("\n" + "="*70)
        print("数据生成完成！")
        print("="*70)
        print(f"  耗时: {elapsed:.1f}秒")
        print(f"  文本数据: {len(text_data)} 条")
        if extract_factors:
            print(f"  文本因子: {len(text_factors_combined)} 条")

        return text_data


if __name__ == '__main__':
    # 创建生成器
    generator = CompleteDataGenerator()

    # 生成数据
    # 注意：如果没有配置QWEN_API_KEY，将使用规则模式
    text_data = generator.generate_all(
        n_texts=500,  # 生成500条文本
        extract_factors=True  # 提取因子
    )

    print("\n完成！数据已保存至data目录")
    print("\n下一步:")
    print("  1. 配置环境变量: export QWEN_API_KEY='your_key'")
    print("  2. 重新运行提取因子（使用LLM）")
    print("  3. 构建RAG索引")
    print("  4. 运行完整回测")
