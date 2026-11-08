"""Immutable, versioned V2 business contracts. No credentials belong here."""
from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from decimal import Decimal, InvalidOperation
from collections.abc import Mapping
import math
import re
from types import MappingProxyType
from typing import Any

from .date_policy import TIMEZONE, instant, iso_instant, require_available
from .errors import InputError
from .state_policy import forbid_secrets

SCHEMA_VERSION = '2.0.0'
CHECK_STATUSES = frozenset({'passed', 'failed', 'insufficient', 'not_checked', 'not_applicable', 'requires_review'})
PROVENANCE = frozenset({'original', 'authorized_excerpt', 'curated_note', 'synthetic_fixture', 'legacy_unverified'})
RELATION_TYPES = frozenset({'BELONGS_TO', 'PRODUCES', 'SUPPLIES', 'SERVES', 'COMPETES_WITH', 'INVESTS_IN', 'AFFECTS', 'LOCATED_IN', 'HAS_RISK', 'COOPERATES_WITH'})
REVIEW_STATUSES = frozenset({'candidate', 'auto_accepted', 'human_approved', 'rejected', 'superseded'})
# Negated/hypothetical statements never become Relation objects; they are isolated.
RELATION_MODALITIES = frozenset({'asserted', 'planned', 'conditional'})
INFERENCE_KINDS = frozenset({'direct', 'contextual', 'inferred'})
EVENT_TYPES = frozenset({'earnings_change', 'new_product', 'capacity_expansion', 'financing_mna', 'customer_cooperation', 'policy_release', 'price_change', 'litigation_penalty', 'technology_route'})
MODES = frozenset({'research_full', 'demo_hybrid', 'offline'})
HASH = re.compile(r'^[a-f0-9]{64}$')
RUN_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,95}$')


