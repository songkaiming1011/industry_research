"""
构建文档片段脚本
整合解析、清洗和分块流程
"""
import sys
from pathlib import Path
from typing import Dict, List
import pandas as pd

# 设置输出编码

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from ingestion.manifest_loader import ManifestLoader
from ingestion.pdf_parser import PDFParser
from ingestion.html_parser import HTMLParser, CSVParser
from ingestion.cleaner import TextCleaner
from ingestion.chunker import DocumentChunker
from datetime import datetime
import json


class DocumentChunkBuilder:
    """文档片段构建器"""

    def __init__(self, data_dir: str = "data/industry"):
        """
        初始化构建器

        Args:
            data_dir: 数据目录
        """
        self.data_dir = Path(data_dir)
        self.processed_dir = self.data_dir / "processed"
        self.processed_dir.mkdir(parents=True, exist_ok=True)

        # 初始化各个组件
        self.pdf_parser = PDFParser()
        self.html_parser = HTMLParser()
        self.csv_parser = CSVParser()
        self.cleaner = TextCleaner()
        self.chunker = DocumentChunker(
            chunk_size=500,
            chunk_overlap=50,
            min_chunk_size=100
        )

    def build_chunks_from_manifest(self, as_of_date: str = None) -> Dict:
        """
        从manifest构建所有文档片段

        Args:
            as_of_date: 数据截止日期过滤

        Returns:
            构建结果统计
        """
        print("="*70)
        print("文档片段构建工具")
        print("="*70)
        print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

        # 加载manifest
        print("【步骤1/6】加载文档清单...")
        try:
            loader = ManifestLoader()
            manifest_df = loader.load_manifest()
            print(f"✓ 已加载 {len(manifest_df)} 份文档")

            # 按截止日期过滤
            if as_of_date:
                manifest_df = manifest_df[manifest_df['as_of_date'] <= as_of_date]
                print(f"  按截止日期过滤后: {len(manifest_df)} 份文档")

        except Exception as e:
            print(f"✗ 加载失败: {e}")
            return {}

        # 初始化统计
        statistics = {
            'total_documents': len(manifest_df),
            'processed_documents': 0,
            'failed_documents': 0,
            'total_paragraphs': 0,
            'cleaned_paragraphs': 0,
            'total_chunks': 0,
            'by_source_type': {},
            'cleaning_stats': {
                'removed_header_footer': 0,
                'removed_toc': 0,
                'removed_too_short': 0,
                'removed_gibberish': 0,
                'removed_repetitive': 0,
                'removed_duplicates': 0
            }
        }

        all_chunks = []

        # 处理每个文档
        print("\n【步骤2/6】解析文档...")
        for idx, row in manifest_df.iterrows():
            doc_metadata = row.to_dict()
            document_id = doc_metadata['document_id']

            try:
                print(f"  处理 [{idx+1}/{len(manifest_df)}] {document_id}...")

                # 解析文档
                paragraphs = self._parse_document(doc_metadata)
                statistics['total_paragraphs'] += len(paragraphs)

                if not paragraphs:
                    print(f"    ⚠ 未提取到段落")
                    continue

                # 清洗文档
                clean_result = self.cleaner.clean_document(paragraphs)
                cleaned_paragraphs = clean_result['paragraphs']
                statistics['cleaned_paragraphs'] += len(cleaned_paragraphs)

                # 更新清洗统计
                for key, value in clean_result['statistics'].items():
                    if key in statistics['cleaning_stats']:
                        statistics['cleaning_stats'][key] += value

                if not cleaned_paragraphs:
                    print(f"    ⚠ 清洗后无有效段落")
                    continue

                # 分块
                chunks = self.chunker.chunk_document(cleaned_paragraphs, doc_metadata)
                all_chunks.extend(chunks)
                statistics['total_chunks'] += len(chunks)

                # 按来源类型统计
                source_type = doc_metadata['source_type']
                if source_type not in statistics['by_source_type']:
                    statistics['by_source_type'][source_type] = {
                        'documents': 0,
                        'chunks': 0
                    }
                statistics['by_source_type'][source_type]['documents'] += 1
                statistics['by_source_type'][source_type]['chunks'] += len(chunks)

                statistics['processed_documents'] += 1

                print(f"    ✓ {len(paragraphs)} 段落 → {len(cleaned_paragraphs)} 清洗 → {len(chunks)} 片段")

            except Exception as e:
                print(f"    ✗ 处理失败: {e}")
                statistics['failed_documents'] += 1

        # 保存片段
        print("\n【步骤3/6】保存文档片段...")
        try:
            chunks_df = pd.DataFrame(all_chunks)
            chunks_file = self.processed_dir / "document_chunks.parquet"
            chunks_df.to_parquet(chunks_file, index=False)
            print(f"✓ 片段已保存到: {chunks_file}")
            print(f"  总片段数: {len(chunks_df)}")

        except Exception as e:
            print(f"✗ 保存失败: {e}")
            return statistics

        # 生成质量报告
        print("\n【步骤4/6】生成质量报告...")
        quality_report = self._generate_quality_report(chunks_df, statistics)

        # 保存质量报告
        print("\n【步骤5/6】保存质量报告...")
        try:
            # 转换numpy/pandas类型为Python原生类型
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
                elif isinstance(obj, (bool, type(None))):  # bool和None
                    return obj
                elif isinstance(obj, (int, float, str)):  # 基本类型
                    return obj
                else:
                    return str(obj)

            serializable_report = convert_to_serializable(quality_report)

            report_file = self.processed_dir / "chunks_quality_report.json"
            with open(report_file, 'w', encoding='utf-8') as f:
                json.dump(serializable_report, f, ensure_ascii=False, indent=2)
            print(f"✓ 质量报告已保存到: {report_file}")

        except Exception as e:
            print(f"✗ 保存失败: {e}")

        # 打印统计
        print("\n【步骤6/6】统计摘要...")
        self._print_statistics(statistics, quality_report)

        print("\n" + "="*70)
        print("文档片段构建完成")
        print("="*70)
        print(f"结束时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

        return statistics

    def _parse_document(self, metadata: Dict) -> List[Dict]:
        """
        解析单个文档

        Args:
            metadata: 文档元数据

        Returns:
            段落列表
        """
        file_path = metadata.get('file_path', '')
        source_type = metadata.get('source_type', '')

        # 根据文件类型选择解析器
        if file_path.endswith('.pdf'):
            return self.pdf_parser.parse(file_path, metadata)
        elif file_path.endswith(('.html', '.htm')):
            return self.html_parser.parse(file_path, metadata)
        elif file_path.endswith('.csv'):
            return self.csv_parser.parse(file_path, metadata)
        else:
            # 默认使用PDF解析器（生成模拟数据）
            return self.pdf_parser.parse(file_path, metadata)

    def _generate_quality_report(self, chunks_df: pd.DataFrame, statistics: Dict) -> Dict:
        """
        生成质量报告

        Args:
            chunks_df: 片段DataFrame
            statistics: 统计信息

        Returns:
            质量报告
        """
        report = {
            'generated_at': datetime.now().isoformat(),
            'summary': statistics,
            'chunk_analysis': {},
            'validation': {}
        }

        # 分块分析
        if len(chunks_df) > 0:
            report['chunk_analysis'] = {
                'total_chunks': len(chunks_df),
                'unique_documents': chunks_df['document_id'].nunique(),
                'avg_chunk_size': int(chunks_df['char_count'].mean()),
                'min_chunk_size': int(chunks_df['char_count'].min()),
                'max_chunk_size': int(chunks_df['char_count'].max()),
                'chunks_by_source_type': chunks_df['source_type'].value_counts().to_dict(),
                'page_coverage': {
                    'min_page': int(chunks_df['page'].min()),
                    'max_page': int(chunks_df['page'].max())
                }
            }

            # 验证
            report['validation'] = {
                'has_document_id': chunks_df['document_id'].notna().all(),
                'has_page_number': chunks_df['page'].notna().all(),
                'has_text': chunks_df['text'].notna().all(),
                'has_duplicates': chunks_df['content_hash'].duplicated().any(),
                'empty_chunks': (chunks_df['char_count'] == 0).sum(),
                'too_short_chunks': (chunks_df['char_count'] < 50).sum()
            }

        return report

    def _print_statistics(self, statistics: Dict, quality_report: Dict):
        """打印统计信息"""
        print(f"\n文档处理统计:")
        print(f"  总文档数: {statistics['total_documents']}")
        print(f"  成功处理: {statistics['processed_documents']}")
        print(f"  处理失败: {statistics['failed_documents']}")

        print(f"\n段落统计:")
        print(f"  原始段落: {statistics['total_paragraphs']}")
        print(f"  清洗后段落: {statistics['cleaned_paragraphs']}")
        print(f"  清洗比例: {statistics['cleaned_paragraphs']/max(1,statistics['total_paragraphs'])*100:.1f}%")

        print(f"\n清洗统计:")
        for key, value in statistics['cleaning_stats'].items():
            print(f"  {key}: {value}")

        print(f"\n片段统计:")
        print(f"  总片段数: {statistics['total_chunks']}")

        if statistics['by_source_type']:
            print(f"\n按来源类型:")
            for source_type, stats in statistics['by_source_type'].items():
                print(f"  {source_type}:")
                print(f"    文档数: {stats['documents']}")
                print(f"    片段数: {stats['chunks']}")

        if 'chunk_analysis' in quality_report:
            analysis = quality_report['chunk_analysis']
            print(f"\n片段质量:")
            print(f"  平均大小: {analysis['avg_chunk_size']} 字符")
            print(f"  大小范围: {analysis['min_chunk_size']} - {analysis['max_chunk_size']}")


def main():
    """主函数"""
    builder = DocumentChunkBuilder()
    statistics = builder.build_chunks_from_manifest()

    # 返回状态码
    if statistics and statistics.get('processed_documents', 0) > 0:
        return 0
    else:
        return 1


if __name__ == '__main__':
    from industry_core.cli import legacy_stage_main
    raise SystemExit(legacy_stage_main('parse'))
