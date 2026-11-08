"""Allowed transitions; approval labels are never inferred from confidence."""
from .errors import InputError, GateError

TRANSITIONS = {
    'run': {'created': {'building', 'failed'}, 'building': {'completed', 'failed'}, 'completed': set(), 'failed': set()},
    'source': {'registered': {'validated', 'rejected'}, 'validated': {'archived', 'rejected'}, 'archived': set(), 'rejected': set()},
    'metric': {'unverified': {'verified', 'rejected'}, 'verified': {'superseded', 'rejected'}, 'rejected': set(), 'superseded': set()},
    'relation': {'candidate': {'auto_accepted', 'human_approved', 'rejected'}, 'auto_accepted': {'human_approved', 'rejected', 'superseded'}, 'human_approved': {'rejected', 'superseded'}, 'rejected': set(), 'superseded': set()},
    'claim': {'not_checked': {'passed', 'failed', 'insufficient', 'not_applicable', 'requires_review'}, 'passed': set(), 'failed': set(), 'insufficient': set(), 'not_applicable': set(), 'requires_review': set()},
}
SECRET_FIELDS = frozenset({'api_key', 'token', 'secret', 'password', 'authorization', 'tushare_token', 'qwen_api_key', 'access_token', 'refresh_token'})


def require_transition(kind, current, target):
    if kind not in TRANSITIONS or current not in TRANSITIONS[kind]:
        raise InputError('Unknown state machine or state')
    if target not in TRANSITIONS[kind][current]:
        raise GateError(f'Forbidden {kind} transition: {current} -> {target}')


def forbid_secrets(value):
    from collections.abc import Mapping
    if isinstance(value, Mapping):
        for key, item in value.items():
            if str(key).lower() in SECRET_FIELDS:
                raise InputError('Credentials are prohibited in research configuration/artifacts')
            forbid_secrets(item)
    elif isinstance(value, (tuple, list)):
        for item in value:
            forbid_secrets(item)


def require_provenance(provenance_kind, profile):
    if profile not in {'verification', 'minimal', 'full'}:
        raise InputError('Unknown acceptance profile')
    if provenance_kind in {'synthetic_fixture', 'legacy_unverified'} and profile != 'verification':
        raise GateError('Synthetic/legacy records cannot enter a formal research profile')
