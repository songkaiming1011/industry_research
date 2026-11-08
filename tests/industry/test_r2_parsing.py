"""Self-authored synthetic fixtures; never counted as real source material."""
from pathlib import Path

import pytest

from ingestion.pdf_parser import PDFParser
from ingestion.html_parser import HTMLParser, CSVParser
from industry_core.errors import IndustryError

META = {'document_id': 'synthetic_r2', 'document_version': 'v1', 'provenance_kind': 'synthetic_fixture', 'title': 'Synthetic parser fixture'}


def test_missing_pdf_must_fail(tmp_path):
    with pytest.raises((IndustryError, FileNotFoundError)):
        PDFParser().parse(str(tmp_path/'missing.pdf'), META)


def test_actual_pdf_text_and_physical_pages(tmp_path):
    import pymupdf
    path = tmp_path/'synthetic_fixture.pdf'
    document = pymupdf.open()
    document.new_page().insert_text((40, 50), 'UNIQUE_SYNTHETIC_PAGE_ONE_110')
    document.new_page().insert_text((40, 50), 'UNIQUE_SYNTHETIC_PAGE_TWO_200')
    document.save(path)
    document.close()
    rows = PDFParser().parse(str(path), META)
    assert any('UNIQUE_SYNTHETIC_PAGE_ONE_110' in row['text'] and row['page'] == 1 for row in rows)
    assert any('UNIQUE_SYNTHETIC_PAGE_TWO_200' in row['text'] and row['page'] == 2 for row in rows)
    assert all(row['locator']['bbox'] for row in rows)


def test_corrupt_pdf_must_fail(tmp_path):
    path = tmp_path/'corrupt.pdf'
    path.write_bytes(b'Synthetic fixture, not a PDF')
    with pytest.raises(IndustryError):
        PDFParser().parse(str(path), META)


def test_scanned_or_empty_pdf_is_not_filled_with_mock_content(tmp_path):
    import pymupdf
    path = tmp_path/'scanned_fixture.pdf'
    document = pymupdf.open()
    document.new_page()
    document.save(path)
    document.close()
    with pytest.raises(IndustryError):
        PDFParser().parse(str(path), META)


def test_actual_html_text_and_dom_locator_without_pdf_pages(tmp_path):
    path = tmp_path/'synthetic_fixture.html'
    path.write_text('<html><body><script>UNSAFE_SCRIPT_MARKER</script><h1>Fixture</h1><p id="p1">UNIQUE_SYNTHETIC_HTML_110</p></body></html>', encoding='utf-8')
    rows = HTMLParser().parse(str(path), META)
    row = next(row for row in rows if 'UNIQUE_SYNTHETIC_HTML_110' in row['text'])
    assert row['page'] is None
    assert row['locator']['css_selector']
    assert all('UNSAFE_SCRIPT_MARKER' not in row['text'] for row in rows)


def test_actual_csv_cells_columns_and_physical_lines(tmp_path):
    path = tmp_path/'synthetic_fixture.csv'
    path.write_text('company,value,unit,period\nSYNTHETIC_A,110,CNY,2023\nSYNTHETIC_B,200,CNY,2023\n', encoding='utf-8')
    rows = CSVParser().parse(str(path), META)
    assert len(rows) == 2
    assert rows[0]['cells']['value'] == '110'
    assert rows[0]['locator']['row_start'] == 2
    assert rows[0]['locator']['columns'] == ['company', 'value', 'unit', 'period']
    assert rows[0]['page'] is None


@pytest.mark.parametrize('parser,suffix', [(HTMLParser, 'html'), (CSVParser, 'csv')])
def test_missing_other_formats_must_fail(tmp_path, parser, suffix):
    with pytest.raises((IndustryError, FileNotFoundError)):
        parser().parse(str(tmp_path/f'missing.{suffix}'), META)


def synthetic_context():
    import hashlib
    from industry_core.schemas import RunContext
    from ingestion.document_processor import PARSER_VERSION, CHUNKER_VERSION
    digest = hashlib.sha256(b'synthetic_fixture').hexdigest()
    return RunContext(
        run_id='synthetic_r2', schema_version='2.0.0', industry_id='synthetic_fixture', company_ids=('CATL',),
        research_cutoff='2024-06-30', timezone='Asia/Shanghai', report_periods=('2023',),
        comparison_scope='consolidated_group', build_mode='offline', document_manifest_hash=digest,
        financial_data_hash=digest, dictionary_hash=digest, reviewed_relations_hash=digest,
        code_version='sha256:'+digest, parser_version=PARSER_VERSION, chunker_version=CHUNKER_VERSION,
        embedding_model_id='lexical_fallback', embedding_revision='synthetic_fixture', embedding_files_hash=digest,
        retrieval_config={'bm25': 1}, prompt_version='synthetic_fixture', report_template_version='synthetic_fixture',
        configured_model=None, created_at='2024-07-01T12:00:00+08:00', run_status='created',
        acceptance_profile='verification', acceptance_config_hash=digest,
    )


