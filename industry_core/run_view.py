"""Explicit, read-only access to a completed snapshot or an unaccepted staging run."""
from __future__ import annotations

from pathlib import Path

from .errors import GateError, IntegrityError
from .run_context import canonical_bytes, digest_bytes, file_hash, read_json, within
from .snapshot_store import SnapshotStore, require_binding


def available_runs(data_root, *, include_staging=False):
    runs = Path(data_root) / 'runs'
    result = []
    for location in ([runs, runs / '.staging'] if include_staging else [runs]):
        if location.exists():
            result.extend(p.name for p in location.iterdir() if p.is_dir() and not p.name.startswith('.') and (p / 'run.json').is_file())
    return sorted(set(result))


def run_folder(data_root, run_id, *, include_staging=False):
    store = SnapshotStore(data_root)
    store._validate_id(run_id)
    complete = within(store.runs, run_id)
    if complete.is_dir():
        return complete
    if include_staging and store._staging(run_id).is_dir():
        return store._staging(run_id)
    raise GateError('Selected run is unavailable; staging must be explicitly enabled')


def run_digest(data_root, run_id, *, include_staging=False):
    """Hash bytes, not mtimes: cached pages must still detect altered artifacts."""
    folder = run_folder(data_root, run_id, include_staging=include_staging)
    rows = [(p.relative_to(folder).as_posix(), file_hash(p)) for p in sorted(folder.rglob('*')) if p.is_file()]
    return digest_bytes(canonical_bytes(rows))


class RunView:
    def __init__(self, data_root, run_id, *, include_staging=False):
        self.data_root = Path(data_root).resolve()
        self.folder = run_folder(self.data_root, run_id, include_staging=include_staging)
        store = SnapshotStore(self.data_root)
        self.context, self.manifest = store._verify(self.folder, run_id)
        self.is_staging = self.folder == store._staging(run_id)
        if not self.is_staging and self.context.run_status != 'completed':
            raise IntegrityError('Published run is not completed')
        self.digest = run_digest(self.data_root, run_id, include_staging=include_staging)
        self._payloads = {}

    def has(self, relative):
        return relative in self.manifest['artifacts']

    def read_payload(self, run_id, relative):
        if run_id != self.context.run_id:
            raise IntegrityError('Read requested a different run')
        record = self.manifest['artifacts'].get(relative)
        if record is None:
            raise GateError(f'Required stage artifact is not available: {relative}')
        path = within(self.folder, relative)
        if file_hash(path) != record['sha256']:
            raise IntegrityError('Run artifact hash changed')
        if relative not in self._payloads:
            envelope = read_json(path)
            if envelope['run_id'] != run_id or envelope['artifact_type'] != record['artifact_type']:
                raise IntegrityError('Run artifact identity changed')
            require_binding(envelope['payload'], run_id, self.context.acceptance_profile)
            self._payloads[relative] = envelope['payload']
        return self._payloads[relative]

    def payload(self, relative):
        return self.read_payload(self.context.run_id, relative)
