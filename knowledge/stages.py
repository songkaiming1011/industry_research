"""V2 extract/review stages: real chunks in, typed candidates and reviews out."""
from __future__ import annotations

import collections

from industry_core.errors import GateError, IntegrityError
from industry_core.run_context import file_hash, read_json, within
from industry_core.schemas import Relation, SourceDocument

from .entity_dictionary import CanonicalDictionary
from .entity_linker import LINKER_VERSION, find_mentions
from .event_extractor import EVENT_EXTRACTOR_VERSION, extract_events
from .relation_extractor import (EXTRACTOR_VERSION, extract_risk_candidates, extract_sentence_candidates,
                                 extract_share_signals, infer_share_competition, merge_candidates)
from .relation_patterns import RULESET_VERSION, compile_rules
from .review_store import apply_reviews, load_review_records


def _payload(store, run_id, relative):
    return read_json(store._staging(run_id) / relative)['payload']


def _issuer(source):
    from .source_context import ISSUER_SOURCE_TYPES
    if source.source_type not in ISSUER_SOURCE_TYPES:
        return None
    if len(source.company_ids) != 1:
        raise GateError('Each issuer filing must name exactly one research company')
    return source.company_ids[0]


def extract_stage(context, config, store):
    root = config['data_root']
    if file_hash(within(root, config['dictionary'])) != context.dictionary_hash:
        raise GateError('Entity dictionary changed after RunContext creation')
    dictionary = CanonicalDictionary.load(within(root, config['dictionary']), research_company_ids=context.company_ids)
    if dictionary.industry_id != context.industry_id:
        raise GateError('Dictionary industry differs from the research scope')
    sources = [SourceDocument.from_dict(row) for row in _payload(store, context.run_id, 'processed/sources.json')]
    by_version = {(s.document_id, s.document_version): s for s in sources}
    issuer_by_document = {s.document_id: _issuer(s) for s in sources}
    chunks = _payload(store, context.run_id, 'processed/chunks.json')
    sentences = _payload(store, context.run_id, 'processed/evidence_sentences.json')
    chunks_by_id = {c['chunk_id']: c for c in chunks}
    from .object_reviews import mapping_candidates, apply_records, load_records, event_candidates
    review_path = within(root, config['reviewed_relations'])
    if file_hash(review_path) != context.reviewed_relations_hash:
        raise GateError('Review inputs changed before extraction')
    object_records = load_records(review_path)
    mapping_rows, mapping_log, mapping_by_sentence = [], [], {}
    for row in [*chunks, *sentences]:
        if (row['document_id'], row['document_version']) not in by_version:
            raise IntegrityError('Chunk/sentence references an unregistered source version')
    rules = compile_rules()
    candidates, isolated, signals = [], [], []
    mention_counts = collections.Counter()
    unresolved_rows = []
    for sentence in sentences:
        source = by_version[(sentence['document_id'], sentence['document_version'])]
        issuer = issuer_by_document[source.document_id]
        chunk = chunks_by_id[sentence['chunk_id']]
        proposed = mapping_candidates(sentence, dictionary, source, chunk, issuer)
        applied, application = apply_records(proposed, object_records)
        mapping_rows.extend(proposed)
        mapping_log.extend(application)
        decisions = {(r['char_start'], r['char_end'], r['entity_id']): r['review_status'] for r in applied if r['review_status'] != 'candidate'}
        mapping_by_sentence[sentence['sentence_id']] = decisions
        found, unresolved = find_mentions(sentence['text'], dictionary, issuer_id=issuer, mapping_decisions=decisions)
        for mention in found:
            mention_counts[(mention['entity_id'], mention['method'])] += 1
        for item in unresolved:
            unresolved_rows.append({**item, 'sentence_id': sentence['sentence_id'], 'document_id': source.document_id})
        relation_rows, rejected = extract_sentence_candidates(sentence, dictionary, rules, issuer_id=issuer, source=source, chunk=chunk, mapping_decisions=decisions)
        from .source_context import policy_candidates
        policies, policy_rejected = policy_candidates(sentence, dictionary, source, chunk, mapping_decisions=decisions)
        relation_rows.extend(policies)
        rejected.extend(policy_rejected)
        candidates.extend(relation_rows)
        isolated.extend(rejected)
        signals.extend(extract_share_signals(sentence, dictionary, issuer_id=issuer, source=source, chunk=chunk))
    by_document = collections.defaultdict(list)
    for chunk in chunks:
        by_document[(chunk['document_id'], chunk['document_version'])].append(chunk)
    for key, document_chunks in sorted(by_document.items()):
        source = by_version[key]
        issuer = _issuer(source)
        if issuer is not None:
            candidates.extend(extract_risk_candidates(document_chunks, dictionary, issuer_id=issuer, source=source))
    relations, evidence = merge_candidates(candidates, by_version, run_id=context.run_id)
    inferred = infer_share_competition(signals, dictionary, by_version, run_id=context.run_id)
    for signal in signals:
        evidence.append({'evidence_id': signal['evidence_id'], 'signal_id': signal['signal_id'], 'run_id': context.run_id, 'evidence_kind': 'relation', 'sentence_id': signal['sentence_id'], 'chunk_id': signal['chunk_id'], 'document_id': signal['document_id'], 'document_version': signal['document_version'], 'text': signal['text'], 'rule_id': 'market_ranking_signal:' + signal['market'], 'company_id': signal['company_id']})
    for relation in inferred:
        for evidence_id in relation.evidence_ids:
            evidence.append({'evidence_id': evidence_id, 'relation_id': relation.relation_id, 'run_id': context.run_id, 'evidence_kind': 'relation', 'link': 'inference_input'})
    events, event_evidence = extract_events(sentences, dictionary, issuer_by_document=issuer_by_document, sources_by_version=by_version, chunks_by_id=chunks_by_id, run_id=context.run_id, mapping_by_sentence=mapping_by_sentence)
    store.write_artifact(context.run_id, 'processed/entity_mapping_candidates.json', mapping_rows, artifact_type='entity_mapping_candidates')
    store.write_artifact(context.run_id, 'processed/entity_mapping_reviews.json', mapping_log, artifact_type='entity_mapping_reviews')
    store.write_artifact(context.run_id, 'processed/event_review_candidates.json', event_candidates(events, event_evidence, chunks_by_id, by_version), artifact_type='event_review_candidates')
    entities = dictionary.to_records()
    mentioned = {entity_id for entity_id, _ in mention_counts}
    missing_companies = sorted(set(context.company_ids) - mentioned)
    if missing_companies:
        raise GateError(f'Research companies were never linked in their sources: {missing_companies}')
    store.write_artifact(context.run_id, 'processed/entities.json', entities, artifact_type='entities')
    store.write_artifact(context.run_id, 'processed/entity_mentions.json', {
        'linker_version': LINKER_VERSION, 'dictionary_version': dictionary.version,
        'counts': [{'entity_id': e, 'method': m, 'count': n} for (e, m), n in sorted(mention_counts.items())],
        'unresolved_mentions': unresolved_rows,
    }, artifact_type='entity_mentions')
    store.write_artifact(context.run_id, 'processed/relation_candidates.json', [r.to_dict() for r in [*relations, *inferred]], artifact_type='relation_candidates')
    store.write_artifact(context.run_id, 'processed/relation_evidence.json', evidence, artifact_type='relation_evidence')
    store.write_artifact(context.run_id, 'processed/relation_isolated.json', isolated, artifact_type='relation_isolated')
    store.write_artifact(context.run_id, 'processed/events.json', [e.to_dict() for e in events], artifact_type='events')
    store.write_artifact(context.run_id, 'processed/event_evidence.json', event_evidence, artifact_type='event_evidence')
    store.write_artifact(context.run_id, 'logs/extraction_summary.json', {
        'extractor_version': EXTRACTOR_VERSION, 'ruleset_version': RULESET_VERSION,
        'event_extractor_version': EVENT_EXTRACTOR_VERSION, 'llm_used': False,
        'sentences': len(sentences), 'rule_matches': len(candidates), 'isolated': len(isolated),
        'relations': len(relations), 'inferred_relations': len(inferred), 'market_signals': len(signals),
        'events': len(events), 'unresolved_mentions': len(unresolved_rows),
        'by_type': dict(collections.Counter(r.relation_type for r in [*relations, *inferred])),
    }, artifact_type='extraction_summary')
    return {'status': 'succeeded'}


