"""
实体链接器
负责实体别名标准化和对齐
"""
from typing import Dict, List, Optional, Tuple
import re
from difflib import SequenceMatcher


class EntityLinker:
    """实体链接器"""

    def __init__(self, entity_dictionary):
        """
        初始化实体链接器

        Args:
            entity_dictionary: EntityDictionary实例
        """
        self.dictionary = entity_dictionary

    def link_entity(
        self,
        entity_text: str,
        entity_type: str = None,
        context: str = None
    ) -> Dict:
        """
        链接实体到标准ID

        Args:
            entity_text: 实体文本
            entity_type: 实体类型提示
            context: 上下文文本

        Returns:
            链接结果 {'id': ..., 'name': ..., 'confidence': ..., 'method': ...}
        """
        # 1. 精确匹配
        result = self._exact_match(entity_text, entity_type)
        if result:
            result['method'] = 'exact_match'
            result['confidence'] = 1.0
            return result

        # 2. 模糊匹配
        result = self._fuzzy_match(entity_text, entity_type)
        if result:
            result['method'] = 'fuzzy_match'
            return result

        # 3. 上下文匹配
        if context:
            result = self._context_match(entity_text, entity_type, context)
            if result:
                result['method'] = 'context_match'
                return result

        # 4. 未找到，返回待审核
        return {
            'id': f'pending_{entity_text}',
            'name': entity_text,
            'type': entity_type or 'unknown',
            'confidence': 0.0,
            'method': 'not_found',
            'status': 'pending'
        }

    def _exact_match(self, entity_text: str, entity_type: str = None) -> Optional[Dict]:
        """精确匹配"""
        result = self.dictionary.standardize_entity(entity_text, entity_type)
        if result['status'] == 'confirmed':
            return result
        return None

    def _fuzzy_match(
        self,
        entity_text: str,
        entity_type: str = None,
        threshold: float = 0.8
    ) -> Optional[Dict]:
        """
        模糊匹配

        Args:
            entity_text: 实体文本
            entity_type: 实体类型
            threshold: 相似度阈值

        Returns:
            匹配结果
        """
        best_match = None
        best_score = 0.0

        # 获取候选实体
        candidates = []
        if entity_type in [None, 'company']:
            candidates.extend([(cid, cinfo['name'], 'company')
                             for cid, cinfo in self.dictionary.companies.items()])
        if entity_type in [None, 'product']:
            candidates.extend([(pid, pinfo['name'], 'product')
                             for pid, pinfo in self.dictionary.products.items()])

        # 计算相似度
        for entity_id, entity_name, etype in candidates:
            score = self._calculate_similarity(entity_text, entity_name)
            if score > best_score and score >= threshold:
                best_score = score
                best_match = {
                    'id': entity_id,
                    'name': entity_name,
                    'type': etype,
                    'confidence': score,
                    'status': 'confirmed'
                }

        return best_match

    def _context_match(
        self,
        entity_text: str,
        entity_type: str,
        context: str
    ) -> Optional[Dict]:
        """
        基于上下文的匹配

        Args:
            entity_text: 实体文本
            entity_type: 实体类型
            context: 上下文

        Returns:
            匹配结果
        """
        # 在上下文中查找已知实体
        context_entities = self.dictionary.find_entities(context)

        # 如果上下文中有公司，可能帮助消歧
        if entity_type == 'product' and context_entities['companies']:
            # 检查产品是否与公司关联
            for product_id, product_info in self.dictionary.products.items():
                if 'related_company' in product_info:
                    if product_info['related_company'] in context_entities['companies']:
                        # 检查实体文本是否匹配产品
                        if self._calculate_similarity(entity_text, product_info['name']) > 0.6:
                            return {
                                'id': product_id,
                                'name': product_info['name'],
                                'type': 'product',
                                'confidence': 0.85,
                                'status': 'confirmed'
                            }

        return None

    def _calculate_similarity(self, text1: str, text2: str) -> float:
        """
        计算文本相似度

        Args:
            text1: 文本1
            text2: 文本2

        Returns:
            相似度分数 (0-1)
        """
        # 使用SequenceMatcher计算相似度
        return SequenceMatcher(None, text1.lower(), text2.lower()).ratio()

    def link_entities_batch(
        self,
        entities: List[Dict],
        context: str = None
    ) -> List[Dict]:
        """
        批量链接实体

        Args:
            entities: 实体列表 [{'text': ..., 'type': ...}, ...]
            context: 上下文

        Returns:
            链接结果列表
        """
        results = []
        for entity in entities:
            entity_text = entity.get('text', '')
            entity_type = entity.get('type')

            result = self.link_entity(entity_text, entity_type, context)
            result['original_text'] = entity_text
            results.append(result)

        return results

    def resolve_ambiguity(
        self,
        entity_text: str,
        candidates: List[Dict],
        context: str = None
    ) -> Dict:
        """
        消歧：从多个候选中选择最佳匹配

        Args:
            entity_text: 实体文本
            candidates: 候选实体列表
            context: 上下文

        Returns:
            最佳匹配
        """
        if not candidates:
            return {
                'id': f'pending_{entity_text}',
                'name': entity_text,
                'confidence': 0.0,
                'status': 'pending'
            }

        if len(candidates) == 1:
            return candidates[0]

        # 使用上下文进行消歧
        if context:
            context_entities = self.dictionary.find_entities(context)

            # 优先选择上下文中出现的相关实体
            for candidate in candidates:
                if candidate['type'] == 'product':
                    product_info = self.dictionary.products.get(candidate['id'])
                    if product_info and 'related_company' in product_info:
                        if product_info['related_company'] in context_entities['companies']:
                            return candidate

        # 否则返回置信度最高的
        return max(candidates, key=lambda x: x.get('confidence', 0))


