"""
文档分块器
负责将清洗后的文档切分为研究片段和证据句
"""
from typing import List, Dict, Optional
import re
import hashlib


class DocumentChunker:
    """文档分块器"""

    def __init__(
        self,
        chunk_size: int = 500,
        chunk_overlap: int = 50,
        min_chunk_size: int = 100
    ):
        """
        初始化分块器

        Args:
            chunk_size: 目标分块大小（字符数）
            chunk_overlap: 分块重叠大小
            min_chunk_size: 最小分块大小
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size

    def chunk_document(self, paragraphs: List[Dict], metadata: Dict) -> List[Dict]:
        """
        将文档分块

        Args:
            paragraphs: 清洗后的段落列表
            metadata: 文档元数据

        Returns:
            分块列表
        """
        chunks = []
        chunk_id = 1

        # 按段落组织分块
        current_chunk_text = []
        current_chunk_paras = []
        current_length = 0

        for para in paragraphs:
            text = para.get('text', '')
            text_length = len(text)

            # 如果当前段落本身就很长，单独成块
            if text_length > self.chunk_size * 1.5:
                # 先保存当前累积的块
                if current_chunk_text:
                    chunk = self._create_chunk(
                        current_chunk_text,
                        current_chunk_paras,
                        chunk_id,
                        metadata
                    )
                    chunks.append(chunk)
                    chunk_id += 1
                    current_chunk_text = []
                    current_chunk_paras = []
                    current_length = 0

                # 将长段落拆分
                sub_chunks = self._split_long_paragraph(para, chunk_id, metadata)
                chunks.extend(sub_chunks)
                chunk_id += len(sub_chunks)

            # 如果添加当前段落会超过目标大小
            elif current_length + text_length > self.chunk_size:
                if current_chunk_text:
                    chunk = self._create_chunk(
                        current_chunk_text,
                        current_chunk_paras,
                        chunk_id,
                        metadata
                    )
                    chunks.append(chunk)
                    chunk_id += 1

                # 开始新块，保留重叠
                if self.chunk_overlap > 0 and current_chunk_text:
                    overlap_text = current_chunk_text[-1]
                    if len(overlap_text) <= self.chunk_overlap:
                        current_chunk_text = [overlap_text]
                        current_chunk_paras = [current_chunk_paras[-1]]
                        current_length = len(overlap_text)
                    else:
                        current_chunk_text = []
                        current_chunk_paras = []
                        current_length = 0
                else:
                    current_chunk_text = []
                    current_chunk_paras = []
                    current_length = 0

                # 添加当前段落
                current_chunk_text.append(text)
                current_chunk_paras.append(para)
                current_length += text_length

            else:
                # 添加到当前块
                current_chunk_text.append(text)
                current_chunk_paras.append(para)
                current_length += text_length

        # 处理最后一个块
        if current_chunk_text and current_length >= self.min_chunk_size:
            chunk = self._create_chunk(
                current_chunk_text,
                current_chunk_paras,
                chunk_id,
                metadata
            )
            chunks.append(chunk)

        return chunks

    def _create_chunk(
        self,
        texts: List[str],
        paragraphs: List[Dict],
        chunk_id: int,
        metadata: Dict
    ) -> Dict:
        """
        创建分块

        Args:
            texts: 文本列表
            paragraphs: 段落列表
            chunk_id: 分块ID
            metadata: 文档元数据

        Returns:
            分块字典
        """
        # 合并文本
        combined_text = '\n'.join(texts)

        # 获取页码范围
        pages = [p.get('page', 0) for p in paragraphs if p.get('page')]
        page_start = min(pages) if pages else 0
        page_end = max(pages) if pages else 0

        # 获取章节路径
        title_paths = [p.get('title_path', '') for p in paragraphs if p.get('title_path')]
        title_path = title_paths[0] if title_paths else ''

        # 计算内容哈希
        content_hash = hashlib.md5(combined_text.encode('utf-8')).hexdigest()

        chunk = {
            'chunk_id': f"{metadata['document_id']}_chunk_{chunk_id:03d}",
            'document_id': metadata['document_id'],
            'text': combined_text,
            'title_path': title_path,
            'page': page_start,
            'page_start': page_start,
            'page_end': page_end,
            'paragraph_no': chunk_id,
            'publish_date': metadata.get('publish_date'),
            'as_of_date': metadata.get('as_of_date'),
            'company_ids': metadata.get('company_ids'),
            'source_type': metadata.get('source_type'),
            'source_quality': self._calculate_source_quality(metadata),
            'char_count': len(combined_text),
            'content_hash': content_hash,
            'embedding_version': None
        }

        return chunk

    def _split_long_paragraph(
        self,
        paragraph: Dict,
        start_id: int,
        metadata: Dict
    ) -> List[Dict]:
        """
        拆分长段落

        Args:
            paragraph: 段落字典
            start_id: 起始ID
            metadata: 文档元数据

        Returns:
            分块列表
        """
        text = paragraph.get('text', '')
        chunks = []

        # 尝试按句子拆分
        sentences = self._split_sentences(text)

        current_chunk = []
        current_length = 0
        chunk_id = start_id

        for sentence in sentences:
            sentence_length = len(sentence)

            if current_length + sentence_length > self.chunk_size:
                if current_chunk:
                    chunk_text = ''.join(current_chunk)
                    chunk = self._create_single_chunk(
                        chunk_text,
                        paragraph,
                        chunk_id,
                        metadata
                    )
                    chunks.append(chunk)
                    chunk_id += 1

                    # 重叠
                    if self.chunk_overlap > 0:
                        current_chunk = [current_chunk[-1]] if current_chunk else []
                        current_length = len(current_chunk[0]) if current_chunk else 0
                    else:
                        current_chunk = []
                        current_length = 0

                current_chunk.append(sentence)
                current_length += sentence_length
            else:
                current_chunk.append(sentence)
                current_length += sentence_length

        # 最后一个块
        if current_chunk and current_length >= self.min_chunk_size:
            chunk_text = ''.join(current_chunk)
            chunk = self._create_single_chunk(
                chunk_text,
                paragraph,
                chunk_id,
                metadata
            )
            chunks.append(chunk)

        return chunks

    def _create_single_chunk(
        self,
        text: str,
        paragraph: Dict,
        chunk_id: int,
        metadata: Dict
    ) -> Dict:
        """创建单个分块"""
        content_hash = hashlib.md5(text.encode('utf-8')).hexdigest()

        return {
            'chunk_id': f"{metadata['document_id']}_chunk_{chunk_id:03d}",
            'document_id': metadata['document_id'],
            'text': text,
            'title_path': paragraph.get('title_path', ''),
            'page': paragraph.get('page', 0),
            'page_start': paragraph.get('page', 0),
            'page_end': paragraph.get('page', 0),
            'paragraph_no': chunk_id,
            'publish_date': metadata.get('publish_date'),
            'as_of_date': metadata.get('as_of_date'),
            'company_ids': metadata.get('company_ids'),
            'source_type': metadata.get('source_type'),
            'source_quality': self._calculate_source_quality(metadata),
            'char_count': len(text),
            'content_hash': content_hash,
            'embedding_version': None
        }

    def _split_sentences(self, text: str) -> List[str]:
        """
        将文本拆分为句子

        Args:
            text: 文本

        Returns:
            句子列表
        """
        # 中文句子分隔符
        sentence_pattern = r'([。！？；\n])'
        parts = re.split(sentence_pattern, text)

        sentences = []
        for i in range(0, len(parts) - 1, 2):
            if i + 1 < len(parts):
                sentence = parts[i] + parts[i + 1]
                if sentence.strip():
                    sentences.append(sentence)

        # 处理最后一部分
        if len(parts) % 2 == 1 and parts[-1].strip():
            sentences.append(parts[-1])

        return sentences

    def _calculate_source_quality(self, metadata: Dict) -> float:
        """
        计算来源质量分

        Args:
            metadata: 文档元数据

        Returns:
            质量分（0-1）
        """
        source_type = metadata.get('source_type', '')
        source_name = metadata.get('source_name', '')

        # 根据来源类型评分
        quality_scores = {
            '年报': 1.0,
            '季报': 0.95,
            '公告': 0.90,
            '政策文件': 1.0,
            '行业研究报告': 0.85
        }

        base_score = quality_scores.get(source_type, 0.7)

        # 根据来源机构调整
        if any(org in source_name for org in ['交易所', '证监会', '国务院', '发改委']):
            base_score = min(1.0, base_score + 0.1)

        return base_score

    def extract_evidence_sentences(self, chunk: Dict) -> List[Dict]:
        """
        从分块中提取证据句

        Args:
            chunk: 分块字典

        Returns:
            证据句列表
        """
        text = chunk.get('text', '')
        sentences = self._split_sentences(text)

        evidence_sentences = []
        for idx, sentence in enumerate(sentences, 1):
            if len(sentence.strip()) >= 20:  # 只保留足够长的句子
                evidence = {
                    'evidence_id': f"{chunk['chunk_id']}_sent_{idx:02d}",
                    'chunk_id': chunk['chunk_id'],
                    'document_id': chunk['document_id'],
                    'text': sentence.strip(),
                    'page': chunk['page'],
                    'sentence_no': idx,
                    'char_count': len(sentence.strip())
                }
                evidence_sentences.append(evidence)

        return evidence_sentences


if __name__ == "__main__":
    # 测试分块器
    chunker = DocumentChunker(chunk_size=200, chunk_overlap=50)

    test_paragraphs = [
        {
            'text': '公司是一家专注于锂电池研发的高新技术企业。',
            'page': 1,
            'title_path': '公司简介'
        },
        {
            'text': '主要产品包括动力电池、储能电池等。报告期内，公司实现营业收入持续增长。',
            'page': 1,
            'title_path': '公司简介'
        },
        {
            'text': '公司持续加大研发投入，推出多款新产品。技术水平保持行业领先地位。',
            'page': 2,
            'title_path': '研发情况'
        }
    ]

    test_metadata = {
        'document_id': 'TEST_DOC',
        'source_type': '年报',
        'source_name': '深圳证券交易所',
        'publish_date': '2024-03-20',
        'as_of_date': '2023-12-31',
        'company_ids': '["CATL"]'
    }

    chunks = chunker.chunk_document(test_paragraphs, test_metadata)

    print(f"生成 {len(chunks)} 个分块:\n")
    for chunk in chunks:
        print(f"分块ID: {chunk['chunk_id']}")
        print(f"页码: {chunk['page_start']}-{chunk['page_end']}")
        print(f"字符数: {chunk['char_count']}")
        print(f"内容: {chunk['text'][:100]}...")
        print()


# V2 path: canonical source/run contracts and stable original locators.
from industry_core.errors import GateError
from industry_core.date_policy import iso_instant
from industry_core.schemas import Chunk
from industry_core.run_context import canonical_bytes
from ingestion.real_parsers import DocumentParseError
from ingestion.versions import PARSER_VERSION, CHUNKER_VERSION

def build_research_chunks(paragraphs, source, context, *, target_size=1000):
    if target_size < 64:
        raise GateError('Chunk size would fragment research content excessively')
    pieces = []
    for paragraph in paragraphs:
        text = paragraph['text'].strip()
        if not text:
            continue
        for start in range(0, len(text), target_size):
            end = min(start + target_size, len(text))
            locator = dict(paragraph['locator'])
            locator.update(paragraph_id=paragraph['paragraph_id'], char_start=start, char_end=end)
            pieces.append({'text': text[start:end], 'locator': locator, 'paragraph': paragraph})
    batches, current, size = [], [], 0
    for piece in pieces:
        previous = current[-1]['paragraph'] if current else None
        this = piece['paragraph']
        boundary = previous is not None and (previous.get('is_table') != this.get('is_table') or previous.get('table_id') != this.get('table_id'))
        if current and (size + len(piece['text']) + 1 > target_size or boundary):
            batches.append(current)
            current, size = [], 0
        current.append(piece)
        size += len(piece['text']) + 1
    if current:
        batches.append(current)
    chunks = []
    for parts in batches:
        text = '\n'.join(p['text'] for p in parts)
        locators = [p['locator'] for p in parts]
        locator_type = locators[0]['type']
        locator = {'type': locator_type, 'parts': locators}
        content_hash = hashlib.sha256(text.encode('utf-8')).hexdigest()
        key = [source.document_id, source.document_version, source.sha256, locator, content_hash, CHUNKER_VERSION]
        chunk_id = 'chunk_' + hashlib.sha256(canonical_bytes(key)).hexdigest()[:32]
        pages = [l['physical_page'] for l in locators if l.get('physical_page') is not None]
        cells = parts[0]['paragraph'].get('cells', {})
        unit_context = cells.get('unit') or cells.get('单位')
        if not unit_context:
            match = re.search(r'单位[：:]\s*([^\n；;]{1,40})', text)
            unit_context = match.group(0) if match else None
        chunk = Chunk(
            chunk_id=chunk_id, document_id=source.document_id, document_version=source.document_version,
            run_id=context.run_id, text=text, content_hash=content_hash,
            section_path=tuple(dict.fromkeys(p['paragraph'].get('title_path', '') for p in parts if p['paragraph'].get('title_path'))),
            paragraph_ids=tuple(dict.fromkeys(p['paragraph']['paragraph_id'] for p in parts)),
            page_start=min(pages) if pages else None, page_end=max(pages) if pages else None,
            locator_type=locator_type, locator=locator, published_at=source.published_at,
            available_at=iso_instant(source.published_at, source.date_precision), company_ids=source.company_ids,
            entity_ids=(), source_quality=1.0 if source.provenance_kind == 'original' else 0.5,
            parser_version=PARSER_VERSION, chunker_version=CHUNKER_VERSION,
            is_table=bool(parts[0]['paragraph'].get('is_table')), table_id=parts[0]['paragraph'].get('table_id'),
            unit_context=unit_context,
            period_context='/'.join([source.content_period_start, source.content_period_end]) if source.content_period_start and source.content_period_end else None,
        )
        chunks.append(chunk)
    if not chunks:
        raise DocumentParseError('Document produced no usable research chunks')
    return chunks

