"""Issuer context is distinct from public-source associations and explicit policy effects."""
import re

ISSUER_SOURCE_TYPES = frozenset({'annual_report', 'interim_disclosure', 'quarterly_report', 'issuer_announcement'})
PUBLIC_POLICY_TYPES = frozenset({'policy', 'policy_document', 'government_policy', 'industry_policy'})


def document_policy_ids(source, dictionary):
    from .entity_linker import find_mentions
    if source.source_type not in PUBLIC_POLICY_TYPES:
        return []
    return sorted({m['entity_id'] for m in find_mentions(source.title, dictionary)[0] if m['entity_type'] == 'policy'})


def policy_candidates(sentence, dictionary, source, chunk, *, mapping_decisions=None):
    from .entity_linker import find_mentions
    from .relation_extractor import detect_modality, _structural_problem
    if chunk.get('is_table'):
        return [], []
    mentions, _ = find_mentions(sentence['text'], dictionary, mapping_decisions=mapping_decisions)
    context_ids = document_policy_ids(source, dictionary)
    if (not any(m['entity_type'] == 'policy' for m in mentions) and len(context_ids) == 1
            and re.search(r'本(?:办法|方案|标准|意见|公告|规定)', sentence['text'])):
        mentions.append({'entity_id': context_ids[0], 'entity_type': 'policy', 'char_start': 0, 'char_end': 0,
                         'surface': source.title, 'method': 'exact_document_title_context'})
    candidates, isolated = [], []
    for policy in [m for m in mentions if m['entity_type'] == 'policy']:
        for target in [m for m in mentions if m['entity_type'] in {'company', 'industry', 'product'} and m['char_start'] > policy['char_end']]:
            between = sentence['text'][policy['char_end']:target['char_start']]
            if not re.search(r'影响|适用于|约束|规范', between) or re.search(r'[。；;]', between) or len(between) > 45:
                continue
            text = sentence['text'][policy['char_start']:target['char_end']]
            modality = detect_modality(text)
            if re.search(r'(?:不|未|并非)(?:适用|影响|约束|规范)', text):
                modality = 'negated'
            row = {'rule_id': 'explicit_policy_effect_v1', 'relation_type': 'AFFECTS', 'subject_id': policy['entity_id'],
                   'object_id': target['entity_id'], 'modality': modality, 'rule_confidence': 0.7,
                   'sentence_id': sentence['sentence_id'], 'chunk_id': chunk['chunk_id'], 'document_id': source.document_id,
                   'document_version': source.document_version, 'evidence_text': sentence['text'],
                   'subject_surface': [policy['surface']], 'object_surface': target['surface'],
                   'subject_method': policy['method'], 'object_method': target['method']}
            problem = _structural_problem(row, dictionary)
            if problem or modality == 'negated':
                isolated.append({**row, 'isolation_reason': problem or 'negated_statement'})
            else:
                candidates.append(row)
    return candidates, isolated


def event_scope(event, evidence, sources, companies, entity_types):
    explicit = set(event['subject_ids']) | set(event.get('affected_ids', ()))
    if explicit & set(companies):
        return True, '原文明确提及的主体/对象'
    public = any(sources.get((e['document_id'], e['document_version']), {}).get('source_type') in PUBLIC_POLICY_TYPES
                 for eid in event['evidence_ids'] if (e := evidence.get(eid)) is not None)
    if event['event_type'] == 'policy_release' and public and any(entity_types.get(e) == 'policy' for e in event['subject_ids']):
        return True, '行业政策背景；未据此认定影响全部研究公司'
    return False, '不在所选事实范围'
