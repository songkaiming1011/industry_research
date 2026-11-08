"""V2 index stage and run-scoped engine loading."""
from __future__ import annotations

import base64
import hashlib
import time

import numpy as np

from industry_core.errors import GateError, IntegrityError
from industry_core.run_context import read_json, within
from industry_core.schemas import plain

from .embedding_provider import LEXICAL_FALLBACK, provider_from_config
from .search_engine import DEFAULTS, ENGINE_VERSION, TOKENIZER_VERSION, BM25, SearchEngine


def _payload(store, run_id, relative):
    if hasattr(store, 'read_payload'):
        return store.read_payload(run_id, relative)
    return read_json(store._staging(run_id) / relative)['payload']


def _requires_semantic(store, context):
    acceptance = _payload(store, context.run_id, 'logs/acceptance_config.json')
    return bool(acceptance['profiles'][context.acceptance_profile].get('require_semantic'))


def chunk_entity_map(chunks, dictionary):
    """Explicit standard-entity mentions per chunk (no issuer self-reference inference)."""
    from knowledge.entity_linker import find_mentions
    result = {}
    for chunk in chunks:
        linked, _ = find_mentions(chunk['text'], dictionary)
        result[chunk['chunk_id']] = sorted({m['entity_id'] for m in linked})
    return result


def _encode_dense(matrix):
    array = np.ascontiguousarray(matrix, dtype='<f4')
    raw = array.tobytes()
    return {'dtype': 'float32_le', 'shape': list(array.shape), 'sha256': hashlib.sha256(raw).hexdigest(),
            'data_base64': base64.b64encode(raw).decode('ascii')}


def _decode_dense(payload):
    raw = base64.b64decode(payload['data_base64'])
    if hashlib.sha256(raw).hexdigest() != payload['sha256']:
        raise IntegrityError('Stored chunk vectors changed')
    return np.frombuffer(raw, dtype='<f4').reshape(payload['shape'])


def _dictionary(config, context):
    from knowledge.entity_dictionary import CanonicalDictionary
    return CanonicalDictionary.load(within(config['data_root'], config['dictionary']), research_company_ids=context.company_ids)


def index_stage(context, config, store):
    if (config.get('embedding_model_id') != LEXICAL_FALLBACK) and context.embedding_model_id != config.get('embedding_model_id'):
        raise GateError('Embedding model differs from the frozen RunContext')
    provider, fallback = provider_from_config(config, profile_requires_semantic=_requires_semantic(store, context))
    if provider.descriptor['files_hash'] != context.embedding_files_hash:
        raise GateError('Local embedding files differ from the frozen RunContext')
    chunks = _payload(store, context.run_id, 'processed/chunks.json')
    dictionary = _dictionary(config, context)
    started = time.perf_counter()
    entities = chunk_entity_map(chunks, dictionary)
    entity_seconds = time.perf_counter() - started
    started = time.perf_counter()
    bm25 = BM25([c['text'] for c in chunks], k1=DEFAULTS['k1'], b=DEFAULTS['b'])
    bm25_seconds = time.perf_counter() - started
    started = time.perf_counter()
    vectors = provider.fit_encode([c['text'] for c in chunks])
    embed_seconds = time.perf_counter() - started
    chunk_ids = [c['chunk_id'] for c in chunks]
    store.write_artifact(context.run_id, 'indices/chunk_entities.json', {'linker': 'exact-alias-linker-v1', 'dictionary_version': dictionary.version, 'chunk_entities': entities}, artifact_type='chunk_entities')
    vector_record = {'chunk_ids_sha256': hashlib.sha256('\n'.join(chunk_ids).encode('utf-8')).hexdigest()}
    if provider.is_semantic:
        dense = _encode_dense(vectors)
        store.write_artifact(context.run_id, 'indices/chunk_vectors.json', {'provider': provider.descriptor, 'chunk_ids': chunk_ids, 'vectors': dense}, artifact_type='chunk_vectors')
        vector_record.update(stored=True, vectors_sha256=dense['sha256'], shape=dense['shape'])
    else:
        vector_record.update(stored=False, note='TF-IDF baseline is refit deterministically from chunks at load time', shape=list(vectors.shape))
    store.write_artifact(context.run_id, 'indices/retrieval_config.json', {
        'engine_version': ENGINE_VERSION, 'tokenizer_version': TOKENIZER_VERSION, 'retrieval_config': plain(context.retrieval_config),
        'options': DEFAULTS, 'provider': provider.descriptor, 'effective_mode': 'semantic' if provider.is_semantic else LEXICAL_FALLBACK,
        **fallback, 'bm25': bm25.stats(), 'vectors': vector_record,
        'timings_seconds': {'entity_linking': round(entity_seconds, 3), 'bm25': round(bm25_seconds, 3), 'embedding': round(embed_seconds, 3)},
        'hard_filters': ['available_at <= cutoff', 'company_ids ∩ request', 'source_type ∈ request', 'relations: human_approved|auto_accepted', 'metrics: verified'],
    }, artifact_type='retrieval_config')
    return {'status': 'succeeded'}


def load_engine(store, run_id, config, *, context=None):
    """Rebuild a SearchEngine from one run's staging artifacts; refuses mismatched vectors."""
    from industry_core.schemas import MetricFact
    context = context or (store.context if hasattr(store, 'read_payload') else store.building_context(run_id))
    retrieval = _payload(store, run_id, 'indices/retrieval_config.json')
    chunks = _payload(store, run_id, 'processed/chunks.json')
    chunk_ids = [c['chunk_id'] for c in chunks]
    if hashlib.sha256('\n'.join(chunk_ids).encode('utf-8')).hexdigest() != retrieval['vectors']['chunk_ids_sha256']:
        raise IntegrityError('Chunks differ from the indexed chunk list')
    provider, _ = provider_from_config(config, profile_requires_semantic=retrieval['provider']['is_semantic'])
    if provider.descriptor != retrieval['provider']:
        raise IntegrityError('Embedding provider differs from the one that built the index')
    if provider.is_semantic:
        stored = _payload(store, run_id, 'indices/chunk_vectors.json')
        if stored['chunk_ids'] != chunk_ids:
            raise IntegrityError('Vector rows do not match chunk order')
        vectors = _decode_dense(stored['vectors'])
    else:
        vectors = provider.fit_encode([c['text'] for c in chunks])
    entities = _payload(store, run_id, 'indices/chunk_entities.json')['chunk_entities']
    relations = _payload(store, run_id, 'processed/relations.json')
    metrics = [MetricFact.from_dict(m).to_dict() for m in _payload(store, run_id, 'processed/metrics.json')]
    return SearchEngine(context=context, chunks=chunks, sources=_payload(store, run_id, 'processed/sources.json'),
                        dictionary=_dictionary(config, context), provider=provider, chunk_vectors=vectors,
                          chunk_entities=entities, relations=relations, metrics=metrics,
                          relation_evidence=_payload(store, run_id, 'processed/relation_evidence.json'), options=retrieval['options'])
