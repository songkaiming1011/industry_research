"""Three retrieval baselines with identical hard filters and auditable denominators."""
import math
from industry_core.date_policy import instant
from industry_core.errors import InputError
from industry_core.run_context import canonical_bytes, digest_bytes
from industry_core.schemas import SearchRequest

BASELINES = {'bm25': ('bm25',), 'semantic': ('semantic',),
             'hybrid': ('bm25', 'semantic', 'entity_match', 'source_quality', 'time_relevance')}


def ratio(n, d):
    return n / d if d else None


def score_retrieval(returned, question, *, allow_synthetic=False):
    status = question.get('label_status', 'unlabeled')
    labeled = status in {'human_labeled', 'human_labeled_no_answer'} or allow_synthetic and status == 'synthetic_fixture'
    labels = set(question.get('relevant_chunk_ids', ()))
    answerable = question.get('should_answer', status != 'human_labeled_no_answer')
    if len(set(returned)) != len(returned):
        raise InputError('Retrieval ranking must not contain duplicate evidence IDs')
    grades = question.get('relevance_grades')
    if grades is not None and (not isinstance(grades, dict) or any(type(v) is not int or not 0 <= v <= 3 for v in grades.values())
                               or {c for c, v in grades.items() if v > 0} != labels):
        raise InputError('Relevance grades must be 0..3, with positive IDs matching the relevant labels')
    row = {'evaluated': labeled, 'recall_at_3': None, 'recall_at_5': None, 'mrr_at_5': None,
           'ndcg_at_3': None, 'ndcg_at_5': None, 'false_evidence': None}
    if labeled and answerable:
        if not labels:
            raise InputError('Answerable labels must name relevant canonical chunks')
        ranks = [returned.index(c) + 1 for c in labels if c in returned[:5]]
        row.update(recall_at_5=len(ranks) / len(labels), mrr_at_5=1 / min(ranks) if ranks else 0.0,
                   relevant_total=len(labels), relevant_retrieved=len(ranks))
        row['recall_at_3'] = len(labels & set(returned[:3])) / len(labels)
        grades = grades if grades is not None else dict.fromkeys(labels, 1)
        for k in (3, 5):
            dcg = sum((2 ** grades.get(cid, 0) - 1) / math.log2(rank + 2) for rank, cid in enumerate(returned[:k]))
            ideal = sum((2 ** grade - 1) / math.log2(rank + 2) for rank, grade in enumerate(sorted(grades.values(), reverse=True)[:k]))
            row[f'ndcg_at_{k}'] = ratio(dcg, ideal)
    elif labeled:
        if labels:
            raise InputError('No-answer labels cannot also name relevant chunks')
        row['false_evidence'] = bool(returned)
    return row


def corpus_binding(engine):
    ctx = engine.context
    return {'document_manifest_hash': ctx.document_manifest_hash, 'parser_version': ctx.parser_version,
            'chunker_version': ctx.chunker_version, 'research_cutoff': ctx.research_cutoff,
            'chunk_ids_sha256': digest_bytes(canonical_bytes(sorted(c['chunk_id'] for c in engine.chunks)))}


def check_question_set(data, engine, *, development=None):
    if data.get('split') not in {'development', 'acceptance'} or not data.get('question_set_version'):
        raise InputError('Question set needs an explicit version and split')
    rows = data.get('questions', [])
    ids = [r['question_id'] for r in rows]
    queries = [''.join(r['query'].lower().split()) for r in rows]
    if not rows or len(set(ids)) != len(ids) or len(set(queries)) != len(queries):
        raise InputError('Questions/IDs must be nonempty and distinct')
    if development and data['split'] == 'acceptance':
        dev = {''.join(q['query'].lower().split()) for q in development['questions']}
        if dev & set(queries) or set(ids) & {q['question_id'] for q in development['questions']}:
            raise InputError('Development and acceptance questions overlap')
    chunks = {c['chunk_id']: c for c in engine.chunks}
    for q in rows:
        kind = q.get('evidence_kind', 'text')
        if kind not in {'text', 'metric', 'relation'}:
            raise InputError('Evaluation evidence kind must be text, metric or relation')
        status = q.get('label_status', 'unlabeled')
        if status not in {'unlabeled', 'human_labeled', 'human_labeled_no_answer'}:
            raise InputError('Only actual human labels may score a research question set')
        request = SearchRequest(query=q['query'], company_ids=tuple(q.get('company_ids', ())),
                                source_types=tuple(q.get('source_types', ())), cutoff=q.get('cutoff'), top_k=5)
        cutoff = request.validate_context(engine.context)
        label_key = {'text': 'relevant_chunk_ids', 'metric': 'relevant_metric_ids', 'relation': 'relevant_relation_ids'}[kind]
        if status == 'unlabeled':
            if any(q.get(k) for k in ('relevant_chunk_ids', 'relevant_metric_ids', 'relevant_relation_ids', 'relevance_grades')):
                raise InputError('Unlabeled question cannot carry presumed relevance labels')
            continue
        if data.get('corpus_binding') != corpus_binding(engine):
            raise InputError('Human labels must bind to the exact frozen corpus')
        if q.get('annotator_type') != 'human' or not q.get('annotator_id') or not q.get('labeled_at'):
            raise InputError('Human labels require an actual annotator and timestamp')
        instant(q['labeled_at'], 'time')
        if any(cid not in chunks or instant(chunks[cid]['available_at']) > cutoff for cid in q.get('relevant_chunk_ids', ())):
            raise InputError('Relevant labels refer to absent or future evidence')
        if kind == 'text' and q.get('relevance_grades') and set(q['relevance_grades']) - set(chunks):
            raise InputError('Relevance grades reference absent chunks')
        companies = set(request.company_ids) or set(engine.understand(request.query)['research_companies'])
        for cid in q.get('relevant_chunk_ids', ()):
            c = chunks[cid]
            entities = engine.chunk_entities[next(i for i, item in enumerate(engine.chunks) if item['chunk_id'] == cid)]
            if companies and not (companies & (set(c['company_ids']) | set(entities))):
                raise InputError('Relevant label exceeds the question company filter')
            if request.source_types and engine.sources[(c['document_id'], c['document_version'])]['source_type'] not in request.source_types:
                raise InputError('Relevant label exceeds the question source filter')
        if kind != 'text':
            key = 'metric_id' if kind == 'metric' else 'relation_id'
            objects = {r[key]: r for r in (engine.metrics if kind == 'metric' else engine.relations)}
            if any(eid not in objects or instant(objects[eid]['available_at']) > cutoff for eid in q.get(label_key, ())):
                raise InputError('Structured labels refer to unavailable or ineligible evidence')
            for evidence_id in q.get(label_key, ()):
                item = objects[evidence_id]
                subjects = {item['company_id']} if kind == 'metric' else {item['subject_id'], item['object_id']}
                if companies and not subjects & companies or not engine.source_matches(item, kind, request.source_types, cutoff):
                    raise InputError('Structured relevance label exceeds the question company/source filter')
        score_retrieval([], {**q, 'relevant_chunk_ids': q.get(label_key, [])})


