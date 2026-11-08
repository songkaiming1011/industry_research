"""Immutable local source archiving and offline source/run validation."""
from dataclasses import replace
from pathlib import Path
import shutil
import json
from urllib.parse import urldefrag

from industry_core.date_policy import publication_available, require_available
from industry_core.errors import GateError, InputError, IntegrityError
from industry_core.run_context import file_hash, read_json, within
from industry_core.schemas import SourceDocument
from industry_core.snapshot_store import atomic_json
from industry_core.state_policy import require_provenance


def independent_source_count(sources, profile):
    """Merge common original identities/URLs while retaining all source records."""
    parents = {}
    def find(key):
        parents.setdefault(key, key)
        if parents[key] != key:
            parents[key] = find(parents[key])
        return parents[key]
    for source in sources:
        if source.provenance_kind in {'original', 'authorized_excerpt'}:
            key = 'source:' + source.source_document_key
            url = 'url:' + urldefrag(source.original_url or source.source_url)[0]
            parents[find(key)] = find(url)
        elif source.provenance_kind == 'synthetic_fixture' and profile == 'verification':
            find('fixture:' + source.source_document_key)
    return len({find(key) for key in list(parents)})


class SourceImporter:
    def __init__(self, data_root):
        self.data_root = Path(data_root).resolve()

    def import_file(self, file_path, metadata):
        original = Path(file_path).resolve()
        if not original.is_file():
            raise IntegrityError('Cannot import a missing original file')
        suffix = original.suffix.lower()
        if suffix not in {'.pdf', '.html', '.htm', '.csv', '.tsv'}:
            raise InputError('Unsupported original source format')
        digest = file_hash(original)
        relative = f'sources/{digest[:2]}/{digest}{suffix}'
        payload = dict(metadata)
        if payload.get('sha256') not in (None, digest):
            raise IntegrityError('Supplied source hash differs from actual bytes')
        payload.update(sha256=digest, local_path=relative)
        payload.setdefault('source_status', 'registered')
        payload.setdefault('authenticity_status', 'pending')
        source = SourceDocument.from_dict(payload)
        registry_path = self.data_root / 'sources/source_versions.json'
        registry = read_json(registry_path) if registry_path.exists() else {'versions': {}}
        identity = json.dumps([source.document_id, source.document_version], ensure_ascii=False)
        previous = registry['versions'].get(identity)
        if previous is not None and previous['sha256'] != digest:
            raise IntegrityError('A source version is immutable; register a new document_version')
        destination = within(self.data_root, relative)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            if file_hash(destination) != digest:
                raise IntegrityError('Archived source bytes were changed')
        else:
            # xb avoids silently overwriting a source created by another import.
            with original.open('rb') as incoming, destination.open('xb') as outgoing:
                shutil.copyfileobj(incoming, outgoing)
            if file_hash(destination) != digest:
                raise IntegrityError('Source bytes changed during import')
        registry['versions'][identity] = {'sha256': digest, 'local_path': relative, 'provenance_kind': source.provenance_kind}
        atomic_json(registry_path, registry)
        return source

    def validate_for_run(self, source, context):
        if not isinstance(source, SourceDocument):
            raise InputError('A canonical SourceDocument is required')
        require_provenance(source.provenance_kind, context.acceptance_profile)
        if source.industry_id != context.industry_id or set(source.company_ids) - set(context.company_ids):
            raise GateError('Source is outside the frozen research scope')
        if source.authenticity_status != 'verified' or source.source_status not in {'validated', 'archived'}:
            raise GateError('Source authenticity/validation remains pending')
        if source.published_at is None or source.date_precision == 'unknown':
            raise GateError('Source disclosure date is unknown')
        require_available(publication_available(source.published_at, source.date_precision), context.research_cutoff)
        path = within(self.data_root, source.local_path)
        if not path.is_file() or file_hash(path) != source.sha256:
            raise IntegrityError('Source file is missing or differs from its registered version')
        expected = {'.pdf': {'application/pdf'}, '.html': {'text/html', 'application/xhtml+xml'}, '.htm': {'text/html', 'application/xhtml+xml'}, '.csv': {'text/csv'}, '.tsv': {'text/tab-separated-values'}}
        if source.media_type not in expected.get(path.suffix.lower(), set()):
            raise GateError('Registered media type conflicts with the actual file route')
        return path
