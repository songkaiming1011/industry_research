"""
关系抽取器
负责从文档片段中抽取结构化关系
"""
from typing import Dict, List, Optional
import pandas as pd
from pathlib import Path
import hashlib
import json

from .relation_patterns import CONDITION_CUES, NEGATION_CUES, PLAN_CUES


class RelationExtractor:
    """关系抽取器"""

    def __init__(
        self,
        entity_dictionary,
        relation_patterns,
        entity_linker,
        data_dir: str = "data/industry"
    ):
        """
        初始化关系抽取器

        Args:
            entity_dictionary: 实体词典
            relation_patterns: 关系模式
            entity_linker: 实体链接器
            data_dir: 数据目录
        """
        self.dictionary = entity_dictionary
        self.patterns = relation_patterns
        self.linker = entity_linker
        self.data_dir = Path(data_dir)
        self.processed_dir = self.data_dir / "processed"

    def extract_relations_from_chunks(
        self,
        chunks_df: pd.DataFrame
    ) -> pd.DataFrame:
        """
        从所有文档片段中抽取关系

        Args:
            chunks_df: 文档片段DataFrame

        Returns:
            关系DataFrame
        """
        all_relations = []

        for idx, chunk in chunks_df.iterrows():
            chunk_dict = chunk.to_dict()

            # 使用规则模式抽取
            relations = self.patterns.extract_relations_from_chunk(
                chunk_dict,
                self.dictionary
            )

            all_relations.extend(relations)

        # 转换为DataFrame
        if all_relations:
            relations_df = pd.DataFrame(all_relations)
        else:
            # 创建空DataFrame但包含所有列
            relations_df = pd.DataFrame(columns=[
                'relation_type', 'subject_id', 'subject_name', 'subject_type',
                'object_id', 'object_name', 'object_type', 'confidence',
                'evidence_text', 'evidence_chunk_id', 'evidence_document_id',
                'evidence_page', 'extraction_method', 'status'
            ])

        return relations_df

    def merge_duplicate_relations(self, relations_df: pd.DataFrame) -> pd.DataFrame:
        """
        合并重复关系

        Args:
            relations_df: 关系DataFrame

        Returns:
            去重后的关系DataFrame
        """
        if len(relations_df) == 0:
            return relations_df

        # 创建关系签名用于去重
        relations_df['relation_signature'] = relations_df.apply(
            lambda row: self._create_relation_signature(
                row['relation_type'],
                row['subject_id'],
                row['object_id']
            ),
            axis=1
        )

        # 按签名分组合并
        merged_relations = []

        for signature, group in relations_df.groupby('relation_signature'):
            # 保留置信度最高的
            best_relation = group.loc[group['confidence'].idxmax()].to_dict()

            # 收集所有证据
            evidences = []
            for _, row in group.iterrows():
                evidences.append({
                    'text': row['evidence_text'],
                    'chunk_id': row['evidence_chunk_id'],
                    'document_id': row['evidence_document_id'],
                    'page': row['evidence_page'],
                    'confidence': row['confidence']
                })

            best_relation['evidences'] = json.dumps(evidences, ensure_ascii=False)
            best_relation['evidence_count'] = len(evidences)

            # 更新置信度（多个证据增强置信度）
            if len(evidences) > 1:
                best_relation['confidence'] = min(
                    1.0,
                    best_relation['confidence'] * (1 + 0.1 * (len(evidences) - 1))
                )

            merged_relations.append(best_relation)

        merged_df = pd.DataFrame(merged_relations)

        # 移除临时列
        if 'relation_signature' in merged_df.columns:
            merged_df = merged_df.drop(columns=['relation_signature'])

        return merged_df

    def _create_relation_signature(
        self,
        relation_type: str,
        subject_id: str,
        object_id: str
    ) -> str:
        """
        创建关系签名用于去重

        Args:
            relation_type: 关系类型
            subject_id: 主体ID
            object_id: 客体ID

        Returns:
            关系签名
        """
        # 对于无向关系，规范化主客体顺序
        if relation_type in ['competitor', 'partner']:
            if subject_id > object_id:
                subject_id, object_id = object_id, subject_id

        signature = f"{relation_type}::{subject_id}::{object_id}"
        return signature

    def validate_relation(self, relation: Dict) -> Dict:
        """
        验证关系是否符合Schema

        Args:
            relation: 关系字典

        Returns:
            验证结果 {'valid': bool, 'errors': []}
        """
        schema = self.patterns.get_relation_schema()
        required_fields = schema['required']

        errors = []

        # 检查必需字段
        for field in required_fields:
            if field not in relation or not relation[field]:
                errors.append(f"缺少必需字段: {field}")

        # 检查关系类型
        if 'relation_type' in relation:
            valid_types = schema['properties']['relation_type']['enum']
            if relation['relation_type'] not in valid_types:
                errors.append(f"无效的关系类型: {relation['relation_type']}")

        # 检查置信度范围
        if 'confidence' in relation:
            conf = relation['confidence']
            if not (0 <= conf <= 1):
                errors.append(f"置信度超出范围 [0,1]: {conf}")

        return {
            'valid': len(errors) == 0,
            'errors': errors
        }

    def filter_relations(
        self,
        relations_df: pd.DataFrame,
        min_confidence: float = 0.7,
        relation_types: List[str] = None,
        status: List[str] = None
    ) -> pd.DataFrame:
        """
        过滤关系

        Args:
            relations_df: 关系DataFrame
            min_confidence: 最小置信度
            relation_types: 关系类型过滤
            status: 状态过滤

        Returns:
            过滤后的DataFrame
        """
        filtered = relations_df.copy()

        # 置信度过滤
        filtered = filtered[filtered['confidence'] >= min_confidence]

        # 关系类型过滤
        if relation_types:
            filtered = filtered[filtered['relation_type'].isin(relation_types)]

        # 状态过滤
        if status:
            filtered = filtered[filtered['status'].isin(status)]

        return filtered

    def save_relations(
        self,
        relations_df: pd.DataFrame,
        filename: str = "relations_candidates.parquet"
    ) -> str:
        """
        保存关系到文件

        Args:
            relations_df: 关系DataFrame
            filename: 文件名

        Returns:
            保存的文件路径
        """
        self.processed_dir.mkdir(parents=True, exist_ok=True)
        file_path = self.processed_dir / filename

        relations_df.to_parquet(file_path, index=False)

        return str(file_path)

    def load_relations(
        self,
        filename: str = "relations_candidates.parquet"
    ) -> pd.DataFrame:
        """
        加载关系

        Args:
            filename: 文件名

        Returns:
            关系DataFrame
        """
        file_path = self.processed_dir / filename

        if not file_path.exists():
            raise FileNotFoundError(f"关系文件不存在: {file_path}")

        return pd.read_parquet(file_path)

    def get_relation_statistics(self, relations_df: pd.DataFrame) -> Dict:
        """
        获取关系统计信息

        Args:
            relations_df: 关系DataFrame

        Returns:
            统计信息字典
        """
        if len(relations_df) == 0:
            return {
                'total_relations': 0,
                'by_type': {},
                'by_status': {},
                'avg_confidence': 0,
                'unique_subjects': 0,
                'unique_objects': 0
            }

        stats = {
            'total_relations': len(relations_df),
            'by_type': relations_df['relation_type'].value_counts().to_dict(),
            'by_status': relations_df['status'].value_counts().to_dict(),
            'avg_confidence': float(relations_df['confidence'].mean()),
            'min_confidence': float(relations_df['confidence'].min()),
            'max_confidence': float(relations_df['confidence'].max()),
            'unique_subjects': relations_df['subject_id'].nunique(),
            'unique_objects': relations_df['object_id'].nunique(),
            'with_evidence': relations_df['evidence_text'].notna().sum()
        }

        return stats


