"""Source-bound parsing, stable research chunks and evidence sentences."""
from dataclasses import dataclass
import hashlib
import re

from industry_core.date_policy import iso_instant
from industry_core.errors import GateError, IndustryError
from industry_core.run_context import canonical_bytes, file_hash, read_json, within
from industry_core.schemas import Chunk, Contract, SourceDocument, freeze
from .real_parsers import read_pdf, read_html, read_csv, DocumentParseError
from .source_importer import SourceImporter

from .versions import PARSER_VERSION, SCOPED_HTML_PARSER_VERSION, CHUNKER_VERSION
from .chunker import build_research_chunks


@dataclass(frozen=True)
class ProcessedDocument(Contract):
    document_id: str
    document_version: str
    run_id: str
    paragraphs: tuple
    chunks: tuple
    evidence_sentences: tuple
    tables: tuple
    quality_report: dict

    def __post_init__(self):
        for name in ('paragraphs', 'chunks', 'evidence_sentences', 'tables', 'quality_report'):
            object.__setattr__(self, name, freeze(getattr(self, name)))




def iter_sentences(chunk_id, text):
    """Evidence sentences with stable IDs; shared by parsing and extraction."""
    # Decimal points inside financial values are not sentence delimiters.
    start = 0
    boundaries = [m.end() for m in re.finditer(r'[。！？!?；;]|\.\s+(?=[A-Z])', text)] + [len(text)]
    for end in dict.fromkeys(boundaries):
        segment = text[start:end]
        stripped = segment.strip()
        if stripped:
            identity = [chunk_id, start, end, stripped]
            yield 'sentence_' + hashlib.sha256(canonical_bytes(identity)).hexdigest()[:28], start, end, stripped
        start = end


def process_document(source, context, *, data_root, chunk_size=1000):
    if context.parser_version not in {PARSER_VERSION, SCOPED_HTML_PARSER_VERSION} or context.chunker_version != CHUNKER_VERSION:
        raise GateError('Parser/chunker version differs from the frozen RunContext')
    if source.media_type in {'text/html', 'application/xhtml+xml'} and source.original_locator and source.original_locator.get('content_selector') is not None:
        if context.parser_version != SCOPED_HTML_PARSER_VERSION:
            raise GateError('Scoped HTML sources require the explicitly versioned article parser')
    path = SourceImporter(data_root).validate_for_run(source, context)
    metadata = source.to_dict()
    if source.media_type == 'application/pdf':
        parsed = read_pdf(path, metadata)
    elif source.media_type in {'text/html', 'application/xhtml+xml'}:
        parsed = read_html(path, metadata)
    elif source.media_type in {'text/csv', 'text/tab-separated-values'}:
        parsed = read_csv(path, metadata)
    else:
        raise DocumentParseError('Unsupported registered media type')
    if parsed['source_hash'] != source.sha256:
        raise GateError('Original bytes changed while parsing')
    paragraphs = []
    for row in parsed['paragraphs']:
        paragraphs.append({**row, 'run_id': context.run_id, 'parser_version': context.parser_version})
    chunks = build_research_chunks(paragraphs, source, context, target_size=chunk_size)
    sentences = []
    for chunk in chunks:
        for sentence_id, start, end, stripped in iter_sentences(chunk.chunk_id, chunk.text):
            sentences.append({'sentence_id': sentence_id, 'chunk_id': chunk.chunk_id, 'run_id': context.run_id, 'document_id': source.document_id, 'document_version': source.document_version, 'text': stripped, 'locator': {'type': chunk.locator_type, 'chunk_locator': chunk.to_dict()['locator'], 'chunk_char_start': start, 'chunk_char_end': end}, 'verification_status': 'not_checked'})
    quality = {**parsed['quality'], 'source_hash': source.sha256, 'paragraph_count': len(paragraphs), 'chunk_count': len(chunks), 'sentence_count': len(sentences), 'cleaning': 'Trim outer whitespace; original paragraph text retained; no inferred values or replacement content'}
    tables = [{**table, 'document_id': source.document_id, 'document_version': source.document_version, 'run_id': context.run_id, 'source_hash': source.sha256, 'content_period_start': source.content_period_start, 'content_period_end': source.content_period_end} for table in parsed['tables']]
    return ProcessedDocument(source.document_id, source.document_version, context.run_id, tuple(paragraphs), tuple(chunks), tuple(sentences), tuple(tables), quality)


