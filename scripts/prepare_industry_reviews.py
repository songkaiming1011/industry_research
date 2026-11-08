"""Prepare empty human-input files and exact worklists without creating decisions."""
import argparse
import json
from pathlib import Path
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from industry_core.errors import IndustryError, InputError
from industry_core.run_context import load_research_config, file_hash, canonical_bytes, digest_bytes, within
from industry_core.run_view import RunView
from industry_evaluation.retrieval import corpus_binding
from industry_evaluation.human_records import DIMENSIONS


def seal(config, manifest_path, output):
    from industry_core.run_context import read_json
    from industry_core.input_bundle import ROLES
    root = Path(config['data_root'])
    original = read_json(within(root, manifest_path))
    if (original.get('schema_version') != '2.0.0' or not original.get('input_set_version')
            or not isinstance(original.get('inputs'), dict) or set(original['inputs']) - ROLES):
        raise InputError('A versioned validation manifest is required')
    for entry in original['inputs'].values():
        if not isinstance(entry, dict) or set(entry) != {'path', 'sha256'}:
            raise InputError('Invalid validation manifest entry')
        entry['sha256'] = file_hash(within(root, entry['path']))
    target = within(root, output)
    if target.exists():
        raise InputError('Sealed manifest must use a new file')
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('x', encoding='utf-8') as stream:
        json.dump(original, stream, ensure_ascii=False, indent=1)
    return {'status': 'hashes_sealed_not_human_reviewed', 'output': str(target)}


def prepare(config, run_id, output, *, blind=False):
    root = Path(config['data_root'])
    target = within(root, output)
    if target.exists():
        raise InputError('Use a new review work directory; existing inputs are never overwritten')
    view = RunView(root, run_id, include_staging=True)
    report = view.payload('reports/report.json')
    binding = corpus_binding(SimpleNamespace(context=view.context, chunks=view.payload('processed/chunks.json')))
    report_hash = view.manifest['artifacts']['reports/report.json']['sha256']
    answers = view.payload('qa/answers.json')['answers']
    from industry_evaluation.work_packets import extraction_packet, financial_drafts
    from industry_evaluation.extraction import extraction_evaluation
    from retrieval.stages import _dictionary
    from industry_finance.metric_catalog import MetricCatalog
    evaluation = view.payload('evaluation/extraction.json') if view.has('evaluation/extraction.json') else extraction_evaluation(view, _dictionary(config, view.context))
    packet = extraction_packet(view, evaluation, blind=blind)
    drafts = financial_drafts(view, MetricCatalog.load(within(root, config['metric_catalog'])))
    empty = {'schema_version': '2.0.0', 'records': []}
    files = {
        'extraction_labels': {**empty, 'run_id': run_id, 'corpus_sha256': view.manifest['artifacts']['processed/chunks.json']['sha256']},
        'answer_reviews': {**empty, 'run_id': run_id, 'answers_sha256': view.manifest['artifacts']['qa/answers.json']['sha256']},
        'report_reviews': empty, 'browser_reviews': empty,
    }
    work = {'status': 'pending_human_input_no_decisions_created', 'run_id': run_id,
            'acceptance_profile': view.context.acceptance_profile, 'cutoff_confirmation': 'not_recorded_by_this_tool',
            'corpus_binding': binding, 'report_id': report['report_id'], 'report_sha256': report_hash,
            'report_rating_dimensions': DIMENSIONS,
            'sentences': [r['source'] for r in packet['records']],
            'sample_manifest_sha256': packet['sample_manifest_sha256'],
            'answers': [{'answer_sha256': digest_bytes(canonical_bytes(a)), 'answer': a} for a in answers]}
    target.mkdir(parents=True)
    manifest = {'schema_version': '2.0.0', 'input_set_version': target.name, 'inputs': {}}
    for role, payload in files.items():
        path = target / (role + '.json')
        with path.open('x', encoding='utf-8') as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=1)
        manifest['inputs'][role] = {'path': path.relative_to(root.resolve()).as_posix(), 'sha256': file_hash(path)}
    with (target / 'worklist.json').open('x', encoding='utf-8') as stream:
        json.dump(work, stream, ensure_ascii=False, indent=1)
    with (target / 'validation_manifest.json').open('x', encoding='utf-8') as stream:
        json.dump(manifest, stream, ensure_ascii=False, indent=1)
    for name, payload in [('extraction_work_packet.json', packet), ('financial_drafts.json', drafts)]:
        with (target / name).open('x', encoding='utf-8') as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=1)
    (target / 'README.md').write_text('工作包不含人工决定。填写gold及真实标注者后，将完成项单独登记至extraction_labels.json的records；不能直接把null模板当已标注。\n财务草稿仅保留原始单元格，人工核对后方可登记正式MetricFact，再使用review_industry_metrics.py逐项复核。\n问答独立实验使用replay_industry_questions.py生成的精确回答哈希模板。\n', encoding='utf-8')
    return {'status': work['status'], 'output': str(target), 'records_created': 0,
            'extraction_samples': packet['sample_count'], 'financial_drafts': len(drafts['records'])}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default='config/industry/battery_r6_verification.json')
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--output', required=True, help='New directory relative to data_root')
    parser.add_argument('--seal-manifest', help='Rehash supplied input files into a new manifest; does not review or approve')
    parser.add_argument('--blind', action='store_true', help='Hide predictions in the empty extraction work packet')
    args = parser.parse_args(argv)
    try:
        config = load_research_config(args.config)
        result = seal(config, args.seal_manifest, args.output) if args.seal_manifest else prepare(config, args.run_id, args.output, blind=args.blind)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except IndustryError as exc:
        print(json.dumps(exc.as_dict(), ensure_ascii=False))
        return exc.exit_code


if __name__ == '__main__':
    raise SystemExit(main())