def graph_stage(context, config, store):
    """Multi-relation graph from reviewed relations of this run only."""
    from .graph_builder import build_graph_artifact
    entities = _payload(store, context.run_id, 'processed/entities.json')
    relations = _payload(store, context.run_id, 'processed/relations.json')
    evidence = _payload(store, context.run_id, 'processed/relation_evidence.json')
    chunks = {c['chunk_id']: c for c in _payload(store, context.run_id, 'processed/chunks.json')}
    artifact = build_graph_artifact(entities, relations, evidence, chunks, research_company_ids=context.company_ids, research_cutoff=context.research_cutoff)
    store.write_artifact(context.run_id, 'graphs/graph.json', artifact, artifact_type='graph')
    counts = collections.Counter(e['review_status'] for e in artifact['edges'])
    store.write_artifact(context.run_id, 'logs/graph_summary.json', {
        'graph_version': artifact['graph_version'], 'nodes': len(artifact['nodes']), 'edges': len(artifact['edges']),
        'edges_by_status': dict(sorted(counts.items())), 'excluded': {k: len(v) for k, v in artifact['excluded'].items()},
        'inferred_edges': sum(e['inference_kind'] == 'inferred' for e in artifact['edges']),
        'companies_without_accepted_relations': [n['entity_id'] for n in artifact['nodes'] if n['is_research_company'] and n['relation_state'] != 'has_accepted_relations'],
        'centrality_status': {k: v['status'] for k, v in artifact['centrality'].items()},
    }, artifact_type='graph_summary')
    return {'status': 'succeeded'}


