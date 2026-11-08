# config_llm.py
# 大模型配置文件（优化版）

import os
from pathlib import Path

# ==================== 基础路径 ====================
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / 'data'
CACHE_DIR = DATA_DIR / 'cache'

# Directories are created by the component that writes them, never on import.

# ==================== API配置 ====================

# 通义千问API配置
QWEN_API_KEY = os.getenv('QWEN_API_KEY', '')  # 从环境变量读取
QWEN_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"

# API超时设置
API_TIMEOUT = 30  # 秒

# ==================== Embedding配置（本地）====================

# 本地Embedding模型
EMBEDDING_MODEL = 'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2'
EMBEDDING_DIMENSION = 384
EMBEDDING_BATCH_SIZE = 32
EMBEDDING_DEVICE = 'cpu'  # 或 'cuda' 如果有GPU

# ==================== 分层模型配置 ====================

# 第1层：批量因子提取（低成本）
FACTOR_MODEL = 'qwen-3.7-flash'  # 首选，最便宜
FACTOR_MODEL_PRICE_INPUT = 0.0001  # 元/千tokens（估算）
FACTOR_MODEL_PRICE_OUTPUT = 0.0001

# 第2层：策略解释（高质量）
EXPLANATION_MODEL = 'qwen-plus'
EXPLANATION_MODEL_PRICE_INPUT = 0.004  # 元/千tokens
EXPLANATION_MODEL_PRICE_OUTPUT = 0.004

# 第3层：备用模型
FALLBACK_MODEL = 'qwen-flash'  # 不支持3.7时使用
FALLBACK_MODEL_PRICE_INPUT = 0.0001
FALLBACK_MODEL_PRICE_OUTPUT = 0.0001

# ==================== LLM调用参数 ====================

# 温度设置
LLM_TEMPERATURE_FACTOR = 0  # 因子提取：确定性输出
LLM_TEMPERATURE_EXPLANATION = 0.7  # 策略解释：略有创造性

# 输出限制
LLM_MAX_OUTPUT_TOKENS_FACTOR = 200  # 因子提取
LLM_MAX_OUTPUT_TOKENS_EXPLANATION = 600  # 策略解释

# ==================== 成本控制 ====================

# 单次运行限制
LLM_MAX_COST_PER_RUN = 5.0  # 元
LLM_MAX_CALLS_PER_RUN = 1000  # 次

# 每日限制
LLM_MAX_COST_PER_DAY = 20.0  # 元

# ==================== 缓存配置 ====================

# 缓存开关
LLM_CACHE_ENABLED = True

# 缓存路径
LLM_CACHE_PATH = str(CACHE_DIR / 'llm_cache.sqlite')

# 缓存有效期
LLM_CACHE_TTL = 86400 * 7  # 7天

# ==================== RAG配置 ====================

# Faiss索引配置
FAISS_INDEX_TYPE = 'IndexFlatIP'  # 余弦相似度（内积）
FAISS_INDEX_PATH = str(DATA_DIR / 'text' / 'faiss_index')
FAISS_METADATA_PATH = str(DATA_DIR / 'text' / 'faiss_metadata.json')

# 检索参数
RAG_TOP_K = 5  # 默认返回5条
RAG_MIN_SIMILARITY = 0.5  # 最小相似度阈值

# ==================== 文本数据配置 ====================

# 去重
TEXT_DEDUP_ENABLED = True
TEXT_MIN_LENGTH = 50  # 最小文本长度（字符）

# 时间衰减
TEXT_TIME_DECAY_HALFLIFE = 3  # 半衰期（天）

# ==================== 规则优先策略 ====================

# 关键词情感词典（规则优先）
POSITIVE_KEYWORDS = [
    '利好', '增长', '上涨', '盈利', '超预期', '突破',
    '业绩优秀', '净利润增长', '营收增长', '市场份额提升',
    '获得订单', '签约', '中标', '合作', '创新高'
]

NEGATIVE_KEYWORDS = [
    '利空', '下跌', '亏损', '低于预期', '暴跌',
    '业绩下滑', '净利润下降', '营收下滑', '市场份额下降',
    '失去订单', '违约', '诉讼', '调查', '创新低'
]

