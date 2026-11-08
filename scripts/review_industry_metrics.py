"""Inspect financial cells and record one actual reviewer decision at a time."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from industry_core.date_policy import require_available
from industry_core.errors import IndustryError, InputError
from industry_core.file_lock import exclusive_lock
from industry_core.run_context import load_research_config, read_json, file_hash, within
from industry_core.schemas import MetricFact, SourceDocument
from industry_core.snapshot_store import atomic_json
from industry_finance.metric_catalog import MetricCatalog
from industry_finance.metric_review import check_observation, create_review, parse_reviews


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['list', 'show', 'decide'])
    parser.add_argument('--config', required=True)
    parser.add_argument('--metric-id')
    parser.add_argument('--label', choices=['verified', 'rejected'])
    parser.add_argument('--reviewer-id')
    parser.add_argument('--comment')
    args = parser.parse_args(argv)
    try:
        config = load_research_config(args.config)
        root = config['data_root']
        raw = read_json(within(root, config['metrics']))
        if raw.get('schema_version') != '2.0.0':
            raise InputError('Metric input must use the V2 contract')
        rows = [MetricFact.from_dict(r) for r in raw.get('metrics', raw.get('records', []))]
        facts = {f.metric_id: f for f in rows}
        if len(facts) != len(rows):
            raise InputError('Duplicate metric ID')
        if args.command == 'list':
            for f in rows:
                print(json.dumps({'metric_id': f.metric_id, 'company_id': f.company_id, 'metric_code': f.metric_code,
                                  'value_raw': str(f.value_raw), 'unit_raw': f.unit_raw, 'input_status_is_not_proof': True}, ensure_ascii=False))
            return 0
        if args.metric_id not in facts:
            raise InputError('An exact metric ID from this input is required')
        fact = facts[args.metric_id]
        sources = [SourceDocument.from_dict(s) for s in read_json(within(root, config['manifest']))['documents']]
        source_map = {(s.document_id, s.document_version): s for s in sources}
        source = source_map.get((fact.source_document_id, fact.source_document_version))
        if source is None or fact.company_id not in config['company_ids'] or source.industry_id != config['industry_id']:
            raise InputError('Metric source/research scope mismatch')
        require_available(fact.available_at, config['research_cutoff'], published_at=source.published_at, date_precision=source.date_precision)
        catalog_path = within(root, config['metric_catalog'])
        catalog = MetricCatalog.load(catalog_path)
        if args.command == 'show':
            observation = check_observation(fact, source, catalog, data_root=root)
            print(json.dumps({'fact': fact.to_dict(), 'source': source.to_dict(), 'program_observation': observation,
                              'human_review': 'not_performed_by_show'}, ensure_ascii=False, indent=2))
            return 0
        if not args.label or not args.reviewer_id or not args.comment:
            raise InputError('decide requires one label, an actual reviewer ID and a reason')
        if not config.get('financial_reviews'):
            raise InputError('Use a versioned config with an explicit financial_reviews path')
        path = within(root, config['financial_reviews'])
        with exclusive_lock(path.with_name(path.name + '.lock')):
            payload = read_json(path) if path.exists() else {'schema_version': '2.0.0', 'review_version': 'financial-review-v1', 'records': []}
            if payload.get('schema_version') != '2.0.0' or not isinstance(payload.get('records'), list):
                raise InputError('Invalid financial review file')
            parse_reviews(payload['records'])
            record = create_review(fact, source, catalog, file_hash(catalog_path), data_root=root, label=args.label,
                                   reviewer_type='human', reviewer_id=args.reviewer_id, comment=args.comment)
            payload['records'].append(record.to_dict())
            atomic_json(path, payload)
        print(json.dumps(record.to_dict(), ensure_ascii=False))
        return 0
    except IndustryError as exc:
        print(json.dumps(exc.as_dict(), ensure_ascii=False))
        return exc.exit_code
    except (OSError, ValueError, TypeError, KeyError):
        print(json.dumps({'status': 'failed', 'error_code': 'financial_review_input_or_runtime_failure'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
