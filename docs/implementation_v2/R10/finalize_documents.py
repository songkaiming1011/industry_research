"""Publish the documentary closeout only after every recorded nonhuman exit check."""
from datetime import datetime
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.date_policy import SHANGHAI
from industry_core.run_context import code_manifest, file_hash, read_json

OUT = Path(__file__).parent
source = read_json(OUT / 'source_manifest_final.json')
assert source == code_manifest(ROOT)
tests = read_json(OUT / 'final_exit_verification/results.json')
integrity = read_json(OUT / 'final_closeout_checks.json')
ui = read_json(OUT / 'final_demo_ui/results.json')
benchmark = read_json(OUT / 'benchmark_final.json')
delivery = read_json(OUT / 'delivery_final/manifest.json')
credentials = read_json(OUT / 'credential_check_final.json')
assert tests['passed'] and tests['offline_test_summary'] == {'tests': 475, 'failures': 0, 'errors': 0, 'skipped': 0}
assert tests['online']['count'] == 4 and tests['online']['executed'] is False
assert integrity['passed'] and len(integrity['checks']) == 58
assert ui['passed'] and len(ui['checks']) == 14 and ui['run_unchanged']
assert len(benchmark['cold']) == 3 and len(benchmark['warm']['samples']) == 20
assert credentials['passed']
for name, item in delivery['exports'].items():
    p = OUT / 'delivery_final' / name
    assert p.stat().st_size == item['bytes'] and file_hash(p) == item['sha256']
    assert 'verification' in p.read_text(encoding='utf-8') and 'minimal/full' in p.read_text(encoding='utf-8')
audits = {p: read_json(OUT / f'final_audit_{p}_result.json') for p in ('verification', 'minimal', 'full')}
assert audits['verification']['passed'] and not audits['minimal']['passed'] and not audits['full']['passed']
for label, expected in [('final_clean_build', 0), ('final_demo_build', 0), ('final_profile_tests', 0), ('final_exit_verification', 0),
                         ('final_audit_verification', 0), ('final_audit_minimal', 1), ('final_audit_full', 1), ('final_evaluate_cli', 0),
                         ('final_closeout_integrity', 0), ('final_demo_ui', 0), ('final_delivery', 0), ('final_benchmark', 0),
                         ('evaluation_scoring_fixture_check', 0), ('credential_scan_final', 0)]:
    assert read_json(OUT / (label + '.json'))['exit_code'] == expected
runs = {}
for run_id, folder in [('demo_run_002', ROOT / 'data/industry/runs/demo_run_002'),
                       ('r10_clean_real_002', OUT / 'final_clean_data/runs/r10_clean_real_002')]:
    ctx = read_json(folder / 'run.json')
    decision = read_json(folder / 'evaluation/acceptance.json')['payload']
    assert ctx['run_status'] == 'completed' and ctx['code_version'] == source['code_version']
    assert decision['passed'] and decision['profile'] == 'verification'
    runs[run_id] = {'folder': folder.relative_to(ROOT).as_posix(), 'run_status': 'completed', 'profile': 'verification',
                    'acceptance_passed': True, 'code_version': ctx['code_version'], 'artifact_manifest_sha256': file_hash(folder / 'artifact_manifest.json')}
result = {'recorded_at': datetime.now(SHANGHAI).isoformat(), 'stage': 'R10', 'code_and_nonhuman_checks': 'passed',
          'overall_status': 'partial_pending_formal_data_human_and_online_acceptance',
          'final_demo': 'demo_run_002', 'old_demo_run_001': 'preserved_by_user_instruction', 'runs': runs,
          'tests': {'r10_fixture_tests': 28, 'r8_r9_r10_specialized': 83, 'isolated_offline': tests['offline_test_summary'],
                    'online': tests['online'], 'real_integrity_checks': 58, 'real_app_checks': 14},
          'real_data': {'documents': 25, 'chunks': 16078, 'companies': 5, 'graph_nodes': 67, 'candidate_relations': 110,
                        'candidate_events': 56, 'financial_facts': 0, 'verified_financial_facts': 0, 'human_approved_relations': 0,
                        'labeled_retrieval_questions': 0, 'labeled_extraction_sentences': 0},
          'formal_audits': {p: {'passed': v['passed'], 'gaps': v['gaps']} for p, v in audits.items()},
          'performance': {'cold_initialization_seconds': [r['initialization_seconds'] for r in benchmark['cold']],
                          'warm_statistics': benchmark['warm_statistics'], 'reference_scale_acceptance': 'not_claimed_different_corpus_size'},
          'quality_metrics': {'recall_at_5': None, 'mrr_at_5': None, 'extraction_accuracy': None, 'human_original_value_accuracy': None,
                              'known_forgery_rejection': {'rejected': 7, 'total': 7, 'value': 1.0}},
          'human_browser_review': {'status': 'not_performed', 'reviewer_id': None, 'reviewed_at': None},
          'human_report_reviews': {'status': 'not_performed', 'reviewers': []}, 'human_15_minute_demo': 'not_performed',
          'research_cutoff': {'value': '2025-08-30', 'user_confirmation': 'pending'},
          'financial_verification_registration_workflow': 'prior_stage_dependency_still_pending',
          'evidence': {'integrity': 'final_closeout_checks.json', 'evaluation': 'final_evaluate_cli/', 'performance': 'benchmark_final.json',
                        'tests': 'final_exit_verification/results.json', 'exports': 'delivery_final/', 'credentials': 'credential_check_final.json'},
          'thresholds_and_lock': 'unchanged', 'historical_audit': '16_files_unchanged', 'source_files_missing': 0}
with (OUT / 'closeout.json').open('x', encoding='utf-8') as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
names = ['closeout.json', 'source_manifest_final.json', 'changes_final.json', 'final_closeout_checks.json',
         'final_exit_verification/results.json', 'benchmark_final.json', 'credential_check_final.json',
         'delivery_final/manifest.json', 'R10_阶段实施与验收报告.md', '启动重建与演示指南.md', '真实浏览器人工验收待办.md']
with (OUT / 'DELIVERY_RECORD_SHA256SUMS.txt').open('x', encoding='utf-8') as f:
    for name in names:
        f.write(file_hash(OUT / name) + '  ' + name + '\n')
print(json.dumps({'nonhuman': result['code_and_nonhuman_checks'], 'overall': result['overall_status'], 'final_demo': result['final_demo']}, ensure_ascii=False))