def freeze(value):
    if isinstance(value, Mapping):
        return MappingProxyType({str(k): freeze(v) for k, v in value.items()})
    if isinstance(value, (tuple, list)):
        return tuple(freeze(v) for v in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(freeze(v) for v in value)
    return value


def plain(value):
    if is_dataclass(value):
        return {f.name: plain(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, Mapping):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [plain(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted(plain(v) for v in value)
    if isinstance(value, Decimal):
        return str(value)
    return value


class Contract:
    def to_dict(self):
        return plain(self)

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise InputError(f'{cls.__name__} requires an object')
        known = {f.name for f in fields(cls)}
        if set(data) - known:
            raise InputError(f'Unknown fields for {cls.__name__}: {sorted(set(data)-known)}')
        try:
            return cls(**data)
        except TypeError as exc:
            raise InputError(f'Missing/invalid fields for {cls.__name__}') from exc


def nonempty(value, field):
    if not isinstance(value, str) or not value.strip():
        raise InputError(f'{field} must be a nonempty string')


def valid_hash(value, field):
    if not isinstance(value, str) or not HASH.fullmatch(value):
        raise InputError(f'{field} must be a SHA-256 digest')


def decimal_value(value):
    if value is None:
        return None
    if isinstance(value, bool):
        raise InputError('Boolean is not a metric value')
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise InputError('Invalid metric value') from exc
    if not result.is_finite():
        raise InputError('Metric values must be finite or null')
    return result


@dataclass(frozen=True)
class RunContext(Contract):
    run_id: str
    schema_version: str
    industry_id: str
    company_ids: tuple[str, ...]
    research_cutoff: str
    timezone: str
    report_periods: tuple[str, ...]
    comparison_scope: str
    build_mode: str
    document_manifest_hash: str
    financial_data_hash: str
    dictionary_hash: str
    reviewed_relations_hash: str
    code_version: str
    parser_version: str
    chunker_version: str
    embedding_model_id: str
    embedding_revision: str
    embedding_files_hash: str
    retrieval_config: Mapping[str, Any]
    prompt_version: str
    report_template_version: str
    configured_model: str | None
    created_at: str
    run_status: str
    acceptance_profile: str
    acceptance_config_hash: str
    supplemental_inputs_hash: str | None = None

    def __post_init__(self):
        forbid_secrets(self.retrieval_config)
        if not isinstance(self.run_id, str) or not RUN_ID.fullmatch(self.run_id):
            raise InputError('Invalid run_id')
        if self.schema_version != SCHEMA_VERSION:
            raise InputError('Unsupported schema version')
        if self.timezone != TIMEZONE:
            raise InputError('The research timezone must be Asia/Shanghai')
        if self.build_mode not in MODES:
            raise InputError('Invalid build mode')
        if self.run_status not in {'created', 'building', 'completed', 'failed'}:
            raise InputError('Invalid run status')
        for name in ('document_manifest_hash', 'financial_data_hash', 'dictionary_hash', 'reviewed_relations_hash', 'embedding_files_hash', 'acceptance_config_hash'):
            valid_hash(getattr(self, name), name)
        if self.supplemental_inputs_hash is not None:
            valid_hash(self.supplemental_inputs_hash, 'supplemental_inputs_hash')
        if self.acceptance_profile not in {'verification', 'minimal', 'full'}:
            raise InputError('Unknown frozen acceptance profile')
        if not re.fullmatch(r'(?:[a-f0-9]{7,40}|sha256:[a-f0-9]{64})', self.code_version):
            raise InputError('code_version must identify a Git commit or source manifest hash')
        if self.configured_model is not None and not isinstance(self.configured_model, str):
            raise InputError('configured_model must be a model ID or null')
        for name in ('industry_id', 'comparison_scope', 'code_version', 'parser_version', 'chunker_version', 'embedding_model_id', 'embedding_revision', 'prompt_version', 'report_template_version'):
            nonempty(getattr(self, name), name)
        for name in ('company_ids', 'report_periods'):
            value = getattr(self, name)
            if isinstance(value, str) or not value or len(set(value)) != len(value):
                raise InputError(f'{name} must be a nonempty unique sequence')
            for item in value:
                nonempty(item, name)
            object.__setattr__(self, name, tuple(value))
        if not isinstance(self.retrieval_config, Mapping):
            raise InputError('retrieval_config must be an object')
        object.__setattr__(self, 'retrieval_config', freeze(self.retrieval_config))
        object.__setattr__(self, 'research_cutoff', iso_instant(self.research_cutoff))
        object.__setattr__(self, 'created_at', iso_instant(self.created_at, 'time'))


@dataclass(frozen=True)
class ExecutionContext(Contract):
    run_id: str
    requested_mode: str
    effective_mode: str
    requested_model: str | None
    effective_model: str | None
    cache_hit: bool
    fallback_reason: str | None

    def __post_init__(self):
        if not RUN_ID.fullmatch(self.run_id) or self.requested_mode not in MODES:
            raise InputError('Invalid execution context')
        if self.effective_mode not in {'offline', 'cloud', 'cached', 'local_template', 'lexical_fallback'}:
            raise InputError('Invalid effective mode')
        if self.requested_mode == 'offline' and self.effective_mode == 'cloud':
            raise InputError('Offline execution cannot call cloud models')
        if self.effective_mode == 'cached' and not self.cache_hit:
            raise InputError('Cached execution must record a cache hit')


@dataclass(frozen=True)
class SourceRef(Contract):
    document_id: str
    version: str
    title: str
    source_url: str
    locator: Mapping[str, Any]
    published_at: str
    available_at: str
    provenance_kind: str
    date_precision: str = 'day'

    def __post_init__(self):
        for name in ('document_id', 'version', 'title', 'source_url'):
            nonempty(getattr(self, name), name)
        if self.provenance_kind not in PROVENANCE:
            raise InputError('Invalid provenance kind')
        if not isinstance(self.locator, Mapping) or not self.locator:
            raise InputError('A format-appropriate source locator is required')
        object.__setattr__(self, 'locator', freeze(self.locator))
        require_available(self.available_at, self.available_at, published_at=self.published_at, date_precision=self.date_precision)
        object.__setattr__(self, 'available_at', iso_instant(self.available_at))


@dataclass(frozen=True)
class SourceDocument(Contract):
    document_id: str
    document_version: str
    parent_document_id: str | None
    source_document_key: str
    title: str
    source_type: str
    source_name: str
    source_url: str
    original_url: str
    published_at: str | None
    date_precision: str
    collected_at: str
    company_ids: tuple[str, ...]
    industry_id: str
    local_path: str
    media_type: str
    sha256: str
    source_status: str
    authenticity_status: str
    license_note: str
    content_period_start: str | None
    content_period_end: str | None
    provenance_kind: str
    original_locator: Mapping[str, Any] | None = None

    def __post_init__(self):
        for name in ('document_id', 'document_version', 'source_document_key', 'title', 'source_type', 'source_name', 'local_path', 'media_type', 'industry_id', 'license_note'):
            nonempty(getattr(self, name), name)
        valid_hash(self.sha256, 'source sha256')
        if self.provenance_kind not in PROVENANCE:
            raise InputError('Invalid provenance kind')
        if self.provenance_kind == 'authorized_excerpt' and not self.original_locator:
            raise InputError('Authorized excerpts require an original source locator')
        if self.original_locator is not None:
            object.__setattr__(self, 'original_locator', freeze(self.original_locator))
        if self.date_precision not in {'day', 'time', 'unknown'}:
            raise InputError('Invalid date precision')
        if self.source_status not in {'registered', 'validated', 'archived', 'rejected'}:
            raise InputError('Invalid source state')
        if self.authenticity_status not in {'pending', 'verified', 'rejected'}:
            raise InputError('Invalid source authenticity state')
        if self.published_at is not None and self.date_precision != 'unknown':
            instant(self.published_at, self.date_precision)
        instant(self.collected_at, 'time')
        if isinstance(self.company_ids, str):
            raise InputError('company_ids must be a sequence')
        object.__setattr__(self, 'company_ids', tuple(self.company_ids))


@dataclass(frozen=True)
class Evidence(Contract):
    evidence_id: str
    evidence_kind: str
    run_id: str
    text_or_value: Any
    source_ref: SourceRef
    score_details: Mapping[str, float]
    match_reason: str
    verification_status: str
    chunk_id: str | None = None
    metric_id: str | None = None
    relation_id: str | None = None

    def __post_init__(self):
        if isinstance(self.source_ref, dict):
            object.__setattr__(self, 'source_ref', SourceRef.from_dict(self.source_ref))
        if not isinstance(self.source_ref, SourceRef):
            raise InputError('Evidence requires a canonical SourceRef')
        nonempty(self.evidence_id, 'evidence_id')
        if not RUN_ID.fullmatch(self.run_id):
            raise InputError('Invalid evidence run_id')
        if self.verification_status not in CHECK_STATUSES:
            raise InputError('Invalid evidence verification status')
        if self.evidence_kind not in {'chunk', 'metric', 'relation', 'event'}:
            raise InputError('Unknown evidence kind')
        for key, value in self.score_details.items():
            if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
                raise InputError(f'Invalid retrieval score: {key}')
        object.__setattr__(self, 'score_details', freeze(self.score_details))
        object.__setattr__(self, 'text_or_value', freeze(self.text_or_value))


@dataclass(frozen=True)
class MetricFact(Contract):
    metric_id: str
    company_id: str
    metric_code: str
    metric_name: str
    value_raw: Decimal | None
    unit_raw: str
    currency_raw: str | None
    value_normalized: Decimal | None
    unit_normalized: str
    currency_normalized: str | None
    period_start: str
    period_end: str
    period_type: str
    value_type: str
    statement_scope: str
    business_segment: str
    accounting_basis: str
    published_at: str
    available_at: str
    source_document_id: str
    source_document_version: str
    source_locator: Mapping[str, Any]
    quality_status: str
    comparison_status: str
    formula_id: str | None = None
    input_metric_ids: tuple[str, ...] = ()
    normalization_rule_id: str | None = None

    def __post_init__(self):
        if self.period_type not in {'annual', 'half_year', 'quarter_cumulative', 'quarter'}:
            raise InputError('Invalid metric period type')
        if self.value_type not in {'period_flow', 'cumulative_flow', 'point_balance', 'ratio'}:
            raise InputError('Invalid metric value type')
        if instant(self.period_start) > instant(self.period_end):
            raise InputError('Metric period is reversed')
        for name in ('value_raw', 'value_normalized'):
            object.__setattr__(self, name, decimal_value(getattr(self, name)))
        object.__setattr__(self, 'source_locator', freeze(self.source_locator))
        object.__setattr__(self, 'input_metric_ids', tuple(self.input_metric_ids))
        instant(self.available_at)


@dataclass(frozen=True)
class MetricReviewRecord(Contract):
    review_record_id: str
    metric_id: str
    input_hash: str
    source_sha256: str
    catalog_sha256: str
    label: str
    reviewer_type: str
    reviewer_id: str
    comment: str
    reviewed_at: str
    observation: Mapping[str, Any]

    def __post_init__(self):
        allowed = {'human': {'verified', 'rejected'}, 'model_review': {'model_supports', 'model_disputes'}}
        if self.label not in allowed.get(self.reviewer_type, set()):
            raise InputError('Only an actual human record can verify or reject a financial fact')
        for name in ('review_record_id', 'metric_id', 'reviewer_id', 'comment'):
            nonempty(getattr(self, name), name)
        for name in ('input_hash', 'source_sha256', 'catalog_sha256'):
            valid_hash(getattr(self, name), name)
        instant(self.reviewed_at, 'time')
        if not isinstance(self.observation, Mapping):
            raise InputError('Financial review observation must be an object')
        object.__setattr__(self, 'observation', freeze(self.observation))


@dataclass(frozen=True)
class Claim(Contract):
    claim_id: str
    run_id: str
    claim_type: str
    text: str
    subject_ids: tuple[str, ...]
    metric_code: str | None
    stated_value: Decimal | None
    unit: str | None
    currency: str | None
    period: Any
    scope: str | None
    evidence_ids: tuple[str, ...]
    formula_id: str | None
    input_fact_ids: tuple[str, ...]
    check_status: str = 'not_checked'
    check_items: tuple[Any, ...] = ()
    issues: tuple[str, ...] = ()
    support_level: str = 'unassessed'

    def __post_init__(self):
        if self.check_status not in CHECK_STATUSES:
            raise InputError('Invalid Claim check status')
        nonempty(self.claim_id, 'claim_id')
        if not RUN_ID.fullmatch(self.run_id):
            raise InputError('Invalid Claim run_id')
        if self.check_status == 'passed' and not self.check_items:
            raise InputError('A Claim without check items cannot be marked passed')
        object.__setattr__(self, 'stated_value', decimal_value(self.stated_value))
        for name in ('subject_ids', 'evidence_ids', 'input_fact_ids', 'check_items', 'issues', 'period'):
            object.__setattr__(self, name, freeze(getattr(self, name)))


@dataclass(frozen=True)
class ValidationResult(Contract):
    object_id: str
    status: str
    check_items: tuple[Any, ...]
    issues: tuple[str, ...]
    validator_version: str

    def __post_init__(self):
        if self.status not in CHECK_STATUSES:
            raise InputError('Unknown validation status')
        if self.status == 'passed' and not self.check_items:
            raise InputError('No checks cannot count as passed')
        object.__setattr__(self, 'check_items', freeze(self.check_items))
        object.__setattr__(self, 'issues', tuple(self.issues))


@dataclass(frozen=True)
class Chunk(Contract):
    chunk_id: str
    document_id: str
    document_version: str
    run_id: str
    text: str
    content_hash: str
    section_path: tuple[str, ...]
    paragraph_ids: tuple[str, ...]
    page_start: int | None
    page_end: int | None
    locator_type: str
    locator: Mapping[str, Any]
    published_at: str
    available_at: str
    company_ids: tuple[str, ...]
    entity_ids: tuple[str, ...]
    source_quality: float
    parser_version: str
    chunker_version: str
    is_table: bool
    table_id: str | None
    unit_context: str | None
    period_context: str | None

    def __post_init__(self):
        import hashlib
        nonempty(self.text, 'chunk text')
        valid_hash(self.content_hash, 'content_hash')
        if self.content_hash != hashlib.sha256(self.text.encode('utf-8')).hexdigest():
            raise InputError('Chunk content hash mismatch')
        if self.locator_type not in {'pdf', 'html', 'csv'}:
            raise InputError('Unsupported chunk locator type')
        if self.locator_type != 'pdf' and (self.page_start is not None or self.page_end is not None):
            raise InputError('HTML/CSV cannot have invented PDF page numbers')
        if self.locator_type == 'pdf' and (not isinstance(self.page_start, int) or not isinstance(self.page_end, int) or self.page_start < 1 or self.page_end < self.page_start):
            raise InputError('Invalid physical PDF page interval')
        for name in ('section_path', 'paragraph_ids', 'company_ids', 'entity_ids', 'locator'):
            object.__setattr__(self, name, freeze(getattr(self, name)))
        instant(self.available_at)


@dataclass(frozen=True)
class Relation(Contract):
    relation_id: str
    subject_id: str
    relation_type: str
    object_id: str
    valid_from: str | None
    valid_to: str | None
    available_at: str
    evidence_ids: tuple[str, ...]
    evidence_document_versions: Mapping[str, str]
    confidence: float
    confidence_components: Mapping[str, float]
    extractor_version: str
    review_status: str
    review_record_ids: tuple[str, ...]
    inference_kind: str
    modality: str = 'asserted'
    rule_ids: tuple[str, ...] = ()
    input_relation_ids: tuple[str, ...] = ()

    def __post_init__(self):
        if self.relation_type not in RELATION_TYPES or self.review_status not in REVIEW_STATUSES:
            raise InputError('Invalid relation type/review status')
        if self.modality not in RELATION_MODALITIES:
            raise InputError('Negated/conditional statements cannot form a relation')
        if self.inference_kind not in INFERENCE_KINDS:
            raise InputError('Unknown relation inference kind')
        if self.inference_kind == 'inferred' and not self.input_relation_ids:
            raise InputError('An inferred relation must cite its input relations')
        # Program inferences and planned/conditional statements need a human decision.
        if self.review_status == 'auto_accepted' and (self.inference_kind == 'inferred' or self.modality != 'asserted'):
            raise InputError('Only stated, asserted relations can be accepted automatically')
        if self.subject_id == self.object_id:
            raise InputError('A relation cannot link an entity to itself')
        for name in ('relation_id', 'subject_id', 'object_id', 'extractor_version'):
            nonempty(getattr(self, name), name)
        if not 0 <= self.confidence <= 1 or not math.isfinite(self.confidence):
            raise InputError('Invalid extraction confidence')
        if self.review_status in {'auto_accepted', 'human_approved'} and not self.evidence_ids:
            raise InputError('Accepted relations must have evidence')
        if self.review_status == 'human_approved' and not self.review_record_ids:
            raise InputError('Human approval requires actual review record references')
        if self.valid_from is not None and self.valid_to is not None and instant(self.valid_from) > instant(self.valid_to):
            raise InputError('Relation validity interval is reversed')
        for name in ('evidence_ids', 'evidence_document_versions', 'confidence_components', 'review_record_ids', 'rule_ids', 'input_relation_ids'):
            object.__setattr__(self, name, freeze(getattr(self, name)))
        instant(self.available_at)


@dataclass(frozen=True)
class Event(Contract):
    event_id: str
    event_type: str
    event_time: str
    time_precision: str
    available_at: str
    subject_ids: tuple[str, ...]
    affected_ids: tuple[str, ...]
    polarity: str
    evidence_ids: tuple[str, ...]
    status: str
    review_status: str = 'candidate'
    extractor_version: str = 'unspecified'

    def __post_init__(self):
        instant(self.event_time, self.time_precision)
        instant(self.available_at)
        if self.event_type not in EVENT_TYPES:
            raise InputError('Unknown event type')
        if self.status not in {'candidate', 'planned', 'occurred', 'rejected', 'superseded'}:
            raise InputError('Invalid event status')
        if self.review_status not in REVIEW_STATUSES:
            raise InputError('Invalid event review status')
        if self.polarity not in {'positive', 'negative', 'neutral', 'uncertain'}:
            raise InputError('Unknown event impact must be uncertain')
        if not self.evidence_ids or not self.subject_ids:
            raise InputError('An event requires a subject and evidence')
        # A disclosure cannot report as occurred something dated after itself.
        if self.status == 'occurred' and instant(self.event_time, self.time_precision) > instant(self.available_at):
            raise InputError('An occurred event cannot postdate its supporting disclosure')
        for name in ('subject_ids', 'affected_ids', 'evidence_ids'):
            object.__setattr__(self, name, tuple(getattr(self, name)))


@dataclass(frozen=True)
class ReviewRecord(Contract):
    review_record_id: str
    object_id: str
    input_hash: str
    label: str
    reviewer_type: str
    reviewer_id: str
    comment: str
    reviewed_at: str

    def __post_init__(self):
        if self.reviewer_type not in {'human', 'model_review'}:
            raise InputError('Reviewer type must distinguish humans from model_review')
        if self.reviewer_type == 'model_review' and self.label == 'human_approved':
            raise InputError('Model self-review cannot be recorded as human approval')
        valid_hash(self.input_hash, 'review input hash')
        nonempty(self.reviewer_id, 'reviewer_id')
        instant(self.reviewed_at, 'time')


@dataclass(frozen=True)
class Entity(Contract):
    entity_id: str
    name: str
    entity_type: str
    aliases: tuple[str, ...]
    codes: Mapping[str, str]
    region: str | None
    industry_id: str
    alignment_method: str
    source_ids: tuple[str, ...]
    status: str

    def __post_init__(self):
        for name in ('entity_id', 'name', 'industry_id', 'alignment_method'):
            nonempty(getattr(self, name), name)
        if self.entity_type not in {'company', 'product', 'policy', 'industry', 'region', 'risk'}:
            raise InputError('Unknown entity type')
        if self.status not in {'standard', 'candidate', 'rejected', 'superseded'}:
            raise InputError('Unknown entity state')
        for name in ('aliases', 'codes', 'source_ids'):
            object.__setattr__(self, name, freeze(getattr(self, name)))


@dataclass(frozen=True)
class SearchRequest(Contract):
    query: str
    company_ids: tuple[str, ...] = ()
    source_types: tuple[str, ...] = ()
    cutoff: str | None = None
    top_k: int = 5

    def __post_init__(self):
        nonempty(self.query, 'query')
        if isinstance(self.top_k, bool) or not isinstance(self.top_k, int) or not 1 <= self.top_k <= 100:
            raise InputError('top_k must be an integer between 1 and 100')
        object.__setattr__(self, 'company_ids', tuple(self.company_ids))
        object.__setattr__(self, 'source_types', tuple(self.source_types))

    def validate_context(self, context):
        from .date_policy import tightened_cutoff
        if set(self.company_ids) - set(context.company_ids):
            raise InputError('Query companies exceed the frozen research scope')
        return tightened_cutoff(context.research_cutoff, self.cutoff)


@dataclass(frozen=True)
class MetricRequest(Contract):
    company_ids: tuple[str, ...]
    metric_code: str
    period: str
    scope: str
    currency: str | None

    def __post_init__(self):
        for name in ('metric_code', 'period', 'scope'):
            nonempty(getattr(self, name), name)
        if isinstance(self.company_ids, str) or not self.company_ids:
            raise InputError('Explicit metric company IDs are required')
        object.__setattr__(self, 'company_ids', tuple(self.company_ids))
