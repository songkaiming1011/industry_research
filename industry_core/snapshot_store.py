"""Staging, strict provenance envelopes and immutable completed run snapshots."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import json
import os

from .errors import InputError, IntegrityError, GateError, IndustryError
from .run_context import canonical_bytes, digest_bytes, file_hash, read_json, within
from .schemas import SCHEMA_VERSION, RUN_ID, RunContext
from .state_policy import require_transition, require_provenance


def require_binding(payload, run_id, profile):
    from collections.abc import Mapping
    if isinstance(payload, Mapping):
        if 'run_id' in payload and payload['run_id'] != run_id:
            raise IntegrityError('Nested business object belongs to a different run')
        if 'schema_version' in payload and payload['schema_version'] != SCHEMA_VERSION:
            raise IntegrityError('Nested business object has a different schema')
        if 'provenance_kind' in payload:
            require_provenance(payload['provenance_kind'], profile)
        for value in payload.values():
            require_binding(value, run_id, profile)
    elif isinstance(payload, (list, tuple)):
        for value in payload:
            require_binding(value, run_id, profile)


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    data = canonical_bytes(value)
    try:
        with temporary.open('xb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except OSError as exc:
        raise IntegrityError('Atomic artifact write failed') from exc


def require_acceptance(folder, context, manifest):
    key = 'evaluation/acceptance.json'
    if key not in manifest['artifacts']:
        raise GateError('Canonical acceptance decision is required for publication')
    decision = read_json(folder / key)['payload']
    if context.supplemental_inputs_hash is not None:
        bundle_key = 'evaluation/input_bundle.json'
        if bundle_key not in manifest['artifacts'] or decision.get('validation_inputs_sha256') != manifest['artifacts'][bundle_key]['sha256']:
            raise GateError('Acceptance must bind the exact frozen validation input bundle')
    gates = decision.get('gates', {})
    config_key = 'logs/acceptance_config.json'
    if config_key in manifest['artifacts']:
        frozen = read_json(folder / config_key)['payload']
        mandatory = set(frozen['mandatory_ratios']) | {'required_artifacts', 'frozen_profile_binding', 'frozen_acceptance_config',
                                                      'minimum_sources', 'minimum_companies', 'minimum_common_metrics', 'minimum_reviewed_relations'}
        if mandatory - set(gates):
            raise GateError('Canonical acceptance omits required gates')
    allowed_na = {'key_financial_check_coverage', 'key_financial_check_pass_rate'} if context.acceptance_profile == 'verification' else set()
    if (decision.get('passed') is not True or decision.get('run_id') != context.run_id
            or decision.get('profile') != context.acceptance_profile
            or decision.get('acceptance_config_hash') != context.acceptance_config_hash
            or not gates or any(g.get('status') not in {'passed', 'not_applicable'} for g in gates.values())
            or any(g.get('status') == 'not_applicable' and k not in allowed_na for k, g in gates.items())):
        raise GateError('Canonical acceptance has not passed for this frozen profile')


class SnapshotStore:
    def __init__(self, data_root):
        self.data_root = Path(data_root).resolve()
        self.runs = self.data_root / 'runs'

    def _validate_id(self, run_id):
        if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id):
            raise InputError('Invalid run_id')

    def _staging(self, run_id):
        self._validate_id(run_id)
        return within(self.runs, '.staging/' + run_id)

    def create(self, context):
        if not isinstance(context, RunContext) or context.run_status != 'created':
            raise InputError('A new run must have created status')
        stage = self._staging(context.run_id)
        if (self.runs / context.run_id).exists() or stage.exists():
            raise InputError('run_id already exists; create a new run instead of overwriting')
        stage.parent.mkdir(parents=True, exist_ok=True)
        try:
            stage.mkdir()
        except FileExistsError as exc:
            raise InputError('run_id was already allocated') from exc
        atomic_json(stage / 'run.json', context.to_dict())
        atomic_json(stage / 'artifact_manifest.json', {'schema_version': SCHEMA_VERSION, 'run_id': context.run_id, 'acceptance_profile': context.acceptance_profile, 'artifacts': {}})
        return context

    def building_context(self, run_id):
        stage = self._staging(run_id)
        context = RunContext.from_dict(read_json(stage / 'run.json'))
        if context.run_id != run_id:
            raise IntegrityError('Staging run_id mismatch')
        return context

    def transition(self, run_id, target):
        self._validate_id(run_id)
        if (self.runs / run_id).exists():
            raise GateError('Completed snapshots are immutable')
        context = self.building_context(run_id)
        require_transition('run', context.run_status, target)
        if target == 'completed':
            raise GateError('Only finalize can complete a run')
        updated = replace(context, run_status=target)
        atomic_json(self._staging(run_id) / 'run.json', updated.to_dict())
        return updated

    def write_artifact(self, run_id, relative, payload, *, artifact_type):
        context = self.building_context(run_id)
        if context.run_status != 'building':
            raise GateError('Artifacts can only be written while building')
        stage = self._staging(run_id)
        path = within(stage, relative)
        if relative.replace('\\', '/') in {'run.json', 'artifact_manifest.json'}:
            raise InputError('Reserved artifact name')
        if path.exists():
            raise IntegrityError('A stage artifact cannot be silently overwritten')
        require_binding(payload, run_id, context.acceptance_profile)
        envelope = {'schema_version': SCHEMA_VERSION, 'run_id': run_id, 'artifact_type': artifact_type, 'payload': payload}
        atomic_json(path, envelope)
        manifest = read_json(stage / 'artifact_manifest.json')
        key = path.relative_to(stage).as_posix()
        manifest['artifacts'][key] = {'sha256': file_hash(path), 'size': path.stat().st_size, 'run_id': run_id, 'schema_version': SCHEMA_VERSION, 'artifact_type': artifact_type}
        atomic_json(stage / 'artifact_manifest.json', manifest)
        return path

    def _verify(self, folder, requested_id, *, required=(), verify_hashes=True):
        context = RunContext.from_dict(read_json(folder / 'run.json'))
        manifest = read_json(folder / 'artifact_manifest.json')
        if context.run_id != requested_id or manifest.get('run_id') != requested_id or manifest.get('schema_version') != SCHEMA_VERSION:
            raise IntegrityError('Snapshot run/schema mismatch')
        if manifest.get('acceptance_profile') != context.acceptance_profile:
            raise IntegrityError('Snapshot acceptance profile mismatch')
        records = manifest.get('artifacts')
        if not isinstance(records, dict) or set(required) - set(records):
            raise IntegrityError('Required artifacts are missing')
        actual_files = {p.relative_to(folder).as_posix() for p in folder.rglob('*') if p.is_file()} - {'run.json', 'artifact_manifest.json'}
        if actual_files != set(records):
            raise IntegrityError('Unregistered or missing files in the snapshot')
        if context.run_status == 'completed':
            if manifest.get('context_sha256') != file_hash(folder / 'run.json'):
                raise IntegrityError('Frozen RunContext hash changed')
            if not records:
                raise IntegrityError('A completed snapshot cannot be empty')
        for relative, record in records.items():
            path = within(folder, relative)
            if not path.is_file():
                raise IntegrityError('Registered artifact is missing')
            if record.get('run_id') != requested_id or record.get('schema_version') != SCHEMA_VERSION:
                raise IntegrityError('Artifact registration has a different run/schema')
            if verify_hashes and (record.get('sha256') != file_hash(path) or record.get('size') != path.stat().st_size):
                raise IntegrityError('Artifact content/hash changed')
            artifact = read_json(path)
            if artifact.get('run_id') != requested_id or artifact.get('schema_version') != SCHEMA_VERSION or artifact.get('artifact_type') != record.get('artifact_type'):
                raise IntegrityError('Artifact envelope has a different run/schema/type')
            require_binding(artifact.get('payload'), requested_id, context.acceptance_profile)
        if context.acceptance_profile != 'verification':
            config_key = 'logs/acceptance_config.json'
            if config_key not in records:
                raise IntegrityError('Formal snapshots require a frozen acceptance configuration')
            accepted_config = read_json(folder / config_key)['payload']
            if digest_bytes(canonical_bytes(accepted_config)) != context.acceptance_config_hash:
                raise IntegrityError('Acceptance configuration hash changed')
            if (context.run_status == 'completed' or required) and set(accepted_config.get('required_artifacts', ())) - set(records):
                raise IntegrityError('Formal required artifact set is incomplete')
        if context.run_status == 'completed' and ('evaluation/acceptance.json' in records or context.supplemental_inputs_hash is not None):
            require_acceptance(folder, context, manifest)
        return context, manifest

    def finalize(self, run_id, *, required_artifacts, acceptance_passed):
        stage = self._staging(run_id)
        context = self.building_context(run_id)
        require_transition('run', context.run_status, 'completed')
        if acceptance_passed is not True or not required_artifacts:
            self.transition(run_id, 'failed')
            raise GateError('Required acceptance has not passed')
        try:
            _, manifest = self._verify(stage, run_id, required=required_artifacts)
            if 'evaluation/acceptance.json' in required_artifacts or context.acceptance_profile != 'verification' or context.supplemental_inputs_hash is not None:
                require_acceptance(stage, context, manifest)
        except IndustryError:
            self.transition(run_id, 'failed')
            raise
        complete = replace(context, run_status='completed')
        atomic_json(stage / 'run.json', complete.to_dict())
        manifest['context_sha256'] = file_hash(stage / 'run.json')
        manifest['required_artifacts'] = sorted(required_artifacts)
        atomic_json(stage / 'artifact_manifest.json', manifest)
        destination = within(self.runs, run_id)
        if destination.exists():
            raise IntegrityError('Completed destination already exists')
        stage.rename(destination)
        return self.load_run(run_id)

    def load_run(self, run_id, verify_hashes=True):
        self._validate_id(run_id)
        folder = within(self.runs, run_id)
        manifest = read_json(folder / 'artifact_manifest.json')
        context, _ = self._verify(folder, run_id, required=manifest.get('required_artifacts', ()), verify_hashes=verify_hashes)
        if context.run_status != 'completed':
            raise GateError('Only completed snapshots can be loaded for research')
        return context

    def load_artifact(self, run_id, relative, *, expected_type=None):
        self.load_run(run_id)
        folder = within(self.runs, run_id)
        manifest = read_json(folder / 'artifact_manifest.json')
        path = within(folder, relative)
        record = manifest['artifacts'].get(path.relative_to(folder).as_posix())
        if not record:
            raise IntegrityError('Unregistered artifact requested')
        if expected_type is not None and record['artifact_type'] != expected_type:
            raise IntegrityError('Unexpected artifact type')
        return read_json(path)['payload']
