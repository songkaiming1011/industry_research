"""Prepare mechanical review queues from one verified snapshot, without decisions or gold."""
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import shutil
import socket
import sys

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from industry_core.date_policy import instant
from industry_core.errors import IntegrityError
from industry_core.run_context import canonical_bytes, code_manifest, digest_bytes, file_hash, load_research_config, read_json, within
from industry_core.run_view import RunView, run_digest
from industry_core.schemas import Relation
from industry_finance.metric_catalog import MetricCatalog
from knowledge.object_reviews import input_hash
from knowledge.review_store import review_input_hash

RUN = 'battery_offline_verify_001'
PRIOR = ROOT / 'docs/implementation_v2/offline_completion_20261029'


def deny(*args, **kwargs):
    raise OSError('Local handoff preparation: outbound sockets disabled')


def write_new(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=1)


def md(value):
    return str(value).replace('|', '\\|').replace('\r', ' ').replace('\n', ' ')


def location(locator):
    pages = sorted({p['physical_page'] for p in locator.get('parts', []) if 'physical_page' in p})
    if locator.get('physical_page') is not None:
        pages = [locator['physical_page']]
    if pages:
        return '物理页 ' + ','.join(map(str, pages))
    return locator.get('css_selector') or '; '.join(p.get('css_selector', '') for p in locator.get('parts', [])) or locator.get('type', '查看完整locator')


