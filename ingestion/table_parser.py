"""
表格解析器
专门处理文档中的表格内容
"""
from typing import List, Dict, Optional
import re


class TableParser:
    """表格解析器"""

    def __init__(self):
        """初始化表格解析器"""
        pass

    def parse_table(self, table_data: List[List[str]], context: Dict) -> Dict:
        """
        解析表格数据

        Args:
            table_data: 表格原始数据
            context: 上下文信息（标题、页码等）

        Returns:
            解析后的表格信息
        """
        if not table_data or len(table_data) == 0:
            return {}

        # 识别表头
        headers = self._identify_headers(table_data)

        # 识别单位和报告期
        unit = self._extract_unit(table_data, context)
        period = self._extract_period(table_data, context)

        # 格式化表格
        formatted_text = self._format_table_with_context(
            table_data, headers, unit, period
        )

        return {
            'text': formatted_text,
            'table_type': self._identify_table_type(headers),
            'headers': headers,
            'unit': unit,
            'period': period,
            'row_count': len(table_data),
            'col_count': len(table_data[0]) if table_data else 0
        }

    def _identify_headers(self, table_data: List[List[str]]) -> List[str]:
        """识别表头"""
        if not table_data:
            return []
        return table_data[0]

    def _extract_unit(self, table_data: List[List[str]], context: Dict) -> Optional[str]:
        """提取单位信息"""
        # 在表格数据和上下文中查找单位
        unit_patterns = [
            r'单位[：:]\s*([^，,。.\s]+)',
            r'金额单位[：:]\s*([^，,。.\s]+)',
            r'\(([^)]*元|[^)]*美元|[^)]*港元)\)',
        ]

        # 先在表格数据中查找
        for row in table_data[:3]:  # 只查找前3行
            for cell in row:
                if isinstance(cell, str):
                    for pattern in unit_patterns:
                        match = re.search(pattern, cell)
                        if match:
                            return match.group(1)

        # 在上下文中查找
        title_path = context.get('title_path', '')
        for pattern in unit_patterns:
            match = re.search(pattern, title_path)
            if match:
                return match.group(1)

        return None

    def _extract_period(self, table_data: List[List[str]], context: Dict) -> Optional[str]:
        """提取报告期信息"""
        period_patterns = [
            r'(\d{4}年\d{1,2}月\d{1,2}日)',
            r'(\d{4}-\d{2}-\d{2})',
            r'(\d{4}年度)',
            r'(\d{4}年第[一二三四]季度)',
        ]

        # 在表格数据中查找
        for row in table_data[:3]:
            for cell in row:
                if isinstance(cell, str):
                    for pattern in period_patterns:
                        match = re.search(pattern, cell)
                        if match:
                            return match.group(1)

        # 在上下文中查找
        title_path = context.get('title_path', '')
        for pattern in period_patterns:
            match = re.search(pattern, title_path)
            if match:
                return match.group(1)

        return None

    def _identify_table_type(self, headers: List[str]) -> str:
        """识别表格类型"""
        headers_text = ' '.join(headers).lower()

        if any(kw in headers_text for kw in ['营业收入', '净利润', '资产', '负债']):
            return '财务表'
        elif any(kw in headers_text for kw in ['产量', '销量', '产能']):
            return '经营数据表'
        elif any(kw in headers_text for kw in ['股东', '持股']):
            return '股权结构表'
        else:
            return '普通表格'

    def _format_table_with_context(
        self,
        table_data: List[List[str]],
        headers: List[str],
        unit: Optional[str],
        period: Optional[str]
    ) -> str:
        """
        将表格格式化为带上下文的文本

        Args:
            table_data: 表格数据
            headers: 表头
            unit: 单位
            period: 报告期

        Returns:
            格式化文本
        """
        lines = []

        # 添加上下文信息
        if unit:
            lines.append(f"单位：{unit}")
        if period:
            lines.append(f"报告期：{period}")

        if lines:
            lines.append("")  # 空行分隔

        # 添加表格内容
        # 表头
        if headers:
            lines.append(" | ".join(headers))
            lines.append("-" * 50)

        # 数据行（跳过表头）
        for row in table_data[1:]:
            if row:
                lines.append(" | ".join(str(cell) for cell in row))

        return "\n".join(lines)


if __name__ == "__main__":
    # 测试表格解析器
    parser = TableParser()

    test_table = [
        ['项目', '2023年', '2022年', '同比变化'],
        ['营业收入（亿元）', '4009.17', '3286.45', '+22.0%'],
        ['净利润（亿元）', '441.21', '333.18', '+32.4%']
    ]

    test_context = {
        'title_path': '主要财务数据',
        'page': 8
    }

    result = parser.parse_table(test_table, test_context)

    print("表格解析结果:")
    print(f"类型: {result['table_type']}")
    print(f"单位: {result['unit']}")
    print(f"报告期: {result['period']}")
    print(f"\n格式化文本:\n{result['text']}")
