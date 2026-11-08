"""Verify task IDs, reading links, local basis and the intended document-only scope."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
DOCUMENT = ROOT / 'docs/方向一_推荐增强版剩余任务与双人分工执行清单_20261103.md'


def main():
    raw = DOCUMENT.read_bytes()
    text = raw.decode('utf-8-sig')
    expected = [f'T{i:02d}' for i in range(1, 31)]
    details = re.findall(r'^### (T\d{2})：', text, re.M)
    rows = re.findall(r'^\| (T\d{2}) \|', text, re.M)
    if sorted(details) != expected or sorted(rows) != expected:
        raise ValueError('Each T01–T30 needs exactly one detail section and one summary row')
    checks = re.findall(r'^\| (E\d{2})', text, re.M)
    if checks != [f'E{i:02d}' for i in range(1, 16)]:
        raise ValueError('Missing or duplicate E01–E15 task mapping')
    links = []
    for target in re.findall(r'\]\(([^)]+)\)', text):
        if '://' in target:
            continue
        path = (DOCUMENT.parent / target.split('#')[0]).resolve()
        if not path.is_relative_to(ROOT) or not path.is_file():
            raise ValueError('Document link missing or outside repository: ' + target)
        links.append(path.relative_to(ROOT).as_posix())
    basis = json.loads((OUT / 'current_task_basis.json').read_text(encoding='utf-8'))
    if basis['sources'] != 33 or basis['metrics_in_snapshot'] != 0 or basis['relations'] != 110:
        raise ValueError('Current basis differs; update document numbers before publishing')
    changes = subprocess.check_output(['git', '-c', 'core.quotepath=false', 'diff', '--name-only'], cwd=ROOT).decode('utf-8')
    result = {'document': DOCUMENT.relative_to(ROOT).as_posix(), 'sha256': hashlib.sha256(raw).hexdigest(),
              'bytes': len(raw), 'task_summary_rows': len(rows), 'unique_task_detail_sections': len(details),
              'enhancement_test_mappings': len(checks), 'local_links_valid': len(links),
              'basis_commit': basis['basis_commit'], 'basis_run': basis['run_id'],
              'business_tests_rerun': False, 'human_records_created': False, 'online_calls': False,
              'tracked_diff_names': changes.splitlines()}
    (OUT / 'document_verification.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
