"""Read-only, offline checks for a Git checkout plus the fixed collaboration assets."""
from __future__ import annotations

import argparse
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import re
import socket
import subprocess
import sys


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], stderr=subprocess.DEVNULL).decode('utf-8').strip()


def check_locked_environment(path, version_lookup=metadata.version):
    packages = set()
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if not re.fullmatch(r'[A-Za-z0-9_.-]+==[^\s;]+', line):
            raise ValueError('Unsupported line in the fixed collaboration lock file')
        name, expected = line.split('==', 1)
        normalized = re.sub(r'[-_.]+', '-', name).lower()
        if normalized in packages:
            raise ValueError('Duplicate package in the fixed lock file')
        packages.add(normalized)
        try:
            actual = version_lookup(name)
        except metadata.PackageNotFoundError:
            raise ValueError('Missing locked package: ' + name) from None
        if actual != expected:
            raise ValueError('Installed version differs from the lock: ' + name)
    if not packages:
        raise ValueError('The fixed lock file must not be empty')
    return len(packages)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-root', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--archive', type=Path, help='Optional disk ZIP: verify its exact archive hash too')
    parser.add_argument('--semantic-smoke', action='store_true', help='Load local BGE and search once; no downloads')
    args = parser.parse_args(argv)
    root = args.project_root.resolve()
    phase = 'environment'
    try:
        if sys.version_info[:2] != (3, 11) or platform.architecture()[0] != '64bit':
            raise ValueError('Use 64-bit CPython 3.11 with the locked environment')
        if sys.prefix == sys.base_prefix:
            raise ValueError('Run with your project virtual environment, not global Python')
        if Path(git(root, 'rev-parse', '--show-toplevel')).resolve() != root:
            raise ValueError('Project directory must be its own Git checkout')
        expected_remote = 'https://github.com/songkaiming1011/industry_research'
        remote = git(root, 'remote', 'get-url', 'origin').removesuffix('.git').rstrip('/')
        if remote not in {expected_remote, 'git@github.com:songkaiming1011/industry_research'}:
            raise ValueError('origin differs from the collaboration repository')
        identity = bool(git(root, 'config', 'user.name') and git(root, 'config', 'user.email'))
        if not identity:
            raise ValueError('Configure your own Git author name and email locally')
        phase = 'assets'
        manifest = json.loads((root / 'docs/协作外置资产清单.json').read_text(encoding='utf-8-sig'))
        if args.archive and digest(args.archive) != manifest['archive_sha256']:
            raise ValueError('Disk archive hash mismatch; obtain the fixed package again')
        paths = set()
        total = 0
        for row in manifest['files']:
            path = (root / row['path']).resolve()
            if not path.is_relative_to(root) or path in paths:
                raise ValueError('Invalid or duplicate asset path')
            paths.add(path)
            if not path.is_file():
                raise ValueError('Missing asset: ' + row['path'])
            if path.stat().st_size != row['bytes'] or digest(path) != row['sha256']:
                raise ValueError('Asset hash/size mismatch: ' + row['path'])
            total += row['bytes']
        phase = 'dependencies'
        locked_packages = check_locked_environment(root / 'requirements-industry.lock.txt')
        check = subprocess.run([sys.executable, '-m', 'pip', 'check'], stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT)
        if check.returncode:
            raise ValueError('pip check failed; run pip check directly to inspect dependency conflicts')

        def no_network(*unused, **kwargs):
            raise OSError('This setup check prohibits network connections')

        socket.socket.connect = no_network
        socket.create_connection = no_network
        os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_DATASETS_OFFLINE='1')
        sys.path.insert(0, str(root))
        phase = 'preflight'
        from industry_core.run_context import load_research_config
        from industry_core.pipeline import preflight
        from industry_core.run_view import RunView
        from industry_core.dashboard_service import DashboardData
        config = load_research_config(root / 'docs/协作本机验证配置.json')
        result = preflight(config)
        phase = 'snapshot'
        view = RunView(config['data_root'], manifest['baseline_run'])
        data = DashboardData(view, companies=view.context.company_ids,
                             cutoff=view.context.research_cutoff, periods=view.context.report_periods)
        data.config(root / 'docs/协作本机验证配置.json')
        # Check the portable review config without recording any human decisions.
        work = load_research_config(root / 'docs/协作人工核对配置.json')
        if work['data_root'] != config['data_root']:
            raise ValueError('Review workspace resolves to a different data root')
        preflight(work)
        summary = {'status': 'passed', 'asset_files': len(paths), 'asset_bytes': total,
                   'locked_packages_verified': locked_packages,
                   'archive_checked': bool(args.archive), 'preflight': result,
                   'snapshot': {'run_id': view.context.run_id, 'profile': view.context.acceptance_profile,
                                'status': view.context.run_status, 'artifacts': len(view.manifest['artifacts'])},
                   'git_branch': git(root, 'branch', '--show-current'), 'git_identity_configured': identity,
                   'semantic_smoke': 'not_requested', 'network_calls': False,
                   'remote_write_access': 'not_checked', 'business_acceptance': 'not_checked',
                   'note': 'Author identity correctness, browser checks and remote push require actual user checks.'}
        if args.semantic_smoke:
            phase = 'semantic_smoke'
            from retrieval.stages import load_engine
            from industry_core.schemas import SearchRequest
            engine = load_engine(view, view.context.run_id, config)
            if not engine.provider.is_semantic:
                raise ValueError('Semantic smoke must use the actual local semantic provider')
            answer = engine.search(SearchRequest(query='宁德时代动力电池产品', company_ids=('CATL',), top_k=3))
            if not answer['text_evidence']:
                raise ValueError('Fixed local search returned no text evidence')
            summary['semantic_smoke'] = {'status': 'passed', 'provider': engine.provider.descriptor['provider'],
                                         'text_evidence_count': len(answer['text_evidence'])}
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        # Dependency/provider exceptions may contain credentials; never print their arbitrary messages.
        safe = str(exc) if type(exc) is ValueError else 'See the setup guide for this phase; private exception text suppressed'
        print(json.dumps({'status': 'failed', 'phase': phase, 'error_type': type(exc).__name__,
                          'message': safe}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
