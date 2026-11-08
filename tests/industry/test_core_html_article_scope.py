"""Synthetic archived HTML with a later navigation item outside the original article."""
from dataclasses import replace
import pytest
from industry_core.errors import IndustryError
from ingestion.real_parsers import read_html
from ingestion.document_processor import process_document, resolve_chunk_source
from ingestion.versions import SCOPED_HTML_PARSER_VERSION
from tests.industry.test_r2_parsing import synthetic_source, synthetic_context


def fixture(tmp_path):
    path = tmp_path / 'synthetic_fixture.html'
    path.write_text('<html><body><nav><p>2026 future navigation synthetic_fixture</p></nav>'
                    '<main id="article"><h1>synthetic_fixture 2024 policy</h1><p>Original policy body available in 2024.</p></main>'
                    '<footer><p>2026 future related links synthetic_fixture</p></footer></body></html>', encoding='utf-8')
    source = replace(synthetic_source(path, tmp_path, 'text/html'), original_locator={'type': 'html', 'content_selector': '#article'})
    return path, source


def test_scope_keeps_original_locator_and_excludes_later_navigation(tmp_path):
    path, source = fixture(tmp_path)
    context = replace(synthetic_context(), parser_version=SCOPED_HTML_PARSER_VERSION)
    parsed = process_document(source, context, data_root=tmp_path)
    assert parsed.chunks and all('2026' not in c.text for c in parsed.chunks)
    assert all(p['parser_version'] == SCOPED_HTML_PARSER_VERSION for p in parsed.paragraphs)
    assert 'Original policy' in resolve_chunk_source(parsed.chunks[0], source, context, data_root=tmp_path)


def test_scoped_source_cannot_silently_use_legacy_parser_identity(tmp_path):
    _, source = fixture(tmp_path)
    with pytest.raises(IndustryError): process_document(source, synthetic_context(), data_root=tmp_path)


@pytest.mark.parametrize('selector', ['#absent', 'p', '', '[invalid'])
def test_missing_ambiguous_or_invalid_scope_fails_without_body_fallback(tmp_path, selector):
    path, source = fixture(tmp_path)
    metadata = source.to_dict()
    metadata['original_locator'] = {'type': 'html', 'content_selector': selector}
    with pytest.raises(IndustryError): read_html(path, metadata)


def test_scoped_span_article_keeps_body_after_heading_without_duplicates(tmp_path):
    path, source = fixture(tmp_path)
    path.write_text('<main id="article"><h1>synthetic_fixture title</h1>'
                    '<span>first policy rule</span><br><span>second <span>nested rule</span></span>'
                    '<div>third rule</div></main>', encoding='utf-8')
    result = read_html(path, source.to_dict())
    assert [p['text'] for p in result['paragraphs']] == [
        'synthetic_fixture title', 'first policy rule', 'second nested rule', 'third rule']


def test_article_inside_layout_table_is_not_discarded(tmp_path):
    path, source = fixture(tmp_path)
    path.write_text('<table><tr><td><main id="article"><p>synthetic_fixture policy body</p></main>'
                    '</td></tr></table>', encoding='utf-8')
    result = read_html(path, source.to_dict())
    assert [p['text'] for p in result['paragraphs']] == ['synthetic_fixture policy body']