def synthetic_source(path, root, media_type):
    from industry_core.schemas import SourceDocument
    from industry_core.run_context import file_hash
    return SourceDocument(
        document_id='synthetic_r2_doc', document_version='v1', parent_document_id=None,
        source_document_key='synthetic_r2_doc', title='Synthetic fixture', source_type='fixture',
        source_name='synthetic_fixture', source_url='https://example.invalid/synthetic_fixture', original_url='',
        published_at='2024-04-01', date_precision='day', collected_at='2024-07-01T12:00:00+08:00',
        company_ids=('CATL',), industry_id='synthetic_fixture', local_path=path.relative_to(root).as_posix(),
        media_type=media_type, sha256=file_hash(path), source_status='validated', authenticity_status='verified',
        license_note='Self-authored synthetic_fixture, not research data', content_period_start='2023-01-01',
        content_period_end='2023-12-31', provenance_kind='synthetic_fixture',
    )


def test_stable_chunks_and_original_html_locator_lookup(tmp_path):
    from dataclasses import replace
    from ingestion.document_processor import process_document, resolve_chunk_source
    path = tmp_path/'fixture.html'
    path.write_text('<html><body><h1>Fixture</h1><p id="source">Synthetic fixture amount 110.25 CNY. Another statement.</p></body></html>')
    source, context = synthetic_source(path, tmp_path, 'text/html'), synthetic_context()
    first = process_document(source, context, data_root=tmp_path)
    second = process_document(source, replace(context, run_id='another_r2_fixture'), data_root=tmp_path)
    assert [chunk.chunk_id for chunk in first.chunks] == [chunk.chunk_id for chunk in second.chunks]
    assert all(chunk.page_start is None for chunk in first.chunks)
    assert '110.25' in ''.join(chunk.text for chunk in first.chunks)
    for chunk in first.chunks:
        assert resolve_chunk_source(chunk, source, context, data_root=tmp_path) == chunk.text
    assert all(sentence['document_id'] == source.document_id for sentence in first.evidence_sentences)


def test_csv_source_locator_and_unit_context(tmp_path):
    from ingestion.document_processor import process_document, resolve_chunk_source
    path = tmp_path/'fixture.csv'
    path.write_text('company,value,unit,period\nCATL,110.25,CNY,2023\n')
    source, context = synthetic_source(path, tmp_path, 'text/csv'), synthetic_context()
    result = process_document(source, context, data_root=tmp_path)
    assert result.chunks[0].unit_context == 'CNY'
    assert result.chunks[0].page_start is None
    assert result.tables[0]['document_id'] == source.document_id
    assert resolve_chunk_source(result.chunks[0], source, context, data_root=tmp_path) == result.chunks[0].text


def test_cross_page_pdf_source_lookup(tmp_path):
    import pymupdf
    from ingestion.document_processor import process_document, resolve_chunk_source
    path = tmp_path/'fixture.pdf'
    document = pymupdf.open()
    document.new_page().insert_text((40, 60), 'SYNTHETIC_PAGE_ONE_110')
    document.new_page().insert_text((40, 60), 'SYNTHETIC_PAGE_TWO_200')
    document.save(path)
    document.close()
    source, context = synthetic_source(path, tmp_path, 'application/pdf'), synthetic_context()
    result = process_document(source, context, data_root=tmp_path)
    assert result.chunks[0].page_start == 1 and result.chunks[0].page_end == 2
    assert resolve_chunk_source(result.chunks[0], source, context, data_root=tmp_path) == result.chunks[0].text


def test_source_changes_invalidate_downstream_and_version(tmp_path):
    from dataclasses import replace
    from ingestion.document_processor import process_document
    from ingestion.source_importer import SourceImporter
    path = tmp_path/'fixture.html'
    path.write_text('<p>SYNTHETIC_ORIGINAL_110</p>')
    source, context = synthetic_source(path, tmp_path, 'text/html'), synthetic_context()
    importer = SourceImporter(tmp_path/'archive')
    archived = importer.import_file(path, source.to_dict())
    path.write_text('<p>SYNTHETIC_CHANGED_999999</p>')
    with pytest.raises(IndustryError):
        process_document(source, context, data_root=tmp_path)
    changed = synthetic_source(path, tmp_path, 'text/html')
    with pytest.raises(IndustryError):
        importer.import_file(path, changed.to_dict())
    new_version = importer.import_file(path, replace(changed, document_version='v2').to_dict())
    assert new_version.sha256 != archived.sha256