LINKER_VERSION = 'exact-alias-linker-v1'
# Characters that can separate items in an enumeration of named parties.
# 与 is deliberately excluded: "A与B" states a relation, not an enumeration.
_LIST_SEPARATORS = frozenset('、，,及和 ')


def _boundary_ok(text, start, end, surface):
    """Latin aliases must not sit inside a longer Latin token (e.g. EVE in EVERY)."""
    if not surface.isascii():
        return True
    before = text[start - 1] if start > 0 else ''
    after = text[end] if end < len(text) else ''
    return not (before.isascii() and before.isalnum()) and not (after.isascii() and after.isalnum())


def find_mentions(text, dictionary, *, issuer_id=None, mapping_decisions=None):
    """Exact-alias mentions with offsets into the original text.

    Returns (linked, unresolved). Ambiguous aliases are linked only when they
    sit inside an enumeration that also contains an unambiguous company alias,
    or when a configured context pattern matches; otherwise they stay
    unresolved and never become graph nodes.
    """
    import re
    from .text_normalize import normalize, original_span
    normalized, index_map = normalize(text)
    blocked = [False] * len(normalized)
    for stop in dictionary.stop_spans:
        for match in re.finditer(re.escape(stop), normalized):
            for i in range(match.start(), match.end()):
                blocked[i] = True
    for pattern in dictionary.stop_patterns:
        for match in pattern.finditer(normalized):
            for i in range(match.start(), match.end()):
                blocked[i] = True
    taken = [False] * len(normalized)
    raw = []
    for surface in dictionary.ordered_surface:
        entity_id, kind = dictionary.surface[surface]
        for match in re.finditer(re.escape(surface), normalized):
            start, end = match.span()
            if any(taken[start:end]) or any(blocked[start:end]):
                continue
            if not _boundary_ok(normalized, start, end, surface):
                continue
            for i in range(start, end):
                taken[i] = True
            raw.append({'entity_id': entity_id, 'kind': kind, 'start': start, 'end': end, 'surface': surface})
    raw.sort(key=lambda m: m['start'])
    linked, unresolved = [], []
    for position, mention in enumerate(raw):
        first, last = original_span(index_map, mention['start'], mention['end'], len(text))
        decision = (mapping_decisions or {}).get((first, last, mention['entity_id']))
        if decision == 'rejected':
            continue
        method = 'exact_alias'
        if mention['kind'] == 'subsidiary_aliases':
            method = 'subsidiary_alias'
        elif mention['kind'] == 'ambiguous_aliases':
            method = 'human_mapping_review' if decision == 'human_approved' else _resolve_ambiguous(normalized, raw, position, dictionary)
            if method is None:
                first, last = original_span(index_map, mention['start'], mention['end'], len(text))
                unresolved.append({'surface': text[first:last], 'candidate_entity_id': mention['entity_id'], 'char_start': first, 'char_end': last, 'reason': 'ambiguous_alias_without_supporting_context', 'status': 'candidate'})
                continue
        first, last = original_span(index_map, mention['start'], mention['end'], len(text))
        linked.append({'entity_id': mention['entity_id'], 'entity_type': dictionary.entity_type(mention['entity_id']), 'surface': text[first:last], 'char_start': first, 'char_end': last, 'norm_start': mention['start'], 'norm_end': mention['end'], 'method': method})
    if issuer_id is not None:
        issuer_blocked = [False] * len(normalized)
        for stop in dictionary.issuer_blockers:
            for match in re.finditer(re.escape(stop), normalized):
                for i in range(match.start(), match.end()):
                    issuer_blocked[i] = True
        for term in dictionary.issuer_terms:
            for match in re.finditer(re.escape(term), normalized):
                start, end = match.span()
                if any(taken[start:end]) or any(blocked[start:end]) or any(issuer_blocked[start:end]):
                    continue
                for i in range(start, end):
                    taken[i] = True
                first, last = original_span(index_map, start, end, len(text))
                linked.append({'entity_id': issuer_id, 'entity_type': 'company', 'surface': text[first:last], 'char_start': first, 'char_end': last, 'norm_start': start, 'norm_end': end, 'method': 'issuer_self_reference'})
    linked.sort(key=lambda m: m['norm_start'])
    return linked, unresolved