def resolve_chunk_source(chunk, source, context, *, data_root):
    """Re-read canonical bytes and locators; never trust a supplied chunk text."""
    path = SourceImporter(data_root).validate_for_run(source, context)
    if chunk.run_id != context.run_id or (chunk.document_id, chunk.document_version) != (source.document_id, source.document_version):
        raise GateError('Chunk identity does not match the current source/run')
    reader = {'application/pdf': read_pdf, 'text/html': read_html, 'application/xhtml+xml': read_html, 'text/csv': read_csv, 'text/tab-separated-values': read_csv}.get(source.media_type)
    if reader is None:
        raise DocumentParseError('Unsupported locator source format')
    parsed = reader(path, source.to_dict())
    paragraphs = {row['paragraph_id']: row for row in parsed['paragraphs']}
    restored = []
    for part in chunk.locator['parts']:
        paragraph = paragraphs.get(part['paragraph_id'])
        if paragraph is None:
            raise GateError('Chunk references a nonexistent original paragraph')
        original_locator = {k: v for k, v in part.items() if k not in {'paragraph_id', 'char_start', 'char_end'}}
        if canonical_bytes(original_locator) != canonical_bytes(paragraph['locator']):
            raise GateError('Chunk source locator was changed')
        start, end = part['char_start'], part['char_end']
        if not isinstance(start, int) or not isinstance(end, int) or not 0 <= start < end <= len(paragraph['text']):
            raise GateError('Chunk character range is invalid')
        restored.append(paragraph['text'][start:end])
    text = '\n'.join(restored)
    if text != chunk.text or hashlib.sha256(text.encode('utf-8')).hexdigest() != chunk.content_hash:
        raise GateError('Chunk content does not match the canonical original')
    return text


def ingest_stage(context, config, store):
    root = config['data_root']
    if file_hash(within(root, config['manifest'])) != context.document_manifest_hash or file_hash(within(root, config['metrics'])) != context.financial_data_hash:
        raise GateError('Inputs changed after RunContext creation')
    sources = [SourceDocument.from_dict(row) for row in read_json(within(root, config['manifest']))['documents']]
    importer = SourceImporter(root)
    for source in sources:
        importer.validate_for_run(source, context)
    from industry_finance.metric_loader import load_canonical_metric_facts
    from industry_core.input_bundle import frozen_build_file
    reviews = frozen_build_file(store, context, 'financial_reviews')
    if reviews is not None and (reviews.get('schema_version') != '2.0.0' or not isinstance(reviews.get('records'), list)):
        raise GateError('Invalid financial review input contract')
    records = reviews['records'] if reviews is not None else []
    options = {}
    if records:
        from industry_finance.metric_catalog import MetricCatalog
        catalog_data = frozen_build_file(store, context, 'metric_catalog')
        if catalog_data is None:
            raise GateError('Financial reviews require a frozen metric catalog')
        options = {'review_records': records, 'catalog': MetricCatalog(catalog_data),
                   'catalog_hash': file_hash(within(root, config['metric_catalog'])), 'data_root': root}
    metrics, quality = load_canonical_metric_facts(within(root, config['metrics']), sources, context, **options)
    store.write_artifact(context.run_id, 'processed/sources.json', [s.to_dict() for s in sources], artifact_type='sources')
    store.write_artifact(context.run_id, 'processed/metrics.json', [m.to_dict() for m in metrics], artifact_type='metrics')
    store.write_artifact(context.run_id, 'processed/metric_source_quality.json', quality, artifact_type='metric_source_quality')
    if context.supplemental_inputs_hash is not None:
        store.write_artifact(context.run_id, 'processed/financial_reviews.json', reviews or {'schema_version': '2.0.0', 'records': []}, artifact_type='financial_reviews')
    return {'status': 'succeeded'}


def parse_stage(context, config, store):
    sources_path = store._staging(context.run_id) / 'processed/sources.json'
    sources = [SourceDocument.from_dict(row) for row in read_json(sources_path)['payload']]
    combined = {'paragraphs': [], 'chunks': [], 'evidence_sentences': [], 'tables': []}
    quality, failed = [], []
    for source in sources:
        try:
            processed = process_document(source, context, data_root=config['data_root'])
            payload = processed.to_dict()
            for name in combined:
                combined[name].extend(payload[name])
            quality.append({'document_id': source.document_id, **payload['quality_report']})
        except IndustryError as exc:
            failed.append({'document_id': source.document_id, 'status': 'failed', 'error_code': exc.code})
    for name, rows in combined.items():
        store.write_artifact(context.run_id, f'processed/{name}.json', rows, artifact_type=name)
    store.write_artifact(context.run_id, 'processed/document_quality.json', {'documents': quality, 'failed': failed}, artifact_type='document_quality')
    if failed:
        raise GateError('One or more required originals failed parsing; quality report retained')
    return {'status': 'succeeded'}