# 关键词得分权重
KEYWORD_MATCH_THRESHOLD = 0.8  # 关键词匹配置信度阈值

# ==================== 事件类型映射 ====================

EVENT_TYPES = {
    '业绩增长': ['净利润增长', '营收增长', '业绩超预期'],
    '业绩下滑': ['净利润下降', '营收下滑', '业绩低于预期'],
    '新品发布': ['发布新品', '推出产品', '上市新品'],
    '合作签约': ['签约', '合作', '战略合作'],
    '订单获得': ['获得订单', '中标', '签订合同'],
    '技术突破': ['技术突破', '研发成功', '专利'],
    '市场扩张': ['市场份额提升', '开拓市场', '新市场'],
    '风险事件': ['诉讼', '调查', '违约', '处罚'],
}

# ==================== 数据模式 ====================

# 数据模式：'demo'（演示）或 'research'（研究）
DATA_MODE = 'auto'  # 自动检测

# 演示模式随机种子
DEMO_RANDOM_SEED = 42

# ==================== 日志配置 ====================

# 日志级别
LOG_LEVEL = 'INFO'  # DEBUG, INFO, WARNING, ERROR

# 日志路径
LOG_DIR = BASE_DIR / 'logs'

LOG_PATH = str(LOG_DIR / 'llm.log')

# ==================== 配置验证 ====================

def validate_config():
    """验证配置完整性"""
    errors = []

    # 检查API Key
    if not QWEN_API_KEY:
        errors.append("未配置QWEN_API_KEY环境变量")

    # 检查目录
    if not DATA_DIR.exists():
        errors.append(f"数据目录不存在: {DATA_DIR}")

    return errors


def get_model_config(task='factor'):
    """
    获取模型配置

    Parameters:
    -----------
    task : str
        任务类型：'factor'（因子提取）或 'explanation'（策略解释）

    Returns:
    --------
    dict
        模型配置
    """
    if task == 'factor':
        return {
            'model': FACTOR_MODEL,
            'temperature': LLM_TEMPERATURE_FACTOR,
            'max_tokens': LLM_MAX_OUTPUT_TOKENS_FACTOR,
            'price_input': FACTOR_MODEL_PRICE_INPUT,
            'price_output': FACTOR_MODEL_PRICE_OUTPUT,
        }
    elif task == 'explanation':
        return {
            'model': EXPLANATION_MODEL,
            'temperature': LLM_TEMPERATURE_EXPLANATION,
            'max_tokens': LLM_MAX_OUTPUT_TOKENS_EXPLANATION,
            'price_input': EXPLANATION_MODEL_PRICE_INPUT,
            'price_output': EXPLANATION_MODEL_PRICE_OUTPUT,
        }
    else:
        raise ValueError(f"Unknown task: {task}")


if __name__ == '__main__':
    print("="*70)
    print("LLM配置文件")
    print("="*70)

    # 验证配置
    errors = validate_config()
    if errors:
        print("\n⚠️ 配置错误:")
        for error in errors:
            print(f"  - {error}")
    else:
        print("\n✅ 配置验证通过")

    # 显示配置
    print("\n分层模型配置:")
    print(f"  批量因子提取: {FACTOR_MODEL} (¥{FACTOR_MODEL_PRICE_INPUT}/千tokens)")
    print(f"  策略解释: {EXPLANATION_MODEL} (¥{EXPLANATION_MODEL_PRICE_INPUT}/千tokens)")
    print(f"  备用模型: {FALLBACK_MODEL}")

    print(f"\nEmbedding配置:")
    print(f"  模型: {EMBEDDING_MODEL}")
    print(f"  维度: {EMBEDDING_DIMENSION}")
    print(f"  设备: {EMBEDDING_DEVICE}")

    print(f"\n成本控制:")
    print(f"  单次运行限制: ¥{LLM_MAX_COST_PER_RUN}")
    print(f"  每日限制: ¥{LLM_MAX_COST_PER_DAY}")

    print(f"\n缓存配置:")
    print(f"  启用: {LLM_CACHE_ENABLED}")
    print(f"  路径: {LLM_CACHE_PATH}")
    print(f"  有效期: {LLM_CACHE_TTL // 86400}天")

    print("="*70)
