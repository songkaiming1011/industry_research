"""Offline evaluation artifacts, retaining every prediction and counterexample."""
from pathlib import Path

from industry_core.run_context import read_json, within
from industry_reporting.stages import build_qa_engine
from .extraction import extraction_evaluation
from .failures import failure_injection
from .retrieval import retrieval_evaluation, corpus_binding
from .human_records import human_records

REPO = Path(__file__).resolve().parents[1]
ACCEPTANCE_QUESTIONS = REPO / 'config/industry/retrieval_acceptance_questions_v1.json'


def evaluate_run(view, config, *, questions=None, extraction_labels=None):
    from industry_core.run_validator import financial_evaluation
    from industry_core.input_bundle import frozen_validation_inputs
    engine = build_qa_engine(view, view.context.run_id, config, requested_mode='offline')
    frozen = frozen_validation_inputs(view)
    dev_path = within(view.data_root, 'evaluation/retrieval_dev_questions_v1.json')
    development = frozen.get('development_questions') if frozen is not None else (read_json(dev_path) if dev_path.is_file() else None)
    acceptance = questions if questions is not None else (frozen.get('acceptance_questions') if frozen is not None else read_json(ACCEPTANCE_QUESTIONS))
    if extraction_labels is None and frozen is not None:
        extraction_labels = frozen.get('extraction_labels')
    if frozen is None and questions is None and all(s['provenance_kind'] == 'synthetic_fixture' for s in view.payload('processed/sources.json')):
        acceptance = {'question_set_version': 'synthetic_fixture_acceptance', 'split': 'acceptance',
                      'questions': [{'question_id': 'fixture_acc', 'query': view.context.company_ids[0] + ' products fixture',
                                     'company_ids': list(view.context.company_ids), 'label_status': 'unlabeled', 'relevant_chunk_ids': []}]}
    if not development:
        if view.context.acceptance_profile != 'verification':
            from industry_core.errors import GateError
            raise GateError('Formal evaluation requires an explicit development set')
        development = {'question_set_version': 'synthetic_fixture_dev', 'split': 'development',
                       'questions': [{'question_id': 'fixture_dev', 'query': 'synthetic_fixture CATL', 'label_status': 'unlabeled'}]}
    if view.context.acceptance_profile != 'verification' and (not development or not acceptance):
        from industry_core.errors import GateError
        raise GateError('Formal evaluation requires an explicit development set')
    if acceptance is None:
        from industry_core.errors import GateError
        raise GateError('A frozen acceptance question set is required')
    result = {'retrieval_development': retrieval_evaluation(engine.search, development),
              'retrieval_acceptance': retrieval_evaluation(engine.search, acceptance, development=development),
              'failure_injection': failure_injection(engine),
              'financial': financial_evaluation(view, engine.calculator),
              'extraction': extraction_evaluation(view, engine.search.dictionary, annotations=extraction_labels),
              'human_reviews': human_records(view),
              'question_set_frozen': {**acceptance, 'corpus_binding': corpus_binding(engine.search)}}
    from .answers import answer_evaluation
    from .qa_experiment import run_question_set, score_judgements, REVIEW_KIND
    from industry_core.run_context import code_manifest
    reviews = frozen.get('answer_reviews') if frozen else None
    if reviews is not None and reviews.get('review_kind') not in (None, REVIEW_KIND):
        from industry_core.errors import InputError
        raise InputError('Unsupported answer review contract')
    experiment_review = reviews is not None and reviews.get('review_kind') == REVIEW_KIND
    result['answers'] = answer_evaluation(view, acceptance, None if experiment_review else reviews)
    result['question_answers'] = run_question_set(view, engine, acceptance, execution_code_version=code_manifest(REPO)['code_version'])
    result['question_answer_judgements'] = score_judgements(result['question_answers'], reviews if experiment_review else None)
    # These are annotation fields, never model-generated judgements.
    for q in result['question_set_frozen']['questions']:
        for key in ('annotator_id', 'annotator_type', 'labeled_at', 'should_answer', 'necessary_facts', 'expected_insufficiency', 'relevance_grades'):
            q.setdefault(key, None)
        q.setdefault('cutoff', view.context.research_cutoff)
        q.setdefault('comparable_periods', [])
        q.setdefault('evidence_kind', 'text')
        q.setdefault('relevant_metric_ids', [])
        q.setdefault('relevant_relation_ids', [])
    return result