EXTRACTOR_VERSION = 'battery-rule-extractor-v1'
LLM_CANDIDATE_SCHEMA_VERSION = 'llm-relation-candidate-v1'
LLM_REQUIRED_FIELDS = ('subject_id', 'relation_type', 'object_id', 'evidence_sentence_id', 'evidence_text', 'confidence')
# Type constraints keep each relation's subject/object semantics explicit.
TYPE_CONSTRAINTS = {
    'SERVES': ({'company'}, {'company'}),
    'SUPPLIES': ({'company'}, {'company', 'product'}),
    'COOPERATES_WITH': ({'company'}, {'company'}),
    'COMPETES_WITH': ({'company'}, {'company'}),
    'INVESTS_IN': ({'company'}, {'company'}),
    'PRODUCES': ({'company'}, {'product'}),
    'LOCATED_IN': ({'company'}, {'region'}),
    'HAS_RISK': ({'company'}, {'risk'}),
    'BELONGS_TO': ({'company', 'product'}, {'industry'}),
    'AFFECTS': ({'policy'}, {'company', 'industry', 'product'}),
}
SYMMETRIC = frozenset({'COOPERATES_WITH', 'COMPETES_WITH'})
# Mention methods that name an entity explicitly in the evidence sentence.
DIRECT_METHODS = frozenset({'exact_alias', 'subsidiary_alias', 'enumeration_context', 'context_pattern'})
# Source quality from the original plan (8.1). Issuer disclosures are 1.0.
SOURCE_QUALITY = {'annual_report': 1.0, 'interim_disclosure': 1.0, 'announcement': 1.0, 'policy': 1.0, 'company_website': 0.9, 'industry_association': 0.85, 'media': 0.75}


