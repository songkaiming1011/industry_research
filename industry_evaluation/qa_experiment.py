"""Offline question-set answers with exact scope and reproducible human-review bindings."""
from dataclasses import replace
from copy import deepcopy

from industry_core.date_policy import instant, publication_available
from industry_core.errors import InputError, IntegrityError
from industry_core.run_context import canonical_bytes, digest_bytes
from industry_core.schemas import MetricFact, SearchRequest
from industry_finance.calculations import Calculator, FactIndex
from industry_reporting.claim_validator import CanonicalStore
from industry_reporting.qa_engine import ResearchQAEngine
from retrieval.search_engine import SearchEngine
from .retrieval import check_question_set, corpus_binding, ratio

VERSION = 'question-set-qa-v1'
REVIEW_KIND = 'question_set_answer_review_v1'


def question_request(question, context):
    if not isinstance(question.get('question_id'), str) or not question['question_id'].strip():
        raise InputError('Every question requires a nonempty string ID')
    for key in ('company_ids', 'source_types'):
        values = question.get(key, ())
        if (not isinstance(values, (list, tuple)) or any(not isinstance(v, str) or not v.strip() for v in values)
                or len(values) != len(set(values))):
            raise InputError('Question filters must be distinct nonempty string lists')
    request = SearchRequest(query=question['query'], company_ids=tuple(question.get('company_ids', ())),
                            source_types=tuple(question.get('source_types', ())), cutoff=question.get('cutoff'),
                            top_k=question.get('top_k', 5))
    cutoff = request.validate_context(context)
    return replace(request, cutoff=cutoff.isoformat())


class _ScopedSearch(SearchEngine):
    def search(self, request, **kwargs):
        request.validate_context(self.context)
        if self.required_source_types:
            if set(request.source_types) - set(self.required_source_types):
                raise InputError('An internal query cannot widen the question source filter')
            request = replace(request, source_types=request.source_types or self.required_source_types)
        return super().search(request, **kwargs)


def scoped_engine(engine, request, metric_facts):
    cutoff = request.validate_context(engine.context)
    companies = request.company_ids or engine.context.company_ids
    context = replace(engine.context, company_ids=companies, research_cutoff=cutoff.isoformat())
    source_keys = {key for key, s in engine.store.sources.items()
                   if (not request.source_types or s['source_type'] in request.source_types)
                   and publication_available(s['published_at'], s['date_precision']) <= cutoff}
    chunks = {c['chunk_id']: c for c, entities in zip(engine.search.chunks, engine.search.chunk_entities)
              if (c['document_id'], c['document_version']) in source_keys and instant(c['available_at']) <= cutoff
              and (not request.company_ids or (set(c['company_ids']) | set(entities)) & set(companies))}
    evidence = {eid: row for eid, row in engine.store.relation_evidence.items() if row.get('chunk_id') in chunks
                and (row['document_id'], row['document_version']) in source_keys}
    evidence_ids = set(evidence) | {'ev_' + cid for cid in chunks}
    relations = [r for r in engine.store.relations.values() if instant(r['available_at']) <= cutoff
                 and set(r['evidence_ids']) and set(r['evidence_ids']) <= evidence_ids
                 and set(companies) & {r['subject_id'], r['object_id']}]
    facts = [f for f in metric_facts if f.company_id in companies and instant(f.available_at) <= cutoff
             and (f.source_document_id, f.source_document_version) in source_keys]
    calculator = Calculator(FactIndex(facts, engine.calculator.catalog, cutoff=cutoff)) if engine.calculator else None
    # Keep the frozen corpus statistics and vector rows; only query eligibility changes.
    search = _ScopedSearch.__new__(_ScopedSearch)
    search.__dict__ = vars(engine.search).copy()
    search.context = context
    search.required_source_types = request.source_types
    search.relations = [r for r in relations if r['review_status'] in {'human_approved', 'auto_accepted'}]
    search.metrics = [f.to_dict() for f in facts if f.quality_status == 'verified']
    canonical = CanonicalStore(run_id=context.run_id, cutoff=cutoff, chunks=chunks.values(),
                               sources=[s for key, s in engine.store.sources.items() if key in source_keys],
                               relations=relations, relation_evidence=evidence.values(), calculator=calculator,
                               dictionary=engine.search.dictionary)
    return ResearchQAEngine(context=context, search_engine=search, validator_store=canonical,
                            calculator=calculator, requested_mode='offline')


def substantive_answer(answer):
    # Performance measurements are retained in raw output but do not change the answer being judged.
    if isinstance(answer, dict):
        return {k: substantive_answer(v) for k, v in answer.items() if k not in {'timings_ms', 'elapsed_ms'}}
    if isinstance(answer, list):
        return [substantive_answer(v) for v in answer]
    return answer


