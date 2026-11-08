"""Strict serial orchestration. Unimplemented necessary stages cannot pass."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse, urldefrag

from .date_policy import SHANGHAI, publication_available, require_available
from .errors import GateError, InputError, IndustryError, StageUnavailable
from .run_context import read_json, file_hash, within, code_manifest, context_from_config, digest_bytes, canonical_bytes
from .schemas import SCHEMA_VERSION, SourceDocument
from .snapshot_store import SnapshotStore, atomic_json
from .state_policy import require_provenance

STAGES = ('ingest', 'parse', 'extract', 'review', 'graph', 'finance', 'index', 'qa', 'report', 'validate')
REPO = Path(__file__).resolve().parents[1]


def acceptance_config():
    return read_json(REPO / 'config/industry/acceptance_v2.json')


def preflight(config, *, profile=None):
    profile = profile or config['acceptance_profile']
    acceptance = acceptance_config()
    if profile not in acceptance['profiles']:
        raise InputError('Unknown acceptance profile')
    limits = acceptance['profiles'][profile]
    root = Path(config['data_root'])
    manifest = read_json(within(root, config['manifest']))
    if not isinstance(manifest, dict) or manifest.get('schema_version') != SCHEMA_VERSION or not isinstance(manifest.get('documents'), list):
        raise GateError('Manifest must use the V2 registered-source contract')
    documents = [SourceDocument.from_dict(row) for row in manifest['documents']]
    ids, identities, companies = set(), set(), set()
    for source in documents:
        identity = (source.document_id, source.document_version)
        if identity in ids:
            raise GateError('Duplicate source document version')
        ids.add(identity)
        require_provenance(source.provenance_kind, profile)
        if source.industry_id != config['industry_id'] or not set(source.company_ids).issubset(config['company_ids']):
            raise GateError('Source company/industry exceeds the research scope')
        if source.authenticity_status != 'verified' or source.source_status not in {'validated', 'archived'}:
            raise GateError('A required source has not passed authenticity validation')
        if source.published_at is None or source.date_precision == 'unknown':
            raise GateError('An unknown disclosure date cannot pass the date gate')
        available = publication_available(source.published_at, source.date_precision)
        require_available(available, config['research_cutoff'])
        path = within(root, source.local_path)
        if not path.is_file():
            raise GateError('Required local original/excerpt is missing')
        if file_hash(path) != source.sha256:
            raise GateError('Registered original source hash mismatch')
        if source.provenance_kind in {'original', 'authorized_excerpt'}:
            original = source.original_url or source.source_url
            parsed = urlparse(original)
            if parsed.scheme not in {'http', 'https'} or not parsed.netloc or 'xxx' in original.lower():
                raise GateError('Original source URL is not resolvable provenance')
            # A duplicate URL cannot inflate the source count via new local IDs.
            identities.add(urldefrag(original)[0])
        elif source.provenance_kind == 'synthetic_fixture' and profile == 'verification':
            identities.add('synthetic:' + source.source_document_key)
        companies.update(source.company_ids)
    from ingestion.source_importer import independent_source_count
    source_count = independent_source_count(documents, profile)
    if source_count < limits['minimum_sources']:
        raise GateError('Insufficient independent local source documents for the selected profile')
    if len(companies) < limits['minimum_companies'] or set(config['company_ids']) - companies:
        raise GateError('Required research companies lack source coverage')
    for field in ('metrics', 'metric_catalog', 'reviewed_relations', 'dictionary'):
        data = read_json(within(root, config[field]))
        if not isinstance(data, dict) or data.get('schema_version') != SCHEMA_VERSION:
            raise GateError(f'{field} has no supported V2 contract')
    return {'status': 'passed', 'profile': profile, 'source_documents': len(documents), 'independent_sources': source_count, 'companies': sorted(companies), 'research_cutoff': config['research_cutoff'], 'remaining_business_acceptance': 'Required during the serial build; preflight is not full acceptance'}


def _embedding_hash(config):
    from retrieval.embedding_provider import embedding_files_hash
    return embedding_files_hash(config)


def unavailable_stage(name):
    def run(context, config, store):
        raise StageUnavailable(f'Necessary stage {name} is not implemented; no completed snapshot was published')
    return run


def execute_stages(context, config, store, handlers, *, required_stages=STAGES, source_manifest=None, frozen_acceptance=None, build_input_bundle=None):
    """Necessary exceptions fail the run, retain staging and propagate nonzero."""
    store.create(context)
    store.transition(context.run_id, 'building')
    events = []
    name = 'context_preparation'
    try:
        if source_manifest is not None:
            store.write_artifact(context.run_id, 'logs/source_manifest.json', source_manifest, artifact_type='source_manifest')
        if frozen_acceptance is not None:
            store.write_artifact(context.run_id, 'logs/acceptance_config.json', frozen_acceptance, artifact_type='acceptance_config')
        if build_input_bundle is not None:
            store.write_artifact(context.run_id, 'logs/build_inputs.json', build_input_bundle, artifact_type='build_inputs')
        for name in required_stages:
            handler = handlers.get(name)
            if handler is None:
                raise StageUnavailable(f'No implementation for necessary stage {name}')
            outcome = handler(store.building_context(context.run_id), config, store)
            if outcome is not None and (not isinstance(outcome, dict) or outcome.get('status') != 'succeeded'):
                raise GateError('A necessary stage did not succeed')
            events.append({'stage': name, 'status': 'succeeded'})
            store.write_artifact(context.run_id, f'logs/build_{len(events):03d}.json', {'run_id': context.run_id, 'events': events}, artifact_type='build_log')
    except Exception as exc:
        events.append({'stage': name, 'status': 'failed', 'error_code': exc.code if isinstance(exc, IndustryError) else 'unexpected_stage_failure'})
        # Exception strings may contain provider credentials; never log them.
        try:
            store.write_artifact(context.run_id, f'logs/build_{len(events):03d}.json', {'run_id': context.run_id, 'events': events}, artifact_type='build_log')
        finally:
            store.transition(context.run_id, 'failed')
        if isinstance(exc, IndustryError):
            raise
        raise GateError('A necessary build stage failed; staging retained') from exc
    return events


def build(config, *, run_id, profile=None, stage=None, handlers=None):
    if stage is not None and stage not in STAGES:
        raise InputError('Unknown build stage')
    config = dict(config)
    if profile is not None:
        config['acceptance_profile'] = profile
    preflight(config)
    code = code_manifest(REPO)
    frozen_acceptance = acceptance_config()
    from .input_bundle import build_inputs
    input_bundle = build_inputs(config)
    context = context_from_config(
        config, run_id=run_id, code_version=code['code_version'],
        created_at=datetime.now(SHANGHAI).isoformat(),
        embedding_files_hash=_embedding_hash(config),
        acceptance_config_hash=digest_bytes(canonical_bytes(frozen_acceptance)),
        supplemental_inputs_hash=digest_bytes(canonical_bytes(input_bundle)),
    )
    # Model files are prepared beforehand (scripts/prepare_embedding_model.py); no download here.
    store = SnapshotStore(config['data_root'])
    required = STAGES if stage is None else STAGES[:STAGES.index(stage) + 1]
    if handlers is None:
        from ingestion.document_processor import ingest_stage, parse_stage
        from knowledge.stages import extract_stage, graph_stage, review_stage
        from industry_finance.stages import finance_stage
        from retrieval.stages import index_stage
        from industry_reporting.stages import qa_stage, report_stage
        from .run_validator import validate_stage
        handlers = {'ingest': ingest_stage, 'parse': parse_stage, 'extract': extract_stage, 'review': review_stage, 'graph': graph_stage, 'finance': finance_stage, 'index': index_stage, 'qa': qa_stage, 'report': report_stage, 'validate': validate_stage}
    events = execute_stages(context, config, store, handlers, required_stages=required, source_manifest=code, frozen_acceptance=frozen_acceptance, build_input_bundle=input_bundle)
    if stage is not None:
        return {'status': 'stage_succeeded', 'run_id': run_id, 'run_status': 'building', 'stage': stage,
                'acceptance_status': 'passed' if stage == 'validate' else 'not_run', 'published_snapshot': False, 'events': events}
    # Successful handlers alone do not establish acceptance. The validator must
    # provide a canonical decision, and all required artifacts must exist.
    manifest = read_json(store._staging(run_id) / 'artifact_manifest.json')
    validation = manifest['artifacts'].get('evaluation/acceptance.json')
    if validation is None:
        store.transition(run_id, 'failed')
        raise GateError('No canonical acceptance decision was produced')
    decision = read_json(store._staging(run_id) / 'evaluation/acceptance.json')['payload']
    complete = store.finalize(run_id, required_artifacts=frozen_acceptance['required_artifacts'], acceptance_passed=decision.get('passed') is True)
    return {'status': 'completed', 'run_id': complete.run_id, 'events': events}


def accept_run(config, *, run_id, profile=None, validation_inputs=None):
    """Append only a new run's missing validate stage; never rebuild or overwrite stages."""
    from .file_lock import exclusive_lock
    from .input_bundle import verify_build_inputs, validation_input_bundle
    from .run_view import RunView
    from .run_validator import validate_stage
    store = SnapshotStore(config['data_root'])
    store._validate_id(run_id)
    if (store.runs / run_id).exists():
        raise GateError('Completed snapshots cannot be accepted again')
    context = store.building_context(run_id)
    if context.run_status != 'building' or context.supplemental_inputs_hash is None:
        raise GateError('Only new pending runs with the report-then-accept contract can continue')
    config = dict(config)
    if profile is not None and profile != context.acceptance_profile:
        raise GateError('Acceptance cannot change the frozen profile')
    config['acceptance_profile'] = context.acceptance_profile
    with exclusive_lock(store.runs / '.locks' / (run_id + '.accept.lock')):
        view = RunView(config['data_root'], run_id, include_staging=True)
        if view.context.run_status != 'building':
            raise GateError('Selected run is no longer pending')
        if code_manifest(REPO)['code_version'] != context.code_version or _embedding_hash(config) != context.embedding_files_hash:
            raise GateError('Code or embedding version changed after report generation')
        verify_build_inputs(view, config)
        preflight(config)
        if view.has('logs/build_010.json') or any(k.startswith('evaluation/') for k in view.manifest['artifacts']):
            raise GateError('Validation was already attempted; create a fresh run')
        build_logs = {k for k in view.manifest['artifacts'] if k.startswith('logs/build_') and k.endswith('.json')
                      and k[len('logs/build_'):-len('.json')].isdigit()}
        if build_logs != {f'logs/build_{i:03d}.json' for i in range(1, 10)}:
            raise GateError('Only the exact nine successful prerequisite stages may be continued')
        events = []
        for i, name in enumerate(STAGES[:-1], 1):
            events.append({'stage': name, 'status': 'succeeded'})
            if view.payload(f'logs/build_{i:03d}.json')['events'] != events:
                raise GateError('The required stage history is incomplete or inconsistent')
        bundle = validation_input_bundle(view, config, manifest_path=validation_inputs)
        try:
            validate_stage(context, config, store, input_bundle=bundle)
            events.append({'stage': 'validate', 'status': 'succeeded'})
            store.write_artifact(run_id, 'logs/build_010.json', {'run_id': run_id, 'events': events}, artifact_type='build_log')
        except Exception as exc:
            events.append({'stage': 'validate', 'status': 'failed', 'error_code': exc.code if isinstance(exc, IndustryError) else 'unexpected_stage_failure'})
            try:
                store.write_artifact(run_id, 'logs/build_010.json', {'run_id': run_id, 'events': events}, artifact_type='build_log')
            finally:
                store.transition(run_id, 'failed')
            if isinstance(exc, IndustryError):
                raise
            raise GateError('Acceptance stage failed; staging retained') from exc
        frozen = view.payload('logs/acceptance_config.json')
        decision = read_json(store._staging(run_id) / 'evaluation/acceptance.json')['payload']
        complete = store.finalize(run_id, required_artifacts=frozen['required_artifacts'], acceptance_passed=decision.get('passed') is True)
        return {'status': 'completed', 'run_id': complete.run_id, 'events': events}