def retrieval_evaluation(engine, data, *, development=None):
    check_question_set(data, engine, development=development)
    out = {}
    for name, components in BASELINES.items():
        if name == 'semantic' and not engine.provider.is_semantic:
            out[name] = {'status': 'not_evaluated_no_semantic_model', 'questions': [],
                         'recall_at_3': None, 'ndcg_at_3': None, 'ndcg_at_5': None,
                         'recall_at_5': None, 'mrr_at_5': None, 'n_labeled': 0}
            continue
        rows = []
        for q in data['questions']:
            request = SearchRequest(query=q['query'], company_ids=tuple(q.get('company_ids', ())),
                                    source_types=tuple(q.get('source_types', ())), cutoff=q.get('cutoff'), top_k=5)
            result = engine.search(request, components=components)
            returned = [e.chunk_id for e in result['text_evidence']]
            kind = q.get('evidence_kind', 'text')
            selected = returned if kind == 'text' else [e[kind + '_id'] for e in result[kind + '_evidence']]
            label_key = {'text': 'relevant_chunk_ids', 'metric': 'relevant_metric_ids', 'relation': 'relevant_relation_ids'}[kind]
            rows.append({'question': q, 'evidence_kind': kind, 'request': request.to_dict(),
                         **score_retrieval(selected, {**q, 'relevant_chunk_ids': q.get(label_key, [])}),
                         'returned': returned, 'text_evidence': [e.to_dict() for e in result['text_evidence']],
                         'relation_evidence': result['relation_evidence'], 'metric_evidence': result['metric_evidence'],
                         'log': result['log']})
        scored = [r for r in rows if r['recall_at_5'] is not None and r['evidence_kind'] == 'text']
        negatives = [r for r in rows if r['false_evidence'] is not None and r['evidence_kind'] == 'text']
        structured = {}
        for kind in ('metric', 'relation'):
            selected = [r for r in rows if r['evidence_kind'] == kind and r['recall_at_5'] is not None]
            structured[kind] = {'n_labeled': len(selected), 'recall_at_5': ratio(sum(r['recall_at_5'] for r in selected), len(selected)),
                                'mrr_at_5': ratio(sum(r['mrr_at_5'] for r in selected), len(selected)),
                                **{key: ratio(sum(r[key] for r in selected), len(selected)) for key in ('recall_at_3', 'ndcg_at_3', 'ndcg_at_5')}}
        out[name] = {'status': 'evaluated' if any(r['evaluated'] for r in rows) else 'not_evaluated_no_human_labels',
                     'n_questions': len(rows), 'n_labeled': len(scored), 'n_no_answer_labeled': len(negatives),
                     'n_human_labeled_total': sum(r['evaluated'] for r in rows), 'structured_scores': structured,
                     'recall_at_5': ratio(sum(r['recall_at_5'] for r in scored), len(scored)),
                     'mrr_at_5': ratio(sum(r['mrr_at_5'] for r in scored), len(scored)),
                     **{key: ratio(sum(r[key] for r in scored), len(scored)) for key in ('recall_at_3', 'ndcg_at_3', 'ndcg_at_5')},
                     'no_answer_false_evidence_rate': ratio(sum(r['false_evidence'] for r in negatives), len(negatives)),
                     'no_answer_false_answer_rate': None,
                     'no_answer_note': 'Returning a candidate is scored separately from answering; human answer judgement pending.',
                     'questions': rows}
    return {'question_set_version': data['question_set_version'], 'split': data['split'],
            'corpus_binding': corpus_binding(engine), 'provider': engine.provider.descriptor, 'baselines': out}
