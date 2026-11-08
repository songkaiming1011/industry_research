"""R0 regression cases; all inputs here are synthetic, never research sources."""
import ast
import os
from pathlib import Path
import subprocess
import sys

import pandas as pd
import pytest

from utils.data_validator import DataValidator

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("data,critical,expected", [
    ({"security_id": ["CATL", None], "value": [1, 2]}, ["security_id"], "FAIL"),
    ({"value": [None, None]}, ["security_id"], "FAIL"),
    ({"security_id": ["CATL", "BYD"], "note": [None, None]}, ["security_id"], "WARNING"),
    ({"security_id": ["CATL", "BYD"], "value": [1, 2]}, ["security_id"], "PASS"),
])
def test_completeness_severity(data, critical, expected):
    result = DataValidator(verbose=False).check_completeness(pd.DataFrame(data), critical)
    assert result["status"] == expected


@pytest.mark.parametrize("configured", [False, True])
def test_config_uses_only_environment(configured):
    env = dict(os.environ)
    for key in ("TUSHARE_TOKEN", "QWEN_API_KEY"):
        env.pop(key, None)
        if configured:
            env[key] = "synthetic-r0-credential"
    code = (
        "import config; "
        f"assert config.TUSHARE_TOKEN == {repr('synthetic-r0-credential' if configured else '')}; "
        f"assert config.QWEN_API_KEY == {repr('synthetic-r0-credential' if configured else '')}"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True)
    # Deliberately never include config values or subprocess output in failures.
    assert result.returncode == 0, "Configuration did not follow the supplied environment"


@pytest.mark.parametrize("relative", [
    *(p.relative_to(ROOT).as_posix() for p in sorted((ROOT / 'scripts').glob('*.py'))),
    "tests/test_env.py", "tests/test_tushare.py", "config_llm.py",
])
def test_import_has_no_execution_side_effects(relative):
    # Preload dependencies before guarding application writes; deny network too.
    code = '''
import builtins, contextlib, importlib.util, io, pathlib, socket, sys
from unittest.mock import patch
import numpy, pandas
path = pathlib.Path(sys.argv[1])
def deny(*args, **kwargs):
    raise AssertionError("Import attempted an application side effect")
original_open = builtins.open
def read_only_open(file, mode="r", *args, **kwargs):
    if any(flag in mode for flag in ("w", "a", "x", "+")):
        deny()
    return original_open(file, mode, *args, **kwargs)
spec = importlib.util.spec_from_file_location("r0_import_probe", path)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
before = sys.stdout
stream = io.StringIO()
with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
    with patch.object(socket.socket, "connect", deny), patch.object(pathlib.Path, "mkdir", deny), patch("sys.exit", deny), patch("builtins.open", read_only_open):
        spec.loader.exec_module(module)
assert sys.stdout is before
assert stream.getvalue() == "", "Import emitted output"
'''
    result = subprocess.run([sys.executable, "-B", "-c", code, str(ROOT / relative)], cwd=ROOT, capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stderr


def test_no_credential_literals():
    findings = []
    paths = []
    for directory, subdirs, files in os.walk(ROOT):
        subdirs[:] = [d for d in subdirs if not d.startswith('.venv') and d not in {'__pycache__', '.git'}]
        paths.extend(Path(directory) / f for f in files if f.endswith('.py'))
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                if any(isinstance(t, ast.Name) and t.id.upper() in {"TUSHARE_TOKEN", "QWEN_API_KEY", "API_KEY"} for t in targets):
                    if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) and node.value.value and not node.value.value.startswith("your_"):
                        findings.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert not findings, f"Credential literals at {findings}"


def test_explicit_offline_factor_extraction(tmp_path, monkeypatch):
    from nlp import llm_factor_extractor_optimized as module
    from unittest.mock import patch
    monkeypatch.setattr(module, 'QWEN_API_KEY', 'synthetic-configured-key')
    # Cache construction is separate from whether cloud access is enabled.
    with patch.object(module.LLMCache, '_init_db'), patch.object(module, 'OpenAI') as client:
        extractor = module.OptimizedLLMFactorExtractor(api_key='')
        assert extractor.client is None
        client.assert_not_called()


def test_smoke_rejects_unknown_cli_before_writing(tmp_path):
    target = tmp_path / 'must-not-exist.json'
    result = subprocess.run(
        [sys.executable, str(ROOT / 'scripts/test_system.py'), '--report', str(target), '--unknown-r0-option'],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 2
    assert not target.exists()


def test_verifier_preserves_existing_results(tmp_path):
    target = tmp_path / 'results.json'
    original = b'{"synthetic_fixture": true, "immutable": true}'
    target.write_bytes(original)
    result = subprocess.run(
        [sys.executable, str(ROOT / 'scripts/verify_industry_r0.py'), '--output', str(tmp_path)],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 2
    assert target.read_bytes() == original
