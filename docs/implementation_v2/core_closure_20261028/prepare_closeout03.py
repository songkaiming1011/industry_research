"""Preserve failed helper evidence and prepare valid standard handles for native background work."""
from pathlib import Path

OUT = Path(__file__).parent
text = (OUT / 'run_closeout02.py').read_text(encoding='utf-8').replace('closeout02_', 'closeout03_')
old = """    completed = subprocess.run([python, '-X', 'utf8', str(OUT / 'run_checks_closeout02.py'), '--label', label, '--', *map(str, arguments)],
                               cwd=ROOT, env=ENV, stdin=subprocess.DEVNULL, creationflags=FLAGS)"""
new = """    with (OUT / (label + '.driver.log')).open('x', encoding='utf-8') as output:
        completed = subprocess.run([python, '-X', 'utf8', str(OUT / 'run_checks_closeout02.py'), '--label', label, '--', *map(str, arguments)],
                                   cwd=ROOT, env=ENV, stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT, creationflags=FLAGS)"""
if old not in text:
    raise RuntimeError('Expected subprocess launcher missing')
text = text.replace(old, new)
old = """        command('closeout03_question_replay', 'scripts/replay_industry_questions.py', '--config', CONFIG, '--run-id', MAIN,
                '--questions', 'config/industry/retrieval_acceptance_questions_v1.json', '--output', OUT / 'closeout03_question_replay_outputs')"""
new = """        command('closeout03_native_probe', OUT / 'probe_no_console_recording.py')
        previous = OUT / 'closeout02_question_replay_outputs'
        if any(file_hash(previous / name) != digest for name, digest in read_json(previous / 'files.json').items()):
            raise RuntimeError('Recorded successful question replay changed')
        packet = read_json(previous / 'question_answers.json')
        if packet['run_id'] != MAIN or packet['execution_code_version'] != frozen['code_version'] or len(packet['records']) != 20:
            raise RuntimeError('Question replay does not match the completed run and tested code')
        record('prior_question_replay_verified', actual_program_exit=0, prior_wrapper_exit=120, questions=20)"""
if old not in text:
    raise RuntimeError('Expected question replay command missing')
text = text.replace(old, new)
with (OUT / 'run_closeout03.py').open('x', encoding='utf-8') as stream:
    stream.write(text)
report = (OUT / 'write_closeout02_report.py').read_text(encoding='utf-8')
for name in ('result', 'comparison', 'performance_samples', 'credential_scan', 'helpers_manifest', 'main_preservation'):
    report = report.replace('closeout02_' + name, 'closeout03_' + name)
with (OUT / 'write_closeout03_report.py').open('x', encoding='utf-8') as stream:
    stream.write(report)
print('Fresh console-handle recovery helpers prepared')
