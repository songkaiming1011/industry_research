"""
HTML文档解析器
支持HTML格式文档的解析和结构提取
"""
from pathlib import Path
from typing import List, Dict, Optional
import re


class HTMLParser:
    """HTML文档解析器"""

    def __init__(self):
        """初始化HTML解析器"""
        self.supported_extensions = ['.html', '.htm']

    def parse(self, file_path, document_metadata):
        from ingestion.real_parsers import read_html
        return read_html(file_path, document_metadata)['paragraphs']


    def extract_links(self, file_path):
        from ingestion.real_parsers import _bytes
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(_bytes(file_path), 'lxml')
        return [{'text': node.get_text(' ', strip=True), 'href': node['href']} for node in soup.select('a[href]')]


class CSVParser:
    """CSV文档解析器"""

    def __init__(self):
        """初始化CSV解析器"""
        self.supported_extensions = ['.csv', '.tsv']

    def parse(self, file_path, document_metadata):
        from ingestion.real_parsers import read_csv
        return read_csv(file_path, document_metadata)['paragraphs']

