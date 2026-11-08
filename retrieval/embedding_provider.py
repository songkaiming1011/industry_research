"""Local embedding providers. Never downloads; never labels TF-IDF as semantic."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import numpy as np

from industry_core.errors import GateError, InputError
from industry_core.run_context import canonical_bytes, digest_bytes, file_hash

LEXICAL_FALLBACK = 'lexical_fallback'
OFFLINE_ENV = {'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1', 'HF_DATASETS_OFFLINE': '1'}


def verify_model_directory(directory, *, model_id, revision):
    """Return (manifest, files_hash) after checking every recorded file hash."""
    directory = Path(directory)
    manifest_path = directory / 'model_manifest.json'
    if not manifest_path.is_file():
        raise GateError('Local model manifest is missing; run the preparation step first')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    if (manifest.get('model_id'), manifest.get('revision')) != (model_id, revision):
        raise GateError('Local model id/revision differs from the research configuration')
    rows = []
    for name, record in sorted(manifest['files'].items()):
        path = directory / name
        if not path.is_file() or path.stat().st_size != record['size'] or file_hash(path) != record['sha256']:
            raise GateError(f'Local model file {name} is missing or changed')
        rows.append({'path': name, 'sha256': record['sha256']})
    if any(p.suffix in {'.bin', '.pt', '.pkl', '.py'} for p in directory.rglob('*') if p.is_file()):
        raise GateError('Model directory contains pickle/code files; only safetensors weights are accepted')
    return manifest, digest_bytes(canonical_bytes(rows))


class LexicalFallbackProvider:
    """Character n-gram TF-IDF baseline; explicitly not a semantic model."""

    kind = LEXICAL_FALLBACK
    is_semantic = False

    def __init__(self):
        from sklearn.feature_extraction.text import TfidfVectorizer
        self._vectorizer = TfidfVectorizer(analyzer='char', ngram_range=(2, 4), min_df=1, sublinear_tf=True, norm='l2', dtype=np.float32)
        self.descriptor = {'provider': LEXICAL_FALLBACK, 'is_semantic': False, 'model_id': None, 'revision': None,
                           'files_hash': digest_bytes(b''), 'parameters': {'analyzer': 'char', 'ngram_range': [2, 4], 'sublinear_tf': True}}

    def fit_encode(self, texts):
        return self._vectorizer.fit_transform(texts)

    def encode_queries(self, texts):
        return self._vectorizer.transform(texts)


class SentenceTransformerProvider:
    """Local sentence-transformers model, loaded offline from a hash-verified directory."""

    is_semantic = True
    kind = 'local_semantic'

    def __init__(self, directory, *, model_id, revision, query_instruction='', batch_size=64, max_seq_length=512):
        manifest, files_hash = verify_model_directory(directory, model_id=model_id, revision=revision)
        for key, value in OFFLINE_ENV.items():
            os.environ[key] = value
        import torch
        from sentence_transformers import SentenceTransformer
        torch.manual_seed(0)
        self._model = SentenceTransformer(str(directory), device='cpu', local_files_only=True, trust_remote_code=False)
        self._model.max_seq_length = max_seq_length
        self._batch_size = batch_size
        self._query_instruction = query_instruction
        self.descriptor = {'provider': 'sentence_transformers', 'is_semantic': True, 'model_id': model_id, 'revision': revision,
                           'files_hash': files_hash, 'licenses': manifest.get('licenses', []),
                           'parameters': {'device': 'cpu', 'normalize_embeddings': True, 'batch_size': batch_size,
                                          'max_seq_length': max_seq_length, 'query_instruction': query_instruction,
                                          'dimension': int(getattr(self._model, 'get_embedding_dimension', self._model.get_sentence_embedding_dimension)())}}

    def _encode(self, texts):
        return self._model.encode(list(texts), batch_size=self._batch_size, normalize_embeddings=True,
                                  convert_to_numpy=True, show_progress_bar=False).astype(np.float32)

    def fit_encode(self, texts):
        return self._encode(texts)

    def encode_queries(self, texts):
        return self._encode([self._query_instruction + t for t in texts])


def provider_from_config(config, *, profile_requires_semantic):
    """Explicit choice: a verified local model, or a recorded lexical fallback."""
    model_id = config.get('embedding_model_id')
    if model_id == LEXICAL_FALLBACK or not config.get('model_directory'):
        if profile_requires_semantic:
            raise GateError('This acceptance profile requires a local semantic embedding model')
        return LexicalFallbackProvider(), {'fallback_reason': 'no local semantic model configured'}
    from industry_core.run_context import within
    directory = within(config['data_root'], config['model_directory'])
    options = config.get('retrieval', {}).get('embedding', {})
    try:
        return SentenceTransformerProvider(directory, model_id=model_id, revision=config['embedding_revision'],
                                           query_instruction=options.get('query_instruction', ''),
                                           batch_size=int(options.get('batch_size', 64)),
                                           max_seq_length=int(options.get('max_seq_length', 512))), {}
    except GateError as exc:
        if profile_requires_semantic:
            raise
        return LexicalFallbackProvider(), {'fallback_reason': str(exc)}


def embedding_files_hash(config):
    if config.get('embedding_model_id') == LEXICAL_FALLBACK or not config.get('model_directory'):
        return digest_bytes(b'')
    from industry_core.run_context import within
    try:
        return verify_model_directory(within(config['data_root'], config['model_directory']),
                                      model_id=config['embedding_model_id'], revision=config['embedding_revision'])[1]
    except (GateError, InputError):
        return digest_bytes(b'')
