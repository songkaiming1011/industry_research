"""Prepare new local-only retry helpers without changing tested production code or old runs."""
from pathlib import Path
import json

OUT = Path(__file__).parent


def new_copy(source, target, changes):
    text = (OUT / source).read_text(encoding='utf-8-sig')
    for old, new in changes:
        if old not in text:
            raise RuntimeError('Expected helper fragment missing: ' + source)
        text = text.replace(old, new)
    with (OUT / target).open('x', encoding='utf-8') as stream:
        stream.write(text)


new_copy('run_checks.py', 'run_checks_retry02.py', [
    ('import time', 'import time\nimport os'),
    ('subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT)',
     "subprocess.run(command, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,\n                                creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == 'nt' else 0)")])
new_copy('rebuild_clean.py', 'rebuild_clean_retry02.py', [
    ("OUT / 'run_checks.py'", "OUT / 'run_checks_retry02.py'"),
    ('cwd=ROOT, env=env)', "cwd=ROOT, env=env, stdin=subprocess.DEVNULL,\n                            creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == 'nt' else 0)")])
new_copy('check_credentials.py', 'check_credentials_retry02.py', [('human_work_core001_20261028', 'human_work_core002_20261028')])
new_copy('run_durable.py', 'run_retry02.py', [
    ('durable_', 'retry02_'), ('battery_core_verify_001', 'battery_core_verify_002'), ('core_clean_verify_001', 'core_clean_verify_002'),
    ('human_work_core001_20261028', 'human_work_core002_20261028'),
    ("OUT / 'run_checks.py'", "OUT / 'run_checks_retry02.py'"),
    ("OUT / 'rebuild_clean.py'", "OUT / 'rebuild_clean_retry02.py'"),
    ("OUT / 'check_credentials.py'", "OUT / 'check_credentials_retry02.py'"),
    ("OUT / 'final_question_replay'", "OUT / 'retry02_question_replay'"),
    ('env=ENV, check=False)', "env=ENV, check=False, stdin=subprocess.DEVNULL,\n                   creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == 'nt' else 0)"),
    ('cwd=ROOT, env=ENV, stdout=stream, stderr=subprocess.STDOUT)', "cwd=ROOT, env=ENV, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,\n                                 creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP) if os.name == 'nt' else 0)"),
    ("record('started', main_run=MAIN, clean_run=CLEAN, source=frozen['code_version'])", "record('started', main_run=MAIN, clean_run=CLEAN, source=frozen['code_version'], pid=os.getpid(), session_id=__import__('ctypes').wintypes.DWORD().value if False else session_id())")])
# Keep two independent output roots, but publish the main run before starting the clean rebuild.
path = OUT / 'run_retry02.py'
text = path.read_text(encoding='utf-8')
start = text.index('    clean_python = ')
end = text.index('    failure = None', start)
worker = text[start:end]
text = text[:start] + '    clean = None\n' + text[end:]
point = text.index('    clean_exit = clean.wait()')
launch = "    if failure is None:\n" + ''.join('    ' + line + '\n' for line in worker.splitlines())
text = text[:point] + launch + text[point:]
text = text.replace('    clean_exit = clean.wait()', '    clean_exit = clean.wait() if clean is not None else 1')
text = text.replace("ENV = dict(os.environ, HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')", """ENV = dict(os.environ, HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')


def session_id():
    import ctypes
    from ctypes import wintypes
    value = wintypes.DWORD()
    if not ctypes.windll.kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(value)):
        raise RuntimeError('Cannot determine native task session')
    return value.value
""")
text = text.replace("__import__('ctypes').wintypes.DWORD().value if False else session_id()", 'session_id()')
path.write_text(text, encoding='utf-8')
new_copy('write_final_report.py', 'write_retry02_report.py', [('durable_', 'retry02_')])
print('Fresh retry02 helpers prepared; no production or existing run edits')