def test_forged_locator_and_parser_version_are_rejected(tmp_path):
    from dataclasses import replace
    from ingestion.document_processor import process_document, resolve_chunk_source
    path = tmp_path/'fixture.html'
    path.write_text('<p>SYNTHETIC_ORIGINAL_110</p>')
    source, context = synthetic_source(path, tmp_path, 'text/html'), synthetic_context()
    result = process_document(source, context, data_root=tmp_path)
    chunk = result.chunks[0]
    locator = chunk.to_dict()['locator']
    locator['parts'][0]['css_selector'] = 'fake-locator'
    with pytest.raises(IndustryError):
        resolve_chunk_source(replace(chunk, locator=locator), source, context, data_root=tmp_path)
    with pytest.raises(IndustryError):
        process_document(source, replace(context, parser_version='wrong-version'), data_root=tmp_path)


def test_real_table_cells_extracted_from_synthetic_pdf(tmp_path):
    import pymupdf
    path = tmp_path/'fixture_table.pdf'
    document = pymupdf.open()
    page = document.new_page()
    for x in (40, 130, 220, 310): page.draw_line((x, 40), (x, 110))
    for y in (40, 75, 110): page.draw_line((40, y), (310, y))
    for x, label in [(50, 'Company'), (140, 'Value'), (230, 'Unit')]: page.insert_text((x, 60), label)
    for x, label in [(50, 'SYNTHETIC'), (140, '110'), (230, 'CNY')]: page.insert_text((x, 95), label)
    document.save(path)
    document.close()
    tables = PDFParser().extract_tables(str(path))
    assert any('110' in row and 'CNY' in row for table in tables for row in table['rows'])


def test_invalid_csv_structure_is_rejected(tmp_path):
    path = tmp_path/'fixture.csv'
    path.write_text('value,value\n110,200\n')
    with pytest.raises(IndustryError):
        CSVParser().parse(str(path), META)


def test_import_does_not_promote_unreviewed_source(tmp_path):
    from ingestion.source_importer import SourceImporter
    path = tmp_path/'fixture.html'
    path.write_text('<p>SYNTHETIC_110</p>')
    payload = synthetic_source(path, tmp_path, 'text/html').to_dict()
    payload.pop('source_status')
    payload.pop('authenticity_status')
    importer = SourceImporter(tmp_path/'archive')
    source = importer.import_file(path, payload)
    assert source.source_status == 'registered'
    assert source.authenticity_status == 'pending'
    with pytest.raises(IndustryError):
        importer.validate_for_run(source, synthetic_context())


def test_financial_verified_label_is_not_inherited(tmp_path):
    import json
    from industry_finance.metric_loader import load_canonical_metric_facts
    path = tmp_path/'fixture.csv'
    path.write_text('company,value,unit,period\nCATL,110.25,CNY,2023\n')
    source, context = synthetic_source(path, tmp_path, 'text/csv'), synthetic_context()
    metric = {
        'metric_id': 'synthetic_metric', 'company_id': 'CATL', 'metric_code': 'revenue', 'metric_name': 'Synthetic revenue',
        'value_raw': '110.25', 'unit_raw': 'CNY', 'currency_raw': 'CNY', 'value_normalized': '110.25',
        'unit_normalized': 'CNY', 'currency_normalized': 'CNY', 'period_start': '2023-01-01', 'period_end': '2023-12-31',
        'period_type': 'annual', 'value_type': 'period_flow', 'statement_scope': 'consolidated_group', 'business_segment': 'group',
        'accounting_basis': 'synthetic_fixture', 'published_at': '2024-04-01', 'available_at': '2024-04-01',
        'source_document_id': source.document_id, 'source_document_version': source.document_version,
        'source_locator': {'type': 'csv', 'row_start': 2, 'column': 'value'}, 'quality_status': 'verified', 'comparison_status': 'not_checked',
    }
    target = tmp_path/'metrics.json'
    target.write_text(json.dumps({'schema_version': '2.0.0', 'metrics': [metric]}))
    facts, report = load_canonical_metric_facts(target, [source], context)
    assert facts[0].quality_status == 'unverified'
    assert report['verified_count'] == 0
    metric['source_document_id'] = 'nonexistent'
    target.write_text(json.dumps({'schema_version': '2.0.0', 'metrics': [metric]}))
    with pytest.raises(IndustryError):
        load_canonical_metric_facts(target, [source], context)


