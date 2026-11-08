"""V2 hybrid retrieval over one run's chunks.

Hard filters (cutoff, companies, source types, review status) are applied before
candidate generation. Every candidate keeps raw and normalized BM25, semantic,
entity, source and time components; zero relevance is never lifted by source quality.
"""
from __future__ import annotations

import collections
import math
import re
import time
from datetime import datetime

import numpy as np
from scipy import sparse

from industry_core.date_policy import instant
from industry_core.errors import InputError
from industry_core.schemas import Evidence, SourceRef

ENGINE_VERSION = 'hybrid-retrieval-v1'
TOKENIZER_VERSION = 'cjk-bigram-ascii-word-v1'
DEFAULT_WEIGHTS = {'bm25': 0.35, 'semantic': 0.35, 'entity_match': 0.15, 'source_quality': 0.10, 'time_relevance': 0.05}
# Thresholds are provisional until tuned on a human-labeled development set.
DEFAULTS = {'k1': 1.5, 'b': 0.75, 'candidate_pool': 100, 'time_decay_days': 365,
            'semantic_min': {'local_semantic': 0.35, 'lexical_fallback': 0.10},
            'semantic_strong': {'local_semantic': 0.55, 'lexical_fallback': 0.35},
            'coverage_strong': 0.6, 'threshold_status': 'provisional_untuned'}
FUNCTION_CHARS = frozenset('的了和与及是在有哪些什么如何多少吗呢请问对比较')
ACCEPTED_RELATION_STATUSES = frozenset({'human_approved', 'auto_accepted'})
CJK = re.compile(r'[㐀-鿿]+')
ASCII_WORD = re.compile(r'[a-z][a-z0-9]*|\d+(?:\.\d+)?')
YEAR = re.compile(r'(?<!\d)(20\d{2})\s*年')
QUERY_CODE = re.compile(r'(?<!\d)(\d{6})(?!\d)|(?<!\d)(\d{4,5})\.hk\b', re.IGNORECASE)
STOP_TOKENS = frozenset({'主要', '公司', '情况', '分析'})


def content_tokens(text):
    """Query tokens that carry meaning: no function-character bigrams, no generic words."""
    return {t for t in tokenize(text) if t not in STOP_TOKENS and not (set(t) & FUNCTION_CHARS)}


def tokenize(text):
    """CJK character bigrams (plus single characters for 1-char runs), ASCII words and numbers."""
    from knowledge.text_normalize import simplify
    text = simplify(text).lower()
    tokens = []
    for run in CJK.findall(text):
        if len(run) == 1:
            tokens.append(run)
        tokens.extend(run[i:i + 2] for i in range(len(run) - 1))
    tokens.extend(ASCII_WORD.findall(text))
    return tokens


class BM25:
    def __init__(self, texts, *, k1, b):
        self.k1, self.b = k1, b
        rows, cols, data, vocabulary = [], [], [], {}
        lengths = np.zeros(len(texts), dtype=np.float64)
        for row, text in enumerate(texts):
            counts = collections.Counter(tokenize(text))
            lengths[row] = sum(counts.values())
            for token, count in counts.items():
                rows.append(row)
                cols.append(vocabulary.setdefault(token, len(vocabulary)))
                data.append(count)
        self.vocabulary = vocabulary
        self.tf = sparse.csc_matrix((data, (rows, cols)), shape=(len(texts), len(vocabulary)), dtype=np.float64)
        self.lengths = lengths
        self.average_length = float(lengths.mean()) if len(texts) else 0.0
        df = np.diff(self.tf.indptr)
        n = len(texts)
        self.idf = np.log((n - df + 0.5) / (df + 0.5) + 1.0)

    def stats(self):
        return {'documents': int(self.tf.shape[0]), 'vocabulary': len(self.vocabulary), 'average_length': round(self.average_length, 6),
                'postings': int(self.tf.nnz), 'k1': self.k1, 'b': self.b, 'tokenizer_version': TOKENIZER_VERSION}

    def scores(self, tokens):
        result = np.zeros(self.tf.shape[0], dtype=np.float64)
        norm = self.k1 * (1 - self.b + self.b * self.lengths / (self.average_length or 1.0))
        for token, weight in collections.Counter(tokens).items():
            column = self.vocabulary.get(token)
            if column is None:
                continue
            start, end = self.tf.indptr[column], self.tf.indptr[column + 1]
            docs, tf = self.tf.indices[start:end], self.tf.data[start:end]
            result[docs] += weight * self.idf[column] * tf * (self.k1 + 1) / (tf + norm[docs])
        return result


