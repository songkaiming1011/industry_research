"""
PDF文档解析器
支持文本型PDF的解析和结构提取
"""
from pathlib import Path
from typing import List, Dict, Optional, Tuple
import re


class PDFParser:
    """PDF文档解析器"""

    def __init__(self):
        """初始化PDF解析器"""
        self.supported_extensions = ['.pdf']

    def parse(self, file_path, document_metadata):
        from ingestion.real_parsers import read_pdf
        return read_pdf(file_path, document_metadata)['paragraphs']










    def extract_tables(self, file_path):
        from ingestion.real_parsers import read_pdf
        from industry_core.run_context import file_hash
        metadata = {'document_id': 'file_' + file_hash(file_path)}
        return read_pdf(file_path, metadata)['tables']


if __name__ == "__main__":
    # 测试PDF解析器
    parser = PDFParser()

    test_metadata = {
        'document_id': 'TEST_DOC_001',
        'title': '宁德时代2023年年度报告',
        'source_type': '年报',
        'company_ids': '["CATL"]'
    }

    paragraphs = parser.parse('test.pdf', test_metadata)

    print(f"解析结果: {len(paragraphs)} 个段落")
    for i, para in enumerate(paragraphs[:3], 1):
        print(f"\n段落 {i}:")
        print(f"  页码: {para['page']}")
        print(f"  章节: {para['title_path']}")
        print(f"  内容: {para['text'][:50]}...")
