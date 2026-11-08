"""Register only checked public policy bodies; never infer financial facts or human reviews."""
from datetime import datetime
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from bs4 import BeautifulSoup
from industry_core.date_policy import SHANGHAI, publication_available, instant
from industry_core.run_context import read_json, file_hash
from ingestion.source_importer import SourceImporter, independent_source_count
from ingestion.real_parsers import read_html, read_pdf
from knowledge.entity_dictionary import CanonicalDictionary

ROWS = [
    ('STORAGE_GUIDANCE_2021', '关于加快推动新型储能发展的指导意见', 'ndrc_storage_2021_page.html',
     'https://www.ndrc.gov.cn/xxgk/zcfb/ghxwj/202107/t20210723_1291321_ext.html', '2021-07-23', '.detail',
     '国家发展改革委、国家能源局', '2021-07-15', 'Official landing PubDate. Landing signature July15 differs from later administrative PDF July19; use landing body, not that PDF.'),
    ('LITHIUM_RULES_2024', '锂离子电池行业规范条件（2024年本）', 'hlbe_lithium_2024_pdf.pdf',
     'https://gxj.hlbe.gov.cn/upload_hlbe/download?siteId=48&id=602780', '2024-06-19', None,
     '呼伦贝尔市工业和信息化局（工信部原文公开转载附件）', '2024-06-18', 'Official local-government landing shows public2024-06-19; PDF header/title and effective2024-06-20 checked. Central site returned403.'),
    ('STORAGE_DISPATCH_2024', '国家能源局关于促进新型储能并网和调度运用的通知', 'nea_dispatch_2024_page.html',
     'https://zfxxgk.nea.gov.cn/2024-04/02/c_1310771072.htm', '2024-04-02', 'td.detail',
     '国家能源局', '2024-04-02', 'Official archived PubDate2024-04-02 17:18:38 and document signature checked.'),
    ('CARBON_FOOTPRINT_2024', '关于建立碳足迹管理体系的实施方案', 'mee_carbon_2024_pdf.pdf',
     'https://www.mee.gov.cn/xxgk2018/xxgk/xxgk03/202406/W020240604697785022042.pdf', '2024-06-04', None,
     '生态环境部', '2024-05-22', 'Official landing PubDate and office printing date June4; document signature May22 is not substituted for public date. PDF printed pages6-15, physical pages1-10.'),
    ('ENERGY_GUIDANCE_2024', '国家能源局印发《2024年能源工作指导意见》', 'mofcom_energy_2024_page.html',
     'https://is.mofcom.gov.cn/jmxw/art/2024/art_ef804099f1934c93829f6827c375b6c7.html', '2024-10-15', '#zoom',
     '商务部驻冰岛大使馆经商处（国家能源局全文转载）', '2024-03-18', 'Visible page April18 conflicts with meta PubDate October15; conservatively use later October15. NEA original DOC archived but unsupported, not ingested.'),
    ('ENERGY_CARBON_ACTION_2024', '国务院关于印发《2024—2025年节能降碳行动方案》的通知', 'mee_action_2024_page.html',
     'https://www.mee.gov.cn/zcwj/gwywj/202405/t20240530_1074495.shtml', '2024-05-30', '.content_body_box',
     '生态环境部（中国政府网公开转载）', '2024-05-23', 'Official PubDate May30, signed May23. Public article explicitly states redacted; no unredacted completeness claim.'),
    ('NEV_PURCHASE_TAX_2023', '关于延续和优化新能源汽车车辆购置税减免政策的公告', 'mof_tax_nev_2023_page.html',
     'https://yn.mof.gov.cn/tongzhitonggao/202308/t20230801_3899680.htm', '2023-08-01', '.my_doccontent',
     '财政部云南监管局（财政部、税务总局、工信部公告公开转载）', '2023-06-19', 'Official regional fiscal site PubDate and visible public date August1. Tax-law database current page meta2026 excluded from corpus.'),
    ('STORAGE_PLAN_2022', '“十四五”新型储能发展实施方案', 'ndrc_storage_2022_pdf.pdf',
     'https://www.ndrc.gov.cn/xxgk/zcfb/tz/202203/P020220321543703119995.pdf', '2022-03-21', None,
     '国家发展改革委、国家能源局', '2022-01-29', 'Official landing PubDate March21, signed January29; linked18-page attachment title checked.'),
]


