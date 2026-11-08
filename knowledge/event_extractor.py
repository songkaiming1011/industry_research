"""Dated event candidates from real disclosure sentences.

An event needs a subject company, an explicit calendar date in the sentence and
a typed trigger. Planned events stay planned; impact direction is uncertain
unless the program has an explicit basis, which this version never claims.
"""
from __future__ import annotations

import hashlib
import re

from industry_core.date_policy import iso_instant, publication_available
from industry_core.run_context import canonical_bytes
from industry_core.schemas import Event

from .entity_linker import find_mentions
from .relation_extractor import detect_modality, _is_reference_only
from .text_normalize import simplify

EVENT_EXTRACTOR_VERSION = 'battery-event-rules-v3-policy-and-nine-types'

# Ordered: the first matching trigger types the event.
TRIGGERS = (
    ('policy_release', r'(?:强制性国家标准|国家标准|指导意见|管理办法|实施方案)[^。；]{0,40}?(?:发布|实施|印发)'),
    ('financing_mna', r'(?:收购|并购|定向增发|非公开发行|募集资金|增资|入股|发行股票|发行H股|配售)'),
    ('earnings_change', r'(?:营业收入|净利润|业绩)[^。；]{0,16}(?:增长|下降|下滑|扭亏|亏损|预增|预减)'),
    ('price_change', r'(?:价格|售价|报价)[^。；]{0,12}(?:上涨|下跌|上调|下调|下降|提高|降低)'),
    ('technology_route', r'(?:技术路线|技术路径)[^。；]{0,16}(?:转向|切换|采用|调整|变更)'),
    ('customer_cooperation', r'(?:定点函|采购协议|供货协议|战略合作|合作协议|主采购协议|签署了|签订了)'),
    ('capacity_expansion', r'(?:投资建设|建成投产|开工建设|正式投产|竣工投产|产能|生产基地|工厂)'),
    ('new_product', r'(?:发布|推出|首发|下线|量产)'),
    ('litigation_penalty', r'(?:诉讼|仲裁|处罚|立案)'),
)
_DATE = re.compile(r'(?P<y>20\d{2})\s*年\s*(?P<m>\d{1,2})\s*月\s*(?P<d>\d{1,2})\s*日')
# Period ends and agreement terms are dates, but not the time an event happened.
_NON_EVENT_PREFIX = ('截至', '截止', '至', '于报告期末')
_NON_EVENT_SUFFIX = ('止', '前', '期间', '的估值', '余额')
_GOVERNMENT = r'(?:人民政府|管委会|市政府|州政府|省政府)'


def _event_date(simple):
    """The single dated occurrence in a sentence, or None if dates are ambiguous."""
    usable = []
    for match in _DATE.finditer(simple):
        before = simple[max(0, match.start() - 4):match.start()]
        after = simple[match.end():match.end() + 4]
        if any(before.endswith(p) for p in _NON_EVENT_PREFIX) or any(after.startswith(s) for s in _NON_EVENT_SUFFIX):
            continue
        usable.append(match)
    return usable[0] if len(usable) == 1 else None


def _clause(simple, start, end):
    left = max(simple.rfind(c, 0, start) for c in '，,。；;') + 1
    rights = [i for i in (simple.find(c, end) for c in '，,。；;') if i != -1]
    return simple[left:min(rights) if rights else len(simple)]


def _stable_id(prefix, value):
    return prefix + hashlib.sha256(canonical_bytes(value)).hexdigest()[:28]