def _stable_id(prefix, value):
    from industry_core.run_context import canonical_bytes
    return prefix + hashlib.sha256(canonical_bytes(value)).hexdigest()[:28]


def detect_modality(text):
    """Return negated/conditional/planned/asserted for the clause around a match."""
    if any(cue in text for cue in NEGATION_CUES):
        return 'negated'
    if any(cue in text for cue in CONDITION_CUES):
        return 'conditional'
    if any(cue in text for cue in PLAN_CUES):
        return 'planned'
    return 'asserted'


def independence_key(source):
    """Filings by the same issuer are one origin, not independent cross-support."""
    return (source.source_name, tuple(sorted(source.company_ids)))


def _placeholder_sentence(normalized, mentions, issuer_id, dictionary):
    """Replace standard mentions by typed placeholders; keep a slot table."""
    pieces, slots, cursor = [], [], 0
    for mention in mentions:
        start, end = mention['norm_start'], mention['norm_end']
        if start < cursor:
            continue
        entity_type = mention['entity_type']
        if entity_type == 'company':
            code = 'S' if mention['entity_id'] == issuer_id else ('C' if dictionary.is_research_company(mention['entity_id']) else 'O')
        else:
            code = {'product': 'P', 'region': 'R', 'risk': 'K', 'industry': 'I', 'policy': 'Y'}[entity_type]
        pieces.append(normalized[cursor:start])
        pieces.append(f'\x01{code}{len(slots)}\x02')
        slots.append(mention)
        cursor = end
    pieces.append(normalized[cursor:])
    return ''.join(pieces), slots


def _slot_indexes(fragment):
    import re
    return [int(n) for n in re.findall(r'\x01[A-Z](\d+)\x02', fragment)]


def _product_run(template, start, slots):
    """Products listed from the first match until a sentence end or a non-production cue."""
    import re
    from .relation_patterns import PRODUCT_LIST_STOPS
    collected, previous_end = [], None
    for match in re.finditer(r'\x01([A-Z])(\d+)\x02', template[start:]):
        gap = template[start + previous_end:start + match.start()] if previous_end is not None else ''
        if '。' in gap or '；' in gap or any(stop in gap for stop in PRODUCT_LIST_STOPS):
            break
        previous_end = match.end()
        if match.group(1) == 'P':
            collected.append(int(match.group(2)))
    return collected


def _clause_bounds(normalized, start, end):
    """Expand to the enclosing clause for modality cues (comma level)."""
    left = max(normalized.rfind(c, 0, start) for c in '，,。；;') + 1
    rights = [normalized.find(c, end) for c in '，,。；;']
    rights = [r for r in rights if r != -1]
    right = min(rights) if rights else len(normalized)
    return left, right


def _is_reference_only(normalized):
    """Cross-references to other filings restate a title, not a fact."""
    import re
    return bool(re.search(r'(?:具体内容详见|详见公司于|详见本公司|详情请参阅|请参阅本公司|详情请见|详见巨潮资讯网)', normalized))