def test_partial_pipeline_has_actual_source_chunks_and_no_completed_claim(tmp_path):
    import json
    from dataclasses import replace
    from industry_core.run_context import load_research_config
    from industry_core.pipeline import build
    from industry_core.snapshot_store import SnapshotStore
    path = tmp_path/'fixture.html'
    path.write_text('<p>SYNTHETIC_PIPELINE_BODY_110</p>')
    source = synthetic_source(path, tmp_path, 'text/html')
    config_path = Path(__file__).resolve().parents[2]/'config/industry/battery_research.json'
    config = json.loads(config_path.read_text())
    config.update(industry_id='synthetic_fixture', company_ids=['CATL'], research_cutoff='2024-06-30', data_root=str(tmp_path), acceptance_profile='verification')
    for name in ('metrics', 'metric_catalog', 'reviewed_relations', 'dictionary'):
        destination = tmp_path/config[name]
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps({'schema_version': '2.0.0', 'records': []}))
    destination = tmp_path/config['manifest']
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps({'schema_version': '2.0.0', 'documents': [source.to_dict()]}))
    saved = tmp_path/'research.json'
    saved.write_text(json.dumps(config))
    config = load_research_config(saved)
    result = build(config, run_id='r2_partial_fixture', stage='parse')
    assert result['status'] == 'stage_succeeded' and result['published_snapshot'] is False
    stage = tmp_path/'runs/.staging/r2_partial_fixture'
    chunks = json.loads((stage/'processed/chunks.json').read_text())['payload']
    assert any('SYNTHETIC_PIPELINE_BODY_110' in chunk['text'] for chunk in chunks)
    sources = json.loads((stage/'processed/sources.json').read_text())['payload']
    assert {chunk['document_id'] for chunk in chunks}.issubset({row['document_id'] for row in sources})
    assert not (tmp_path/'runs/r2_partial_fixture').exists()
    with pytest.raises(IndustryError):
        SnapshotStore(tmp_path).load_run('r2_partial_fixture')


def test_source_identity_dedup_keeps_independent_provenance_records():
    from types import SimpleNamespace
    from ingestion.source_importer import independent_source_count
    # Fictional identity graph, used only to verify grouping semantics.
    rows = [
        SimpleNamespace(provenance_kind='original', source_document_key='fixture_A', original_url='https://example.invalid/1', source_url=''),
        SimpleNamespace(provenance_kind='original', source_document_key='fixture_B', original_url='https://example.invalid/1', source_url=''),
        SimpleNamespace(provenance_kind='original', source_document_key='fixture_A', original_url='https://example.invalid/2', source_url=''),
    ]
    assert independent_source_count(rows, 'verification') == 1
    assert len(rows) == 3


def test_excerpt_requires_actual_original_locator(tmp_path):
    from dataclasses import replace
    path = tmp_path/'fixture.html'
    path.write_text('<p>Self-authored synthetic fixture</p>')
    source = synthetic_source(path, tmp_path, 'text/html')
    with pytest.raises(IndustryError):
        replace(source, provenance_kind='authorized_excerpt', original_locator=None)


def test_format_routing_cannot_invent_html_locators_for_pdf(tmp_path):
    from dataclasses import replace
    from ingestion.document_processor import process_document
    path = tmp_path/'fixture.html'
    path.write_text('<p>Self-authored synthetic fixture</p>')
    source = synthetic_source(path, tmp_path, 'text/html')
    with pytest.raises(IndustryError):
        process_document(replace(source, media_type='application/pdf'), synthetic_context(), data_root=tmp_path)


def test_mixed_pdf_reports_unparsed_physical_pages(tmp_path):
    import pymupdf
    from ingestion.real_parsers import read_pdf
    path = tmp_path/'mixed_fixture.pdf'
    document = pymupdf.open()
    document.new_page()
    document.new_page().insert_text((40, 60), 'SYNTHETIC_TEXT_PAGE_TWO')
    document.save(path)
    document.close()
    result = read_pdf(path, META)
    assert {'physical_page': 1, 'issue': 'no_extractable_text'} in result['quality']['warnings']
    assert all(row['page'] == 2 for row in result['paragraphs'])