def _resolve_ambiguous(normalized, raw, position, dictionary):
    import re
    mention = raw[position]
    for pattern in dictionary.context_patterns(mention['entity_id']):
        for match in re.finditer(pattern, normalized):
            if match.start() <= mention['start'] < match.end():
                return 'context_pattern'
    # Walk outwards through adjacent mentions joined only by list separators.
    def neighbours(step):
        index = position + step
        current = mention
        while 0 <= index < len(raw):
            other = raw[index]
            gap = normalized[current['end']:other['start']] if step > 0 else normalized[other['end']:current['start']]
            if not gap or len(gap) > 3 or set(gap) - _LIST_SEPARATORS:
                return
            yield other
            current = other
            index += step
    for step in (-1, 1):
        for other in neighbours(step):
            if other['kind'] == 'aliases' and dictionary.entity_type(other['entity_id']) == 'company':
                return 'enumeration_context'
    return None


def link_code(text, dictionary):
    """Map an explicit stock code beside a code label to its standard company."""
    import re
    from .text_normalize import simplify
    normalized = simplify(text)
    if not any(term in normalized for term in dictionary.code_context_terms):
        return None
    found = {dictionary.codes[code] for code in re.findall(r'(?<!\d)(\d{4,6})(?!\d)', normalized) if code in dictionary.codes}
    return found.pop() if len(found) == 1 else None


class CanonicalEntityLinker:
    """V2 interface from the implementation plan: link(mentions, industry_id)."""

    def __init__(self, dictionary):
        self.dictionary = dictionary

    def link(self, mentions, industry_id):
        from .text_normalize import simplify
        if industry_id != self.dictionary.industry_id:
            raise ValueError('Mentions belong to a different industry dictionary')
        results = []
        for mention in mentions:
            text = mention['text']
            key = simplify(text.strip())
            entry = self.dictionary.surface.get(key)
            if entry is not None and entry[1] != 'ambiguous_aliases':
                results.append({**mention, 'entity_id': entry[0], 'confidence': 1.0, 'reason': 'exact_alias', 'status': 'standard'})
                continue
            code_id = link_code(text, self.dictionary) or self.dictionary.codes.get(key) or self.dictionary.codes.get(key.lstrip('0'))
            if code_id is not None and (key.isdigit() or link_code(text, self.dictionary)):
                results.append({**mention, 'entity_id': code_id, 'confidence': 1.0, 'reason': 'stock_code', 'status': 'standard'})
                continue
            reason = 'ambiguous_alias_requires_context' if entry is not None else 'no_exact_alias'
            # Long phrases and unknown strings are never promoted to entities.
            results.append({**mention, 'entity_id': None, 'confidence': 0.0, 'reason': reason, 'status': 'candidate'})
        return results


if __name__ == "__main__":
    # 测试实体链接器
    from knowledge.entity_dictionary import EntityDictionary

    dictionary = EntityDictionary()
    dictionary.create_product_dictionary()
    dictionary.create_policy_dictionary()

    linker = EntityLinker(dictionary)

    # 测试精确匹配
    result1 = linker.link_entity("宁德时代", "company")
    print(f"精确匹配: {result1}")

    # 测试模糊匹配
    result2 = linker.link_entity("宁德", "company")
    print(f"模糊匹配: {result2}")

    # 测试上下文匹配
    context = "比亚迪推出的刀片电池技术领先"
    result3 = linker.link_entity("刀片", "product", context)
    print(f"上下文匹配: {result3}")

    # 测试批量链接
    entities = [
        {'text': '宁德时代', 'type': 'company'},
        {'text': '磷酸铁锂', 'type': 'product'},
        {'text': '未知公司', 'type': 'company'}
    ]
    results = linker.link_entities_batch(entities)
    print(f"\n批量链接结果:")
    for r in results:
        print(f"  {r['original_text']} -> {r['name']} (置信度: {r['confidence']})")