def extract_sentence_candidates(sentence, dictionary, rules, *, issuer_id, source, chunk, mapping_decisions=None):
    """Rule candidates for one evidence sentence. Returns (relations, isolated)."""
    import re
    from .entity_linker import find_mentions
    from .text_normalize import normalize
    text = sentence['text']
    mentions, _ = find_mentions(text, dictionary, issuer_id=issuer_id, mapping_decisions=mapping_decisions)
    if not mentions:
        return [], []
    normalized, _ = normalize(text)
    if chunk.get('is_table'):
        # Table rows (R&D projects, related-party ledgers) are not relation statements.
        return [], []
    if _is_reference_only(normalized):
        return [], []
    template, slots = _placeholder_sentence(normalized, mentions, issuer_id, dictionary)
    candidates, isolated = [], []
    for rule in rules:
        for match in rule['regex'].finditer(template):
            groups = match.groupdict()
            if rule.get('issuer_subject') or groups.get('S') is None:
                if issuer_id is None:
                    continue
                subject_slots = []
                subject_id = issuer_id
            else:
                subject_slots = _slot_indexes(groups['S'])
                subject_id = slots[subject_slots[0]]['entity_id']
            object_fragment = groups.get('L') or groups.get('O') or groups.get('P') or groups.get('R')
            if object_fragment is None:
                continue
            if rule.get('all_products'):
                object_slots = _product_run(template, match.start('P'), slots)
            else:
                object_slots = _slot_indexes(object_fragment)
            for slot in object_slots:
                object_id = slots[slot]['entity_id']
                relation_subject, relation_object = (object_id, subject_id) if rule.get('reverse') else (subject_id, object_id)
                # Placeholder offsets are approximate; the modality check uses the
                # normalized clause that holds both entities.
                span_mentions = [slots[i] for i in subject_slots] + [slots[slot]]
                lo = min(m['norm_start'] for m in span_mentions)
                hi = max(m['norm_end'] for m in span_mentions)
                left, right = _clause_bounds(normalized, lo, hi)
                clause = normalized[min(left, lo):max(right, hi)]
                modality = detect_modality(clause)
                record = {
                    'rule_id': rule['rule_id'], 'relation_type': rule['relation_type'],
                    'subject_id': relation_subject, 'object_id': relation_object, 'modality': modality,
                    'rule_confidence': rule['confidence'], 'sentence_id': sentence['sentence_id'],
                    'chunk_id': chunk['chunk_id'], 'document_id': source.document_id,
                    'document_version': source.document_version, 'evidence_text': text,
                    'subject_surface': [slots[i]['surface'] for i in subject_slots] or ['(issuer self-reference)'],
                    'object_surface': slots[slot]['surface'],
                    'subject_method': slots[subject_slots[0]]['method'] if subject_slots else 'document_issuer',
                    'object_method': slots[slot]['method'],
                }
                problem = _structural_problem(record, dictionary)
                if problem:
                    isolated.append({**record, 'isolation_reason': problem})
                elif modality == 'negated':
                    isolated.append({**record, 'isolation_reason': 'negated_statement'})
                else:
                    candidates.append(record)
    # An explicit customer reading supersedes the generic cooperation reading
    # of the same pair in the same sentence.
    customers = {(c['subject_id'], c['object_id']) for c in candidates if c['relation_type'] == 'SERVES'}
    kept = []
    seen = set()
    for c in candidates:
        if c['relation_type'] == 'COOPERATES_WITH' and (c['subject_id'], c['object_id']) in customers:
            continue
        key = (c['relation_type'], c['subject_id'], c['object_id'], c['modality'])
        if key in seen:
            continue
        seen.add(key)
        kept.append(c)
    return kept, isolated


def _structural_problem(record, dictionary):
    from industry_core.schemas import RELATION_TYPES
    if record['relation_type'] not in RELATION_TYPES:
        return 'illegal_relation_type'
    if record['subject_id'] not in dictionary.entities or record['object_id'] not in dictionary.entities:
        return 'unknown_entity'
    if record['subject_id'] == record['object_id']:
        return 'self_relation'
    allowed_subject, allowed_object = TYPE_CONSTRAINTS[record['relation_type']]
    if dictionary.entity_type(record['subject_id']) not in allowed_subject or dictionary.entity_type(record['object_id']) not in allowed_object:
        return 'entity_type_constraint'
    return None