def write_new(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(payload, stream, ensure_ascii=False, indent=2)


def main():
    root = ROOT / 'data/industry'
    destinations = [root / 'manifests/battery_sources_core_v2.json', root / 'dictionaries/battery_entities_core_v2.json',
                    ROOT / 'config/industry/battery_core_verification.json', OUT / 'policy_registration.json']
    if any(p.exists() for p in destinations):
        raise RuntimeError('Registration outputs must be new')
    registry = root / 'sources/source_versions.json'
    if not (OUT / 'source_versions.before.json').exists():
        write_new(OUT / 'source_versions.before.json', read_json(registry))
    old = read_json(root / 'manifests/battery_sources_v1.json')
    dictionary = read_json(root / 'dictionaries/battery_entities_v1.json')
    documents, checks = list(old['documents']), []
    importer = SourceImporter(root)
    for identity, title, filename, url, public, selector, publisher, issued, note in ROWS:
        path = OUT / 'raw' / filename
        metadata = {'document_id': 'POL_' + identity, 'document_version': 'official_archive_20261028',
                    'parent_document_id': None, 'source_document_key': 'policy:' + identity,
                    'title': title, 'source_type': 'policy', 'source_name': publisher, 'source_url': url, 'original_url': url,
                    'media_type': 'text/html' if selector else 'application/pdf',
                    'published_at': public, 'date_precision': 'day', 'collected_at': datetime.now(SHANGHAI).isoformat(),
                    'company_ids': [], 'industry_id': 'battery', 'source_status': 'validated', 'authenticity_status': 'verified',
                    'license_note': 'Public government policy body for local research; source rights retained; no redistribution licence inferred. ' + note,
                    'content_period_start': None, 'content_period_end': None, 'provenance_kind': 'original',
                    'original_locator': {'type': 'html', 'content_selector': selector} if selector else None}
        parsed = (read_html(path, metadata) if selector else read_pdf(path, metadata, tables=False))
        text = ''.join(p['text'] for p in parsed['paragraphs'])
        required = title.replace('国家能源局印发', '').replace('《', '').replace('》', '')
        required = {'ENERGY_CARBON_ACTION_2024': '2024—2025年节能降碳行动方案',
                    'NEV_PURCHASE_TAX_2023': '为支持新能源汽车产业发展'}.get(identity, required)
        compact = ''.join(text.split())
        if ''.join(required.split()) not in compact or len(compact) < 500:
            raise RuntimeError('Article title/body completeness check failed: ' + identity)
        if publication_available(public, 'day') > instant('2025-08-30'):
            raise RuntimeError('Source is outside verification cutoff')
        source = importer.import_file(path, metadata)
        documents.append(source.to_dict())
        aliases = [title]
        if identity == 'ENERGY_GUIDANCE_2024': aliases.append('2024年能源工作指导意见')
        dictionary['entities'].append({'entity_id': 'POLICY_' + identity, 'name': title, 'entity_type': 'policy', 'role': 'policy',
                                       'aliases': aliases, 'ambiguous_aliases': [], 'codes': {}, 'region': 'CN'})
        checks.append({'document_id': source.document_id, 'sha256': file_hash(path), 'public_date': public,
                       'document_signature_date': issued, 'source_url': url, 'selector': selector,
                       'paragraphs': len(parsed['paragraphs']), 'characters': len(text), 'note': note,
                       'verified_by': 'programmatic_official_source_check', 'human_review': False})
    # Standard metadata supports identification and a future effective date, not its technical body.
    dictionary['entities'].append({'entity_id': 'POLICY_BATTERY_STANDARD_2025', 'name': 'GB 38031-2025 电动汽车用动力蓄电池安全要求',
                                  'entity_type': 'policy', 'role': 'policy', 'aliases': ['GB 38031-2025', 'GB38031-2025'],
                                  'ambiguous_aliases': [], 'codes': {}, 'region': 'CN'})
    dictionary['dictionary_version'] = 'battery-entities-core-v2-official-policy-candidates'
    CanonicalDictionary(dictionary, research_company_ids=['CATL', 'BYD', 'CALB', 'EVE', 'GOTION'])
    write_new(destinations[0], {'schema_version': '2.0.0', 'documents': documents})
    write_new(destinations[1], dictionary)
    config = read_json(ROOT / 'config/industry/battery_r6_verification.json')
    config.update(manifest='manifests/battery_sources_core_v2.json', dictionary='dictionaries/battery_entities_core_v2.json',
                  parser_version='real-local-v2.2-html-scope')
    write_new(destinations[2], config)
    from industry_core.schemas import SourceDocument
    write_new(destinations[3], {'passed': True, 'added_policy_bodies': len(checks), 'total_registered_documents': len(documents),
                               'independent_sources': independent_source_count([SourceDocument.from_dict(d) for d in documents], 'verification'),
                               'cutoff_confirmed': False, 'checks': checks,
                               'standard': {'status': 'metadata_only_not_ingested', 'published_at': '2025-03-28', 'effective_at': '2026-07-01',
                                            'as_of_cutoff': 'planned_not_yet_effective', 'full_text': 'normal_download_redirected_to_metadata',
                                            'mutable_current_status_excluded': True},
                               'excluded': ['MIIT403', 'MOFCOM_regulations_explicit_no_automated_collection', 'tax_database_PubDate2026',
                                            'NEA_original_DOC_unsupported', 'standard_body_not_obtained']})
    print('Registered', len(checks), 'policy bodies; no financial facts or human decisions created')


if __name__ == '__main__': main()