def run_question_set(view, engine, questions, *, execution_code_version):
    questions = deepcopy(questions)
    requests = [question_request(q, engine.context) for q in questions['questions']]
    check_question_set(questions, engine.search)
    binding = {'run_id': view.context.run_id, 'source_code_version': view.context.code_version,
               'execution_code_version': execution_code_version, 'corpus_binding': corpus_binding(engine.search),
               'question_set_sha256': digest_bytes(canonical_bytes(questions)),
               'artifact_hashes': {name: view.manifest['artifacts'][name]['sha256'] for name in (
                   'reports/report.json', 'processed/chunks.json', 'processed/metrics.json', 'processed/relations.json')}}
    experiment_id = 'qa_experiment_' + digest_bytes(canonical_bytes(binding))[:24]
    metric_facts = [MetricFact.from_dict(row) for row in view.payload('processed/metrics.json')]
    rows = []
    for question, request in zip(questions['questions'], requests):
        qa = scoped_engine(engine, request, metric_facts)
        answer = qa.answer(request.query, company_ids=request.company_ids, top_k=request.top_k).to_dict()
        if answer['execution']['effective_mode'] != 'local_template':
            raise IntegrityError('Question-set experiments must execute the offline local path')
        content = {'question_id': question['question_id'], 'request': request.to_dict(), 'answer': substantive_answer(answer)}
        rows.append({'question': question, 'request': request.to_dict(), 'answer': answer,
                     'answer_sha256': digest_bytes(canonical_bytes(content))})
    aggregate = digest_bytes(canonical_bytes([{'question_id': r['question']['question_id'], 'answer_sha256': r['answer_sha256']} for r in rows]))
    return {'schema_version': '2.0.0', 'version': VERSION, 'experiment_id': experiment_id, **binding,
            'question_set': questions,
            'question_set_version': questions['question_set_version'], 'split': questions['split'],
            'execution': 'offline', 'answers_sha256': aggregate, 'records': rows}


def review_template(experiment):
    return {'schema_version': '2.0.0', 'review_kind': REVIEW_KIND, 'run_id': experiment['run_id'],
            'experiment_id': experiment['experiment_id'], 'answers_sha256': experiment['answers_sha256'], 'records': []}


def score_judgements(experiment, reviews=None):
    latest = {}
    rows = {r['question']['question_id']: r for r in experiment['records']}
    binding_fields = ('run_id', 'source_code_version', 'execution_code_version', 'corpus_binding', 'question_set_sha256', 'artifact_hashes')
    expected_id = 'qa_experiment_' + digest_bytes(canonical_bytes({k: experiment[k] for k in binding_fields}))[:24]
    questions = {q['question_id']: q for q in experiment['question_set']['questions']}
    if (experiment['schema_version'] != '2.0.0' or experiment['version'] != VERSION or experiment['experiment_id'] != expected_id
            or digest_bytes(canonical_bytes(experiment['question_set'])) != experiment['question_set_sha256']
            or len(rows) != len(experiment['records']) or set(rows) != set(questions)
            or any(row['question'] != questions[qid] for qid, row in rows.items())):
        raise IntegrityError('Question set or experiment binding changed')
    hashes = [{'question_id': r['question']['question_id'], 'answer_sha256': r['answer_sha256']} for r in experiment['records']]
    if digest_bytes(canonical_bytes(hashes)) != experiment['answers_sha256']:
        raise IntegrityError('Aggregate answer hash changed')
    for row in experiment['records']:
        content = {'question_id': row['question']['question_id'], 'request': row['request'], 'answer': substantive_answer(row['answer'])}
        if digest_bytes(canonical_bytes(content)) != row['answer_sha256']:
            raise IntegrityError('Recorded answer content changed')
    if reviews is not None:
        expected = review_template(experiment)
        if any(reviews.get(k) != v for k, v in expected.items() if k != 'records') or not isinstance(reviews.get('records'), list):
            raise InputError('Question answer reviews must bind the exact experiment and aggregate answer hash')
        for record in reviews['records']:
            question_id = record.get('question_id')
            if (question_id not in rows or record.get('answer_sha256') != rows[question_id]['answer_sha256']
                    or record.get('reviewer_type') != 'human'
                    or not isinstance(record.get('reviewer_id'), str) or not record['reviewer_id'].strip()
                    or not isinstance(record.get('comment'), str) or not record['comment'].strip()
                    or type(record.get('makes_unsupported_answer')) is not bool):
                raise InputError('Question answer judgement requires an exact answer and actual human record')
            at = instant(record.get('reviewed_at'), 'time')
            if question_id in latest and latest[question_id][0] == at and latest[question_id][1] != record:
                raise InputError('Conflicting question answer judgements at the same time')
            if question_id not in latest or at > latest[question_id][0]:
                latest[question_id] = (at, record)
    records, negatives = [], []
    for question_id, row in rows.items():
        judgement = latest.get(question_id, (None, None))[1]
        negative = row['question'].get('label_status') == 'human_labeled_no_answer'
        if negative and judgement is not None:
            negatives.append(judgement['makes_unsupported_answer'])
        records.append({'question_id': question_id, 'answer_sha256': row['answer_sha256'], 'human_judgement': judgement,
                        'human_no_answer_label': negative})
    return {'experiment_id': experiment['experiment_id'], 'run_id': experiment['run_id'],
            'status': 'evaluated' if negatives else 'not_evaluated_no_matched_no_answer_judgements',
            'questions': len(rows), 'judged_questions': len(latest), 'no_answer_judged_count': len(negatives),
            'no_answer_false_answer_rate': ratio(sum(negatives), len(negatives)), 'records': records}
