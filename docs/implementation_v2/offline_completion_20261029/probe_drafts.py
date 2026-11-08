"""Inspect raw financial draft usability against historical parsed tables, without registration."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from industry_core.run_context import file_hash, load_research_config, within
from industry_core.run_view import RunView, run_digest
from industry_evaluation.work_packets import financial_drafts
from industry_finance.metric_catalog import MetricCatalog


def main():
    config = load_research_config(ROOT / 'config/industry/battery_core_verification.json')
    view = RunView(config['data_root'], 'battery_core_verify_002')
    original_metrics = file_hash(within(view.data_root, config['metrics']))
    drafts = financial_drafts(view, MetricCatalog.load(within(view.data_root, config['metric_catalog'])))
    records = drafts['records']
    sources = {(s['document_id'], s['document_version']): s for s in view.payload('processed/sources.json')}
    valid = all(r['quality_status'] == 'unverified' and r['value'] is None and r['reviewer_id'] is None and r['locator']
                and r['source_sha256'] == sources[(r['document_id'], r['document_version'])]['sha256'] for r in records)
    unchanged = run_digest(view.data_root, view.context.run_id) == view.digest and file_hash(within(view.data_root, config['metrics'])) == original_metrics
    summary = {'passed': bool(records) and valid and unchanged, 'scope': 'raw_draft_preview_not_new_pipeline',
               'drafts': len(records), 'documents': len({r['document_id'] for r in records}),
               'all_have_raw_locator_and_unverified_state': bool(valid), 'metric_facts_created': 0,
               'original_metric_file_unchanged': file_hash(within(view.data_root, config['metrics'])) == original_metrics,
               'snapshot_unchanged': unchanged}
    for name, value in [('financial_drafts_preview.json', drafts), ('financial_drafts_preview_summary.json', summary)]:
        with (OUT / name).open('x', encoding='utf-8') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=1)
    print(json.dumps(summary))
    return 0 if summary['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
