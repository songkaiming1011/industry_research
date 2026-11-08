"""Financial review proof fixtures; no real company figures or reviews are created."""
from dataclasses import replace
import json

import pytest

from industry_core.errors import IndustryError
from industry_core.run_context import file_hash
from industry_finance.metric_catalog import MetricCatalog
from test_r2_parsing import synthetic_source, synthetic_context
from test_r5_finance import fact, ROOT

CATALOG_PATH = ROOT / 'data/industry/financials/metric_catalog_v1.json'


@pytest.fixture
def financial(tmp_path):
    path = tmp_path / 'synthetic_fixture.csv'
    path.write_text('company_id,metric_code,value,unit,currency,period,scope\nCATL,revenue,110,元,CNY,2023,consolidated_group\n', encoding='utf-8')
    source = synthetic_source(path, tmp_path, 'text/csv')
    value = replace(fact('CATL', 'revenue', '110', year=2023, cumulative=4, unit='元'), source_document_id=source.document_id,
                    source_document_version=source.document_version, published_at=source.published_at, available_at=source.published_at,
                    source_locator={'type': 'csv', 'row_start': 2, 'column': 'value'})
    return tmp_path, source, value, MetricCatalog.load(CATALOG_PATH), file_hash(CATALOG_PATH)


def test_valid_synthetic_review_is_consumed_without_trusting_input_status(financial):
    from industry_finance.metric_review import create_review, apply_metric_reviews
    root, source, value, catalog, digest = financial
    record = create_review(value, source, catalog, digest, data_root=root, label='verified', reviewer_type='human',
                           reviewer_id='synthetic_fixture_reviewer', comment='synthetic_fixture exact-cell review')
    facts, quality = apply_metric_reviews([replace(value, quality_status='unverified')], [source], [record],
                                          catalog=catalog, catalog_hash=digest, data_root=root)
    assert facts[0].quality_status == 'verified'
    assert quality['verified_count'] == 1 and quality['human_reviewed_count'] == 1


@pytest.mark.parametrize('mutation', ['value', 'period', 'scope', 'source_hash', 'catalog_hash'])
def test_stale_review_never_promotes_changed_input(financial, mutation):
    from industry_finance.metric_review import create_review, apply_metric_reviews
    root, source, value, catalog, digest = financial
    record = create_review(value, source, catalog, digest, data_root=root, label='verified', reviewer_type='human',
                           reviewer_id='synthetic_fixture_reviewer', comment='synthetic_fixture')
    if mutation == 'value':
        value = replace(value, value_raw='999999', value_normalized='999999')
    elif mutation == 'period':
        value = replace(value, period_start='2022-01-01', period_end='2022-12-31')
    elif mutation == 'scope':
        value = replace(value, statement_scope='parent_company')
    elif mutation == 'source_hash':
        source = replace(source, sha256='1' * 64)
    else:
        digest = '1' * 64
    facts, quality = apply_metric_reviews([value], [source], [record], catalog=catalog, catalog_hash=digest, data_root=root)
    assert facts[0].quality_status == 'unverified' and quality['verified_count'] == 0


def test_model_cannot_register_human_verified_record(financial):
    from industry_finance.metric_review import create_review
    root, source, value, catalog, digest = financial
    with pytest.raises(IndustryError):
        create_review(value, source, catalog, digest, data_root=root, label='verified', reviewer_type='model_review',
                      reviewer_id='synthetic_fixture_model', comment='not a person')


def test_conflicting_financial_labels_with_equivalent_timezones_rejected(financial):
    from industry_finance.metric_review import create_review, apply_metric_reviews
    root, source, value, catalog, digest = financial
    record = create_review(value, source, catalog, digest, data_root=root, label='verified', reviewer_type='human',
                           reviewer_id='synthetic_fixture_reviewer', comment='synthetic_fixture')
    record = replace(record, reviewed_at='2026-10-28T12:00:00+08:00')
    conflicting = replace(record, review_record_id='synthetic_fixture_conflict', label='rejected', reviewed_at='2026-10-28T04:00:00Z')
    with pytest.raises(IndustryError):
        apply_metric_reviews([value], [source], [record, conflicting], catalog=catalog, catalog_hash=digest, data_root=root)


