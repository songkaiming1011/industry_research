"""Independently audit a remote checkout plus the v2 disk bundle; preserve old runs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
PACKAGE = ROOT / 'docs/协作硬盘交付包_20261108_v2'


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args]).decode('utf-8').strip()


def deny_network(*args, **kwargs):
    raise OSError('Handoff audit explicitly prohibits application network access')


def offline():
    socket.socket.connect = deny_network
    socket.create_connection = deny_network
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_DATASETS_OFFLINE='1')


def ui_check(checkout):
    offline()
    sys.path.insert(0, str(checkout))
    from streamlit.testing.v1 import AppTest
    from streamlit.runtime.memory_media_file_storage import MemoryMediaFileStorage
    from unittest.mock import patch
    served = {}
    original = MemoryMediaFileStorage.load_and_get_id

    def save(self, data, mimetype, kind, filename=None):
        file_id = original(self, data, mimetype, kind, filename)
        if filename:
            served[filename] = self._files_by_id[file_id].content
        return file_id

    with patch.object(MemoryMediaFileStorage, 'load_and_get_id', save):
        app = AppTest.from_file(str(checkout / 'app/industry_dashboard.py'), default_timeout=240).run()
        app.text_input(key='research_config_path').set_value(str(checkout / 'docs/协作本机验证配置.json')).run()
        pages = list(app.radio(key='industry_page').options)
        for page in pages:
            app.radio(key='industry_page').set_value(page).run()
            assert not app.exception and not app.error, ('page', page)
        app.radio(key='industry_page').set_value('竞争网络').run()
        options = [x for x in app.selectbox(key='iv_network_relation_id').options if x != 'None']
        from industry_core.run_view import RunView
        view = RunView(checkout / 'data/industry', 'battery_offline_verify_001')
        relation = view.payload('graphs/graph.json')['edges'][0]['relation_id']
        app.selectbox(key='iv_network_relation_id').set_value(relation).run()
        assert not app.exception and not app.error
        app.radio(key='industry_page').set_value('证据问答').run()
        app.text_input(key='iv_qa_query').set_value('宁德时代的主要产品有哪些？').run()
        app.button(key='iv_ask').click().run()
        assert not app.exception and not app.error
        answer = app.session_state['iv_result_answer']
        print(json.dumps({'qa_diagnostic': {'status': answer['answer_status'], 'evidence_count': len(answer['evidence']),
                                          'effective_mode': answer['execution']['effective_mode'],
                                          'missing_conditions': answer['missing_conditions']}}, ensure_ascii=False), flush=True)
        assert answer['evidence']
        assert answer['execution']['requested_mode'] == 'offline'
        assert answer['execution']['effective_mode'] == 'local_template'
        assert answer['execution']['effective_model'] is None
        app.radio(key='industry_page').set_value('研究报告').run()
        app.button(key='iv_generate_report').click().run()
        assert not app.exception and not app.error
        report_id = app.session_state['iv_result_report']['report_id']
        exports = app.session_state['iv_result_exports']
        expected = {name: hashlib.sha256(content).hexdigest() for name, (_, content) in exports.items()}

        def downloads():
            buttons = app.get('download_button')
            assert len(buttons) == 3
            for button in buttons:
                name = button.proto.label.removeprefix('下载 ')
                assert name in served and served[name]
                assert hashlib.sha256(served[name]).hexdigest() == expected[name]
                assert report_id.encode('utf-8') in served[name]
            assert app.session_state['iv_result_report']['report_id'] == report_id
            return buttons

        downloads()
        app.run()
        buttons = downloads()
        state = app._tree.get_widget_states()
        state.widgets.add(id=buttons[0].proto.id, trigger_value=True)
        app._run(widget_state=state)
        downloads()
        app.radio(key='industry_page').set_value('研究任务首页').run()
        app.radio(key='industry_page').set_value('研究报告').run()
        downloads()
    print(json.dumps({'pages': pages, 'relation_id': relation, 'offline_answer_evidence': len(answer['evidence']),
                      'report_id': report_id, 'export_hashes': expected, 'download_rerun_navigation_stable': True,
                      'human_browser_check': False}, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkout', type=Path, required=True)
    parser.add_argument('--suite', action='store_true')
    parser.add_argument('--ui', action='store_true')
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    if args.suite:
        os.chdir(checkout)
        sys.path.insert(0, str(checkout))
        offline()
        import pytest
        return pytest.main(['tests/industry', '-m', 'not online', '-q', '-p', 'no:cacheprovider'])
    if args.ui:
        ui_check(checkout)
        return 0
    result = {'remote_checkout_commit': git(checkout, 'rev-parse', 'HEAD'), 'checks': []}
    delivery = json.loads((PACKAGE / '交付清单.json').read_text(encoding='utf-8'))
    names = {row['name'] for row in delivery['files']}
    if {p.name for p in PACKAGE.iterdir()} != names | {'交付清单.json'}:
        raise ValueError('Unexpected or missing top-level disk delivery file')
    for row in delivery['files']:
        path = PACKAGE / row['name']
        if path.stat().st_size != row['bytes'] or digest(path) != row['sha256']:
            raise ValueError('Disk delivery file mismatch: ' + row['name'])
    for disk_name, git_path in [('00_首次使用完整指南.md', 'docs/方向一_硬盘资产交接与首次协作完整指南_20261108.md'),
                                ('02_协作外置资产清单.json', 'docs/协作外置资产清单.json'),
                                ('03_首次环境与资产自检.py', 'scripts/check_industry_collaboration.py')]:
        if digest(PACKAGE / disk_name) != digest(checkout / git_path):
            raise ValueError('Disk copy is not identical to remote Git content: ' + disk_name)
    tracked = set(git(checkout, 'ls-files', '-z').strip('\0').split('\0'))
    assets = json.loads((checkout / 'docs/协作外置资产清单.json').read_text(encoding='utf-8-sig'))
    expected = {row['path']: row for row in assets['files']}
    archive_path = PACKAGE / '01_原文模型与验证快照.zip'
    if digest(archive_path) != assets['archive_sha256']:
        raise ValueError('Fixed asset ZIP hash mismatch')
    if tracked & set(expected):
        raise ValueError('Disk ZIP would overwrite files tracked by Git')
    with zipfile.ZipFile(archive_path) as archive:
        if len(archive.infolist()) != len(expected) or set(archive.namelist()) != set(expected):
            raise ValueError('Disk ZIP member set differs or contains duplicates')
        for info in archive.infolist():
            target = (checkout / info.filename).resolve()
            if not target.is_relative_to(checkout) or target.exists():
                raise ValueError('Unsafe or pre-existing asset extraction target')
            with archive.open(info) as stream:
                actual = hashlib.file_digest(stream, 'sha256').hexdigest()
            if info.file_size != expected[info.filename]['bytes'] or actual != expected[info.filename]['sha256']:
                raise ValueError('Disk asset member differs: ' + info.filename)
            archive.extract(info, checkout)
    # Compare local production sources against the remote tracked tree, not a packaging whitelist.
    modules = ['analysis', 'app', 'backtest', 'config', 'factors', 'industry_core', 'industry_evaluation',
               'industry_finance', 'industry_reporting', 'industry_visualization', 'ingestion', 'knowledge',
               'ml', 'models', 'nlp', 'notebooks', 'retrieval', 'risk_model', 'scripts', 'tests', 'utils', 'visualization']
    code_paths = [p for p in ROOT.iterdir() if p.is_file() and p.suffix in {'.py', '.sh', '.json', '.ini', '.txt'}]
    for module in modules:
        for directory, folders, files in os.walk(ROOT / module):
            folders[:] = [d for d in folders if d not in {'__pycache__', '.pytest_cache'}]
            code_paths.extend(Path(directory) / name for name in files if Path(name).suffix in
                              {'.py', '.sh', '.bat', '.cmd', '.ps1', '.json', '.yaml', '.yml', '.toml', '.ini', '.ipynb'})
    for path in code_paths:
        relative = path.relative_to(ROOT).as_posix()
        if relative not in tracked or digest(path) != digest(checkout / relative):
            raise ValueError('Local source/config missing or different on remote main: ' + relative)
    # Every declared raw rebuild input must be supplied by Git or the ZIP, with identical bytes.
    sys.path.insert(0, str(checkout))
    from industry_core.local_inputs import collect_local_inputs
    from industry_core.run_context import load_research_config
    inputs = collect_local_inputs(load_research_config(checkout / 'docs/协作本机验证配置.json'))
    for row in inputs:
        relative = 'data/industry/' + row['path']
        if relative not in tracked | set(expected):
            raise ValueError('Required rebuild input is not delivered: ' + relative)
    result.update(tracked_files=len(tracked), local_source_config_files_checked=len(code_paths),
                  external_assets=len(expected), required_raw_inputs_covered=len(inputs),
                  git_zip_overlap=0, package_matches_remote_files=True, zip_all_member_hashes_verified=True)
    route = ['README.md', 'docs/GIT协作启动说明.md', 'docs/方向一_硬盘资产交接与首次协作完整指南_20261108.md',
             'docs/方向一_项目进展与功能架构说明_20261103.md',
             'docs/方向一_AI辅助行业研究系统_推荐增强版完整设计方案_20261102.md',
             'docs/方向一_推荐增强版剩余任务与双人分工执行清单_20261103.md',
             'docs/方向一_增强版双人并行开发与Git协作方案_20261108.md',
             'docs/方向一_数据标注详细步骤规则与存放规范_20261105.md']
    links = 0
    for relative in route:
        path = checkout / relative
        if relative not in tracked:
            raise ValueError('Reading document missing from remote')
        for link in re.findall(r'\]\(([^)]+)\)', path.read_text(encoding='utf-8-sig')):
            if '://' in link:
                continue
            target = (path.parent / link.split('#')[0]).resolve()
            rel = target.relative_to(checkout).as_posix()
            if rel not in tracked and not (target.is_dir() and any(p.startswith(rel + '/') for p in expected)):
                raise ValueError('Reading route has an undelivered link: ' + relative + ' -> ' + rel)
            links += 1
    result.update(reading_documents=len(route), reading_local_links_checked=links)
    env = dict(os.environ)
    env.pop('PYTHONPATH', None)
    for key in list(env):
        if key.endswith(('_API_KEY', '_TOKEN', '_SECRET')):
            env.pop(key, None)
    env.update(PYTHONUTF8='1', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_DATASETS_OFFLINE='1')
    commands = [
        ('setup_semantic', [sys.executable, '-X', 'utf8', 'scripts/check_industry_collaboration.py', '--archive', str(archive_path), '--semantic-smoke']),
        ('full_industry_offline', [sys.executable, '-X', 'utf8', str(Path(__file__).resolve()), '--checkout', str(checkout), '--suite']),
        ('real_snapshot_apptest', [sys.executable, '-X', 'utf8', str(Path(__file__).resolve()), '--checkout', str(checkout), '--ui']),
        ('relation_review_list', [sys.executable, '-X', 'utf8', 'scripts/review_industry_relations.py', 'list', '--config', 'docs/协作人工核对配置.json', '--run-id', 'battery_offline_verify_001', '--status', 'candidate']),
    ]
    for name, command in commands:
        print(json.dumps({'start': name}), flush=True)
        process = subprocess.run(command, cwd=checkout, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (OUT / (name + '.log')).write_bytes(process.stdout)
        result['checks'].append({'name': name, 'exit_code': process.returncode})
        (OUT / 'verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(result['checks'][-1]), flush=True)
        if process.returncode:
            raise SystemExit(process.returncode)
    if git(checkout, 'status', '--porcelain', '--untracked-files=no'):
        raise ValueError('Checks changed tracked source/inputs in the remote clone')
    result.update(tracked_tree_unchanged=True, fresh_dependency_install=False, partner_account_push=False,
                  human_browser_check=False, cloud_calls=False, model_downloads=False)
    (OUT / 'verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
