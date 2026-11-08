"""Offline parsing of actual bytes, with format-specific source locators."""
from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path
import re

from industry_core.errors import IndustryError, InputError


class DocumentParseError(IndustryError):
    code = 'document_parse_failed'


class MissingSourceError(DocumentParseError):
    code = 'original_file_missing'


class NeedsOCRError(DocumentParseError):
    code = 'ocr_required'


def _bytes(path):
    path = Path(path)
    if not path.is_file():
        raise MissingSourceError('Original local file does not exist')
    try:
        content = path.read_bytes()
    except OSError as exc:
        raise DocumentParseError('Original local file is unreadable') from exc
    if not content:
        raise DocumentParseError('Original local file is empty')
    return content


def _paragraph(text, locator, metadata, index, source_hash, **extra):
    text = text.strip()
    if not text or '\ufffd' in text and text.count('\ufffd') / len(text) > 0.05:
        raise DocumentParseError('Empty or badly decoded paragraph')
    document_id = metadata.get('document_id')
    if not document_id:
        raise InputError('Parser requires the registered document_id')
    identity = json.dumps([document_id, metadata.get('document_version'), source_hash, locator, text], sort_keys=True, ensure_ascii=False)
    return {
        'document_id': document_id, 'document_version': metadata.get('document_version'),
        'paragraph_id': 'para_' + hashlib.sha256(identity.encode('utf-8')).hexdigest()[:24],
        'paragraph_no': index, 'text': text, 'raw_text': text,
        'page': locator.get('physical_page'), 'locator': locator,
        'source_format': locator['type'], 'title_path': extra.pop('title_path', ''), **extra,
    }


def read_pdf(path, metadata, *, tables=True):
    import pymupdf
    content = _bytes(path)
    digest = hashlib.sha256(content).hexdigest()
    if not content.lstrip().startswith(b'%PDF-'):
        raise DocumentParseError('File has no PDF header')
    try:
        document = pymupdf.open(stream=content, filetype='pdf')
    except Exception as exc:
        raise DocumentParseError('PDF is damaged or unsupported') from exc
    paragraphs, found_tables, warnings = [], [], []
    try:
        if document.needs_pass:
            raise DocumentParseError('Encrypted PDF needs an explicit password')
        for index, page in enumerate(document):
            page_number = index + 1
            paragraph_count_before = len(paragraphs)
            page_tables = []
            if tables:
                try:
                    for table_index, table in enumerate(page.find_tables().tables):
                        rows = table.extract()
                        bbox = [float(v) for v in table.bbox]
                        table_id = f'pdf_table_{page_number}_{table_index}'
                        item = {'table_id': table_id, 'rows': rows, 'locator': {'type': 'pdf', 'physical_page': page_number, 'bbox': bbox, 'table_index': table_index}}
                        found_tables.append(item)
                        page_tables.append(item)
                except (ValueError, RuntimeError):
                    warnings.append({'physical_page': page_number, 'issue': 'table_extraction_failed'})
            for block in page.get_text('blocks', sort=True):
                if len(block) < 7 or block[6] != 0 or not block[4].strip():
                    continue
                locator = {'type': 'pdf', 'physical_page': page_number, 'bbox': [float(v) for v in block[:4]], 'block_id': int(block[5])}
                overlapping = next((t for t in page_tables if pymupdf.Rect(block[:4]).intersects(pymupdf.Rect(t['locator']['bbox']))), None)
                paragraphs.append(_paragraph(block[4], locator, metadata, len(paragraphs) + 1, digest, is_table=overlapping is not None, table_id=overlapping['table_id'] if overlapping else None))
            if len(paragraphs) == paragraph_count_before:
                warnings.append({'physical_page': page_number, 'issue': 'no_extractable_text'})
        if not paragraphs:
            raise NeedsOCRError('PDF has no extractable text; OCR is required, no replacement text was generated')
        return {'paragraphs': paragraphs, 'tables': found_tables, 'quality': {'status': 'parsed', 'physical_pages': len(document), 'warnings': warnings}, 'source_hash': digest}
    except DocumentParseError:
        raise
    except Exception as exc:
        raise DocumentParseError('PDF text extraction failed') from exc
    finally:
        document.close()


