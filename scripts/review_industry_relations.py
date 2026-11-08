"""Interactive relation review. One decision per relation, entered by the reviewer.

Usage:
  python scripts/review_industry_relations.py list   --config CONFIG --run-id RUN [--status candidate]
  python scripts/review_industry_relations.py show   --config CONFIG --run-id RUN --relation-id ID
  python scripts/review_industry_relations.py decide --config CONFIG --run-id RUN --relation-id ID
         --label human_approved|rejected --reviewer-id YOUR_ID --comment "why"

The tool reads candidates from a run's extract stage and appends to the review
file named in the research config. Changing that file changes the next run's
RunContext hash, so reviews are always bound to a new, explicit build.
There is intentionally no option to approve several relations at once.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from industry_core.errors import IndustryError, InputError
from industry_core.run_context import load_research_config, read_json, within
from industry_core.schemas import RUN_ID, Relation, REVIEW_STATUSES


def _load(config, run_id):
    if not RUN_ID.fullmatch(run_id):
        raise InputError('Invalid run_id')
    from industry_core.run_view import RunView
    view = RunView(config['data_root'], run_id, include_staging=True)
    relative = 'processed/relations.json' if view.has('processed/relations.json') else 'processed/relation_candidates.json'
    relations = [Relation.from_dict(r) for r in view.payload(relative)]
    evidence = view.payload('processed/relation_evidence.json')
    texts = {row['evidence_id']: row for row in evidence if 'text' in row}
    by_relation = {r.relation_id: [texts[e] for e in r.evidence_ids] for r in relations}
    return {r.relation_id: r for r in relations}, by_relation


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=['list', 'show', 'decide'])
    parser.add_argument('--config', required=True)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--relation-id')
    parser.add_argument('--status', choices=sorted(REVIEW_STATUSES), default=None)
    parser.add_argument('--label', choices=['human_approved', 'rejected'])
    parser.add_argument('--reviewer-id')
    parser.add_argument('--comment', default='')
    args = parser.parse_args(argv)
    try:
        config = load_research_config(args.config)
        relations, evidence = _load(config, args.run_id)
        if args.command == 'list':
            for relation in sorted(relations.values(), key=lambda r: (r.relation_type, r.subject_id, r.object_id)):
                if args.status is not None and relation.review_status != args.status:
                    continue
                print(f'{relation.relation_id}\t{relation.relation_type}\t{relation.subject_id}\t{relation.object_id}\t{relation.modality}\t{relation.inference_kind}\tevidence={len(relation.evidence_ids)}')
            return 0
        if not args.relation_id or args.relation_id not in relations:
            raise InputError('A relation_id produced by this run is required')
        relation = relations[args.relation_id]
        if args.command == 'show':
            print(json.dumps({'relation': relation.to_dict(), 'evidence': evidence[relation.relation_id]}, ensure_ascii=False, indent=2))
            return 0
        if not args.label or not args.reviewer_id or not args.comment.strip():
            raise InputError('decide requires --label, your own --reviewer-id and a --comment')
        from knowledge.review_store import append_review
        record = append_review(within(config['data_root'], config['reviewed_relations']), relation=relation, evidence_rows=evidence[relation.relation_id], label=args.label, reviewer_type='human', reviewer_id=args.reviewer_id, comment=args.comment)
        print(json.dumps(record.to_dict(), ensure_ascii=False))
        return 0
    except IndustryError as exc:
        print(json.dumps(exc.as_dict(), ensure_ascii=False))
        return exc.exit_code


if __name__ == '__main__':
    raise SystemExit(main())
