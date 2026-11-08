"""
文本清洗器
负责清除页眉页脚、重复内容和乱码
"""
import re
from typing import List, Dict, Set


class TextCleaner:
    """文本清洗器"""

    def __init__(self):
        """初始化清洗器"""
        # 常见页眉页脚模式
        self.header_footer_patterns = [
            r'^\d+\s*$',  # 纯页码
            r'^第\s*\d+\s*页',  # "第X页"
            r'^\s*Page\s+\d+',  # "Page X"
            r'^\s*-\s*\d+\s*-\s*$',  # "-X-"
            r'^共\s*\d+\s*页',  # "共X页"
        ]

        # 目录模式
        self.toc_patterns = [
            r'^目\s*录\s*$',
            r'^\s*第[一二三四五六七八九十]+章',
            r'^\s*\d+\.\d+',  # 1.1, 1.2等
            r'\.{3,}',  # 省略号
        ]

        # 需要保留的标点
        self.keep_punctuation = set('，。；：？！""''（）【】《》')

    def clean_paragraph(self, text: str, context: Dict = None) -> Dict:
        """
        清洗单个段落

        Args:
            text: 原始文本
            context: 上下文信息

        Returns:
            清洗结果字典
        """
        if not text or not isinstance(text, str):
            return {
                'cleaned_text': '',
                'is_valid': False,
                'removed_reasons': ['empty_text']
            }

        original_text = text
        removed_reasons = []

        # 1. 检查是否为页眉页脚
        if self._is_header_footer(text):
            return {
                'cleaned_text': '',
                'is_valid': False,
                'removed_reasons': ['header_footer']
            }

        # 2. 检查是否为目录行
        if self._is_toc_line(text):
            return {
                'cleaned_text': '',
                'is_valid': False,
                'removed_reasons': ['toc_line']
            }

        # 3. 移除多余空白
        text = self._remove_extra_whitespace(text)

        # 4. 移除乱码
        text, has_gibberish = self._remove_gibberish(text)
        if has_gibberish:
            removed_reasons.append('gibberish_removed')

        # 5. 检查是否为空或过短
        if len(text.strip()) < 10:
            return {
                'cleaned_text': text,
                'is_valid': False,
                'removed_reasons': ['too_short']
            }

        # 6. 检查是否为重复字符
        if self._is_repetitive(text):
            return {
                'cleaned_text': text,
                'is_valid': False,
                'removed_reasons': ['repetitive']
            }

        return {
            'cleaned_text': text,
            'is_valid': True,
            'removed_reasons': removed_reasons,
            'char_count': len(text)
        }

    def _is_header_footer(self, text: str) -> bool:
        """判断是否为页眉页脚"""
        text = text.strip()

        # 检查常见模式
        for pattern in self.header_footer_patterns:
            if re.match(pattern, text, re.IGNORECASE):
                return True

        # 检查是否过短且只有数字和空格
        if len(text) < 20 and re.match(r'^[\d\s\-\./]+$', text):
            return True

        return False

    def _is_toc_line(self, text: str) -> bool:
        """判断是否为目录行"""
        text = text.strip()

        for pattern in self.toc_patterns:
            if re.match(pattern, text):
                return True

        # 检查是否包含大量点号（目录常见）
        dot_count = text.count('.')
        if dot_count > 5 and len(text) < 100:
            return True

        return False

    def _remove_extra_whitespace(self, text: str) -> str:
        """移除多余空白"""
        # 替换多个空格为单个空格
        text = re.sub(r' +', ' ', text)

        # 替换多个换行为单个换行
        text = re.sub(r'\n+', '\n', text)

        # 移除行首行尾空白
        text = text.strip()

        return text

    def _remove_gibberish(self, text: str) -> tuple:
        """
        移除乱码

        Returns:
            (清洗后文本, 是否发现乱码)
        """
        has_gibberish = False

        # 移除控制字符
        text = re.sub(r'[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f-\x9f]', '', text)

        # 检查异常字符比例
        total_chars = len(text)
        if total_chars > 0:
            # 统计可读字符
            readable_chars = len(re.findall(r'[一-龥a-zA-Z0-9\s\.,;:!?()（）。，；：！？]', text))
            readable_ratio = readable_chars / total_chars

            # 如果可读字符比例过低，标记为乱码
            if readable_ratio < 0.5:
                has_gibberish = True

        return text, has_gibberish

    def _is_repetitive(self, text: str) -> bool:
        """判断是否为重复字符"""
        if len(text) < 20:
            return False

        # 检查单字符重复
        for char in set(text):
            if text.count(char) > len(text) * 0.5:
                return True

        # 检查短语重复
        words = text.split()
        if len(words) > 0 and len(set(words)) / len(words) < 0.3:
            return True

        return False

    def remove_duplicates(self, paragraphs: List[Dict]) -> List[Dict]:
        """
        移除重复段落

        Args:
            paragraphs: 段落列表

        Returns:
            去重后的段落列表
        """
        seen_texts: Set[str] = set()
        unique_paragraphs = []
        duplicate_count = 0

        for para in paragraphs:
            text = para.get('text', '').strip()

            # 计算文本哈希（用于快速比较）
            text_normalized = re.sub(r'\s+', '', text.lower())

            if text_normalized and text_normalized not in seen_texts:
                seen_texts.add(text_normalized)
                unique_paragraphs.append(para)
            else:
                duplicate_count += 1

        return unique_paragraphs

    def clean_document(self, paragraphs: List[Dict]) -> Dict:
        """
        清洗整个文档

        Args:
            paragraphs: 段落列表

        Returns:
            清洗结果
        """
        cleaned_paragraphs = []
        statistics = {
            'original_count': len(paragraphs),
            'removed_header_footer': 0,
            'removed_toc': 0,
            'removed_too_short': 0,
            'removed_gibberish': 0,
            'removed_repetitive': 0,
            'removed_duplicates': 0,
            'final_count': 0
        }

        # 第一阶段：清洗每个段落
        for para in paragraphs:
            text = para.get('text', '')
            result = self.clean_paragraph(text, para)

            if result['is_valid']:
                # 更新段落文本
                para['text'] = result['cleaned_text']
                para['char_count'] = result['char_count']
                cleaned_paragraphs.append(para)
            else:
                # 统计移除原因
                reasons = result['removed_reasons']
                if 'header_footer' in reasons:
                    statistics['removed_header_footer'] += 1
                if 'toc_line' in reasons:
                    statistics['removed_toc'] += 1
                if 'too_short' in reasons:
                    statistics['removed_too_short'] += 1
                if 'gibberish_removed' in reasons:
                    statistics['removed_gibberish'] += 1
                if 'repetitive' in reasons:
                    statistics['removed_repetitive'] += 1

        # 第二阶段：去重
        before_dedup = len(cleaned_paragraphs)
        cleaned_paragraphs = self.remove_duplicates(cleaned_paragraphs)
        statistics['removed_duplicates'] = before_dedup - len(cleaned_paragraphs)

        statistics['final_count'] = len(cleaned_paragraphs)

        return {
            'paragraphs': cleaned_paragraphs,
            'statistics': statistics
        }


if __name__ == "__main__":
    # 测试文本清洗器
    cleaner = TextCleaner()

    test_paragraphs = [
        {'text': '第 1 页', 'page': 1},  # 页眉
        {'text': '一、公司基本情况', 'page': 1},  # 正常内容
        {'text': '本公司是一家专注于锂电池研发的企业。', 'page': 1},  # 正常内容
        {'text': '........', 'page': 2},  # 目录线
        {'text': '第一章 总则', 'page': 2},  # 目录项
        {'text': '二、经营情况', 'page': 3},  # 正常内容
        {'text': '本公司是一家专注于锂电池研发的企业。', 'page': 3},  # 重复内容
        {'text': '短', 'page': 4},  # 过短
    ]

    result = cleaner.clean_document(test_paragraphs)

    print("清洗统计:")
    for key, value in result['statistics'].items():
        print(f"  {key}: {value}")

    print(f"\n保留的段落:")
    for para in result['paragraphs']:
        print(f"  - {para['text'][:50]}")
