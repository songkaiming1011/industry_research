"""
文档清单加载器
负责文档manifest的读取、验证和管理
"""
import pandas as pd
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime
import hashlib


class ManifestLoader:
    """文档清单加载器"""

    def __init__(self, data_dir: str = "data/industry"):
        """
        初始化加载器

        Args:
            data_dir: 行业数据根目录
        """
        self.data_dir = Path(data_dir)
        self.manifest_file = self.data_dir / "manifest.csv"
        self.documents_dir = self.data_dir / "documents"
        self.documents_dir.mkdir(parents=True, exist_ok=True)

        self.manifest_df = None

        # 允许的来源类型
        self.valid_source_types = [
            '年报',
            '季报',
            '公告',
            '政策文件',
            '行业研究报告',
            '新闻',
            '公司官网',
            '招股说明书',
            '其他'
        ]

    def create_manifest(self, documents: List[Dict]) -> pd.DataFrame:
        """
        创建文档清单

        Args:
            documents: 文档信息列表

        Returns:
            清单DataFrame

        文档字段要求:
        - document_id: 文档唯一ID (必需)
        - title: 文档标题 (必需)
        - source_type: 来源类型 (必需)
        - source_name: 来源名称 (必需)
        - publish_date: 发布日期 ISO格式 (必需)
        - as_of_date: 数据截止日期 ISO格式 (必需)
        - company_ids: 关联公司ID列表 JSON格式
        - industry_id: 行业ID (必需)
        - file_path: 本地文件路径
        - url: 在线URL
        - license_note: 使用说明
        - checksum: 文件哈希
        """
        # 定义列
        columns = [
            'document_id',
            'title',
            'source_type',
            'source_name',
            'publish_date',
            'as_of_date',
            'company_ids',
            'industry_id',
            'file_path',
            'url',
            'license_note',
            'checksum'
        ]

        # 验证必需字段
        required_fields = [
            'document_id',
            'title',
            'source_type',
            'source_name',
            'publish_date',
            'as_of_date',
            'industry_id'
        ]

        for doc in documents:
            for field in required_fields:
                if field not in doc or not doc[field]:
                    raise ValueError(f"文档缺少必需字段 {field}: {doc.get('document_id', 'unknown')}")

            # 验证来源类型
            if doc['source_type'] not in self.valid_source_types:
                raise ValueError(
                    f"无效的source_type: {doc['source_type']}. "
                    f"允许的类型: {', '.join(self.valid_source_types)}"
                )

            # 验证日期格式
            try:
                datetime.fromisoformat(doc['publish_date'])
                datetime.fromisoformat(doc['as_of_date'])
            except ValueError as e:
                raise ValueError(
                    f"日期格式错误 (需要ISO格式 YYYY-MM-DD): {doc['document_id']}, {e}"
                )

            # 验证file_path或url至少有一个
            if not doc.get('file_path') and not doc.get('url'):
                raise ValueError(
                    f"文档必须有file_path或url至少一个: {doc['document_id']}"
                )

        # 创建DataFrame
        df = pd.DataFrame(documents, columns=columns)

        # 检查document_id唯一性
        if df['document_id'].duplicated().any():
            duplicates = df[df['document_id'].duplicated()]['document_id'].tolist()
            raise ValueError(f"存在重复的document_id: {duplicates}")

        self.manifest_df = df
        return df

    def save_manifest(self) -> str:
        """
        保存manifest到CSV

        Returns:
            保存的文件路径
        """
        if self.manifest_df is None:
            raise ValueError("Manifest未创建，请先调用create_manifest")

        self.manifest_df.to_csv(self.manifest_file, index=False, encoding='utf-8-sig')
        return str(self.manifest_file)

    def load_manifest(self) -> pd.DataFrame:
        """
        加载manifest

        Returns:
            Manifest DataFrame
        """
        if not self.manifest_file.exists():
            raise FileNotFoundError(f"Manifest文件不存在: {self.manifest_file}")

        self.manifest_df = pd.read_csv(self.manifest_file, encoding='utf-8-sig')
        return self.manifest_df

    def get_document(self, document_id: str) -> Optional[Dict]:
        """
        获取文档信息

        Args:
            document_id: 文档ID

        Returns:
            文档信息字典
        """
        if self.manifest_df is None:
            self.load_manifest()

        result = self.manifest_df[self.manifest_df['document_id'] == document_id]
        if result.empty:
            return None

        return result.iloc[0].to_dict()

    def filter_documents(
        self,
        company_ids: Optional[List[str]] = None,
        source_types: Optional[List[str]] = None,
        industry_id: Optional[str] = None,
        as_of_date: Optional[str] = None
    ) -> pd.DataFrame:
        """
        按条件过滤文档

        Args:
            company_ids: 公司ID列表
            source_types: 来源类型列表
            industry_id: 行业ID
            as_of_date: 数据截止日期上限

        Returns:
            过滤后的DataFrame
        """
        if self.manifest_df is None:
            self.load_manifest()

        df = self.manifest_df.copy()

        if industry_id:
            df = df[df['industry_id'] == industry_id]

        if source_types:
            df = df[df['source_type'].isin(source_types)]

        if company_ids:
            # 过滤包含任一指定公司的文档
            df = df[df['company_ids'].apply(
                lambda x: any(cid in str(x) for cid in company_ids) if pd.notna(x) else False
            )]

        if as_of_date:
            df = df[df['as_of_date'] <= as_of_date]

        return df

    def validate_manifest(self) -> Dict[str, any]:
        """
        验证manifest数据质量

        Returns:
            验证结果字典
        """
        if self.manifest_df is None:
            self.load_manifest()

        df = self.manifest_df

        validation = {
            'total_documents': len(df),
            'unique_document_ids': df['document_id'].nunique(),
            'has_duplicate_ids': df['document_id'].duplicated().any(),
            'missing_title': df['title'].isna().sum(),
            'missing_publish_date': df['publish_date'].isna().sum(),
            'missing_file_or_url': (df['file_path'].isna() & df['url'].isna()).sum(),
            'source_types': df['source_type'].value_counts().to_dict(),
            'date_range': {
                'earliest_publish': df['publish_date'].min(),
                'latest_publish': df['publish_date'].max(),
                'earliest_as_of': df['as_of_date'].min(),
                'latest_as_of': df['as_of_date'].max()
            },
            'has_file_path': df['file_path'].notna().sum(),
            'has_url': df['url'].notna().sum(),
            'has_checksum': df['checksum'].notna().sum()
        }

        return validation

    def calculate_file_checksum(self, file_path: str) -> str:
        """
        计算文件哈希值

        Args:
            file_path: 文件路径

        Returns:
            SHA256哈希值
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        sha256_hash = hashlib.sha256()
        with open(path, "rb") as f:
            for byte_block in iter(lambda: f.read(4096), b""):
                sha256_hash.update(byte_block)

        return sha256_hash.hexdigest()

    def check_file_existence(self) -> Dict[str, List[str]]:
        """
        检查manifest中的文件是否存在

        Returns:
            包含缺失文件列表的字典
        """
        if self.manifest_df is None:
            self.load_manifest()

        missing_files = []
        existing_files = []

        for _, row in self.manifest_df.iterrows():
            if pd.notna(row['file_path']):
                file_path = Path(row['file_path'])
                if not file_path.is_absolute():
                    file_path = self.data_dir / file_path

                if file_path.exists():
                    existing_files.append(str(row['file_path']))
                else:
                    missing_files.append(str(row['file_path']))

        return {
            'existing': existing_files,
            'missing': missing_files,
            'total_checked': len(existing_files) + len(missing_files)
        }


def create_sample_manifest() -> List[Dict]:
    """
    创建示例manifest数据（动力电池行业）

    Returns:
        文档信息列表
    """
    documents = [
        # 宁德时代年报
        {
            'document_id': 'CATL_2023_Annual',
            'title': '宁德时代2023年年度报告',
            'source_type': '年报',
            'source_name': '深圳证券交易所',
            'publish_date': '2024-03-20',
            'as_of_date': '2023-12-31',
            'company_ids': '["CATL"]',
            'industry_id': 'battery',
            'file_path': 'documents/reports/CATL_2023_Annual.pdf',
            'url': 'http://www.szse.cn/disclosure/listed/bulletinDetail/index.html?xxx',
            'license_note': '公开披露文件，用于研究目的',
            'checksum': ''
        },
        # 比亚迪年报
        {
            'document_id': 'BYD_2023_Annual',
            'title': '比亚迪2023年年度报告',
            'source_type': '年报',
            'source_name': '深圳证券交易所',
            'publish_date': '2024-03-25',
            'as_of_date': '2023-12-31',
            'company_ids': '["BYD"]',
            'industry_id': 'battery',
            'file_path': 'documents/reports/BYD_2023_Annual.pdf',
            'url': 'http://www.szse.cn/disclosure/listed/bulletinDetail/index.html?xxx',
            'license_note': '公开披露文件，用于研究目的',
            'checksum': ''
        },
        # 中创新航年报
        {
            'document_id': 'CALB_2023_Annual',
            'title': '中创新航2023年年度报告',
            'source_type': '年报',
            'source_name': '香港交易所',
            'publish_date': '2024-03-28',
            'as_of_date': '2023-12-31',
            'company_ids': '["CALB"]',
            'industry_id': 'battery',
            'file_path': 'documents/reports/CALB_2023_Annual.pdf',
            'url': 'https://www.hkexnews.hk/xxx',
            'license_note': '公开披露文件，用于研究目的',
            'checksum': ''
        },
        # 亿纬锂能年报
        {
            'document_id': 'EVE_2023_Annual',
            'title': '亿纬锂能2023年年度报告',
            'source_type': '年报',
            'source_name': '深圳证券交易所',
            'publish_date': '2024-03-22',
            'as_of_date': '2023-12-31',
            'company_ids': '["EVE"]',
            'industry_id': 'battery',
            'file_path': 'documents/reports/EVE_2023_Annual.pdf',
            'url': 'http://www.szse.cn/disclosure/listed/bulletinDetail/index.html?xxx',
            'license_note': '公开披露文件，用于研究目的',
            'checksum': ''
        },
        # 国轩高科年报
        {
            'document_id': 'GOTION_2023_Annual',
            'title': '国轩高科2023年年度报告',
            'source_type': '年报',
            'source_name': '深圳证券交易所',
            'publish_date': '2024-03-26',
            'as_of_date': '2023-12-31',
            'company_ids': '["GOTION"]',
            'industry_id': 'battery',
            'file_path': 'documents/reports/GOTION_2023_Annual.pdf',
            'url': 'http://www.szse.cn/disclosure/listed/bulletinDetail/index.html?xxx',
            'license_note': '公开披露文件，用于研究目的',
            'checksum': ''
        },
        # 行业政策文件
        {
            'document_id': 'Policy_NEV_2023',
            'title': '新能源汽车产业发展规划（2021-2035年）',
            'source_type': '政策文件',
            'source_name': '国务院办公厅',
            'publish_date': '2020-11-02',
            'as_of_date': '2023-12-31',
            'company_ids': '["CATL","BYD","CALB","EVE","GOTION"]',
            'industry_id': 'battery',
            'file_path': 'documents/policies/NEV_Development_Plan.pdf',
            'url': 'http://www.gov.cn/zhengce/content/xxx',
            'license_note': '政府公开文件',
            'checksum': ''
        },
        # 行业研究报告
        {
            'document_id': 'Research_Battery_2024Q1',
            'title': '2024年Q1动力电池行业研究报告',
            'source_type': '行业研究报告',
            'source_name': '中国汽车动力电池产业创新联盟',
            'publish_date': '2024-04-15',
            'as_of_date': '2024-03-31',
            'company_ids': '["CATL","BYD","CALB","EVE","GOTION"]',
            'industry_id': 'battery',
            'file_path': 'documents/research/Battery_Industry_2024Q1.pdf',
            'url': 'http://www.cbfia.org.cn/xxx',
            'license_note': '行业协会公开报告',
            'checksum': ''
        }
    ]

    return documents


if __name__ == "__main__":
    # 创建并保存示例manifest
    loader = ManifestLoader()
    documents = create_sample_manifest()

    print(f"创建文档清单，共 {len(documents)} 份文档\n")

    df = loader.create_manifest(documents)
    print(df[['document_id', 'title', 'source_type', 'publish_date']])

    # 保存
    file_path = loader.save_manifest()
    print(f"\n文档清单已保存到: {file_path}")

    # 验证
    validation = loader.validate_manifest()
    print("\n数据验证结果:")
    for key, value in validation.items():
        print(f"  {key}: {value}")

    # 检查文件存在性
    print("\n文件存在性检查:")
    file_check = loader.check_file_existence()
    print(f"  已检查文件数: {file_check['total_checked']}")
    print(f"  缺失文件数: {len(file_check['missing'])}")
    if file_check['missing']:
        print(f"  缺失文件: {file_check['missing'][:3]}...")
