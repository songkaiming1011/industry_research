"""Acquire issuer originals discovered in archived official disclosure responses.

This explicit online command never runs during offline research builds. It reads
disclosure dates from CNInfo/HKEX responses, not from the reporting year or clock.
Financial values are not created by this command.
"""
from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from industry_core.run_context import file_hash, read_json
from industry_core.snapshot_store import atomic_json
from ingestion.source_importer import SourceImporter

SHANGHAI = ZoneInfo('Asia/Shanghai')
CNINFO_QUERY = 'https://www.cninfo.com.cn/new/hisAnnouncement/query'
HKEX_QUERY = 'https://www1.hkexnews.hk/search/titleSearchServlet.do'
COMPANIES = {
    'CATL': ('300750', 'cninfo_catl_periodic.json', ('宁德时代新能源科技股份有限公司',)),
    'BYD': ('002594', 'cninfo_byd.json', ('比亚迪股份有限公司',)),
    'EVE': ('300014', 'cninfo_eve.json', ('惠州亿纬锂能股份有限公司',)),
    'GOTION': ('002074', 'cninfo_gotion.json', ('国轩高科股份有限公司',)),
    'CALB': ('03931', 'hkex_calb_filings.json', ('中創新航', '中创新航', 'CALB')),
}


def compact(text):
    return re.sub(r'\s+', '', text)


def candidates(discovery):
    selected = []
    for company, (code, filename, tokens) in COMPANIES.items():
        response_path = discovery / filename
        response = read_json(response_path)
        if company == 'CALB':
            rows = json.loads(response['result'])
            if response.get('hasNextRow'):
                raise ValueError('HKEX response is incomplete; archive all pages first')
        else:
            rows = response['announcements']
            if response.get('hasMore'):
                raise ValueError('CNInfo response is incomplete; archive all pages first')
        for row in rows:
            if company == 'CALB':
                if row['STOCK_CODE'] != code:
                    continue
                title = row['TITLE']
                annual = re.fullmatch(r'(2023|2024)年年度報告', title)
                interim = re.fullmatch(r'(2023|2024)年中期[報报][告]', title)
                results = title == '截至2025年6月30日止六個月之中期業績公告'
                if not (annual or interim or results):
                    continue
                year = int((annual or interim).group(1)) if not results else 2025
                published = datetime.strptime(row['DATE_TIME'], '%d/%m/%Y %H:%M').replace(tzinfo=SHANGHAI).isoformat()
                precision = 'time'
                url = urljoin('https://www1.hkexnews.hk', row['FILE_LINK'])
                reference_id = row['NEWS_ID']
                source_name = 'HKEXnews issuer disclosure'
                query_url = HKEX_QUERY
            else:
                if row['secCode'] != code:
                    continue
                title = row['announcementTitle']
                match = re.fullmatch(r'(2023|2024|2025)年(年度|半年度)报告(（更正后）)?', title)
                if not match or (match.group(1) == '2025' and match.group(2) == '年度'):
                    continue
                year = int(match.group(1))
                annual = match.group(2) == '年度'
                published = datetime.fromtimestamp(row['announcementTime'] / 1000, SHANGHAI).date().isoformat()
                precision = 'day'
                url = urljoin('https://static.cninfo.com.cn/', row['adjunctUrl'])
                if published not in row['adjunctUrl']:
                    raise ValueError('Disclosure timestamp and original path date disagree')
                reference_id = row['announcementId']
                source_name = 'CNInfo issuer disclosure'
                query_url = CNINFO_QUERY
            period = 'annual' if annual else 'half_year'
            selected.append({
                'company': company, 'code': code, 'title': title, 'year': year,
                'period': period, 'published_at': published, 'date_precision': precision,
                'url': url, 'disclosure_id': reference_id, 'source_name': source_name,
                'query_url': query_url, 'query_file': str(response_path),
                'query_sha256': file_hash(response_path), 'identity_tokens': tokens,
                'version': 'corrected' if '更正' in title else 'original',
            })
    # Corrected and original versions share document identity and count only once.
    # Preserve the archived response listing both, but choose the available revision.
    chosen = {}
    for row in selected:
        key = row['company'], row['year'], row['period']
        if key not in chosen or row['published_at'] > chosen[key]['published_at']:
            chosen[key] = row
    return sorted(chosen.values(), key=lambda r: (r['period'] != 'annual', r['company'], r['year']))


