"""Human adjudication of exact recorded answers, separate from retrieval candidates."""
from industry_core.date_policy import instant
from industry_core.errors import InputError
from industry_core.run_context import canonical_bytes, digest_bytes
from .retrieval import ratio


def answer_evaluation(view, questions, reviews=None):
    answers = view.payload('qa/answers.json')['answers']
    artifact_hash = view.manifest['artifacts']['qa/answers.json']['sha256']
    labels = {q['query']: q for q in questions['questions']}
    supplied = (reviews or {}).get('records', [])
    if supplied and ((reviews or {}).get('run_id') != view.context.run_id
                     or reviews.get('answers_sha256') != artifact_hash):
        raise InputError('Answer judgements must bind to the exact run and answer artifact')
    by_hash = {digest_bytes(canonical_bytes(a)): a for a in answers}
    latest = {}
    for r in supplied:
        if (r.get('answer_sha256') not in by_hash or r.get('reviewer_type') != 'human'
                or not str(r.get('reviewer_id', '')).strip() or not str(r.get('comment', '')).strip()
                or type(r.get('makes_unsupported_answer')) is not bool):
            raise InputError('Answer judgement requires an actual human and exact recorded answer')
        at = instant(r.get('reviewed_at'), 'time')
        key = r['answer_sha256']
        if key in latest and latest[key][0] == at and latest[key][1] != r:
            raise InputError('Conflicting answer judgements at the same time')
        if key not in latest or at > latest[key][0]:
            latest[key] = (at, r)
    rows, negatives = [], []
    for answer_hash, answer in by_hash.items():
        q = labels.get(answer['question'])
        matching_scope = bool(q and not q.get('source_types') and not q.get('company_ids')
                              and (not q.get('cutoff') or instant(q['cutoff']) == instant(view.context.research_cutoff)))
        negative = bool(matching_scope and q.get('label_status') == 'human_labeled_no_answer')
        review = latest.get(answer_hash, (None, None))[1]
        if negative and review is not None:
            negatives.append(review['makes_unsupported_answer'])
        rows.append({'answer_sha256': answer_hash, 'answer': answer, 'question_label': q,
                     'human_no_answer_label': negative, 'human_judgement': review,
                     'status': 'human_reviewed' if review else 'not_evaluated_no_human_answer_judgement'})
    return {'run_id': view.context.run_id, 'answers_sha256': artifact_hash,
            'status': 'evaluated' if negatives else 'not_evaluated_no_matched_no_answer_judgements',
            'no_answer_false_answer_rate': ratio(sum(negatives), len(negatives)),
            'no_answer_judged_count': len(negatives), 'records': rows,
            'note': 'Recorded QA only; unmatched queries or explicit company/source/tighter-cutoff filters are not scored. A dedicated filtered answer must be recorded separately.'}
