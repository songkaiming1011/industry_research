"""Prepare distinct command records and remaining checks for the already accepted main run."""
from pathlib import Path

OUT = Path(__file__).parent


def copy_new(source, target, replacements):
    content = (OUT / source).read_text(encoding='utf-8')
    for old, new in replacements:
        if old not in content:
            raise RuntimeError('Missing expected fragment in ' + source)
        content = content.replace(old, new)
    with (OUT / target).open('x', encoding='utf-8') as stream:
        stream.write(content)


copy_new('run_checks_retry02.py', 'run_checks_closeout02.py', [("args.label + '.json'", "args.label + '.command.json'")])
copy_new('rebuild_clean_retry02.py', 'rebuild_clean_closeout02.py', [('run_checks_retry02.py', 'run_checks_closeout02.py')])
copy_new('write_retry02_report.py', 'write_closeout02_report.py', [
    ('retry02_result.json', 'closeout02_result.json'), ('retry02_comparison.json', 'closeout02_comparison.json'),
    ('retry02_performance_samples.json', 'closeout02_performance_samples.json'), ('retry02_credential_scan.json', 'closeout02_credential_scan.json')])
print('Fresh remaining-work helpers prepared')