def extract_risk_candidates(chunks, dictionary, *, issuer_id, source):
    """HAS_RISK from the issuer's own risk section headings, with the heading as evidence."""
    import re
    from .relation_patterns import RISK_HEADING, RISK_SECTION_START
    from .text_normalize import simplify
    heading = re.compile(RISK_HEADING)
    start = re.compile(RISK_SECTION_START)
    candidates, active, remaining = [], False, 0
    for chunk in chunks:
        for line_no, line in enumerate(chunk['text'].split('\n')):
            simple = simplify(line).strip()
            if start.search(simple) and len(simple) <= 30:
                active, remaining = True, 40
                continue
            if not active:
                continue
            remaining -= 1
            if remaining <= 0:
                active = False
                continue
            match = heading.match(simple)
            if not match:
                continue
            risk_id = dictionary.match_risk_heading(match.group('name'))
            if risk_id is None:
                continue
            candidates.append({
                'rule_id': 'has_risk_section_heading', 'relation_type': 'HAS_RISK', 'subject_id': issuer_id,
                'object_id': risk_id, 'modality': 'asserted', 'rule_confidence': 0.9,
                'sentence_id': _stable_id('heading_', [chunk['chunk_id'], line_no, line]),
                'chunk_id': chunk['chunk_id'], 'document_id': source.document_id,
                'document_version': source.document_version, 'evidence_text': line.strip(),
                'subject_surface': ['(issuer risk section)'], 'object_surface': match.group('name'),
                'subject_method': 'document_issuer', 'object_method': 'risk_heading',
            })
    return candidates


def validate_llm_candidate(raw, dictionary, sentences_by_id):
    """LLM output enters the candidate pool only if every structural check passes."""
    from industry_core.schemas import RELATION_TYPES
    if not isinstance(raw, dict):
        return None, 'not_an_object'
    missing = [field for field in LLM_REQUIRED_FIELDS if field not in raw]
    if missing:
        return None, 'schema_missing_fields'
    if set(raw) - set(LLM_REQUIRED_FIELDS) - {'event_date', 'note'}:
        return None, 'schema_unknown_fields'
    if raw['relation_type'] not in RELATION_TYPES:
        return None, 'illegal_relation_type'
    confidence = raw['confidence']
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
        return None, 'invalid_confidence'
    sentence = sentences_by_id.get(raw['evidence_sentence_id'])
    if sentence is None:
        return None, 'unknown_evidence_id'
    if raw['evidence_text'] != sentence['text']:
        return None, 'evidence_text_mismatch'
    for role in ('subject_id', 'object_id'):
        if raw[role] not in dictionary.entities:
            return None, 'unknown_entity'
    from .entity_linker import find_mentions
    present = {m['entity_id'] for m in find_mentions(sentence['text'], dictionary)[0]}
    if raw['subject_id'] not in present or raw['object_id'] not in present:
        return None, 'entity_not_in_evidence'
    record = {'relation_type': raw['relation_type'], 'subject_id': raw['subject_id'], 'object_id': raw['object_id']}
    problem = _structural_problem(record, dictionary)
    if problem:
        return None, problem
    return {**record, 'rule_id': 'llm_candidate', 'modality': detect_modality(sentence['text']), 'rule_confidence': float(confidence), 'sentence_id': sentence['sentence_id'], 'chunk_id': sentence['chunk_id'], 'document_id': sentence['document_id'], 'document_version': sentence['document_version'], 'evidence_text': sentence['text'], 'subject_surface': [], 'object_surface': '', 'subject_method': 'llm', 'object_method': 'llm'}, None


def relation_identity(relation_type, subject_id, object_id):
    if relation_type in SYMMETRIC and subject_id > object_id:
        subject_id, object_id = object_id, subject_id
    return relation_type, subject_id, object_id