def _cosine(matrix, query):
    if sparse.issparse(matrix):
        return np.asarray(matrix @ query.T.toarray()).ravel()
    return matrix @ query.ravel()


def _ref(source, chunk):
    locator = {'type': chunk['locator_type'], 'chunk_id': chunk['chunk_id'], 'paragraph_ids': list(chunk['paragraph_ids'][:20])}
    if chunk['locator_type'] == 'pdf':
        locator.update(physical_page_start=chunk['page_start'], physical_page_end=chunk['page_end'])
    return SourceRef(document_id=source['document_id'], version=source['document_version'], title=source['title'],
                     source_url=source['original_url'] or source['source_url'], locator=locator,
                     published_at=source['published_at'], available_at=chunk['available_at'],
                     provenance_kind=source['provenance_kind'], date_precision=source['date_precision'])


class SearchEngine:
    def __init__(self, *, context, chunks, sources, dictionary, provider, chunk_vectors, chunk_entities,
                 relations=(), metrics=(), relation_evidence=(), options=None):
        self.context = context
        self.options = {**DEFAULTS, **(options or {})}
        weights = dict(DEFAULT_WEIGHTS)
        configured = dict(context.retrieval_config)
        weights.update({k: float(configured[k]) for k in DEFAULT_WEIGHTS if k in configured})
        weights.update({k: float(v) for k, v in dict(configured.get('weights', {})).items() if k in DEFAULT_WEIGHTS})
        if abs(sum(weights.values()) - 1.0) > 1e-9 or min(weights.values()) < 0:
            raise InputError('Retrieval weights must be nonnegative and sum to 1')
        self.weights = weights
        self.chunks = list(chunks)
        self.sources = {(s['document_id'], s['document_version']): s for s in sources}
        for chunk in self.chunks:
            if (chunk['document_id'], chunk['document_version']) not in self.sources:
                raise InputError('Chunk references an unregistered source version')
        self.dictionary = dictionary
        self.provider = provider
        self.vectors = chunk_vectors
        self.chunk_entities = [frozenset(chunk_entities.get(c['chunk_id'], ())) for c in self.chunks]
        self.bm25 = BM25([c['text'] for c in self.chunks], k1=self.options['k1'], b=self.options['b'])
        self.available = np.array([instant(c['available_at']).timestamp() for c in self.chunks])
        self.companies = [frozenset(c['company_ids']) for c in self.chunks]
        self.source_types = [self.sources[(c['document_id'], c['document_version'])]['source_type'] for c in self.chunks]
        self.quality = np.array([float(c['source_quality']) for c in self.chunks])
        self.relations = [r for r in relations if r['review_status'] in ACCEPTED_RELATION_STATUSES]
        self.metrics = [m for m in metrics if m.get('quality_status') == 'verified']
        self.relation_evidence = {e['evidence_id']: e for e in relation_evidence if 'text' in e}
        self.chunk_by_id = {c['chunk_id']: c for c in self.chunks}

    # ---------- query understanding ----------
    def understand(self, query):
        from knowledge.entity_linker import find_mentions, link_code
        linked, unresolved = find_mentions(query, self.dictionary)
        entities = {m['entity_id']: m['method'] for m in linked}
        for six, hk in QUERY_CODE.findall(query):
            code = six or hk
            for variant in (code, code.lstrip('0')):
                if variant in self.dictionary.codes:
                    entities.setdefault(self.dictionary.codes[variant], 'stock_code')
        explicit = link_code(query, self.dictionary)
        if explicit:
            entities.setdefault(explicit, 'stock_code_context')
        expansion = []
        # Only company names are expanded; industry/product aliases would dilute the topic terms.
        for entity_id in sorted(entities):
            if self.dictionary.entity_type(entity_id) == 'company':
                expansion.extend(a for a in self.dictionary.aliases_of(entity_id) if a not in query)
        companies = sorted(e for e in entities if self.dictionary.is_research_company(e))
        topic = query
        for mention in sorted(linked, key=lambda m: -m['char_start']):
            if self.dictionary.is_research_company(mention['entity_id']):
                topic = topic[:mention['char_start']] + ' ' + topic[mention['char_end']:]
        topic = QUERY_CODE.sub(' ', topic)
        years = sorted({int(y) for y in YEAR.findall(query)})
        return {'entities': dict(sorted(entities.items())), 'research_companies': companies, 'alias_expansion': expansion,
                'unresolved': [u['surface'] for u in unresolved], 'topic_text': ' '.join(topic.split()), 'years': years}

    # ---------- search ----------
    def search(self, request, *, components=('bm25', 'semantic', 'entity_match', 'source_quality', 'time_relevance')):
        started = time.perf_counter()
        cutoff = request.validate_context(self.context)
        understanding = self.understand(request.query)
        companies = set(request.company_ids)
        constraint = 'request' if companies else None
        if not companies and understanding['research_companies']:
            companies, constraint = set(understanding['research_companies']), 'query_entities'
        mask = self.available <= cutoff.timestamp()
        if request.source_types:
            mask &= np.array([t in request.source_types for t in self.source_types])
        if companies:
            mask &= np.array([bool(c & companies) or bool(e & companies) for c, e in zip(self.companies, self.chunk_entities)])
        filtered_ids = np.flatnonzero(mask)
        # Entity names already act as a hard filter; relevance is scored on the remaining topic.
        topic = understanding['topic_text']
        query_content = content_tokens(topic) if companies and content_tokens(topic) else content_tokens(request.query)
        if query_content == content_tokens(request.query):
            alias_tokens = [t for alias in understanding['alias_expansion'] for t in content_tokens(alias)]
        else:
            alias_tokens = []
        expanded_tokens = sorted(query_content) + alias_tokens
        bm25_raw = self.bm25.scores(expanded_tokens) if 'bm25' in components and expanded_tokens else np.zeros(len(self.chunks))
        if 'semantic' in components:
            if alias_tokens:
                semantic_query = request.query + ''.join(' ' + a for a in understanding['alias_expansion'][:2])
            else:
                semantic_query = topic
            cosine = _cosine(self.vectors, self.provider.encode_queries([semantic_query]))
        else:
            cosine = np.zeros(len(self.chunks))
        semantic_min = self.options['semantic_min'][self.provider.kind]
        strong = self.options['semantic_strong'][self.provider.kind]
        pool = int(self.options['candidate_pool'])
        candidates = set()
        for values in (bm25_raw, cosine):
            masked = np.where(mask, values, -np.inf)
            top = np.argsort(-masked, kind='stable')[:pool]
            candidates.update(int(i) for i in top if np.isfinite(masked[i]))
        relevant = sorted(i for i in candidates if bm25_raw[i] > 0 or cosine[i] >= semantic_min)
        bm25_max = max((bm25_raw[i] for i in relevant), default=0.0)
        query_entities = set(understanding['entities'])
        rows = []
        for i in relevant:
            chunk = self.chunks[i]
            entity = 0.0
            if query_entities and 'entity_match' in components:
                entity = sum(1.0 if e in self.chunk_entities[i] else 0.5 if e in self.companies[i] else 0.0 for e in query_entities) / len(query_entities)
            days = (cutoff.timestamp() - self.available[i]) / 86400
            time_score = math.exp(-days / self.options['time_decay_days']) if 'time_relevance' in components else 0.0
            quality = float(self.quality[i]) if 'source_quality' in components else 0.0
            bm25_norm = float(bm25_raw[i] / bm25_max) if bm25_max > 0 else 0.0
            semantic_norm = float(min(max(cosine[i], 0.0), 1.0))
            final = (self.weights['bm25'] * bm25_norm + self.weights['semantic'] * semantic_norm
                     + self.weights['entity_match'] * entity + self.weights['source_quality'] * quality
                     + self.weights['time_relevance'] * time_score)
            coverage = len(query_content & set(tokenize(chunk['text']))) / len(query_content) if query_content else 0.0
            rows.append({'index': i, 'final': final, 'details': {
                'bm25_raw': float(bm25_raw[i]), 'bm25_norm': bm25_norm, 'semantic_cosine': float(cosine[i]),
                'semantic_norm': semantic_norm, 'entity_match': entity, 'source_quality': quality,
                'time_relevance': time_score, 'query_token_coverage': coverage, 'final_score': final}})
        rows.sort(key=lambda r: (-r['final'], -r['details']['bm25_raw'], self.chunks[r['index']]['chunk_id']))
        top = rows[:request.top_k]
        evidence = [self._evidence(r, understanding) for r in top]
        # A period ending after the cutoff year cannot have been disclosed by the cutoff.
        future_years = [y for y in understanding['years'] if y >= cutoff.year]
        if understanding['years'] and len(future_years) == len(understanding['years']) and all(y > cutoff.year for y in future_years):
            status = 'requested_period_after_cutoff'
        elif not evidence:
            status = 'no_relevant_evidence'
        elif any(r['details']['query_token_coverage'] >= self.options['coverage_strong'] or r['details']['semantic_cosine'] >= strong for r in top):
            # Retrieval relevance only; whether the evidence answers the question is checked later.
            status = 'relevant_candidates'
        else:
            status = 'weak_matches_only'
        log = {'engine_version': ENGINE_VERSION, 'run_id': self.context.run_id, 'query': request.query,
               'provider': self.provider.descriptor['provider'], 'is_semantic': self.provider.is_semantic,
               'components': list(components), 'weights': self.weights,
               'normalization': {'bm25': 'divide_by_max_in_filtered_relevant_pool; all-zero -> 0; single/all-equal -> 1',
                                 'semantic': 'cosine clipped to [0,1], not pool-relative'},
               'relevance_gate': {'bm25_raw_gt': 0, 'semantic_cosine_gte': semantic_min, 'strong_semantic_gte': strong,
                                  'strong_coverage_gte': self.options['coverage_strong'], 'threshold_status': self.options['threshold_status']},
               'query_tokens': expanded_tokens,
               'filters': {'cutoff': cutoff.isoformat(), 'company_ids': sorted(companies), 'company_constraint_source': constraint,
                           'source_types': list(request.source_types), 'relation_review_statuses': sorted(ACCEPTED_RELATION_STATUSES),
                           'metric_quality_status': 'verified'},
               'understanding': understanding, 'filtered_chunks': int(len(filtered_ids)), 'candidate_pool': len(candidates),
               'relevant_candidates': len(relevant), 'returned': [e.chunk_id for e in evidence], 'evidence_status': status,
               'elapsed_ms': round((time.perf_counter() - started) * 1000, 3)}
        return {'evidence_status': status, 'text_evidence': evidence,
                'relation_evidence': self._relations(query_entities, cutoff, companies, request.source_types),
                'metric_evidence': self._metrics(query_entities, cutoff, companies, request.source_types), 'log': log}

    def _evidence(self, row, understanding):
        chunk = self.chunks[row['index']]
        source = self.sources[(chunk['document_id'], chunk['document_version'])]
        details = row['details']
        reasons = []
        if details['bm25_raw'] > 0:
            reasons.append(f"关键词覆盖 {details['query_token_coverage']:.0%}")
        if details['semantic_cosine'] >= self.options['semantic_min'][self.provider.kind]:
            reasons.append(('语义相似度' if self.provider.is_semantic else '字符相似度') + f" {details['semantic_cosine']:.2f}")
        matched = sorted(set(understanding['entities']) & self.chunk_entities[row['index']])
        if matched:
            reasons.append('提及 ' + '、'.join(matched))
        return Evidence(evidence_id='ev_' + chunk['chunk_id'], evidence_kind='chunk', run_id=self.context.run_id,
                        text_or_value=chunk['text'], source_ref=_ref(source, chunk), score_details=details,
                        match_reason='；'.join(reasons) or '仅弱匹配', verification_status='not_checked', chunk_id=chunk['chunk_id'])

    def _scope_ok(self, ids, available_at, cutoff, companies):
        return instant(available_at) <= cutoff and (not companies or bool(set(ids) & companies))

    def source_matches(self, item, kind, source_types, cutoff):
        if not source_types:
            return True
        if kind == 'metric':
            source = self.sources.get((item.get('source_document_id'), item.get('source_document_version')))
            return source is not None and source['source_type'] in source_types and instant(source['published_at'], source['date_precision']) <= cutoff
        if not item.get('evidence_ids'):
            return False
        for evidence_id in item['evidence_ids']:
            row = self.relation_evidence.get(evidence_id)
            chunk_id = row.get('chunk_id') if row is not None else (evidence_id[3:] if evidence_id.startswith('ev_') else None)
            chunk = self.chunk_by_id.get(chunk_id)
            if chunk is None or instant(chunk['available_at']) > cutoff:
                return False
            source = self.sources[(chunk['document_id'], chunk['document_version'])]
            if source['source_type'] not in source_types or instant(source['published_at'], source['date_precision']) > cutoff:
                return False
        return True

    def _relations(self, entities, cutoff, companies, source_types=()):
        return [{'relation_id': r['relation_id'], 'subject_id': r['subject_id'], 'relation_type': r['relation_type'], 'object_id': r['object_id'],
                 'review_status': r['review_status'], 'evidence_ids': list(r['evidence_ids'])}
                for r in self.relations if entities & {r['subject_id'], r['object_id']}
                and self._scope_ok((r['subject_id'], r['object_id']), r['available_at'], cutoff, companies)
                and self.source_matches(r, 'relation', source_types, cutoff)]

    def _metrics(self, entities, cutoff, companies, source_types=()):
        return [{'metric_id': m['metric_id'], 'company_id': m['company_id'], 'metric_code': m['metric_code']}
                for m in self.metrics if m['company_id'] in entities and self._scope_ok((m['company_id'],), m['available_at'], cutoff, companies)
                and self.source_matches(m, 'metric', source_types, cutoff)]


