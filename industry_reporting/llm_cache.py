"""Validated LLM response cache, separate from immutable run snapshots.

Only responses whose claims all passed validation are stored. A hit requires every
key component to match; offline reads keep the original generation mode.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from industry_core.errors import IntegrityError
from industry_core.run_context import canonical_bytes, digest_bytes
from industry_core.schemas import SCHEMA_VERSION

CACHE_VERSION = 'qa-llm-cache-v1'


def normalize_query(query):
    return ' '.join(str(query).split()).lower()


def cache_key(*, run_id, query, intent, filters, evidence_digest, model_id, model_revision, prompt_version,
              generation_parameters, generation_mode, validator_version):
    components = {'run_id': run_id, 'normalized_query': normalize_query(query), 'intent': intent, 'filters': filters,
                  'evidence_digest': evidence_digest, 'model_id': model_id, 'model_revision': model_revision,
                  'prompt_version': prompt_version, 'generation_parameters': generation_parameters,
                  'schema_version': SCHEMA_VERSION, 'generation_mode': generation_mode, 'validator_version': validator_version,
                  'cache_version': CACHE_VERSION}
    return digest_bytes(canonical_bytes(components)), components


def evidence_digest(rows):
    """Digest over the exact evidence IDs and texts the model saw."""
    return digest_bytes(canonical_bytes([{'id': r['id'], 'text_sha256': hashlib.sha256(r['text'].encode('utf-8')).hexdigest()} for r in rows]))


class LLMCache:
    def __init__(self, directory):
        self.directory = Path(directory)

    def _path(self, key):
        return self.directory / key[:2] / f'{key}.json'

    def get(self, key, components):
        path = self._path(key)
        if not path.is_file():
            return None
        record = json.loads(path.read_text(encoding='utf-8'))
        body = {k: record[k] for k in ('components', 'response', 'generation')}
        if record.get('sha256') != digest_bytes(canonical_bytes(body)):
            raise IntegrityError('LLM cache entry changed after it was written')
        if record['components'] != components:
            return None
        return record

    def put(self, key, components, response, generation, *, validated):
        if not validated:
            return False
        body = {'components': components, 'response': response, 'generation': generation}
        record = {**body, 'sha256': digest_bytes(canonical_bytes(body)), 'stored_at': datetime.now(timezone.utc).isoformat(timespec='seconds')}
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix('.tmp')
        temporary.write_text(json.dumps(record, ensure_ascii=False, sort_keys=True), encoding='utf-8')
        temporary.replace(path)
        return True
