"""Synthetic fixtures; identities below are not actual human evaluations."""
from types import SimpleNamespace
import pytest
from industry_core.errors import InputError
from industry_core.run_context import canonical_bytes, digest_bytes
from industry_evaluation.answers import answer_evaluation


def fixture():
    answer = {'run_id': 'synthetic_fixture', 'question': 'synthetic_fixture no answer', 'answer': 'insufficient', 'answer_status': 'insufficient'}
    view = SimpleNamespace(context=SimpleNamespace(run_id='synthetic_fixture', research_cutoff='2025-08-30T23:59:59+08:00'),
                           payload=lambda _: {'answers': [answer]},
                           manifest={'artifacts': {'qa/answers.json': {'sha256': 'a' * 64}}})
    questions = {'questions': [{'query': answer['question'], 'label_status': 'human_labeled_no_answer'}]}
    review = {'run_id': 'synthetic_fixture', 'answers_sha256': 'a' * 64, 'records': [{
        'answer_sha256': digest_bytes(canonical_bytes(answer)), 'reviewer_type': 'human',
        'reviewer_id': 'synthetic_fixture_identity', 'comment': 'synthetic_fixture judgement',
        'reviewed_at': '2026-10-28T12:00:00+08:00', 'makes_unsupported_answer': False}]}
    return view, questions, review


def test_no_judgement_does_not_estimate_false_answer_rate():
    v, q, _ = fixture()
    result = answer_evaluation(v, q)
    assert result['no_answer_false_answer_rate'] is None and result['no_answer_judged_count'] == 0


@pytest.mark.parametrize('unsupported', [True, False])
def test_exact_recorded_answer_judgement(unsupported):
    v, q, r = fixture()
    r['records'][0]['makes_unsupported_answer'] = unsupported
    result = answer_evaluation(v, q, r)
    assert result['no_answer_judged_count'] == 1
    assert result['no_answer_false_answer_rate'] == float(unsupported)


@pytest.mark.parametrize('problem', ['run', 'artifact', 'answer', 'model', 'empty', 'conflict'])
def test_stale_or_nonhuman_judgement_rejected(problem):
    v, q, r = fixture()
    if problem == 'run': r['run_id'] = 'other_fixture'
    elif problem == 'artifact': r['answers_sha256'] = 'b' * 64
    elif problem == 'answer': r['records'][0]['answer_sha256'] = 'b' * 64
    elif problem == 'model': r['records'][0]['reviewer_type'] = 'model_review'
    elif problem == 'empty': r['records'][0]['reviewer_id'] = ''
    else: r['records'].append({**r['records'][0], 'makes_unsupported_answer': True})
    with pytest.raises(InputError): answer_evaluation(v, q, r)


def test_unmatched_question_does_not_score():
    v, q, r = fixture()
    q['questions'][0]['query'] = 'other_fixture'
    assert answer_evaluation(v, q, r)['no_answer_false_answer_rate'] is None


@pytest.mark.parametrize('scope', [{'company_ids': ['CATL']}, {'source_types': ['policy']}, {'cutoff': '2025-01-01T00:00:00+08:00'}])
def test_other_fact_scope_cannot_score_a_broader_recorded_answer(scope):
    v, q, r = fixture()
    q['questions'][0].update(scope)
    assert answer_evaluation(v, q, r)['no_answer_false_answer_rate'] is None