def merge_candidates(records, sources_by_version, *, run_id):
    """One relation per (type, subject, object, modality); every evidence retained.

    Independent support is counted by distinct source documents. Repeated
    sentences in one document (or the same filing re-disclosed) do not add
    cross-source support.
    """
    from industry_core.date_policy import iso_instant, publication_available
    from industry_core.schemas import Relation
    groups = {}
    for record in records:
        relation_type, subject_id, object_id = relation_identity(record['relation_type'], record['subject_id'], record['object_id'])
        key = (relation_type, subject_id, object_id, record['modality'])
        groups.setdefault(key, []).append(record)
    relations, evidence_rows = [], []
    for (relation_type, subject_id, object_id, modality), rows in sorted(groups.items()):
        rows = sorted(rows, key=lambda r: (r['document_id'], r['sentence_id'], r['rule_id']))
        evidence = {}
        for row in rows:
            evidence_id = _stable_id('evidence_', [row['document_id'], row['document_version'], row['sentence_id']])
            if evidence_id not in evidence:
                evidence[evidence_id] = row
        supporting = [sources_by_version[(r['document_id'], r['document_version'])] for r in evidence.values()]
        available = min(publication_available(s.published_at, s.date_precision) for s in supporting)
        origins = {independence_key(s) for s in supporting}
        source_quality = max(SOURCE_QUALITY.get(s.source_type, 0.5) for s in supporting)
        extraction = max(r['rule_confidence'] for r in evidence.values())
        cross_source = min(1.0, (len(origins) - 1) / 2) if len(origins) > 1 else 0.0
        components = {
            'extraction_confidence': extraction, 'source_quality': source_quality,
            'evidence_completeness': 1.0, 'cross_source_support': cross_source,
            'temporal_consistency': 1.0,
        }
        # Plan 8.3 fusion weights.
        confidence = round(0.30 * extraction + 0.25 * source_quality + 0.20 * 1.0 + 0.15 * cross_source + 0.10 * 1.0, 6)
        relation_id = _stable_id('relation_', [relation_type, subject_id, object_id, modality])
        relation = Relation(
            relation_id=relation_id, subject_id=subject_id, relation_type=relation_type, object_id=object_id,
            valid_from=None, valid_to=None, available_at=iso_instant(available),
            evidence_ids=tuple(sorted(evidence)), evidence_document_versions={r['document_id']: r['document_version'] for r in evidence.values()},
            confidence=min(confidence, 1.0), confidence_components=components,
            extractor_version=EXTRACTOR_VERSION, review_status='candidate', review_record_ids=(),
            # Direct only if some evidence names both parties in the sentence.
            inference_kind='direct' if any(r['subject_method'] in DIRECT_METHODS and r['object_method'] in DIRECT_METHODS for r in evidence.values()) else 'contextual',
            modality=modality, rule_ids=tuple(sorted({r['rule_id'] for r in evidence.values()})),
        )
        relations.append(relation)
        for evidence_id, row in sorted(evidence.items()):
            evidence_rows.append({'evidence_id': evidence_id, 'relation_id': relation_id, 'run_id': run_id, 'evidence_kind': 'relation', 'sentence_id': row['sentence_id'], 'chunk_id': row['chunk_id'], 'document_id': row['document_id'], 'document_version': row['document_version'], 'text': row['evidence_text'], 'rule_id': row['rule_id'], 'subject_surface': row['subject_surface'], 'object_surface': row['object_surface'], 'subject_method': row['subject_method'], 'object_method': row['object_method']})
    return relations, evidence_rows


def infer_share_competition(records, dictionary, sources_by_version, *, run_id):
    """Inferred COMPETES_WITH between research companies ranked in the same market.

    Each company's own ranking sentence is an input signal; the pair is an
    explicit program inference, never presented as a stated rivalry.
    """
    from industry_core.date_policy import iso_instant, publication_available
    from industry_core.schemas import Relation

    def available(record):
        source = sources_by_version[(record['document_id'], record['document_version'])]
        return publication_available(source.published_at, source.date_precision)

    by_market = {}
    for record in records:
        if dictionary.is_research_company(record['company_id']):
            by_market.setdefault(record['market'], {}).setdefault(record['company_id'], []).append(record)
    pairs = {}
    for market, companies in sorted(by_market.items()):
        names = sorted(companies)
        for i, first in enumerate(names):
            for second in names[i + 1:]:
                pairs.setdefault((first, second), {})[market] = companies[first] + companies[second]
    relations = []
    for (first, second), markets in sorted(pairs.items()):
        inputs = [r for rows in markets.values() for r in rows]
        # The clue is usable once each company's earliest ranking was public.
        known = max(min(available(r) for r in inputs if r['company_id'] == company) for company in (first, second))
        relation_id = _stable_id('relation_', ['COMPETES_WITH', first, second, 'share_inference'])
        relations.append(Relation(
            relation_id=relation_id, subject_id=first, relation_type='COMPETES_WITH', object_id=second,
            valid_from=None, valid_to=None, available_at=iso_instant(known),
            evidence_ids=tuple(sorted({r['evidence_id'] for r in inputs})),
            evidence_document_versions={r['document_id']: r['document_version'] for r in inputs},
            confidence=0.5, confidence_components={'inference_rule': 0.5, 'shared_markets': float(len(markets))},
            extractor_version=EXTRACTOR_VERSION, review_status='candidate', review_record_ids=(),
            inference_kind='inferred', modality='asserted',
            rule_ids=tuple('competes_same_market_ranking:' + m for m in sorted(markets)),
            input_relation_ids=tuple(sorted({r['signal_id'] for r in inputs})),
        ))
    return relations


