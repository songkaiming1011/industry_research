"""
公司主表
定义行业研究的公司实体
"""
import pandas as pd
from pathlib import Path
from typing import List, Dict, Optional
import json


class CompanyRegistry:
    """公司注册和管理"""

    def __init__(self, data_dir: str = "data/industry"):
        """
        初始化公司注册表

        Args:
            data_dir: 行业数据根目录
        """
        self.data_dir = Path(data_dir)
        self.financials_dir = self.data_dir / "financials"
        self.financials_dir.mkdir(parents=True, exist_ok=True)

        self.companies_file = self.financials_dir / "companies.csv"
        self.companies_df = None

    def create_company_table(self, companies: List[Dict]) -> pd.DataFrame:
        """
        创建公司主表

        Args:
            companies: 公司信息列表

        Returns:
            公司主表DataFrame
        """
        # 定义表结构
        columns = [
            'company_id',
            'company_name',
            'stock_code',
            'aliases',
            'industry_id',
            'company_type',
            'description',
            'source_count'
        ]

        # 验证数据
        for company in companies:
            if 'company_id' not in company:
                raise ValueError(f"公司缺少company_id: {company}")
            if 'company_name' not in company:
                raise ValueError(f"公司缺少company_name: {company}")

        # 创建DataFrame
        df = pd.DataFrame(companies, columns=columns)

        # 数据类型转换
        df['source_count'] = df['source_count'].fillna(0).astype(int)

        # 确保唯一性
        if df['company_id'].duplicated().any():
            duplicates = df[df['company_id'].duplicated()]['company_id'].tolist()
            raise ValueError(f"存在重复的company_id: {duplicates}")

        self.companies_df = df
        return df

    def save_companies(self) -> str:
        """
        保存公司主表到CSV

        Returns:
            保存的文件路径
        """
        if self.companies_df is None:
            raise ValueError("公司表未创建，请先调用create_company_table")

        self.companies_df.to_csv(self.companies_file, index=False, encoding='utf-8-sig')
        return str(self.companies_file)

    def load_companies(self) -> pd.DataFrame:
        """
        加载公司主表

        Returns:
            公司主表DataFrame
        """
        if not self.companies_file.exists():
            raise FileNotFoundError(f"公司表不存在: {self.companies_file}")

        self.companies_df = pd.read_csv(self.companies_file, encoding='utf-8-sig')
        return self.companies_df

    def get_company(self, company_id: str) -> Optional[Dict]:
        """
        获取公司信息

        Args:
            company_id: 公司ID

        Returns:
            公司信息字典，不存在返回None
        """
        if self.companies_df is None:
            self.load_companies()

        result = self.companies_df[self.companies_df['company_id'] == company_id]
        if result.empty:
            return None

        return result.iloc[0].to_dict()

    def get_all_companies(self, industry_id: Optional[str] = None) -> pd.DataFrame:
        """
        获取所有公司

        Args:
            industry_id: 可选的行业过滤

        Returns:
            公司表DataFrame
        """
        if self.companies_df is None:
            self.load_companies()

        if industry_id:
            return self.companies_df[self.companies_df['industry_id'] == industry_id]

        return self.companies_df

    def validate_company_table(self) -> Dict[str, any]:
        """
        验证公司表数据质量

        Returns:
            验证结果字典
        """
        if self.companies_df is None:
            self.load_companies()

        df = self.companies_df

        validation = {
            'total_companies': len(df),
            'has_duplicate_id': df['company_id'].duplicated().any(),
            'missing_company_name': df['company_name'].isna().sum(),
            'missing_stock_code': df['stock_code'].isna().sum(),
            'missing_industry_id': df['industry_id'].isna().sum(),
            'unique_industries': df['industry_id'].nunique(),
            'companies_with_aliases': df['aliases'].notna().sum(),
            'total_sources': int(df['source_count'].sum())
        }

        return validation


def create_battery_industry_companies() -> List[Dict]:
    """
    创建动力电池行业公司数据

    Returns:
        公司信息列表
    """
    companies = [
        {
            'company_id': 'CATL',
            'company_name': '宁德时代',
            'stock_code': '300750',
            'aliases': json.dumps(['宁德时代', 'CATL', '时代新能源', 'Contemporary Amperex'], ensure_ascii=False),
            'industry_id': 'battery',
            'company_type': '上市公司',
            'description': '全球动力电池龙头企业，主要产品为磷酸铁锂电池和三元锂电池',
            'source_count': 0
        },
        {
            'company_id': 'BYD',
            'company_name': '比亚迪',
            'stock_code': '002594',
            'aliases': json.dumps(['比亚迪', 'BYD', 'Build Your Dreams'], ensure_ascii=False),
            'industry_id': 'battery',
            'company_type': '上市公司',
            'description': '新能源汽车和电池制造商，垂直整合的产业链布局',
            'source_count': 0
        },
        {
            'company_id': 'CALB',
            'company_name': '中创新航',
            'stock_code': '03931.HK',
            'aliases': json.dumps(['中创新航', 'CALB', '中航锂电'], ensure_ascii=False),
            'industry_id': 'battery',
            'company_type': '上市公司',
            'description': '动力电池制造商，三元和磷酸铁锂产品线齐全',
            'source_count': 0
        },
        {
            'company_id': 'EVE',
            'company_name': '亿纬锂能',
            'stock_code': '300014',
            'aliases': json.dumps(['亿纬锂能', 'EVE Energy', '亿纬'], ensure_ascii=False),
            'industry_id': 'battery',
            'company_type': '上市公司',
            'description': '锂电池制造商，消费电池和动力电池双业务',
            'source_count': 0
        },
        {
            'company_id': 'GOTION',
            'company_name': '国轩高科',
            'stock_code': '002074',
            'aliases': json.dumps(['国轩高科', 'Gotion High-tech', '国轩'], ensure_ascii=False),
            'industry_id': 'battery',
            'company_type': '上市公司',
            'description': '动力电池制造商，磷酸铁锂电池为主要产品',
            'source_count': 0
        }
    ]

    return companies


if __name__ == "__main__":
    # 创建并保存公司主表
    registry = CompanyRegistry()
    companies = create_battery_industry_companies()

    df = registry.create_company_table(companies)
    print(f"创建公司主表，共 {len(df)} 家公司")
    print(df)

    # 保存
    file_path = registry.save_companies()
    print(f"\n公司表已保存到: {file_path}")

    # 验证
    validation = registry.validate_company_table()
    print("\n数据验证结果:")
    for key, value in validation.items():
        print(f"  {key}: {value}")
