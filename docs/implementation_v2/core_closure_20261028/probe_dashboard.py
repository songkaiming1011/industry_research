"""Real-data AppTest probe. Not a human browser inspection or R10 validation."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest
from industry_core.run_view import run_digest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--config', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir()
    root = ROOT / 'data/industry'
    before = run_digest(root, args.run_id, include_staging=True)
    rows = []
    result = {'run_id': args.run_id, 'network': 'disabled', 'human_browser_check': 'not_performed', 'checks': rows}

    def inspect(app, label, started):
        row = {'check': label, 'exceptions': [e.message for e in app.exception], 'errors': [e.value for e in app.error],
               'seconds': round(time.monotonic() - started, 3)}
        row['passed'] = not row['exceptions'] and not row['errors']
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
        if not row['passed']:
            raise RuntimeError(label)

    try:
        with patch('socket.socket.connect', side_effect=OSError('R9 real-data probe: offline')):
            started = time.monotonic()
            app = AppTest.from_file(str(ROOT / 'app/industry_dashboard.py'), default_timeout=180).run()
            app.selectbox(key='selected_run_id').set_value(args.run_id).run()
            app.text_input(key='research_config_path').set_value(str(args.config.resolve())).run()
            inspect(app, 'select_run', started)
            for page in ('研究任务首页', '行业全景', '竞争网络', '公司比较', '事件与政策', '证据问答', '研究报告'):
                started = time.monotonic()
                app.radio(key='industry_page').set_value(page).run()
                inspect(app, page, started)
            app.radio(key='industry_page').set_value('竞争网络').run()
            relation = next(x for x in app.selectbox(key='iv_network_relation_id').options if x != 'None')
            started = time.monotonic()
            app.selectbox(key='iv_network_relation_id').set_value(relation).run()
            inspect(app, 'relation_drilldown', started)
            result['relation_id'] = relation
            result['source_cards'] = [e.value for e in app.markdown if '文档 ID' in e.value or '披露日期' in e.value or '检索相关性' in e.value]
            app.radio(key='industry_page').set_value('事件与政策').run()
            event = next(x for x in app.selectbox(key='iv_event_id').options if x != 'None')
            started = time.monotonic()
            app.selectbox(key='iv_event_id').set_value(event).run()
            inspect(app, 'event_drilldown', started)
            result['event_id'] = event
            app.radio(key='industry_page').set_value('证据问答').run()
            started = time.monotonic()
            app.text_input(key='iv_qa_query').set_value('宁德时代主要产品有哪些？').run()
            app.button(key='iv_ask').click().run()
            inspect(app, 'offline_question', started)
            answer = app.session_state['iv_result_answer']
            result['qa'] = answer
            assert answer['evidence'] and answer['execution']['effective_mode'] == 'local_template'
            app.run()
            assert app.session_state['iv_result_answer'] == answer
            app.radio(key='industry_page').set_value('研究报告').run()
            started = time.monotonic()
            app.button(key='iv_generate_report').click().run()
            inspect(app, 'generate_report', started)
            report = app.session_state['iv_result_report']
            files = app.session_state['iv_result_exports']
            hashes = {name: hashlib.sha256(content).hexdigest() for name, (_, content) in files.items()}
            assert len(app.get('download_button')) == 3
            started = time.monotonic()
            app.run()
            buttons = app.get('download_button')
            states = app._tree.get_widget_states()
            states.widgets.add(id=buttons[0].proto.id, trigger_value=True)
            app._run(widget_state=states)
            app.radio(key='industry_page').set_value('行业全景').run()
            app.radio(key='industry_page').set_value('研究报告').run()
            assert app.session_state['iv_result_report']['report_id'] == report['report_id']
            assert {name: hashlib.sha256(content).hexdigest() for name, (_, content) in app.session_state['iv_result_exports'].items()} == hashes
            inspect(app, 'report_survives_download_and_navigation', started)
            result['report'] = {'report_id': report['report_id'], 'state': report['state'], 'statistics': report['statistics'], 'files': hashes}
            for name, (_, content) in files.items():
                with (args.output / name).open('xb') as stream:
                    stream.write(content)
            app.selectbox(key='selected_run_id').set_value('battery_r8_verify_001').run()
            assert 'iv_result_report' not in app.session_state and 'iv_result_answer' not in app.session_state and not app.get('download_button')
            rows.append({'check': 'run_switch_clears_results', 'passed': True})
        result['run_unchanged'] = run_digest(root, args.run_id, include_staging=True) == before
        assert result['run_unchanged']
    except Exception as error:
        rows.append({'check': 'probe_execution', 'passed': False, 'error_type': type(error).__name__})
    result['passed'] = bool(rows) and all(r['passed'] for r in rows)
    with (args.output / 'results.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