def review_stage(context, config, store):
    root = config['data_root']
    path = within(root, config['reviewed_relations'])
    if file_hash(path) != context.reviewed_relations_hash:
        raise GateError('Review records changed after RunContext creation')
    records = load_review_records(path)
    from .object_reviews import load_records, apply_records
    if (store._staging(context.run_id) / 'processed/event_review_candidates.json').is_file():
        objects = _payload(store, context.run_id, 'processed/event_review_candidates.json')
        applied, event_log = apply_records(objects, load_records(path))
        from industry_core.schemas import Event
        reviewed_events = [Event.from_dict({**r['event'], 'review_status': r['review_status']}).to_dict() for r in applied]
        store.write_artifact(context.run_id, 'processed/reviewed_events.json', reviewed_events, artifact_type='reviewed_events')
        store.write_artifact(context.run_id, 'processed/event_review_application.json', event_log, artifact_type='event_review_application')
    relations = [Relation.from_dict(row) for row in _payload(store, context.run_id, 'processed/relation_candidates.json')]
    evidence = _payload(store, context.run_id, 'processed/relation_evidence.json')
    texts = {row['evidence_id']: row for row in evidence if 'text' in row}
    by_relation = collections.defaultdict(list)
    for relation in relations:
        for evidence_id in relation.evidence_ids:
            if evidence_id not in texts:
                raise IntegrityError('Relation cites evidence without stored text')
            by_relation[relation.relation_id].append(texts[evidence_id])
    reviewed, log, unknown = apply_reviews(relations, by_relation, records)
    approved = [r for r in reviewed if r.review_status == 'human_approved']
    store.write_artifact(context.run_id, 'processed/relations.json', [r.to_dict() for r in reviewed], artifact_type='relations')
    store.write_artifact(context.run_id, 'processed/review_application.json', {
        'records_loaded': len(records), 'human_records': sum(r.reviewer_type == 'human' for r in records),
        'model_review_records': sum(r.reviewer_type == 'model_review' for r in records),
        'human_approved_relations': len(approved), 'unknown_review_objects': unknown, 'relations': log,
    }, artifact_type='review_application')
    if unknown:
        raise GateError('Review records reference relations that this extraction did not produce')
    minimum = read_json(store._staging(context.run_id) / 'logs/acceptance_config.json')['payload']['profiles'][context.acceptance_profile]['minimum_reviewed_relations']
    if len(approved) < minimum:
        raise GateError(f'Only {len(approved)} human-approved relations; profile requires {minimum}')
    return {'status': 'succeeded'}
