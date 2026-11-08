"""Local verification delivery index and canonical exports; no redistribution assertion."""
import base64
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.run_context import file_hash, read_json, load_research_config
from industry_core.run_view import RunView

config = load_research_config(ROOT / 'config/industry/battery_r6_verification.json')
view = RunView(config['data_root'], 'demo_run_002')
out = Path(__file__).parent / 'delivery_final'
out.mkdir()
report = view.payload('reports/report.json')
files = {}
for name, entry in view.payload('logs/report_summary.json')['files'].items():
    payload = view.payload(f'reports/exports/{name}.json')
    blob = base64.b64decode(payload['content_base64'], validate=True)
    assert blob and hashlib.sha256(blob).hexdigest() == entry['sha256']
    assert report['acceptance_profile'] == 'verification' and 'verification' in blob.decode('utf-8') and 'minimal/full' in blob.decode('utf-8')
    with (out / name).open('xb') as f:
        f.write(blob)
    files[name] = {'sha256': entry['sha256'], 'bytes': len(blob), 'report_id': report['report_id']}
with (out / 'SHA256SUMS.txt').open('x', encoding='utf-8') as f:
    for name, row in files.items():
        f.write(row['sha256'] + '  ' + name + '\n')
assets = []
for source in view.payload('processed/sources.json'):
    path = Path(config['data_root']) / source['local_path']
    assert file_hash(path) == source['sha256']
    assets.append({'kind': 'original_source', 'document_id': source['document_id'], 'path': path.relative_to(ROOT).as_posix(),
                   'sha256': source['sha256'], 'license_note': source['license_note']})
model = Path(config['data_root']) / config['model_directory']
manifest = read_json(model / 'model_manifest.json')
for name, entry in manifest['files'].items():
    path = model / name
    assert file_hash(path) == entry['sha256']
    assets.append({'kind': 'local_model', 'path': path.relative_to(ROOT).as_posix(), 'sha256': entry['sha256']})
result = {'run_id': view.context.run_id, 'run_status': view.context.run_status, 'profile': view.context.acceptance_profile,
          'acceptance_passed': view.payload('evaluation/acceptance.json')['passed'], 'overall_full_delivery': False,
          'report_id': report['report_id'], 'report_state': report['state'], 'exports': files, 'local_assets': assets,
          'guides': ['docs/implementation_v2/R10/启动重建与演示指南.md', 'docs/implementation_v2/R9/真实浏览器人工检查清单.md'],
          'limitations': ['25_of_50_sources', '0_human_approved_relations', '0_verified_financial_values', 'human_labels_pending',
                          'human_browser_and_report_reviews_pending', 'online_not_run', 'research_cutoff_awaiting_confirmation',
                          'model_mirror_hash_only_original_host_hash_not_rechecked'],
          'distribution': 'Local index only. Source and model licences retained; no redistribution permission inferred.'}
with (out / 'manifest.json').open('x', encoding='utf-8') as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
print(json.dumps({'run_id': result['run_id'], 'profile': result['profile'], 'exports': len(files), 'local_assets': len(assets)}, ensure_ascii=False))