def extract_events(sentences, dictionary, *, issuer_by_document, sources_by_version, chunks_by_id, run_id, mapping_by_sentence=None):
    events, evidence_rows = {}, []
    for sentence in sentences:
        chunk = chunks_by_id[sentence['chunk_id']]
        if chunk.get('is_table'):
            continue
        simple = simplify(sentence['text'])
        if _is_reference_only(simple):
            continue
        match = _event_date(simple)
        if match is None:
            # No date, or several dates whose roles are unclear: no event.
            continue
        trigger = next(((name, found) for name, pattern in TRIGGERS for found in [re.search(pattern, simple)] if found), None)
        if trigger is None:
            continue
        event_type, trigger_match = trigger
        if event_type == 'customer_cooperation' and re.search(_GOVERNMENT, simple):
            # A government framework agreement is not a customer relationship.
            if not re.search(r'(?:项目|产能|基地|产业园)', simple):
                continue
            event_type = 'capacity_expansion'
        source = sources_by_version[(sentence['document_id'], sentence['document_version'])]
        issuer = issuer_by_document[sentence['document_id']]
        mentions, _ = find_mentions(sentence['text'], dictionary, issuer_id=issuer,
                                    mapping_decisions=(mapping_by_sentence or {}).get(sentence['sentence_id']))
        companies = [m['entity_id'] for m in mentions if m['entity_type'] == 'company']
        policies = sorted({m['entity_id'] for m in mentions if m['entity_type'] == 'policy'})
        if issuer is not None and issuer not in companies:
            continue
        subjects = (issuer,) if issuer is not None else tuple(policies if event_type == 'policy_release' and policies else sorted(set(companies)))
        if not subjects:
            continue
        try:
            day = f"{int(match['y']):04d}-{int(match['m']):02d}-{int(match['d']):02d}"
            iso_instant(day, 'day')
        except Exception:
            continue
        available = publication_available(source.published_at, source.date_precision)
        # Modality from the date through the trigger clause: "on <date>, plans to build"
        # is planned, while a later unrelated clause does not change a signing.
        modality = detect_modality(_clause(simple, min(match.start(), trigger_match.start()), max(match.end(), trigger_match.end())))
        if event_type in {'earnings_change', 'price_change', 'technology_route'} and re.search(
                r'(?:未|没有|并非|不再)[^。；，]{0,18}(?:增长|下降|下滑|扭亏|亏损|预增|预减|上涨|下跌|上调|下调|提高|降低|转向|切换|采用|调整|变更)',
                _clause(simple, min(match.start(), trigger_match.start()), max(match.end(), trigger_match.end()))):
            modality = 'negated'
        if modality == 'negated':
            continue
        status = 'planned' if modality in {'planned', 'conditional'} else 'occurred'
        if status == 'occurred' and iso_instant(day, 'day') > available.isoformat():
            status = 'planned'
        evidence_id = _stable_id('evidence_', [source.document_id, source.document_version, sentence['sentence_id']])
        affected = sorted(({c for c in companies if c not in subjects} | {m['entity_id'] for m in mentions if m['entity_type'] in {'product', 'region', 'industry'}}) - set(subjects))
        # The same dated fact restated in later filings merges into one event.
        event_id = _stable_id('event_', [event_type, issuer if issuer is not None else subjects, day, affected])
        record = events.get(event_id)
        if record is None:
            events[event_id] = {'event_id': event_id, 'event_type': event_type, 'event_time': day, 'time_precision': 'day', 'available': available, 'subject_ids': subjects, 'affected_ids': tuple(affected), 'evidence_ids': {evidence_id}, 'status': status}
        else:
            record['evidence_ids'].add(evidence_id)
            record['available'] = min(record['available'], available)
            if status == 'occurred':
                record['status'] = 'occurred'
        evidence_rows.append({'evidence_id': evidence_id, 'event_id': event_id, 'run_id': run_id, 'evidence_kind': 'event', 'sentence_id': sentence['sentence_id'], 'chunk_id': sentence['chunk_id'], 'document_id': source.document_id, 'document_version': source.document_version, 'text': sentence['text']})
    from .source_context import document_policy_ids
    for source in sources_by_version.values():
        policies = document_policy_ids(source, dictionary)
        if len(policies) != 1 or source.date_precision == 'unknown' or source.published_at is None:
            continue
        supporting = [s for s in sentences if (s['document_id'], s['document_version']) == (source.document_id, source.document_version)
                      and not chunks_by_id[s['chunk_id']].get('is_table')]
        if not supporting:
            continue
        quote = next((s for s in supporting if policies[0] in {m['entity_id'] for m in find_mentions(s['text'], dictionary)[0]}), supporting[0])
        available = publication_available(source.published_at, source.date_precision)
        eid = _stable_id('evidence_', [source.document_id, source.document_version, quote['sentence_id'], 'public_availability'])
        event_id = _stable_id('event_', ['policy_release', policies, source.published_at, source.document_id])
        events[event_id] = {'event_type': 'policy_release', 'event_time': source.published_at, 'time_precision': source.date_precision,
                            'available': available, 'subject_ids': tuple(policies), 'affected_ids': (), 'evidence_ids': {eid}, 'status': 'occurred'}
        evidence_rows.append({'evidence_id': eid, 'event_id': event_id, 'run_id': run_id, 'evidence_kind': 'event',
                              'sentence_id': quote['sentence_id'], 'chunk_id': quote['chunk_id'], 'document_id': source.document_id,
                              'document_version': source.document_version, 'text': quote['text'], 'source_title': source.title,
                              'date_basis': 'source_publication_not_enactment_or_effective_date'})
    result = []
    for event_id in sorted(events):
        row = events[event_id]
        result.append(Event(
            event_id=event_id, event_type=row['event_type'], event_time=row['event_time'],
            time_precision=row.get('time_precision', 'day'), available_at=iso_instant(row['available']),
            subject_ids=row['subject_ids'], affected_ids=row['affected_ids'], polarity='uncertain',
            evidence_ids=tuple(sorted(row['evidence_ids'])), status=row['status'],
            review_status='candidate', extractor_version=EVENT_EXTRACTOR_VERSION,
        ))
    return result, evidence_rows
