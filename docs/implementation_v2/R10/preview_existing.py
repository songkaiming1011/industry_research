"""Read-only R10 preview against the R9 real run; never updates that staging run."""
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.run_context import load_research_config
from industry_core.run_view import RunView, run_digest
from industry_core.run_validator import source_checks, validate_run
from industry_evaluation.runner import evaluate_run

config = load_research_config(ROOT / 'config/industry/battery_r6_verification.json')
run = 'battery_r9_verify_001'
out = Path(__file__).parent / 'preview01'
out.mkdir()
before = run_digest(config['data_root'], run, include_staging=True)
with patch('socket.socket.connect', side_effect=OSError('offline preview')):
    view = RunView(config['data_root'], run, include_staging=True)
    sources = source_checks(view)
    print('source_checks', sources['valid'], sources['available'], sources['total'], flush=True)
    values = evaluate_run(view, config)
    values['sources'] = sources
    values['decision_without_attaching_evaluation'] = validate_run(view, config, prepared=sources)
    for name, value in values.items():
        with (out / (name + '.json')).open('x', encoding='utf-8') as f:
            json.dump(value, f, ensure_ascii=False, indent=1)
after = run_digest(config['data_root'], run, include_staging=True)
assert before == after
print('run_bytes_unchanged', before, flush=True)
print('gaps', values['decision_without_attaching_evaluation']['gaps'], flush=True)
