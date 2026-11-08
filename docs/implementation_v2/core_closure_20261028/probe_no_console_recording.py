"""Synthetic fixture: both the inner program and its wrapper print under the native task."""
import json
from pathlib import Path

with (Path(__file__).parent / 'closeout03_native_probe_payload.json').open('x', encoding='utf-8') as stream:
    json.dump({'provenance_kind': 'synthetic_fixture', 'purpose': 'native task stdout and command record'}, stream)
print('Synthetic fixture native child stdout is valid', flush=True)
