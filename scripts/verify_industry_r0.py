"""R0 checks in a disposable copy; never rewrite legacy data or audit results."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
DIRECTORIES = (
    "analysis", "app", "backtest", "factors", "industry_finance",
    "industry_reporting", "industry_visualization", "ingestion", "knowledge",
    "ml", "nlp", "retrieval", "risk_model", "scripts", "tests", "utils",
    "visualization", "data", "industry_core", "industry_evaluation", "config",
)


def isolated_copy(destination: Path) -> None:
    for name in DIRECTORIES:
        if not (ROOT / name).exists():
            continue
        shutil.copytree(
            ROOT / name, destination / name,
            ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.log"),
        )
    for pattern in ("*.py", "*.json", "pytest.ini", "requirements*.txt"):
        for path in ROOT.glob(pattern):
            shutil.copy2(path, destination / path.name)
    # Baseline execution must not use or archive the old credential literals.
    config = destination / "config.py"
    lines = config.read_text(encoding="utf-8-sig").splitlines(keepends=True)
    for node in ast.parse("".join(lines)).body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id in {"TUSHARE_TOKEN", "QWEN_API_KEY"}
            for t in node.targets
        ) and isinstance(node.value, ast.Constant):
            for number in range(node.lineno - 1, node.end_lineno):
                lines[number] = ""
            lines[node.lineno - 1] = f"{node.targets[0].id} = ''\n"
    config.write_text("".join(lines), encoding="utf-8")
    (destination / "docs").mkdir(exist_ok=True)
    (destination / "results").mkdir(exist_ok=True)
    (destination / "sitecustomize.py").write_text(
        "import socket\n"
        "def deny_network(*args, **kwargs):\n"
        "    raise OSError('R0 verification: network disabled')\n"
        "socket.socket.connect = deny_network\n"
        "socket.create_connection = deny_network\n",
        encoding="utf-8",
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline", action="store_true")
    args = parser.parse_args(argv)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if (output / "results.json").exists():
        parser.error("Choose a fresh output directory; recorded results are immutable")
    commands = [
        ("collection", ["-m", "pytest", "--collect-only", "-q"]),
        ("pit", ["-m", "pytest", "tests/test_pit_data.py", "-q"]),
        ("integration", ["tests/integration_test.py"]),
    ]
    if not args.baseline:
        commands = [
            ("pip_check", ["-m", "pip", "check"]),
            ("runtime_imports", ["-c", "import importlib, importlib.metadata, json, pathlib, sys; assert sys.prefix != sys.base_prefix, 'Use the isolated industry environment'; modules=['streamlit','plotly','networkx','pyarrow','pymupdf','bs4','lxml','markdown','sentence_transformers','faiss','openai','cvxpy','backtrader','tushare','akshare']; [importlib.import_module(name) for name in modules]; pathlib.Path('r0-environment.json').write_text(json.dumps({'python':sys.version,'prefix':sys.prefix,'base_prefix':sys.base_prefix,'modules_imported':modules,'packages':sorted([{'name':d.metadata['Name'],'version':d.version} for d in importlib.metadata.distributions()],key=lambda d:d['name'].lower())},indent=2),encoding='utf-8'); print('Isolated runtime imports passed')"]),
        ] + commands + [
            ("online_inventory", ["-m", "pytest", "--collect-only", "-m", "online", "-q"]),
            ("offline_pytest", ["-m", "pytest", "-m", "not online", "-q", "--junitxml=r0-pytest.xml"]),
            ("legacy_smoke", ["scripts/test_system.py"]),
            ("homepage", ["-c", "from streamlit.testing.v1 import AppTest; a=AppTest.from_file('app.py', default_timeout=45).run(); assert not a.exception, [e.message for e in a.exception]; assert len(a.title)>0; print('Legacy homepage rendered:', a.title[0].value)"]),
        ]
    results = []
    online_ids = []
    offline_summary = None
    with tempfile.TemporaryDirectory(prefix="industry_r0_") as folder:
        work = Path(folder)
        isolated_copy(work)
        env = dict(os.environ)
        for key in list(env):
            if any(secret in key.upper() for secret in ("API_KEY", "TOKEN", "PASSWORD", "SECRET")):
                env.pop(key)
        env.update({"PYTHONPATH": str(work), "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "MPLBACKEND": "Agg"})
        for label, command in commands:
            start = time.monotonic()
            try:
                proc = subprocess.run(
                    [sys.executable, "-X", "utf8", *command], cwd=work, env=env,
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                )
                code, log = proc.returncode, proc.stdout + proc.stderr
            except subprocess.TimeoutExpired as exc:
                code = 124
                log = str(exc) + "\n"
                for stream in (exc.stdout, exc.stderr):
                    if stream:
                        log += stream.decode("utf-8", errors="replace") if isinstance(stream, bytes) else stream
            (output / f"{label}.log").write_text(log, encoding="utf-8")
            if label == 'online_inventory' and code == 0:
                online_ids = [line.strip() for line in log.splitlines() if '::' in line and line.strip().startswith('tests/')]
            row = {"check": label, "command": [sys.executable, "-X", "utf8", *command], "exit_code": code, "seconds": round(time.monotonic() - start, 3), "log": f"{label}.log"}
            results.append(row)
            print(f"{label}: exit={code} ({row['seconds']}s)", flush=True)
        for name in ("r0-pytest.xml", "r0-environment.json", "tests/integration_test_report.json", "docs/test_report.json"):
            path = work / name
            if path.exists():
                shutil.copy2(path, output / path.name)
        junit = work / 'r0-pytest.xml'
        if junit.exists():
            suites = list(ET.parse(junit).getroot().iter('testsuite'))
            offline_summary = {key: sum(int(s.attrib.get(key, 0)) for s in suites) for key in ('tests', 'failures', 'errors', 'skipped')}
    report = {"stage": "R0", "baseline": args.baseline, "network": "disabled", "isolated_copy": True, "checks": results, "offline_test_summary": offline_summary, "online": {"executed": False, "count": len(online_ids) if not args.baseline else None, "test_ids": online_ids}, "passed": all(r["exit_code"] == 0 for r in results)}
    (output / "results.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
