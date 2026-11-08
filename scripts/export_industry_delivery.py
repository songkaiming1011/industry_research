"""Create a new local asset index and decode report exports without changing a snapshot."""
import argparse
import base64
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from industry_core.errors import IndustryError, InputError, IntegrityError
from industry_core.local_inputs import collect_local_inputs
from industry_core.run_context import canonical_bytes, code_manifest, digest_bytes, file_hash, load_research_config, within
from industry_core.run_view import RunView, run_digest

REPO = Path(__file__).resolve().parents[1]


def export_delivery(config_path, run_id, output, *, include_staging=False, supporting_documents=()):
    config = load_research_config(config_path)
    output = Path(output).resolve()
    if output.exists():
        raise InputError('Delivery requires a new output directory')
    view = RunView(config['data_root'], run_id, include_staging=include_staging)
    if output.is_relative_to(view.folder) or output == view.data_root:
        raise InputError('Delivery cannot be written into an existing snapshot or data root')
    if any(config[k] != getattr(view.context, k) for k in ('industry_id', 'research_cutoff', 'comparison_scope', 'acceptance_profile')):
        raise IntegrityError('Delivery configuration differs from the selected run')
    if tuple(config['company_ids']) != view.context.company_ids or tuple(config['report_periods']) != view.context.report_periods:
        raise IntegrityError('Delivery companies or periods differ from the frozen scope')
    inputs = collect_local_inputs(config)
    by_path = {r['path']: r['sha256'] for r in inputs}
    frozen_inputs = view.payload('logs/build_inputs.json')['files']
    for role, row in frozen_inputs.items():
        if config.get(role) != row['path'] or by_path.get(row['path']) != row['sha256']:
            raise IntegrityError('A frozen build input differs from the delivery inputs')
    exports = {}
    report = view.payload('reports/report.json')
    for name, row in view.payload('logs/report_summary.json')['files'].items():
        within(output, name)
        entry = view.payload(f'reports/exports/{name}.json')
        data = base64.b64decode(entry['content_base64'], validate=True)
        if not data or entry['report_id'] != report['report_id'] or digest_bytes(data) != row['sha256'] or entry['sha256'] != row['sha256']:
            raise IntegrityError('Report export identity, content or hash is invalid')
        exports[name] = data
    supporting = []
    for value in supporting_documents:
        path = Path(value).resolve()
        if not path.is_relative_to(REPO):
            raise InputError('Supporting documents must be local project files')
        supporting.append({'path': path.relative_to(REPO).as_posix(), 'sha256': file_hash(path)})
    acceptance = view.payload('evaluation/acceptance.json') if view.has('evaluation/acceptance.json') else None
    source_rows = view.payload('processed/sources.json')
    lock = REPO / 'requirements-industry.lock.txt'
    current_source = code_manifest(REPO)
    index = {'run_id': run_id, 'report_id': report['report_id'], 'profile': view.context.acceptance_profile,
             'run_status': view.context.run_status, 'staging': view.is_staging, 'research_cutoff': view.context.research_cutoff,
             'cutoff_confirmation': 'not_recorded_by_this_tool', 'snapshot_digest': view.digest,
             'snapshot_source': view.context.code_version, 'index_execution_source': current_source['code_version'],
             'same_source_version': view.context.code_version == current_source['code_version'],
             'scope': 'local_index_and_report_exports_no_redistribution_permission_inferred',
             'acceptance_passed_for_recorded_profile': acceptance['passed'] if acceptance else None,
             'not_formal_acceptance': view.context.acceptance_profile == 'verification',
             'source_count': len({s['source_document_key'] for s in source_rows}),
             'source_rights': [{'document_id': s['document_id'], 'source_url': s['source_url'], 'license_note': s['license_note']} for s in source_rows],
             'input_assets': inputs, 'snapshot_artifacts': view.manifest['artifacts'],
             'lock_file': {'path': lock.name, 'sha256': file_hash(lock)}, 'supporting_documents': supporting,
             'model_note': 'Local files are indexed; any origin attestation is a separately hashed supporting document.',
             'exports': {name: {'bytes': len(data), 'sha256': digest_bytes(data)} for name, data in exports.items()},
             'remaining': ['真实财务/关系/标签/报告和浏览器人工验收仍须实际记录', '真实云端另行授权',
                           'verification链路通过不能替代minimal/full'],
             'commands': {'dashboard': f'.venv-industry/Scripts/python.exe -m streamlit run app/industry_dashboard.py',
                          'prepare': f'.venv-industry/Scripts/python.exe scripts/prepare_industry_rebuild.py --config "{Path(config_path).as_posix()}" --destination NEW_DATA --config-output NEW_CONFIG --output NEW_EVIDENCE',
                          'build': '.venv-industry/Scripts/python.exe scripts/industry_pipeline.py build --config NEW_CONFIG --run-id NEW_RUN_ID'}}
    payload = canonical_bytes(index)
    if run_digest(view.data_root, run_id, include_staging=include_staging) != view.digest:
        raise IntegrityError('Snapshot changed during delivery indexing')
    output.mkdir(parents=True)
    for name, data in exports.items():
        target = within(output / 'exports', name)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            stream.write(data)
    with (output / 'assets_manifest.json').open('xb') as stream:
        stream.write(payload)
    with (output / 'source_manifest_current.json').open('xb') as stream:
        stream.write(canonical_bytes(current_source))
    (output / 'README.md').write_text('本地交付索引：以assets_manifest.json记录的run/profile/源码为准。\nverification仅验证链路；源码不同会显式列出，不能将旧快照称为新代码实测。\nexports为本运行同report_id的导出；原始来源未复制，不据此获得再分发许可。\n启动、全新重建命令及未完成项见assets_manifest.json；实际人工记录不由该工具生成。\n', encoding='utf-8')
    return {'status': 'local_delivery_indexed', 'run_id': run_id, 'profile': index['profile'],
            'source_count': index['source_count'], 'snapshot_unchanged': True, 'same_source_version': index['same_source_version'],
            'output': str(output), 'index_sha256': file_hash(output / 'assets_manifest.json')}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--include-staging', action='store_true')
    parser.add_argument('--support-document', action='append', default=[])
    args = parser.parse_args(argv)
    try:
        print(json.dumps(export_delivery(args.config, args.run_id, args.output, include_staging=args.include_staging,
                                         supporting_documents=args.support_document), ensure_ascii=False))
        return 0
    except IndustryError as exc:
        print(json.dumps(exc.as_dict(), ensure_ascii=False))
        return exc.exit_code
    except (OSError, ValueError, KeyError, TypeError):
        print(json.dumps({'status': 'failed', 'error_code': 'invalid_delivery_input_or_output'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