def main():
    socket.socket.connect = deny
    socket.create_connection = deny
    if (OUT / 'tasks.json').exists():
        raise RuntimeError('Use a fresh task directory')
    config_path = PRIOR / 'verification_config.json'
    config = load_research_config(config_path)
    view = RunView(config['data_root'], RUN)
    source_before = code_manifest(ROOT)['code_version']
    if source_before != view.context.code_version:
        raise IntegrityError('Production code changed since the chosen verification snapshot')
    protected = {r['path']: r['sha256'] for r in view.payload('logs/build_inputs.json')['files'].values()}
    if any(file_hash(within(view.data_root, p)) != sha for p, sha in protected.items()):
        raise IntegrityError('A frozen raw input changed; select the intended new inputs before handoff')
    chunks = {c['chunk_id']: c for c in view.payload('processed/chunks.json')}
    sources = {(s['document_id'], s['document_version']): s for s in view.payload('processed/sources.json')}
    entities = {e['entity_id']: e['name'] for e in view.payload('processed/entities.json')}
    evidence = {e['evidence_id']: e for e in view.payload('processed/relation_evidence.json') if 'text' in e}
    relations = view.payload('processed/relations.json')
    def ref(item):
        chunk = chunks[item['chunk_id']]
        source = sources[(item['document_id'], item['document_version'])]
        if instant(chunk['available_at']) > instant(view.context.research_cutoff):
            raise IntegrityError('A task uses evidence after the cutoff')
        return {'document_id': source['document_id'], 'document_version': source['document_version'],
                'published_at': source['published_at'], 'source_sha256': source['sha256'],
                'source_url': source['source_url'], 'local_file': str(within(view.data_root, source['local_path'])),
                'locator': chunk['locator'], 'location': location(chunk['locator']), 'text': item.get('text', chunk['text'])}
    def priority(row):
        return (0 if row['inference_kind'] == 'inferred' else 1 if row['modality'] != 'asserted' else
                2 if row['relation_type'] in {'SERVES', 'SUPPLIES', 'COMPETES_WITH'} else 3, row['relation_id'])
    queue = []
    for row in sorted(relations, key=priority):
        supports = [evidence[eid] for eid in row['evidence_ids']]
        reasons = ['按程序属性安排阅读次序，不表示支持该关系']
        if row['inference_kind'] == 'inferred':
            reasons.append('推断关系：需要检查排名等输入是否足以支撑；获审后仍保留inferred')
        if row['modality'] != 'asserted':
            reasons.append('计划/条件：不能当作已经发生')
        queue.append({'relation_id': row['relation_id'], 'relation': row,
                      'display': entities.get(row['subject_id'], row['subject_id']) + ' → ' + row['relation_type'] + ' → ' + entities.get(row['object_id'], row['object_id']),
                      'input_hash': review_input_hash(Relation.from_dict(row), supports), 'reading_reasons': reasons,
                      'sources': [ref(item) for item in supports], 'human_decision': None, 'reviewer_id': None, 'reviewed_at': None})
    mappings = view.payload('processed/entity_mapping_candidates.json')
    unresolved = [r for r in mappings if r['program_status'] == 'unresolved']
    mapping_tasks = [{'candidate': r, 'input_hash': input_hash(r), 'source': ref(r), 'human_decision': None, 'reviewer_id': None}
                     for r in sorted(unresolved, key=lambda r: r['object_id'])[:50]]
    events = view.payload('processed/event_review_candidates.json')
    event_tasks = [{'candidate': r, 'input_hash': input_hash(r), 'human_decision': None, 'reviewer_id': None} for r in events]
    work = view.data_root / 'evaluation/offline_work_packet_20261029'
    drafts = read_json(work / 'financial_drafts.json')
    packet = read_json(work / 'extraction_work_packet.json')
    if packet['run_id'] != RUN or packet['corpus_sha256'] != view.manifest['artifacts']['processed/chunks.json']['sha256']:
        raise IntegrityError('Existing annotation packet refers to a different corpus')
    catalog = MetricCatalog.load(within(view.data_root, config['metric_catalog']))
    raw_codes = ('revenue', 'net_profit_parent', 'operating_cost', 'rd_expense', 'operating_cash_flow', 'total_assets', 'total_liabilities')
    finance = []
    for company in view.context.company_ids:
        for period in ('2023', '2024'):
            for code in raw_codes:
                matches = [r for r in drafts['records'] if company in r['company_ids'] and code in r['metric_code_candidates']]
                finance.append({'task_id': f'{company}_{period}_{code}', 'company_id': company, 'requested_period': period,
                                'metric_code': code, 'metric_name': catalog.metric(code)['name'],
                                'candidate_draft_ids': [r['draft_id'] for r in matches],
                                'note': '候选未按报告年度归属单元格期间；请求期间是计划，不是已核实事实',
                                'confirmed_raw_value': None, 'confirmed_unit': None, 'confirmed_currency': None,
                                'confirmed_scope': None, 'confirmed_locator': None, 'reviewer_id': None, 'reviewed_at': None})
    for row in drafts['records']:
        if row['quality_status'] != 'unverified' or row['value'] is not None or row['reviewer_id'] is not None:
            raise IntegrityError('Drafts unexpectedly contain approved values')
        source = sources[(row['document_id'], row['document_version'])]
        if row['source_sha256'] != source['sha256']:
            raise IntegrityError('Financial draft source hash mismatch')
    tasks = {'run_id': RUN, 'snapshot_digest': view.digest, 'source': view.context.code_version,
             'purpose': 'mechanical_tasks_not_human_review_or_gold', 'cutoff_confirmed': False,
             'relation_queue': queue, 'mapping_reading_sample': mapping_tasks, 'event_queue': event_tasks,
             'financial_requested_observations': finance,
             'existing_work_packet': str(work), 'extraction_packet_sha256': file_hash(work / 'extraction_work_packet.json'),
             'financial_draft_sha256': file_hash(work / 'financial_drafts.json')}
    write_new(OUT / 'tasks.json', tasks)
    lines = ['# 待审关系导航（未作任何批准）', '', '阅读次序按推断/计划/产业链等程序属性安排，不是可信度排名。全部保留原候选状态，真实审阅后逐条记录。', '',
             '| 次序 | relation_id | 关系 | 属性 | 原文定位 |', '|---|---|---|---|---|']
    for n, task in enumerate(queue, 1):
        row = task['relation']
        refs = '; '.join(s['document_id'] + ' ' + s['location'] for s in task['sources'])
        lines.append(f'| {n} | {row["relation_id"]} | {md(task["display"])} | {row["review_status"]}/{row["inference_kind"]}/{row["modality"]} | {md(refs)} |')
    with (OUT / '关系审核导航.md').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(lines) + '\n')
    labels = ['# 抽取标注导航（空gold）', '', '当前396条样本只绑定本verification语料。语料、分块或正式运行变更后，由程序重建/校核绑定；不要直接沿用旧run的标签。', '',
              '| sample_id | 分层 | document_id | 定位 |', '|---|---|---|---|']
    for row in packet['records']:
        labels.append(f'| {row["sample_id"]} | {row["stratum"]} | {row["source"]["document_id"]} | {md(location(row["locator"]))} |')
    with (OUT / '抽取标注导航.md').open('x', encoding='utf-8') as stream:
        stream.write('\n'.join(labels) + '\n')
    workspace = within(view.data_root, 'annotations/human_handoff_20261030')
    metric_target = within(view.data_root, 'financials/human_handoff_20261030/metrics.json')
    targets = [(within(view.data_root, config['reviewed_relations']), workspace / 'reviewed_relations.json'),
               (within(view.data_root, config['financial_reviews']), workspace / 'financial_reviews.json'),
               (within(view.data_root, config['metrics']), metric_target)]
    if any(target.exists() for _, target in targets):
        raise IntegrityError('Review workspace already exists; do not overwrite')
    for source, target in targets:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            stream.write(source.read_bytes())
        if file_hash(source) != file_hash(target):
            raise IntegrityError('Working input copy differs')
    working_config = read_json(config_path)
    working_config.update(reviewed_relations=(workspace / 'reviewed_relations.json').relative_to(view.data_root).as_posix(),
                          financial_reviews=(workspace / 'financial_reviews.json').relative_to(view.data_root).as_posix(),
                          metrics=metric_target.relative_to(view.data_root).as_posix())
    write_new(OUT / 'review_workspace_config.json', working_config)
    load_research_config(OUT / 'review_workspace_config.json')
    summary = {'passed': True, 'prepared_at': datetime.now().astimezone().isoformat(), 'run_id': RUN,
               'source_unchanged': code_manifest(ROOT)['code_version'] == source_before,
               'snapshot_unchanged': run_digest(view.data_root, RUN) == view.digest,
               'frozen_inputs_unchanged': all(file_hash(within(view.data_root, p)) == sha for p, sha in protected.items()),
               'relations': len(queue), 'inferred_relations': sum(r['relation']['inference_kind'] == 'inferred' for r in queue),
               'mapping_occurrences': len(mappings), 'unresolved_occurrences': len(unresolved), 'mapping_initial_reading_sample': len(mapping_tasks),
               'events': len(events), 'financial_drafts': len(drafts['records']), 'requested_financial_slots': len(finance),
               'extraction_samples': packet['sample_count'], 'human_decisions_created': 0, 'gold_created': 0,
               'metric_facts_created': 0, 'profile': 'verification', 'formal_run_started': False, 'network_executed': False}
    summary['passed'] = summary['source_unchanged'] and summary['snapshot_unchanged'] and summary['frozen_inputs_unchanged']
    write_new(OUT / 'preparation_result.json', summary)
    write_new(OUT / 'files.json', {p.name: file_hash(p) for p in OUT.iterdir() if p.is_file() and p.name != 'files.json'})
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if summary['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