def acquire(candidate, discovery, importer):
    import pymupdf
    row = candidate
    host = urlparse(row['url']).hostname
    if host not in {'static.cninfo.com.cn', 'www1.hkexnews.hk'}:
        raise ValueError('Original URL is not an approved official disclosure host')
    document_id = f"{row['company']}_{row['year']}_{row['period']}"
    stem = f"{document_id}_{row['disclosure_id']}"
    downloads = discovery / 'original_downloads'
    downloads.mkdir(parents=True, exist_ok=True)
    path = downloads / (stem + '.pdf')
    result_path = downloads / (stem + '.acquisition.json')
    if path.exists() and not result_path.exists():
        raise ValueError('Unlogged existing download requires inspection before reuse')
    if result_path.exists():
        previous = read_json(result_path)
        if previous.get('original_sha256') != file_hash(path) or previous.get('url') != row['url']:
            raise ValueError('Previously acquired original was changed')
        collected = previous['collected_at']
    else:
        collected = datetime.now(SHANGHAI).isoformat()
        completed = subprocess.run([
            'curl.exe', '-L', '--fail', '--silent', '--show-error', '--max-time', '55',
            '-A', 'Mozilla/5.0', row['url'], '-o', str(path),
        ], capture_output=True, text=True, timeout=60)
        if completed.returncode:
            atomic_json(downloads / (stem + '.failure.json'), {
                'url': row['url'], 'exit_code': completed.returncode,
                'stderr': completed.stderr, 'attempted_at': collected,
            })
            raise RuntimeError('Original download failed; failure record retained')
    with pymupdf.open(path) as document:
        cover = '\n'.join(document[i].get_text() for i in range(min(8, len(document))))
        normalized = compact(cover)
        identities = [token for token in row['identity_tokens'] if compact(token) in normalized]
        if not identities or str(row['year']) not in normalized:
            raise ValueError('Original cover does not confirm issuer and reporting year')
        if not path.read_bytes().startswith(b'%PDF-') or len(document) < 2:
            raise ValueError('Original is not a readable multi-page PDF')
        pages = len(document)
        cover_excerpt = cover[:3500]
    assessment = {
        **{k: v for k, v in row.items() if k != 'identity_tokens'},
        'document_id': document_id, 'collected_at': collected,
        'original_sha256': file_hash(path), 'physical_pages': pages,
        'issuer_identity_matches': identities, 'cover_excerpt': cover_excerpt,
        'authenticity_method': 'Official disclosure metadata + actual PDF issuer/year identity + byte hash',
        'human_review': False,
    }
    if not result_path.exists():
        atomic_json(result_path, assessment)
    source = importer.import_file(path, {
        'document_id': document_id,
        'document_version': f"disclosure_{row['disclosure_id']}",
        'parent_document_id': None, 'source_document_key': document_id,
        'title': row['title'], 'source_type': 'annual_report' if row['period'] == 'annual' else 'interim_disclosure',
        'source_name': row['source_name'], 'source_url': row['url'], 'original_url': row['url'],
        'published_at': row['published_at'], 'date_precision': row['date_precision'],
        'collected_at': collected, 'company_ids': [row['company']], 'industry_id': 'battery',
        'media_type': 'application/pdf', 'source_status': 'validated', 'authenticity_status': 'verified',
        'license_note': 'Public issuer disclosure; issuer/source copyright retained. Local research archive; no redistribution licence inferred.',
        'content_period_start': f"{row['year']}-01-01",
        'content_period_end': f"{row['year']}-" + ('12-31' if row['period'] == 'annual' else '06-30'),
        'provenance_kind': 'original',
    })
    return source, assessment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--discovery-dir', type=Path, required=True)
    parser.add_argument('--data-root', type=Path, required=True)
    parser.add_argument('--batch', choices=['annual', 'remaining', 'all'], required=True)
    args = parser.parse_args()
    rows = candidates(args.discovery_dir)
    if len(rows) != 25:
        raise ValueError('Expected exactly five independent reporting documents per issuer')
    chosen = [r for r in rows if args.batch == 'all' or (r['period'] == 'annual') == (args.batch == 'annual')]
    importer = SourceImporter(args.data_root)
    sources, assessments = [], []
    for row in chosen:
        source, assessment = acquire(row, args.discovery_dir, importer)
        sources.append(source.to_dict())
        assessments.append(assessment)
        print(json.dumps({'document_id': source.document_id, 'pages': assessment['physical_pages'], 'status': 'archived_verified_identity'}, ensure_ascii=False), flush=True)
    atomic_json(args.discovery_dir / f'{args.batch}_acquisition.json', {
        'schema_version': '2.0.0', 'documents': sources, 'assessments': assessments,
        'count': len(sources), 'financial_values_verified': 0,
    })
    if args.batch in {'remaining', 'all'}:
        if args.batch == 'remaining':
            sources = read_json(args.discovery_dir / 'annual_acquisition.json')['documents'] + sources
        atomic_json(args.data_root / 'manifests/battery_sources_v1.json', {'schema_version': '2.0.0', 'documents': sources})
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
