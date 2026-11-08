"""
因子注册表 (Factor Registry)

功能：
1. 统一管理所有因子的元数据
2. 记录因子名称、类别、计算方法、回看窗口、更新频率
3. 提供因子查询和验证功能
4. 支持因子依赖关系追踪

作者：股票策略开发团队
日期：2024-10-20
版本：v2.0
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field, asdict
from datetime import datetime
import json
from pathlib import Path


@dataclass
class FactorMetadata:
    """
    因子元数据

    Attributes:
    -----------
    name : str
        因子名称（唯一标识）
    display_name : str
        因子显示名称（中文）
    category : str
        因子类别（value/growth/quality/momentum/technical/text）
    description : str
        因子描述
    calculation_method : str
        计算方法简述
    lookback_window : int
        回看窗口（交易日数量）
    update_frequency : str
        更新频率（daily/weekly/monthly/quarterly）
    data_sources : List[str]
        数据来源（market/fundamental/text等）
    dependencies : List[str]
        依赖的其他因子
    neutralization : str
        中性化方式（none/industry/market_cap）
    standardization : str
        标准化方式（none/zscore/rank/minmax）
    fillna_method : str
        缺失值处理（none/forward/mean/median/zero）
    clip_method : str
        极值处理（none/mad/percentile）
    enabled : bool
        是否启用
    version : str
        因子版本
    created_at : str
        创建时间
    updated_at : str
        更新时间
    """
    name: str
    display_name: str
    category: str
    description: str
    calculation_method: str
    lookback_window: int
    update_frequency: str
    data_sources: List[str]
    dependencies: List[str] = field(default_factory=list)
    neutralization: str = "none"
    standardization: str = "zscore"
    fillna_method: str = "median"
    clip_method: str = "mad"
    enabled: bool = True
    version: str = "v2.0"
    created_at: str = field(default_factory=lambda: datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    updated_at: str = field(default_factory=lambda: datetime.now().strftime('%Y-%m-%d %H:%M:%S'))

    def to_dict(self) -> Dict:
        """转换为字典"""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict) -> 'FactorMetadata':
        """从字典创建"""
        return cls(**data)


class FactorRegistry:
    """
    因子注册表

    管理所有因子的元数据，提供因子注册、查询、验证功能
    """

    def __init__(self, registry_file: Optional[str] = None):
        """
        初始化因子注册表

        Parameters:
        -----------
        registry_file : str, optional
            注册表文件路径，如果为None则使用默认路径
        """
        if registry_file is None:
            registry_file = 'data/processed/factor_registry.json'

        self.registry_file = Path(registry_file)
        self.factors: Dict[str, FactorMetadata] = {}

        # 如果文件存在则加载
        if self.registry_file.exists():
            self.load()
        else:
            # 否则初始化默认因子
            self._initialize_default_factors()

        print(f"[FactorRegistry] 因子注册表初始化完成")
        print(f"  - 已注册因子数量：{len(self.factors)}")
        print(f"  - 注册表文件：{self.registry_file}")

    def _initialize_default_factors(self):
        """初始化默认因子（基于当前项目已有的因子）"""

        # ===== 价值因子 (Value Factors) =====
        self.register(FactorMetadata(
            name='pe_ratio',
            display_name='市盈率',
            category='value',
            description='股价与每股收益的比率，衡量估值水平',
            calculation_method='close / eps',
            lookback_window=1,
            update_frequency='daily',
            data_sources=['market', 'fundamental']
        ))

        self.register(FactorMetadata(
            name='pb_ratio',
            display_name='市净率',
            category='value',
            description='股价与每股净资产的比率',
            calculation_method='close / book_value_per_share',
            lookback_window=1,
            update_frequency='daily',
            data_sources=['market', 'fundamental']
        ))

        self.register(FactorMetadata(
            name='ps_ratio',
            display_name='市销率',
            category='value',
            description='股价与每股营收的比率',
            calculation_method='market_cap / total_revenue',
            lookback_window=1,
            update_frequency='daily',
            data_sources=['market', 'fundamental']
        ))

        self.register(FactorMetadata(
            name='pcf_ratio',
            display_name='市现率',
            category='value',
            description='股价与每股现金流的比率',
            calculation_method='market_cap / cash_flow',
            lookback_window=1,
            update_frequency='daily',
            data_sources=['market', 'fundamental']
        ))

        # ===== 成长因子 (Growth Factors) =====
        self.register(FactorMetadata(
            name='revenue_growth_yoy',
            display_name='营收同比增长率',
            category='growth',
            description='营业收入同比增长率',
            calculation_method='(revenue_q - revenue_q_lastyear) / revenue_q_lastyear',
            lookback_window=252,
            update_frequency='quarterly',
            data_sources=['fundamental']
        ))

        self.register(FactorMetadata(
            name='profit_growth_yoy',
            display_name='利润同比增长率',
            category='growth',
            description='净利润同比增长率',
            calculation_method='(profit_q - profit_q_lastyear) / profit_q_lastyear',
            lookback_window=252,
            update_frequency='quarterly',
            data_sources=['fundamental']
        ))

        self.register(FactorMetadata(
            name='eps_growth_yoy',
            display_name='EPS同比增长率',
            category='growth',
            description='每股收益同比增长率',
            calculation_method='(eps_q - eps_q_lastyear) / eps_q_lastyear',
            lookback_window=252,
            update_frequency='quarterly',
            data_sources=['fundamental']
        ))

        # ===== 质量因子 (Quality Factors) =====
        self.register(FactorMetadata(
            name='roe',
            display_name='净资产收益率',
            category='quality',
            description='净利润与净资产的比率，衡量盈利能力',
            calculation_method='net_profit / net_assets',
            lookback_window=1,
            update_frequency='quarterly',
            data_sources=['fundamental']
        ))

        self.register(FactorMetadata(
            name='roa',
            display_name='总资产收益率',
            category='quality',
            description='净利润与总资产的比率',
            calculation_method='net_profit / total_assets',
            lookback_window=1,
            update_frequency='quarterly',
            data_sources=['fundamental']
        ))

        self.register(FactorMetadata(
            name='gross_margin',
            display_name='销售毛利率',
            category='quality',
            description='毛利润与营业收入的比率',
            calculation_method='(revenue - cost) / revenue',
            lookback_window=1,
            update_frequency='quarterly',
            data_sources=['fundamental']
        ))

        self.register(FactorMetadata(
            name='debt_to_assets',
            display_name='资产负债率',
            category='quality',
            description='总负债与总资产的比率，衡量财务风险',
            calculation_method='total_liabilities / total_assets',
            lookback_window=1,
            update_frequency='quarterly',
            data_sources=['fundamental']
        ))

        # ===== 动量因子 (Momentum Factors) =====
        self.register(FactorMetadata(
            name='return_20d',
            display_name='20日收益率',
            category='momentum',
            description='过去20个交易日的累计收益率',
            calculation_method='(close_t - close_t-20) / close_t-20',
            lookback_window=20,
            update_frequency='daily',
            data_sources=['market']
        ))

        self.register(FactorMetadata(
            name='return_60d',
            display_name='60日收益率',
            category='momentum',
            description='过去60个交易日的累计收益率',
            calculation_method='(close_t - close_t-60) / close_t-60',
            lookback_window=60,
            update_frequency='daily',
            data_sources=['market']
        ))

        self.register(FactorMetadata(
            name='return_120d',
            display_name='120日收益率',
            category='momentum',
            description='过去120个交易日的累计收益率',
            calculation_method='(close_t - close_t-120) / close_t-120',
            lookback_window=120,
            update_frequency='daily',
            data_sources=['market']
        ))

        # ===== 技术因子 (Technical Factors) =====
        self.register(FactorMetadata(
            name='volatility_20d',
            display_name='20日波动率',
            category='technical',
            description='过去20个交易日收益率的标准差',
            calculation_method='std(returns_20d)',
            lookback_window=20,
            update_frequency='daily',
            data_sources=['market']
        ))

        self.register(FactorMetadata(
            name='volatility_60d',
            display_name='60日波动率',
            category='technical',
            description='过去60个交易日收益率的标准差',
            calculation_method='std(returns_60d)',
            lookback_window=60,
            update_frequency='daily',
            data_sources=['market']
        ))

        self.register(FactorMetadata(
            name='turnover_rate_20d',
            display_name='20日平均换手率',
            category='technical',
            description='过去20个交易日的平均换手率',
            calculation_method='mean(turnover_rate_20d)',
            lookback_window=20,
            update_frequency='daily',
            data_sources=['market']
        ))

        self.register(FactorMetadata(
            name='amount_20d',
            display_name='20日平均成交额',
            category='technical',
            description='过去20个交易日的平均成交额',
            calculation_method='mean(amount_20d)',
            lookback_window=20,
            update_frequency='daily',
            data_sources=['market']
        ))

        # ===== 文本因子 (Text Factors) =====
        self.register(FactorMetadata(
            name='sentiment_factor',
            display_name='情感因子',
            category='text',
            description='基于新闻和公告文本的情感倾向，-1到1',
            calculation_method='LLM sentiment analysis',
            lookback_window=30,
            update_frequency='daily',
            data_sources=['text'],
            fillna_method='zero'
        ))

        self.register(FactorMetadata(
            name='event_factor',
            display_name='事件因子',
            category='text',
            description='基于事件类型和强度的综合得分，0到1',
            calculation_method='event_magnitude * confidence * time_decay',
            lookback_window=30,
            update_frequency='daily',
            data_sources=['event'],
            fillna_method='zero'
        ))

        self.register(FactorMetadata(
            name='popularity_factor',
            display_name='热度因子',
            category='text',
            description='基于新闻和公告频率的热度得分',
            calculation_method='count(documents) / baseline',
            lookback_window=30,
            update_frequency='daily',
            data_sources=['text'],
            fillna_method='zero'
        ))

        print("[FactorRegistry] 默认因子初始化完成")

    def register(self, factor: FactorMetadata):
        """
        注册因子

        Parameters:
        -----------
        factor : FactorMetadata
            因子元数据
        """
        if factor.name in self.factors:
            print(f"[WARNING] 因子 {factor.name} 已存在，将被覆盖")

        self.factors[factor.name] = factor
        factor.updated_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    def get(self, name: str) -> Optional[FactorMetadata]:
        """
        获取因子元数据

        Parameters:
        -----------
        name : str
            因子名称

        Returns:
        --------
        FactorMetadata or None
        """
        return self.factors.get(name)

    def list_factors(self,
                    category: Optional[str] = None,
                    enabled_only: bool = True) -> List[FactorMetadata]:
        """
        列出因子

        Parameters:
        -----------
        category : str, optional
            筛选类别
        enabled_only : bool
            是否只返回启用的因子

        Returns:
        --------
        List[FactorMetadata]
        """
        factors = list(self.factors.values())

        if category:
            factors = [f for f in factors if f.category == category]

        if enabled_only:
            factors = [f for f in factors if f.enabled]

        return factors

    def get_factor_names(self,
                        category: Optional[str] = None,
                        enabled_only: bool = True) -> List[str]:
        """
        获取因子名称列表

        Parameters:
        -----------
        category : str, optional
            筛选类别
        enabled_only : bool
            是否只返回启用的因子

        Returns:
        --------
        List[str]
        """
        factors = self.list_factors(category, enabled_only)
        return [f.name for f in factors]

    def get_categories(self) -> List[str]:
        """
        获取所有因子类别

        Returns:
        --------
        List[str]
        """
        return list(set(f.category for f in self.factors.values()))

    def get_statistics(self) -> Dict:
        """
        获取注册表统计信息

        Returns:
        --------
        Dict
        """
        total = len(self.factors)
        enabled = len([f for f in self.factors.values() if f.enabled])
        disabled = total - enabled

        by_category = {}
        for category in self.get_categories():
            by_category[category] = len(self.list_factors(category, enabled_only=False))

        return {
            'total_factors': total,
            'enabled_factors': enabled,
            'disabled_factors': disabled,
            'by_category': by_category
        }

    def validate_factor(self, name: str) -> Dict:
        """
        验证因子配置

        Parameters:
        -----------
        name : str
            因子名称

        Returns:
        --------
        Dict : 验证结果
        """
        result = {
            'name': name,
            'exists': False,
            'valid': False,
            'issues': []
        }

        factor = self.get(name)
        if factor is None:
            result['issues'].append(f"因子 {name} 未注册")
            return result

        result['exists'] = True

        # 验证必要字段
        if not factor.name:
            result['issues'].append("因子名称不能为空")

        if not factor.category:
            result['issues'].append("因子类别不能为空")

        if factor.lookback_window <= 0:
            result['issues'].append("回看窗口必须大于0")

        if not factor.data_sources:
            result['issues'].append("数据来源不能为空")

        # 验证依赖
        for dep in factor.dependencies:
            if dep not in self.factors:
                result['issues'].append(f"依赖因子 {dep} 未注册")

        result['valid'] = len(result['issues']) == 0
        return result

    def save(self, file_path: Optional[str] = None):
        """
        保存注册表到文件

        Parameters:
        -----------
        file_path : str, optional
            保存路径，如果为None则使用默认路径
        """
        if file_path is None:
            file_path = self.registry_file

        # 确保目录存在
        Path(file_path).parent.mkdir(parents=True, exist_ok=True)

        # 转换为字典
        data = {
            'version': 'v2.0',
            'created_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'total_factors': len(self.factors),
            'factors': {name: factor.to_dict() for name, factor in self.factors.items()}
        }

        # 保存
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        print(f"[FactorRegistry] 注册表已保存至：{file_path}")

    def load(self, file_path: Optional[str] = None):
        """
        从文件加载注册表

        Parameters:
        -----------
        file_path : str, optional
            文件路径，如果为None则使用默认路径
        """
        if file_path is None:
            file_path = self.registry_file

        if not Path(file_path).exists():
            print(f"[WARNING] 注册表文件不存在：{file_path}")
            return

        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # 加载因子
        self.factors = {}
        for name, factor_dict in data.get('factors', {}).items():
            self.factors[name] = FactorMetadata.from_dict(factor_dict)

        print(f"[FactorRegistry] 注册表已加载：{file_path}")
        print(f"  - 加载因子数量：{len(self.factors)}")

    def export_to_dataframe(self) -> pd.DataFrame:
        """
        导出为DataFrame

        Returns:
        --------
        pd.DataFrame
        """
        if not self.factors:
            return pd.DataFrame()

        records = [factor.to_dict() for factor in self.factors.values()]
        df = pd.DataFrame(records)

        # 调整列顺序
        column_order = [
            'name', 'display_name', 'category', 'description',
            'calculation_method', 'lookback_window', 'update_frequency',
            'data_sources', 'dependencies', 'neutralization',
            'standardization', 'fillna_method', 'clip_method',
            'enabled', 'version', 'created_at', 'updated_at'
        ]
        df = df[[col for col in column_order if col in df.columns]]

        return df


# ============================================
# 使用示例
# ============================================

def example_usage():
    """使用示例"""
    print("="*60)
    print("因子注册表使用示例")
    print("="*60)

    # 1. 初始化注册表
    print("\n[示例1] 初始化注册表")
    registry = FactorRegistry()

    # 2. 查看统计信息
    print("\n[示例2] 统计信息")
    stats = registry.get_statistics()
    print(f"  - 总因子数：{stats['total_factors']}")
    print(f"  - 启用因子数：{stats['enabled_factors']}")
    print(f"  - 按类别分布：")
    for category, count in stats['by_category'].items():
        print(f"    {category}: {count}")

    # 3. 查询因子
    print("\n[示例3] 查询因子")
    factor = registry.get('pe_ratio')
    if factor:
        print(f"  - 名称：{factor.name}")
        print(f"  - 显示名称：{factor.display_name}")
        print(f"  - 类别：{factor.category}")
        print(f"  - 回看窗口：{factor.lookback_window}天")

    # 4. 列出某类别的所有因子
    print("\n[示例4] 列出价值因子")
    value_factors = registry.get_factor_names(category='value')
    for name in value_factors:
        print(f"  - {name}")

    # 5. 验证因子
    print("\n[示例5] 验证因子")
    result = registry.validate_factor('pe_ratio')
    print(f"  - 存在：{result['exists']}")
    print(f"  - 有效：{result['valid']}")
    if result['issues']:
        print(f"  - 问题：{result['issues']}")

    # 6. 导出为DataFrame
    print("\n[示例6] 导出为DataFrame")
    df = registry.export_to_dataframe()
    print(f"  - 行数：{len(df)}")
    print(f"  - 列数：{len(df.columns)}")
    print("\n前5个因子：")
    print(df[['name', 'display_name', 'category', 'lookback_window']].head())

    # 7. 保存注册表
    print("\n[示例7] 保存注册表")
    registry.save('data/processed/factor_registry.json')

    print("\n"+"="*60)
    print("示例运行完成！")
    print("="*60)


if __name__ == "__main__":
    example_usage()