def extract_share_signals(sentence, dictionary, *, issuer_id, source, chunk):
    """A research company's own market ranking statement, used only as an inference input."""
    import re
    from .relation_patterns import SHARE_SIGNAL
    from .text_normalize import simplify
    if issuer_id is None or not dictionary.is_research_company(issuer_id):
        return []
    simple = simplify(sentence['text'])
    if not re.search(SHARE_SIGNAL, simple):
        return []
    if not re.search(r'(?:公司|本集团|' + '|'.join(re.escape(a) for a in dictionary.rows[issuer_id]['aliases']) + ')', simple):
        return []
    # Statements about the whole market (e.g. 中国企业占据) are not company rankings.
    if re.search(r'(?:中国企业|中国汽车|中国新能源汽车产销|全年中国)', simple):
        return []
    if not re.search(r'(?:动力电池|储能电池|储能电芯)', simple):
        return []
    # A ranking needs an explicit place or share figure, not "competitiveness leads".
    if not re.search(r'(?:第[一二三四五六七八九十\d]+|前[三五十]|TOP\s*\d+|\d+(?:\.\d+)?\s*%)', simple):
        return []
    market = 'storage' if re.search(r'储能', simple) else 'power'
    evidence_id = _stable_id('evidence_', [source.document_id, source.document_version, sentence['sentence_id']])
    return [{'signal_id': _stable_id('signal_', [issuer_id, market, sentence['sentence_id']]), 'company_id': issuer_id, 'market': market, 'evidence_id': evidence_id, 'sentence_id': sentence['sentence_id'], 'chunk_id': chunk['chunk_id'], 'document_id': source.document_id, 'document_version': source.document_version, 'text': sentence['text']}]


if __name__ == "__main__":
    # 测试关系抽取器
    from knowledge.entity_dictionary import EntityDictionary
    from knowledge.entity_linker import EntityLinker
    from knowledge.relation_patterns import RelationPatterns

    # 初始化组件
    dictionary = EntityDictionary()
    dictionary.create_product_dictionary()
    dictionary.create_policy_dictionary()

    linker = EntityLinker(dictionary)
    patterns = RelationPatterns()
    extractor = RelationExtractor(dictionary, patterns, linker)

    # 创建测试数据
    test_chunks = pd.DataFrame([
        {
            'chunk_id': 'test_001',
            'document_id': 'test_doc',
            'text': '宁德时代是特斯拉的主要供应商，为其提供动力电池。',
            'page': 1
        },
        {
            'chunk_id': 'test_002',
            'document_id': 'test_doc',
            'text': '比亚迪与广汽集团签署战略合作协议，共同开发新能源汽车。',
            'page': 2
        },
        {
            'chunk_id': 'test_003',
            'document_id': 'test_doc',
            'text': '宁德时代生产磷酸铁锂电池和三元锂电池两种产品。',
            'page': 3
        }
    ])

    # 抽取关系
    relations_df = extractor.extract_relations_from_chunks(test_chunks)

    print(f"抽取到 {len(relations_df)} 条关系:\n")
    for _, rel in relations_df.iterrows():
        print(f"关系: {rel['subject_name']} --[{rel['relation_type']}]--> {rel['object_name']}")
        print(f"  置信度: {rel['confidence']}")
        print(f"  证据: {rel['evidence_text'][:50]}...")
        print()
