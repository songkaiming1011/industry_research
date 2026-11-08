"""Record existing share-package assets without copying model or source documents."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
source = ROOT / 'docs/implementation_v2/full_collaboration_20261105/generated_v2/协作文件清单.json'
manifest = json.loads(source.read_text(encoding='utf-8-sig'))
result = {
    'asset_package': '协作完整开发包_20261105_v2/02_原文模型与验证快照.zip',
    'archive_sha256': '933dc0408b8401ea79473b57ebd9bb676b187b6113c74859b6dac819f4a64372',
    'baseline_run': manifest['run_id'],
    'profile': 'verification',
    'historical_source_version': manifest['source_version'],
    'note': 'Historical snapshot identity is preserved; current Git source has a new identity.',
    'files': [row for row in manifest['files'] if row['archive'] == 'runtime'],
}
target = ROOT / 'docs/协作外置资产清单.json'
if target.exists():
    raise FileExistsError('Do not replace an existing asset manifest')
target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps({'external_assets': len(result['files'])}))
