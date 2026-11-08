"""Only synthetic identities are used; no actual human evaluations are created."""
from types import SimpleNamespace
import pytest
from industry_core.errors import InputError
from industry_evaluation.human_records import human_records, DIMENSIONS


def fixture(monkeypatch, records):
    data = {'report_reviews': {'schema_version': '2.0.0', 'records': records}}
    monkeypatch.setattr('industry_core.input_bundle.frozen_validation_inputs', lambda _: data)
    return SimpleNamespace(data_root='.', context=SimpleNamespace(run_id='synthetic_fixture'),
                           payload=lambda _: {'report_id': 'fixture_report'},
                           manifest={'artifacts': {'reports/report.json': {'sha256': 'a' * 64}}})


def record(**changes):
    return {**{'run_id': 'synthetic_fixture', 'report_id': 'fixture_report', 'report_sha256': 'a' * 64,
               'reviewer_type': 'human', 'reviewer_id': 'synthetic_fixture_identity',
               'reviewed_at': '2026-10-28T10:00:00+08:00', 'ratings': {k: 4 for k in DIMENSIONS},
               'unresolved_critical_errors': []}, **changes}


def test_deduplicate_reviewers_and_preserve_latest_errors(monkeypatch):
    v = fixture(monkeypatch, [record(), record(reviewed_at='2026-10-28T11:00:00+08:00',
        unresolved_critical_errors=['synthetic_fixture unresolved error']), record(reviewer_id='synthetic_fixture_second')])
    result = human_records(v)
    assert result['independent_report_reviewers'] == 2 and result['mean_report_rating'] == 4
    assert result['unresolved_critical_errors'] == ['synthetic_fixture unresolved error']


@pytest.mark.parametrize('changes', [{'reviewer_type': 'model_review'}, {'report_id': 'stale_fixture'},
                                     {'report_sha256': 'b' * 64}, {'ratings': {}}])
def test_wrong_report_or_nonhuman_rejected(monkeypatch, changes):
    with pytest.raises(InputError): human_records(fixture(monkeypatch, [record(**changes)]))


def test_conflicting_simultaneous_review_rejected(monkeypatch):
    with pytest.raises(InputError):
        human_records(fixture(monkeypatch, [record(), record(ratings={k: 2 for k in DIMENSIONS})]))


def test_equivalent_timezones_do_not_bypass_conflict_check(monkeypatch):
    with pytest.raises(InputError):
        human_records(fixture(monkeypatch, [record(), record(reviewed_at='2026-10-28T02:00:00Z', ratings={k: 2 for k in DIMENSIONS})]))
