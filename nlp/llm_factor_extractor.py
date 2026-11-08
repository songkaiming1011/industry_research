"""
Week 7 Day 5: LLM因子提取器
使用通义千问API提取情感、事件、舆情三类因子
"""
import pandas as pd
import numpy as np
import os
import time
from datetime import datetime


class LLMFactorExtractor:
    """
    LLM因子提取器

    使用大模型从文本中提取：
    1. 情感因子 (-1到1)
    2. 事件因子 (0到10)
    3. 舆情因子 (0到1)
    """

    def __init__(self, api_key=None, base_url=None):
        """
        初始化LLM因子提取器

        Parameters:
        -----------
        api_key : str
            通义千问API密钥
        base_url : str
            API基础URL（默认使用通义千问）
        """
        self.api_key = api_key
        self.base_url = base_url or "https://dashscope.aliyuncs.com/compatible-mode/v1"
        self.client = None

        print("[LLMFactorExtractor] LLM因子提取器初始化")

        if api_key:
            self._initialize_client()
        else:
            print("  [Warning] API密钥未设置，部分功能不可用")
            print("  请访问 https://dashscope.console.aliyun.com/ 获取API密钥")

    def _initialize_client(self):
        """初始化OpenAI客户端（通义千问兼容接口）"""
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

    def extract_sentiment(self, text, model="qwen-plus"):
        """
        提取情感因子

        Parameters:
        -----------
        text : str
            文本内容
        model : str
            模型名称

        Returns:
        --------
        float
            情感得分 (-1到1)
            -1: 极度负面
            0: 中性
            1: 极度正面
        """
        if self.client is None:
            # 模拟模式
            return np.random.uniform(-0.5, 0.5)

        prompt = f"""
请分析以下财报/新闻的情感倾向，给出-1到1之间的得分：

评分标准：
1.0: 极度正面（业绩暴增、重大利好）
0.5: 正面（业绩增长、小幅利好）
0.0: 中性（平稳发展）
-0.5: 负面（业绩下滑、小幅利空）
-1.0: 极度负面（业绩暴跌、重大利空）

文本：
{text[:500]}

请只返回一个数字（如：0.8），不要有其他文字。
"""

        try:
            response = self.client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": "你是专业的金融分析师，擅长情感分析。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=10
            )

            # 解析结果
            content = response.choices[0].message.content.strip()

            # 提取数字
            try:
                score = float(content)
                # 限制范围
                score = max(-1.0, min(1.0, score))
                return score
            except:
                # 解析失败，返回中性
                return 0.0

        except Exception as e:
            print(f"    [Error] 情感分析失败: {str(e)}")
            return 0.0

    def extract_events(self, text, model="qwen-plus"):
        """
        提取事件因子

        Parameters:
        -----------
        text : str
            文本内容
        model : str
            模型名称

        Returns:
        --------
        dict
            {
                'event_type': str,  # 事件类型
                'event_score': float,  # 事件得分 (0-10)
            }
        """
        if self.client is None:
            # 模拟模式
            return {
                'event_type': 'unknown',
                'event_score': np.random.uniform(3, 7)
            }

        prompt = f"""
请识别以下文本中的重要事件，并评分0-10：

事件类型和评分标准：
- 业绩暴增：10分
- 重组并购：9分
- 高管增持：8分
- 新品发布：7分
- 分红派息：6分
- 常规公告：5分
- 业绩下滑：3分
- 违规处罚：1分
- 无重要事件：0分

文本：
{text[:500]}

请返回格式：事件类型,得分
例如：高管增持,8
"""

        try:
            response = self.client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": "你是事件识别专家。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=50
            )

            # 解析结果
            content = response.choices[0].message.content.strip()

            # 解析 "事件类型,得分"
            parts = content.split(',')
            if len(parts) >= 2:
                event_type = parts[0].strip()
                try:
                    event_score = float(parts[1].strip())
                    event_score = max(0.0, min(10.0, event_score))
                except:
                    event_score = 5.0
            else:
                event_type = 'unknown'
                event_score = 5.0

            return {
                'event_type': event_type,
                'event_score': event_score
            }

        except Exception as e:
            print(f"    [Error] 事件提取失败: {str(e)}")
            return {
                'event_type': 'error',
                'event_score': 5.0
            }

    def extract_popularity(self, stock_code, date, rag_system, top_k=10):
        """
        提取舆情因子

        基于RAG检索该股票当天的新闻数量和质量

        Parameters:
        -----------
        stock_code : str
            股票代码
        date : str
            日期
        rag_system : RAGSystem
            RAG检索系统
        top_k : int
            检索数量

        Returns:
        --------
        float
            舆情得分 (0-1)
        """
        if rag_system is None:
            # 模拟模式
            return np.random.uniform(0.3, 0.7)

        # 检索相关新闻
        query = f"{stock_code} {date}"
        results, scores = rag_system.retrieve_with_filter(
            query=query,
            stock_code=stock_code,
            top_k=top_k
        )

        # 计算舆情得分
        if len(results) == 0:
            return 0.0

        # 基于检索数量和相似度
        popularity = min(1.0, len(results) / top_k)

        # 加权平均相似度
        avg_similarity = sum(scores) / len(scores) if len(scores) > 0 else 0.0

        # 综合得分
        final_score = (popularity * 0.6 + avg_similarity * 0.4)

        return final_score

    def batch_extract_factors(
        self,
        text_dataset,
        rag_system=None,
        max_samples=None,
        save_path='data/factors/text_factors.csv'
    ):
        """
        批量提取文本因子

        Parameters:
        -----------
        text_dataset : pd.DataFrame
            文本数据集，包含 stock_code, date, content
        rag_system : RAGSystem, optional
            RAG系统（用于舆情因子）
        max_samples : int, optional
            最大处理数量（用于测试）
        save_path : str
            保存路径

        Returns:
        --------
        pd.DataFrame
            文本因子数据
        """
        print("\n[批量提取文本因子]")
        print("="*70)

        if len(text_dataset) == 0:
            print("  [Error] 文本数据为空")
            return pd.DataFrame()

        # 限制数量
        if max_samples:
            text_dataset = text_dataset.head(max_samples)

        print(f"  待处理: {len(text_dataset)} 条")

        results = []

        for idx, row in text_dataset.iterrows():
            stock_code = row['stock_code']
            date = row['date']
            text = str(row['content'])

            # 提取三类因子
            try:
                # 1. 情感因子
                sentiment = self.extract_sentiment(text)

                # 2. 事件因子
                event_info = self.extract_events(text)

                # 3. 舆情因子
                popularity = self.extract_popularity(
                    stock_code, date, rag_system
                )

                result = {
                    'stock_code': stock_code,
                    'date': date,
                    'sentiment_factor': sentiment,
                    'event_type': event_info['event_type'],
                    'event_factor': event_info['event_score'],
                    'popularity_factor': popularity
                }

                results.append(result)

                # 进度显示
                if (idx + 1) % 10 == 0:
                    print(f"    Progress: {idx + 1}/{len(text_dataset)}")

                # API限流
                if self.client:
                    time.sleep(0.5)

            except Exception as e:
                print(f"    [Error] {stock_code} {date}: {str(e)}")
                continue

        df_factors = pd.DataFrame(results)

        if len(df_factors) > 0:
            # 保存
            os.makedirs(os.path.dirname(save_path), exist_ok=True)
            df_factors.to_csv(save_path, index=False, encoding='utf-8-sig')

            print(f"\n  [OK] 提取完成: {len(df_factors)} 条")
            print(f"  保存至: {save_path}")

            # 统计
            print(f"\n  因子统计:")
            print(f"    情感因子: [{df_factors['sentiment_factor'].min():.2f}, {df_factors['sentiment_factor'].max():.2f}]")
            print(f"    事件因子: [{df_factors['event_factor'].min():.2f}, {df_factors['event_factor'].max():.2f}]")
            print(f"    舆情因子: [{df_factors['popularity_factor'].min():.2f}, {df_factors['popularity_factor'].max():.2f}]")

        else:
            print("\n  [Warning] 未提取到因子")

        return df_factors

    def generate_mock_factors(self, text_dataset, save_path='data/factors/text_factors.csv'):
        """
        生成模拟因子（用于测试，不调用API）

        Parameters:
        -----------
        text_dataset : pd.DataFrame
            文本数据
        save_path : str
            保存路径

        Returns:
        --------
        pd.DataFrame
            模拟因子数据
        """
        print("\n[生成模拟因子] (不调用API)")

        np.random.seed(42)

        results = []

        for idx, row in text_dataset.iterrows():
            result = {
                'stock_code': row['stock_code'],
                'date': row['date'],
                'sentiment_factor': np.random.uniform(-0.3, 0.7),
                'event_type': np.random.choice(['业绩增长', '高管增持', '分红', '常规公告']),
                'event_factor': np.random.uniform(4, 8),
                'popularity_factor': np.random.uniform(0.2, 0.8)
            }
            results.append(result)

        df_factors = pd.DataFrame(results)

        # 保存
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        df_factors.to_csv(save_path, index=False, encoding='utf-8-sig')

        print(f"  [OK] 模拟因子生成: {len(df_factors)} 条")
        print(f"  保存至: {save_path}")

        return df_factors


if __name__ == '__main__':
    print("="*70)
    print("LLM Factor Extractor - Ready")
    print("="*70)
    print("\nUsage:")
    print("  1. Register Qwen API: https://dashscope.console.aliyun.com/")
    print("  2. Set API key in config.py or environment variable")
    print("  3. Run: python tests/test_week7_day5.py")