def _selector(node):
    parts = []
    while node is not None and getattr(node, 'name', None) not in (None, '[document]'):
        siblings = [p for p in node.previous_siblings if getattr(p, 'name', None) == node.name]
        parts.append(f'{node.name}:nth-of-type({len(siblings) + 1})')
        node = node.parent
    return ' > '.join(reversed(parts))


def read_html(path, metadata):
    from bs4 import BeautifulSoup
    content = _bytes(path)
    if content.lstrip().startswith(b'%PDF-'):
        raise DocumentParseError('PDF bytes cannot be parsed as archived HTML')
    digest = hashlib.sha256(content).hexdigest()
    soup = BeautifulSoup(content, 'lxml')
    for tag in soup(['script', 'style', 'noscript', 'template']):
        tag.decompose()
    root = soup.body or soup
    selector = (metadata.get('original_locator') or {}).get('content_selector')
    if selector is not None:
        if not isinstance(selector, str) or not selector.strip():
            raise DocumentParseError('HTML article scope requires a nonempty selector')
        try:
            matches = soup.select(selector)
        except Exception as exc:
            raise DocumentParseError('Invalid HTML article selector') from exc
        if len(matches) != 1:
            raise DocumentParseError('HTML article selector must identify exactly one archived element')
        root = matches[0]
    selected = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'li', 'blockquote', 'pre', 'table'}
    nodes = root.find_all(selected)
    if selector is not None:
        nodes = [n for n in root.find_all(selected | {'div', 'span'})
                 if n.name in selected or n.find(selected) is None]
    node_ids = {id(n) for n in nodes}
    if not nodes and root.get_text(strip=True):
        nodes = [root]
    paragraphs, tables, heading = [], [], ''
    for node in nodes:
        parents = []
        for parent in node.parents:
            if parent is root:
                break
            parents.append(parent)
        if any(id(parent) in node_ids for parent in parents):
            continue
        text = node.get_text(' ', strip=True)
        if not text:
            continue
        locator = {'type': 'html', 'css_selector': _selector(node), 'element_id': node.get('id')}
        if node.name in {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}:
            heading = text
        is_table = node.name == 'table'
        table_id = f'html_table_{len(tables) + 1}' if is_table else None
        if is_table:
            tables.append({'table_id': table_id, 'rows': [[cell.get_text(' ', strip=True) for cell in row.find_all(['td', 'th'])] for row in node.find_all('tr')], 'locator': locator})
        paragraphs.append(_paragraph(text, locator, metadata, len(paragraphs) + 1, digest, title_path=heading, is_table=is_table, table_id=table_id))
    if not paragraphs:
        raise DocumentParseError('HTML contains no usable archived body text')
    return {'paragraphs': paragraphs, 'tables': tables, 'quality': {'status': 'parsed', 'encoding': soup.original_encoding, 'warnings': []}, 'source_hash': digest}


def read_csv(path, metadata):
    content = _bytes(path)
    digest = hashlib.sha256(content).hexdigest()
    try:
        text = content.decode(metadata.get('encoding', 'utf-8-sig'))
        reader = csv.DictReader(io.StringIO(text, newline=''), delimiter='\t' if Path(path).suffix.lower() == '.tsv' else ',', strict=True)
        columns = reader.fieldnames
        if not columns or any(not name for name in columns) or len(set(columns)) != len(columns):
            raise DocumentParseError('CSV requires nonempty, unique column names')
        previous_line = reader.line_num
        paragraphs = []
        for cells in reader:
            if None in cells or any(value is None for value in cells.values()):
                raise DocumentParseError('CSV row/column count mismatch')
            locator = {'type': 'csv', 'row_start': previous_line + 1, 'row_end': reader.line_num, 'columns': list(columns)}
            previous_line = reader.line_num
            body = '; '.join(f'{key}={value}' for key, value in cells.items())
            paragraphs.append(_paragraph(body, locator, metadata, len(paragraphs) + 1, digest, cells=dict(cells), is_table=True, table_id='csv_table_1'))
    except (UnicodeError, csv.Error) as exc:
        raise DocumentParseError('CSV encoding or structure is invalid') from exc
    if not paragraphs:
        raise DocumentParseError('CSV contains no data rows')
    return {'paragraphs': paragraphs, 'tables': [{'table_id': 'csv_table_1', 'columns': columns, 'rows': [p['cells'] for p in paragraphs]}], 'quality': {'status': 'parsed', 'warnings': []}, 'source_hash': digest}