def evaluate(engine, questions, *, k=5, components=None):
    """Recall@k / MRR@k only on questions with human relevance labels; others are reported as not evaluated."""
    from industry_core.schemas import SearchRequest
    rows = []
    for question in questions:
        request = SearchRequest(query=question['query'], company_ids=tuple(question.get('company_ids', ())), top_k=k)
        result = engine.search(request, **({'components': components} if components else {}))
        returned = [e.chunk_id for e in result['text_evidence']]
        labels = set(question.get('relevant_chunk_ids', ()))
        row = {'question_id': question['question_id'], 'returned': returned, 'evidence_status': result['evidence_status']}
        if question.get('label_status') == 'human_labeled' and labels:
            ranks = [returned.index(c) + 1 for c in labels if c in returned]
            row.update(evaluated=True, hit=bool(ranks), reciprocal_rank=1 / min(ranks) if ranks else 0.0)
        elif question.get('label_status') == 'human_labeled_no_answer':
            row.update(evaluated=True, false_answer=bool(returned))
        else:
            row.update(evaluated=False)
        rows.append(row)
    scored = [r for r in rows if r['evaluated'] and 'hit' in r]
    no_answer = [r for r in rows if r['evaluated'] and 'false_answer' in r]
    return {'k': k, 'n_questions': len(rows), 'n_labeled': len(scored), 'n_no_answer_labeled': len(no_answer),
            'recall_at_k': sum(r['hit'] for r in scored) / len(scored) if scored else None,
            'mrr_at_k': sum(r['reciprocal_rank'] for r in scored) / len(scored) if scored else None,
            'no_answer_false_rate': sum(r['false_answer'] for r in no_answer) / len(no_answer) if no_answer else None,
            'status': 'evaluated' if scored else 'not_evaluated_no_human_labels', 'questions': rows}
