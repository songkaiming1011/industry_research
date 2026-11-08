"""Synthetic fixture payload deliberately shares the command label; records must remain separate."""
import json
from pathlib import Path

path = Path(__file__).parent / 'closeout02_recorder_probe.json'
with path.open('x', encoding='utf-8') as stream:
    json.dump({'provenance_kind': 'synthetic_fixture', 'value': 'separate business payload'}, stream)
print('Synthetic fixture payload written')
