"""Review one exact entity-mapping occurrence or event; decisions take effect in a new run."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from industry_core.errors import IndustryError, InputError
from industry_core.run_context import load_research_config, within
from industry_core.run_view import RunView
from knowledge.object_reviews import append_record, apply_records, input_hash, load_records


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['list', 'show', 'decide'])
    parser.add_argument('--config', required=True)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--kind', choices=['entity_mapping', 'event'], required=True)
    parser.add_argument('--object-id')
    parser.add_argument('--status', choices=['candidate', 'human_approved', 'rejected'])
    parser.add_argument('--label', choices=['human_approved', 'rejected'])
    parser.add_argument('--reviewer-id')
    parser.add_argument('--comment', default='')
    args = parser.parse_args(argv)
    try:
        config = load_research_config(args.config)
        view = RunView(config['data_root'], args.run_id, include_staging=True)
        role = 'processed/entity_mapping_candidates.json' if args.kind == 'entity_mapping' else 'processed/event_review_candidates.json'
        candidates = view.payload(role)
        path = within(config['data_root'], config['reviewed_relations'])
        reviewed, log = apply_records(candidates, load_records(path))
        if args.command == 'list':
            print(json.dumps([{'object_id': r['object_id'], 'review_status': r['review_status']} for r in reviewed
                              if args.status is None or r['review_status'] == args.status], ensure_ascii=False))
        else:
            row = next((r for r in candidates if r['object_id'] == args.object_id), None)
            if row is None:
                raise InputError('An object ID from this run is required')
            if args.command == 'show':
                print(json.dumps({'candidate': row, 'input_hash': input_hash(row)}, ensure_ascii=False))
            else:
                if not args.reviewer_id or not args.label or not args.comment.strip():
                    raise InputError('decide requires your reviewer ID, label and comment')
                record = append_record(path, row, label=args.label, reviewer_type='human', reviewer_id=args.reviewer_id, comment=args.comment)
                print(json.dumps(record.to_dict(), ensure_ascii=False))
        return 0
    except IndustryError as exc:
        print(json.dumps(exc.as_dict(), ensure_ascii=False))
        return exc.exit_code


if __name__ == '__main__':
    raise SystemExit(main())
