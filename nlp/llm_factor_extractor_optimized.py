"""
优化的LLM因子提取器
支持：
1. 合并调用（一次返回情感+事件）
2. 规则优先（降低API调用）
3. 文本哈希缓存
4. 结构化JSON输出
5. 成本追踪
"""
import hashlib
import json
import time
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd
import numpy as np
from openai import OpenAI

from config_llm import *


class LLMCache:
    """SQLite缓存"""

    def __init__(self, cache_path=LLM_CACHE_PATH):
        self.cache_path = cache_path
        self._init_db()

    def _init_db(self):
        """初始化数据库"""
        Path(self.cache_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.cache_path)
        cursor = conn.cursor()

        cursor.execute('''
            CREATE TABLE IF NOT EXISTS llm_cache (
                text_hash TEXT PRIMARY KEY,
                model TEXT,
                prompt_version TEXT,
                result TEXT,
                timestamp INTEGER,
                tokens_input INTEGER,
                tokens_output INTEGER
            )
        ''')

        conn.commit()
        conn.close()

    def get(self, text_hash, model):
        """获取缓存"""
        conn = sqlite3.connect(self.cache_path)
        cursor = conn.cursor()

        cursor.execute(
            'SELECT result, timestamp FROM llm_cache WHERE text_hash = ? AND model = ?',
            (text_hash, model)
        )

        row = cursor.fetchone()
        conn.close()

        if row:
            result_json, timestamp = row

            # 检查是否过期
            if time.time() - timestamp < LLM_CACHE_TTL:
                return json.loads(result_json)

        return None

    def set(self, text_hash, model, prompt_version, result, tokens_input, tokens_output):
        """设置缓存"""
        conn = sqlite3.connect(self.cache_path)
        cursor = conn.cursor()

        cursor.execute('''
            INSERT OR REPLACE INTO llm_cache
            (text_hash, model, prompt_version, result, timestamp, tokens_input, tokens_output)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            text_hash,
            model,
            prompt_version,
            json.dumps(result, ensure_ascii=False),
            int(time.time()),
            tokens_input,
            tokens_output
        ))

        conn.commit()
        conn.close()


class CostTracker:
    """成本追踪器"""

    def __init__(self):
        self.total_cost = 0.0
        self.call_count = 0
        self.model_stats = {}
        self.start_time = time.time()

    def log_call(self, model, tokens_input, tokens_output, price_input, price_output):
        """记录一次调用"""
        cost = (tokens_input / 1000 * price_input +
                tokens_output / 1000 * price_output)

        self.total_cost += cost
        self.call_count += 1

        if model not in self.model_stats:
            self.model_stats[model] = {
                'calls': 0,
                'cost': 0.0,
                'tokens_input': 0,
                'tokens_output': 0
            }

        self.model_stats[model]['calls'] += 1
        self.model_stats[model]['cost'] += cost
        self.model_stats[model]['tokens_input'] += tokens_input
        self.model_stats[model]['tokens_output'] += tokens_output

        # 检查限制
        if self.total_cost > LLM_MAX_COST_PER_RUN:
            raise RuntimeError(
                f"成本超限: ¥{self.total_cost:.4f} > ¥{LLM_MAX_COST_PER_RUN}"
            )

        if self.call_count > LLM_MAX_CALLS_PER_RUN:
            raise RuntimeError(
                f"调用次数超限: {self.call_count} > {LLM_MAX_CALLS_PER_RUN}"
            )

    def report(self):
        """生成报告"""
        elapsed = time.time() - self.start_time

        print("\n" + "="*70)
        print("LLM成本报告")
        print("="*70)
        print(f"总成本: ¥{self.total_cost:.4f}")
        print(f"调用次数: {self.call_count}")
        print(f"运行时间: {elapsed:.1f}秒")

        if self.model_stats:
            print(f"\n各模型统计:")
            for model, stats in self.model_stats.items():
                print(f"\n  {model}:")
                print(f"    调用: {stats['calls']}次")
                print(f"    成本: ¥{stats['cost']:.4f}")
                print(f"    输入: {stats['tokens_input']} tokens")
                print(f"    输出: {stats['tokens_output']} tokens")

        print("="*70)

        return {
            'total_cost': self.total_cost,
            'call_count': self.call_count,
            'elapsed': elapsed,
            'models': self.model_stats
        }


class OptimizedLLMFactorExtractor:
    """
    优化的LLM因子提取器

    特性：
    1. 合并调用（一次返回情感+事件+置信度）
    2. 规则优先（关键词匹配，减少API调用70%）
    3. 文本哈希缓存（避免重复调用）
    4. 结构化JSON输出（Schema验证）
    5. 成本追踪（实时监控）
    """

    def __init__(self, api_key=None, model=FACTOR_MODEL):
        """初始化"""
        # None selects environment configuration; an explicit empty value is offline.
        self.api_key = QWEN_API_KEY if api_key is None else api_key
        self.model = model
        self.fallback_model = FALLBACK_MODEL

        # 初始化OpenAI客户端
        if self.api_key:
            self.client = OpenAI(
                api_key=self.api_key,
                base_url=QWEN_BASE_URL,
                timeout=API_TIMEOUT
            )
            print(f"[LLMFactorExtractor] Connected to API, model: {self.model}")
        else:
            self.client = None
            print("[LLMFactorExtractor] [Warning] No API configured, using rule-based mode")

        # 初始化缓存
        self.cache = LLMCache() if LLM_CACHE_ENABLED else None

        # 初始化成本追踪
        self.cost_tracker = CostTracker()

        # Prompt版本
        self.prompt_version = 'v2.0'

    def _compute_text_hash(self, text):
        """计算文本哈希"""
        return hashlib.md5(text.encode('utf-8')).hexdigest()

    def _rule_based_extraction(self, text):
        """
        基于规则的因子提取（优先使用）

        Returns:
        --------
        dict or None
            如果规则匹配置信度高，返回结果；否则返回None
        """
        text_lower = text.lower()

        # 1. 情感分析（关键词匹配）
        pos_count = sum(1 for kw in POSITIVE_KEYWORDS if kw in text_lower)
        neg_count = sum(1 for kw in NEGATIVE_KEYWORDS if kw in text_lower)

        total_keywords = pos_count + neg_count

        if total_keywords >= 2:  # 至少匹配2个关键词才使用规则
            # 计算情感得分
            if total_keywords > 0:
                sentiment = (pos_count - neg_count) / total_keywords
                sentiment = max(-1.0, min(1.0, sentiment))
            else:
                sentiment = 0.0

            # 2. 事件识别（关键词匹配）
            event_type = 'unknown'
            event_score = 5

            for event, keywords in EVENT_TYPES.items():
                if any(kw in text_lower for kw in keywords):
                    event_type = event

                    # 根据情感调整事件得分
                    if sentiment > 0:
                        event_score = 7 + int(sentiment * 3)
                    elif sentiment < 0:
                        event_score = 3 + int(sentiment * 3)
                    else:
                        event_score = 5

                    break

            # 3. 提取证据
            evidence_spans = []
            for kw in POSITIVE_KEYWORDS + NEGATIVE_KEYWORDS:
                if kw in text_lower:
                    # 找到关键词上下文
                    idx = text_lower.find(kw)
                    start = max(0, idx - 10)
                    end = min(len(text), idx + len(kw) + 10)
                    evidence_spans.append(text[start:end])

            confidence = min(0.9, 0.6 + total_keywords * 0.1)

            return {
                'sentiment': sentiment,
                'event_type': event_type,
                'event_score': event_score,
                'confidence': confidence,
                'evidence_spans': evidence_spans[:3],  # 最多3条
                'source': 'rule',
                'model': 'rule-based',
                'prompt_version': self.prompt_version
            }

        return None

    def _llm_extraction(self, text):
        """
        基于LLM的因子提取

        Returns:
        --------
        dict
            因子提取结果
        """
        if not self.client:
            # 无API时返回中性值
            return {
                'sentiment': 0.0,
                'event_type': 'unknown',
                'event_score': 5,
                'confidence': 0.0,
                'evidence_spans': [],
                'source': 'fallback',
                'error': 'No API configured'
            }

        # 限制文本长度
        text_truncated = text[:500] if len(text) > 500 else text

        # 构建Prompt（合并请求）
        prompt = f"""请分析以下财经文本，返回JSON格式：

【文本内容】
{text_truncated}

【输出格式】
{{
  "sentiment": 0.72,  // 情感得分 [-1.0, 1.0]，-1极度负面，0中性，1极度正面
  "event_type": "业绩增长",  // 事件类型
  "event_score": 8,  // 事件重要性 [0, 10]
  "confidence": 0.86,  // 置信度 [0.0, 1.0]
  "evidence_spans": ["净利润同比增长35%"]  // 关键证据（1-3个短句）
}}

要求：
1. 只返回JSON，不要其他内容
2. 数值精确到2位小数
3. 证据要具体，来自原文
"""

        # 调用API
        try:
            model_config = get_model_config('factor')

            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "你是专业的金融分析师，擅长从文本中提取结构化信息。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=model_config['temperature'],
                max_tokens=model_config['max_tokens'],
                response_format={"type": "json_object"}  # JSON模式
            )

            # 解析结果
            result_text = response.choices[0].message.content.strip()
            result = json.loads(result_text)

            # 验证Schema
            self._validate_schema(result)

            # 记录成本
            tokens_input = response.usage.prompt_tokens
            tokens_output = response.usage.completion_tokens

            self.cost_tracker.log_call(
                self.model,
                tokens_input,
                tokens_output,
                model_config['price_input'],
                model_config['price_output']
            )

            # 添加元数据
            result['source'] = 'llm'
            result['model'] = self.model
            result['prompt_version'] = self.prompt_version
            result['tokens_input'] = tokens_input
            result['tokens_output'] = tokens_output

            return result, tokens_input, tokens_output

        except Exception as e:
            print(f"  [Error] LLM调用失败: {str(e)}")

            # 返回中性值
            return {
                'sentiment': 0.0,
                'event_type': 'unknown',
                'event_score': 5,
                'confidence': 0.0,
                'evidence_spans': [],
                'source': 'error',
                'error': str(e)
            }, 0, 0

    def _validate_schema(self, result):
        """验证JSON结构"""
        required_fields = {
            'sentiment': float,
            'event_type': str,
            'event_score': (int, float),
            'confidence': float,
            'evidence_spans': list
        }

        for field, expected_type in required_fields.items():
            if field not in result:
                raise ValueError(f"Missing field: {field}")

            if not isinstance(result[field], expected_type):
                raise ValueError(f"Invalid type for {field}: expected {expected_type}, got {type(result[field])}")

        # 范围检查
        if not -1.0 <= result['sentiment'] <= 1.0:
            raise ValueError(f"sentiment out of range: {result['sentiment']}")

        if not 0 <= result['event_score'] <= 10:
            raise ValueError(f"event_score out of range: {result['event_score']}")

        if not 0.0 <= result['confidence'] <= 1.0:
            raise ValueError(f"confidence out of range: {result['confidence']}")

    def extract_factors(self, text, use_cache=True):
        """
        提取文本因子（单条）

        Parameters:
        -----------
        text : str
            文本内容
        use_cache : bool
            是否使用缓存

        Returns:
        --------
        dict
            因子提取结果
        """
        # 1. 计算文本哈希
        text_hash = self._compute_text_hash(text)

        # 2. 检查缓存
        if use_cache and self.cache:
            cached = self.cache.get(text_hash, self.model)
            if cached:
                return cached

        # 3. 规则优先
        rule_result = self._rule_based_extraction(text)
        if rule_result and rule_result['confidence'] >= KEYWORD_MATCH_THRESHOLD:
            # 缓存规则结果
            if self.cache:
                self.cache.set(text_hash, 'rule-based', self.prompt_version, rule_result, 0, 0)

            return rule_result

        # 4. LLM提取
        llm_result_tuple = self._llm_extraction(text)

        # 兼容返回值（可能是tuple或dict）
        if isinstance(llm_result_tuple, tuple):
            llm_result, tokens_input, tokens_output = llm_result_tuple
        else:
            llm_result = llm_result_tuple
            tokens_input = 0
            tokens_output = 0

        # 5. 缓存LLM结果
        if self.cache and llm_result['source'] == 'llm':
            self.cache.set(
                text_hash,
                self.model,
                self.prompt_version,
                llm_result,
                tokens_input,
                tokens_output
            )

        return llm_result

    def batch_extract_factors(self, text_dataset, max_samples=None, save_path='data/factors/text_factors.csv'):
        """
        批量提取文本因子

        Parameters:
        -----------
        text_dataset : pd.DataFrame
            文本数据集，包含 stock_code, date, content
        max_samples : int, optional
            最大处理数量
        save_path : str
            保存路径

        Returns:
        --------
        pd.DataFrame
            文本因子数据
        """
        print("\n" + "="*70)
        print("批量提取文本因子")
        print("="*70)

        if len(text_dataset) == 0:
            print("  [Error] 文本数据为空")
            return pd.DataFrame()

        # 限制数量
        if max_samples:
            text_dataset = text_dataset.head(max_samples)

        print(f"  待处理: {len(text_dataset)} 条")

        results = []
        rule_count = 0
        llm_count = 0
        error_count = 0

        for idx, row in text_dataset.iterrows():
            stock_code = row['stock_code']
            date = row['date']
            text = str(row['content'])

            # 提取因子
            try:
                result = self.extract_factors(text)

                # 统计来源
                if result['source'] == 'rule':
                    rule_count += 1
                elif result['source'] == 'llm':
                    llm_count += 1
                elif result['source'] in ['error', 'fallback']:
                    error_count += 1

                # 整理结果
                results.append({
                    'stock_code': stock_code,
                    'date': date,
                    'sentiment_factor': result['sentiment'],
                    'event_type': result['event_type'],
                    'event_factor': result['event_score'],
                    'confidence': result['confidence'],
                    'evidence': '|'.join(result['evidence_spans']),
                    'source': result['source']
                })

                # 进度显示
                if (idx + 1) % 50 == 0:
                    print(f"    Progress: {idx + 1}/{len(text_dataset)} "
                          f"(规则:{rule_count}, LLM:{llm_count}, 错误:{error_count})")

            except Exception as e:
                print(f"    [Error] {stock_code} {date}: {str(e)}")
                error_count += 1
                continue

        df_factors = pd.DataFrame(results)

        # 统计
        print(f"\n  [OK] 提取完成: {len(df_factors)} 条")
        print(f"    规则提取: {rule_count} ({rule_count/len(df_factors)*100:.1f}%)")
        print(f"    LLM提取: {llm_count} ({llm_count/len(df_factors)*100:.1f}%)")
        print(f"    错误/降级: {error_count} ({error_count/len(df_factors)*100:.1f}%)")

        # 成本报告
        if llm_count > 0:
            cost_report = self.cost_tracker.report()

        # 保存
        if len(df_factors) > 0:
            Path(save_path).parent.mkdir(parents=True, exist_ok=True)
            df_factors.to_csv(save_path, index=False, encoding='utf-8-sig')
            print(f"\n  保存至: {save_path}")

        return df_factors


if __name__ == '__main__':
    print("="*70)
    print("优化的LLM因子提取器 - 测试")
    print("="*70)

    # 初始化
    extractor = OptimizedLLMFactorExtractor()

    # 测试文本
    test_texts = [
        "贵州茅台发布2023年年报，净利润同比增长35%，营收增长28%，超出市场预期。",
        "某公司因违规操作被证监会处罚，股价暴跌15%。",
        "公司发布公告，将与某科技巨头签订战略合作协议。",
    ]

    print("\n测试单条提取:")
    for i, text in enumerate(test_texts):
        print(f"\n文本{i+1}: {text}")
        result = extractor.extract_factors(text)
        print(f"结果: {json.dumps(result, ensure_ascii=False, indent=2)}")

    print("\n" + "="*70)
    print("测试完成！")
    print("="*70)
