"""Verify registered originals and append a source navigation table; creates no labels."""
import json
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.run_context import read_json, file_hash, within, code_manifest
from industry_core.date_policy import publication_available, require_available


def main():
    output = Path(__file__).with_name('source_inventory.json')
    if output.exists():
        raise FileExistsError('Preserve existing inventory')
    guide = ROOT / 'docs/方向一_数据标注与人工核对操作指南_20261103.md'
    before = code_manifest(ROOT)['code_version']
    manifest = ROOT / 'data/industry/manifests/battery_sources_core_v2.json'
    rows = read_json(manifest)['documents']
    run_sources = read_json(ROOT / 'data/industry/runs/battery_offline_verify_001/processed/sources.json')['payload']
    if rows != run_sources:
        raise ValueError('Manifest differs from selected run sources')
    records = []
    table = ['| 序号 | document_id / 公司 | 资料名称（点击原文件） | 类型 | 公开日期 |', '|---|---|---|---|---|']
    type_names = {'annual_report': '年报', 'interim_disclosure': '半年披露', 'policy': '政策'}
    for index, row in enumerate(rows, 1):
        source = within(ROOT / 'data/industry', row['local_path'])
        actual_hash = file_hash(source)
        if actual_hash != row['sha256']:
            raise ValueError('Original source hash mismatch')
        require_available(publication_available(row['published_at'], row['date_precision']), '2025-08-30')
        relative = source.relative_to(ROOT).as_posix()
        records.append({'document_id': row['document_id'], 'title': row['title'], 'company_ids': row['company_ids'],
                        'source_type': row['source_type'], 'published_at': row['published_at'],
                        'document_version': row['document_version'], 'project_path': relative,
                        'absolute_path': str(source), 'sha256': actual_hash, 'bytes': source.stat().st_size,
                        'source_url': row['original_url'] or row['source_url']})
        title = row['title'].replace('|', '\\|')
        table.append(f'| {index} | `{row["document_id"]}` | [{title}](../{quote(relative, safe="/")}) | {type_names[row["source_type"]]} | {row["published_at"][:10]} |')
    text = guide.read_text(encoding='utf-8')
    if text.count('<!-- SOURCE_INVENTORY -->') != 1:
        raise ValueError('Expected a fresh source navigation marker')
    guide.write_text(text.replace('<!-- SOURCE_INVENTORY -->', '\n'.join(table)), encoding='utf-8')
    result = {'manifest': manifest.relative_to(ROOT).as_posix(), 'manifest_sha256': file_hash(manifest),
              'run_id': 'battery_offline_verify_001', 'source_count': len(records),
              'by_type': dict(Counter(r['source_type'] for r in records)),
              'by_extension': dict(Counter(Path(r['project_path']).suffix for r in records)),
              'all_files_exist_and_hashes_match': True, 'all_available_by_validation_cutoff': True,
              'source_version': before, 'records': records,
              'human_decisions_or_gold_created': 0, 'downloaded': False}
    if len(records) != 33 or code_manifest(ROOT)['code_version'] != before:
        raise ValueError('Unexpected count or source mutation')
    with output.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(json.dumps({k: result[k] for k in ('source_count', 'by_type', 'by_extension', 'all_files_exist_and_hashes_match')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
