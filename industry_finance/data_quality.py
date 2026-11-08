"""
数据质量检查模块
负责财务指标和文档数据的质量验证
"""
import pandas as pd
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from datetime import datetime
import json


class DataQualityChecker:
    """数据质量检查器"""

    def __init__(self, data_dir: str = "data/industry"):
        """
        初始化检查器

        Args:
            data_dir: 行业数据根目录
        """
        self.data_dir = Path(data_dir)
        self.financials_dir = self.data_dir / "financials"

    def check_company_table(self, companies_df: pd.DataFrame) -> Dict[str, any]:
        """
        检查公司表质量

        Args:
            companies_df: 公司表DataFrame

        Returns:
            质量检查结果
        """
        issues = []
        stats = {}

        # 1. 必需字段完整性
        required_fields = ['company_id', 'company_name', 'industry_id']
        for field in required_fields:
            if field not in companies_df.columns:
                issues.append(f"缺少必需字段: {field}")
            else:
                missing_count = companies_df[field].isna().sum()
                if missing_count > 0:
                    issues.append(f"{field} 有 {missing_count} 个缺失值")

        # 2. ID唯一性
        if 'company_id' in companies_df.columns:
            duplicates = companies_df['company_id'].duplicated().sum()
            if duplicates > 0:
                duplicate_ids = companies_df[companies_df['company_id'].duplicated()]['company_id'].tolist()
                issues.append(f"发现 {duplicates} 个重复的company_id: {duplicate_ids}")

        # 3. 数据统计
        stats['total_companies'] = len(companies_df)
        stats['unique_industries'] = companies_df['industry_id'].nunique() if 'industry_id' in companies_df.columns else 0
        stats['with_stock_code'] = companies_df['stock_code'].notna().sum() if 'stock_code' in companies_df.columns else 0
        stats['with_aliases'] = companies_df['aliases'].notna().sum() if 'aliases' in companies_df.columns else 0

        return {
            'status': 'pass' if len(issues) == 0 else 'warning',
            'issues': issues,
            'stats': stats
        }

    def check_metrics_table(self, metrics_df: pd.DataFrame) -> Dict[str, any]:
        """
        检查财务指标表质量

        Args:
            metrics_df: 指标表DataFrame

        Returns:
            质量检查结果
        """
        issues = []
        stats = {}
        warnings = []

        # 1. 必需字段完整性
        required_fields = ['company_id', 'metric_name', 'value', 'period']
        for field in required_fields:
            if field not in metrics_df.columns:
                issues.append(f"缺少必需字段: {field}")
            else:
                missing_count = metrics_df[field].isna().sum()
                if missing_count > 0:
                    issues.append(f"{field} 有 {missing_count} 个缺失值")

        # 2. 数值字段检查
        if 'value' in metrics_df.columns:
            # 非数值类型
            non_numeric = pd.to_numeric(metrics_df['value'], errors='coerce').isna().sum()
            if non_numeric > 0:
                issues.append(f"value字段有 {non_numeric} 个非数值")

            # 异常值（极端值）
            numeric_values = pd.to_numeric(metrics_df['value'], errors='coerce')
            if numeric_values.notna().any():
                q1 = numeric_values.quantile(0.25)
                q3 = numeric_values.quantile(0.75)
                iqr = q3 - q1
                outliers = ((numeric_values < q1 - 3 * iqr) | (numeric_values > q3 + 3 * iqr)).sum()
                if outliers > 0:
                    warnings.append(f"发现 {outliers} 个极端值（可能是正常的负值或大值）")

        # 3. 日期格式检查
        if 'period' in metrics_df.columns:
            invalid_dates = 0
            for date_str in metrics_df['period'].dropna():
                try:
                    datetime.fromisoformat(str(date_str))
                except (ValueError, TypeError):
                    invalid_dates += 1

            if invalid_dates > 0:
                issues.append(f"period字段有 {invalid_dates} 个无效日期格式")

        # 4. 来源追溯性
        if 'source_document_id' in metrics_df.columns:
            missing_source = metrics_df['source_document_id'].isna().sum()
            if missing_source > 0:
                warnings.append(f"{missing_source} 条指标缺少来源文档ID")

        # 5. 数据统计
        stats['total_metrics'] = len(metrics_df)
        stats['unique_companies'] = metrics_df['company_id'].nunique() if 'company_id' in metrics_df.columns else 0
        stats['unique_metric_names'] = metrics_df['metric_name'].nunique() if 'metric_name' in metrics_df.columns else 0
        stats['unique_periods'] = metrics_df['period'].nunique() if 'period' in metrics_df.columns else 0

        # 6. 指标覆盖度检查
        if 'company_id' in metrics_df.columns and 'metric_name' in metrics_df.columns:
            coverage = metrics_df.groupby('company_id')['metric_name'].nunique()
            stats['min_metrics_per_company'] = int(coverage.min())
            stats['max_metrics_per_company'] = int(coverage.max())
            stats['avg_metrics_per_company'] = float(coverage.mean())

            # 检查是否有公司缺少关键指标
            key_metrics = ['营业收入', '净利润', '毛利率']
            for company in metrics_df['company_id'].unique():
                company_metrics = metrics_df[metrics_df['company_id'] == company]['metric_name'].unique()
                missing_key = [m for m in key_metrics if m not in company_metrics]
                if missing_key:
                    warnings.append(f"公司 {company} 缺少关键指标: {', '.join(missing_key)}")

        return {
            'status': 'pass' if len(issues) == 0 else 'fail' if len(issues) > 2 else 'warning',
            'issues': issues,
            'warnings': warnings,
            'stats': stats
        }

    def check_manifest(self, manifest_df: pd.DataFrame) -> Dict[str, any]:
        """
        检查文档清单质量

        Args:
            manifest_df: 清单DataFrame

        Returns:
            质量检查结果
        """
        issues = []
        stats = {}
        warnings = []

        # 1. 必需字段完整性
        required_fields = [
            'document_id', 'title', 'source_type',
            'source_name', 'publish_date', 'as_of_date', 'industry_id'
        ]
        for field in required_fields:
            if field not in manifest_df.columns:
                issues.append(f"缺少必需字段: {field}")
            else:
                missing_count = manifest_df[field].isna().sum()
                if missing_count > 0:
                    issues.append(f"{field} 有 {missing_count} 个缺失值")

        # 2. ID唯一性
        if 'document_id' in manifest_df.columns:
            duplicates = manifest_df['document_id'].duplicated().sum()
            if duplicates > 0:
                duplicate_ids = manifest_df[manifest_df['document_id'].duplicated()]['document_id'].tolist()
                issues.append(f"发现 {duplicates} 个重复的document_id: {duplicate_ids}")

        # 3. 日期逻辑检查
        if 'publish_date' in manifest_df.columns and 'as_of_date' in manifest_df.columns:
            for idx, row in manifest_df.iterrows():
                try:
                    publish = datetime.fromisoformat(str(row['publish_date']))
                    as_of = datetime.fromisoformat(str(row['as_of_date']))

                    # 发布日期不应早于数据截止日期太多（一般报告在数据期后发布）
                    if publish < as_of:
                        days_diff = (as_of - publish).days
                        if days_diff > 365:  # 超过1年视为可能有误
                            warnings.append(
                                f"文档 {row['document_id']}: "
                                f"发布日期({row['publish_date']})比数据截止日期({row['as_of_date']})早{days_diff}天"
                            )
                except (ValueError, TypeError):
                    pass  # 日期格式错误已在前面检查

        # 4. 文件/URL可用性
        if 'file_path' in manifest_df.columns and 'url' in manifest_df.columns:
            no_source = (manifest_df['file_path'].isna() & manifest_df['url'].isna()).sum()
            if no_source > 0:
                issues.append(f"{no_source} 个文档既没有file_path也没有url")

        # 5. 数据统计
        stats['total_documents'] = len(manifest_df)
        stats['unique_industries'] = manifest_df['industry_id'].nunique() if 'industry_id' in manifest_df.columns else 0

        if 'source_type' in manifest_df.columns:
            stats['source_type_distribution'] = manifest_df['source_type'].value_counts().to_dict()

        if 'publish_date' in manifest_df.columns:
            valid_dates = pd.to_datetime(manifest_df['publish_date'], errors='coerce')
            if valid_dates.notna().any():
                stats['date_range'] = {
                    'earliest': str(valid_dates.min().date()),
                    'latest': str(valid_dates.max().date())
                }

        return {
            'status': 'pass' if len(issues) == 0 else 'warning',
            'issues': issues,
            'warnings': warnings,
            'stats': stats
        }

    def check_data_consistency(
        self,
        companies_df: pd.DataFrame,
        metrics_df: pd.DataFrame,
        manifest_df: Optional[pd.DataFrame] = None
    ) -> Dict[str, any]:
        """
        检查数据一致性（跨表）

        Args:
            companies_df: 公司表
            metrics_df: 指标表
            manifest_df: 文档清单（可选）

        Returns:
            一致性检查结果
        """
        issues = []
        warnings = []

        # 1. 指标表中的公司ID必须在公司表中
        if 'company_id' in metrics_df.columns and 'company_id' in companies_df.columns:
            metrics_companies = set(metrics_df['company_id'].unique())
            valid_companies = set(companies_df['company_id'].unique())

            orphan_companies = metrics_companies - valid_companies
            if orphan_companies:
                issues.append(
                    f"指标表中有 {len(orphan_companies)} 个公司ID不在公司表中: "
                    f"{list(orphan_companies)[:5]}"
                )

        # 2. 指标表中引用的文档ID应在清单中
        if manifest_df is not None and 'source_document_id' in metrics_df.columns and 'document_id' in manifest_df.columns:
            metrics_docs = set(metrics_df['source_document_id'].dropna().unique())
            valid_docs = set(manifest_df['document_id'].unique())

            orphan_docs = metrics_docs - valid_docs
            if orphan_docs:
                warnings.append(
                    f"指标表中有 {len(orphan_docs)} 个文档ID不在清单中: "
                    f"{list(orphan_docs)[:5]}"
                )

        # 3. 行业ID一致性
        if 'industry_id' in companies_df.columns:
            company_industries = set(companies_df['industry_id'].unique())
            if manifest_df is not None and 'industry_id' in manifest_df.columns:
                manifest_industries = set(manifest_df['industry_id'].unique())

                # 清单中的行业应该覆盖公司表的行业
                if not company_industries.issubset(manifest_industries):
                    missing = company_industries - manifest_industries
                    warnings.append(
                        f"公司表中有 {len(missing)} 个行业在文档清单中没有对应文档: {list(missing)}"
                    )

        return {
            'status': 'pass' if len(issues) == 0 else 'warning',
            'issues': issues,
            'warnings': warnings
        }

    def generate_quality_report(
        self,
        companies_df: pd.DataFrame,
        metrics_df: pd.DataFrame,
        manifest_df: Optional[pd.DataFrame] = None
    ) -> Dict[str, any]:
        """
        生成完整的数据质量报告

        Args:
            companies_df: 公司表
            metrics_df: 指标表
            manifest_df: 文档清单（可选）

        Returns:
            完整质量报告
        """
        report = {
            'generated_at': datetime.now().isoformat(),
            'company_table': self.check_company_table(companies_df),
            'metrics_table': self.check_metrics_table(metrics_df),
            'overall_status': 'pass'
        }

        if manifest_df is not None:
            report['manifest'] = self.check_manifest(manifest_df)
            report['consistency'] = self.check_data_consistency(
                companies_df, metrics_df, manifest_df
            )

        # 计算总体状态
        statuses = [
            report['company_table']['status'],
            report['metrics_table']['status']
        ]
        if manifest_df is not None:
            statuses.append(report['manifest']['status'])
            statuses.append(report['consistency']['status'])

        if 'fail' in statuses:
            report['overall_status'] = 'fail'
        elif 'warning' in statuses:
            report['overall_status'] = 'warning'

        return report

    def save_quality_report(self, report: Dict, filename: str = "data_quality_report.json"):
        """
        保存质量报告

        Args:
            report: 质量报告字典
            filename: 文件名
        """
        report_path = self.data_dir / "processed" / filename
        report_path.parent.mkdir(parents=True, exist_ok=True)

        # 转换numpy类型为Python原生类型
        def convert_to_serializable(obj):
            """递归转换为可JSON序列化的对象"""
            if isinstance(obj, dict):
                return {k: convert_to_serializable(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [convert_to_serializable(item) for item in obj]
            elif hasattr(obj, 'item'):  # numpy类型
                return obj.item()
            elif hasattr(obj, 'tolist'):  # numpy数组
                return obj.tolist()
            else:
                return obj

        serializable_report = convert_to_serializable(report)

        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(serializable_report, f, ensure_ascii=False, indent=2)

        return str(report_path)


if __name__ == "__main__":
    # 示例：加载数据并检查质量
    from industry_finance.companies import CompanyRegistry
    from industry_finance.metric_loader import MetricLoader
    from ingestion.manifest_loader import ManifestLoader

    checker = DataQualityChecker()

    # 加载数据
    try:
        company_registry = CompanyRegistry()
        companies_df = company_registry.load_companies()
        print("✓ 公司表已加载")
    except FileNotFoundError:
        print("✗ 公司表不存在，跳过检查")
        companies_df = None

    try:
        metric_loader = MetricLoader()
        metrics_df = metric_loader.load_metrics()
        print("✓ 指标表已加载")
    except FileNotFoundError:
        print("✗ 指标表不存在，跳过检查")
        metrics_df = None

    try:
        manifest_loader = ManifestLoader()
        manifest_df = manifest_loader.load_manifest()
        print("✓ 文档清单已加载")
    except FileNotFoundError:
        print("✗ 文档清单不存在，跳过检查")
        manifest_df = None

    # 生成质量报告
    if companies_df is not None and metrics_df is not None:
        print("\n" + "="*60)
        print("数据质量检查报告")
        print("="*60)

        report = checker.generate_quality_report(
            companies_df, metrics_df, manifest_df
        )

        print(f"\n总体状态: {report['overall_status'].upper()}")

        # 公司表
        print("\n【公司表】")
        print(f"  状态: {report['company_table']['status']}")
        print(f"  统计: {report['company_table']['stats']}")
        if report['company_table']['issues']:
            print(f"  问题: {report['company_table']['issues']}")

        # 指标表
        print("\n【指标表】")
        print(f"  状态: {report['metrics_table']['status']}")
        print(f"  统计: {report['metrics_table']['stats']}")
        if report['metrics_table']['issues']:
            print(f"  问题: {report['metrics_table']['issues']}")
        if report['metrics_table']['warnings']:
            print(f"  警告: {report['metrics_table']['warnings']}")

        # 文档清单
        if manifest_df is not None:
            print("\n【文档清单】")
            print(f"  状态: {report['manifest']['status']}")
            print(f"  统计: {report['manifest']['stats']}")
            if report['manifest']['issues']:
                print(f"  问题: {report['manifest']['issues']}")

            print("\n【数据一致性】")
            print(f"  状态: {report['consistency']['status']}")
            if report['consistency']['issues']:
                print(f"  问题: {report['consistency']['issues']}")

        # 保存报告
        report_file = checker.save_quality_report(report)
        print(f"\n质量报告已保存到: {report_file}")