@pytest.mark.parametrize('mutation', ['cell', 'unit', 'currency', 'period', 'scope', 'normalization', 'company'])
def test_wrong_source_cell_or_metadata_cannot_be_verified(financial, mutation):
    from industry_finance.metric_review import create_review
    root, source, value, catalog, digest = financial
    if mutation == 'cell': value = replace(value, value_raw='999999', value_normalized='999999')
    elif mutation == 'unit': value = replace(value, unit_raw='万元')
    elif mutation == 'currency': value = replace(value, currency_raw='USD', currency_normalized='USD')
    elif mutation == 'period': value = replace(value, period_start='2022-01-01', period_end='2022-12-31')
    elif mutation == 'scope': value = replace(value, statement_scope='parent_company')
    elif mutation == 'normalization': value = replace(value, value_normalized='999999')
    else: value = replace(value, company_id='BYD')
    with pytest.raises(IndustryError):
        create_review(value, source, catalog, digest, data_root=root, label='verified', reviewer_type='human',
                      reviewer_id='synthetic_fixture_reviewer', comment='synthetic_fixture counterexample')


def test_loader_formal_path_requires_valid_review_and_accepts_actual_proof(financial):
    from industry_finance.metric_loader import load_canonical_metric_facts
    from industry_finance.metric_review import create_review
    root, source, value, catalog, digest = financial
    path = root / 'metrics.json'
    path.write_text(json.dumps({'schema_version': '2.0.0', 'metrics': [replace(value, quality_status='verified').to_dict()]}), encoding='utf-8')
    context = replace(synthetic_context(), acceptance_profile='minimal')
    with pytest.raises(IndustryError):
        load_canonical_metric_facts(path, [source], context)
    record = create_review(value, source, catalog, digest, data_root=root, label='verified', reviewer_type='human',
                           reviewer_id='synthetic_fixture_reviewer', comment='synthetic_fixture')
    facts, quality = load_canonical_metric_facts(path, [source], context, review_records=[record], catalog=catalog,
                                                catalog_hash=digest, data_root=root)
    assert facts[0].quality_status == 'verified' and quality['verified_count'] == 1


@pytest.mark.parametrize('media', ['html', 'pdf'])
def test_actual_table_cell_with_context_quotes(financial, media):
    from industry_finance.metric_review import create_review, apply_metric_reviews
    root, _, value, catalog, digest = financial
    path = root / ('synthetic_fixture.' + media)
    if media == 'html':
        path.write_text('<table><tr><td>CATL revenue 2023 consolidated_group CNY 元</td><td>110</td></tr></table>', encoding='utf-8')
        locator = {'type': 'html', 'table_index': 0, 'row_index': 0, 'column_index': 1}
        source = synthetic_source(path, root, 'text/html')
    else:
        import pymupdf
        with pymupdf.open() as doc:
            page = doc.new_page()
            for x in (50, 350, 450): page.draw_line((x, 100), (x, 180))
            for y in (100, 140, 180): page.draw_line((50, y), (450, y))
            page.insert_text((60, 120), 'CATL revenue 2023 consolidated_group')
            page.insert_text((360, 120), '110')
            page.insert_text((60, 160), 'CNY')
            page.insert_text((60, 200), 'synthetic_fixture')
            page.insert_text((60, 220), 'yuan')
            doc.save(path)
        locator = {'type': 'pdf', 'physical_page': 1, 'table_index': 0, 'row_index': 0, 'column_index': 1}
        source = synthetic_source(path, root, 'application/pdf')
    locator['context_quotes'] = {'company': 'CATL', 'metric': 'revenue', 'period': '2023',
                                 'scope': 'consolidated_group', 'currency': 'CNY', 'unit': '元' if media == 'html' else 'yuan'}
    value = replace(value, source_document_id=source.document_id, source_document_version=source.document_version,
                    source_locator=locator)
    r = create_review(value, source, catalog, digest, data_root=root, label='verified', reviewer_type='human',
                      reviewer_id='synthetic_fixture_reviewer', comment='synthetic_fixture cell and context')
    actual, _ = apply_metric_reviews([value], [source], [r], catalog=catalog, catalog_hash=digest, data_root=root)
    assert actual[0].quality_status == 'verified'
