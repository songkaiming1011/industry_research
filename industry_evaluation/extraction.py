"""Stratified annotation worklist and exact-match extraction scores."""
import re

from industry_core.date_policy import instant
from industry_core.errors import InputError
from knowledge.entity_linker import find_mentions
from .retrieval import ratio


def _prf(tp, predicted, gold):
    p, r = ratio(tp, predicted), ratio(tp, gold)
    return {'true_positive': tp, 'predicted': predicted, 'gold': gold, 'precision': p, 'recall': r,
            'f1': 2 * p * r / (p + r) if p is not None and r is not None and p + r else (0.0 if p == 0 and r == 0 else None)}


def extraction_evaluation(view, dictionary, *, annotations=None):
    sentences = view.payload('processed/evidence_sentences.json')
    relations = view.payload('processed/relation_candidates.json')
    events = view.payload('processed/events.json')
    relation_evidence = view.payload('processed/relation_evidence.json')
    event_evidence = view.payload('processed/event_evidence.json')
    rel_by_eid = {e['evidence_id']: e for e in relation_evidence if 'text' in e}
    ev_by_eid = {e['evidence_id']: e for e in event_evidence}
    by_sentence = {}
    for r in relations:
        for eid in r['evidence_ids']:
            e = rel_by_eid.get(eid, {})
            if e.get('sentence_id'):
                by_sentence.setdefault(e['sentence_id'], []).append(r)
    event_by_sentence = {}
    for event in events:
        for eid in event['evidence_ids']:
            e = ev_by_eid.get(eid, {})
            if e.get('sentence_id'):
                event_by_sentence.setdefault(e['sentence_id'], []).append(event)
    buckets = {'normal': [], 'ambiguous': [], 'negated': [], 'planned': []}
    unresolved_sentence_ids = {r['sentence_id'] for r in view.payload('processed/entity_mentions.json')['unresolved_mentions']}
    for s in sorted(sentences, key=lambda x: x['sentence_id']):
        kind = ('negated' if re.search(r'未|不|否认|并非', s['text']) else 'planned' if re.search(r'拟|计划|将|预计', s['text'])
                else 'ambiguous' if s['sentence_id'] in unresolved_sentence_ids else 'normal')
        buckets[kind].append(s)
    sample = []
    for i in range(max(map(len, buckets.values()), default=0)):
        for kind, bucket in buckets.items():
            if i < len(bucket):
                sample.append((kind, bucket[i]))
                if len(sample) >= min(50, len(sentences)):
                    break
        if len(sample) >= min(50, len(sentences)):
            break
    # Include every candidate sentence as well, so high-confidence review has an honest denominator.
    sampled_ids = {s['sentence_id'] for _, s in sample}
    sample += [('candidate', s) for s in sentences if s['sentence_id'] in by_sentence and s['sentence_id'] not in sampled_ids]
    sampled_ids = {s['sentence_id'] for _, s in sample}
    sample += [('event_candidate', s) for s in sentences if s['sentence_id'] in event_by_sentence and s['sentence_id'] not in sampled_ids]
    labels = {r['sentence_id']: r for r in (annotations or {}).get('records', [])}
    if len(labels) != len((annotations or {}).get('records', [])):
        raise InputError('Duplicate extraction annotation sentence')
    if labels and (annotations.get('run_id') != view.context.run_id or annotations.get('corpus_sha256') != view.manifest['artifacts']['processed/chunks.json']['sha256']):
        raise InputError('Extraction labels refer to a different frozen corpus')
    if set(labels) - {s['sentence_id'] for s in sentences}:
        raise InputError('Extraction annotation references an absent sentence')
    for s in sentences:
        if s['sentence_id'] in labels and s['sentence_id'] not in {item['sentence_id'] for _, item in sample}:
            sample.append(('additional_labeled', s))
    rows, totals = [], {k: [0, 0, 0] for k in ('entity', 'relation')}
    norm_ok = norm_n = direction_ok = direction_n = event_ok = event_n = high_ok = high_n = 0
    for kind, s in sample:
        entities, unresolved = find_mentions(s['text'], dictionary)
        predicted_relations = by_sentence.get(s['sentence_id'], [])
        predicted_events = event_by_sentence.get(s['sentence_id'], [])
        row = {'sentence_id': s['sentence_id'], 'stratum': kind, 'source': s,
               'predicted_entities': entities, 'unresolved': unresolved, 'predicted_relations': predicted_relations,
               'predicted_events': predicted_events, 'label_status': 'unlabeled', 'annotator_type': None,
               'annotator_id': None, 'labeled_at': None, 'gold_entities': None, 'gold_relations': None, 'gold_events': None}
        label = labels.get(s['sentence_id'])
        if label:
            if label.get('annotator_type') != 'human' or not label.get('annotator_id') or not label.get('labeled_at'):
                raise InputError('Extraction labels require an actual human annotator')
            instant(label['labeled_at'], 'time')
            row.update({k: label[k] for k in ('annotator_type', 'annotator_id', 'labeled_at', 'gold_entities', 'gold_relations', 'gold_events')}, label_status='human_labeled')
            entity_key = lambda e: (e['char_start'], e['char_end'], e['entity_id'])
            relation_key = lambda r: (r['subject_id'], r['relation_type'], r['object_id'])
            pe, ge = {entity_key(e) for e in entities}, {entity_key(e) for e in label['gold_entities']}
            pr, gr = {relation_key(r) for r in predicted_relations}, {relation_key(r) for r in label['gold_relations']}
            for name, predicted, gold in [('entity', pe, ge), ('relation', pr, gr)]:
                for i, v in enumerate((len(predicted & gold), len(predicted), len(gold))):
                    totals[name][i] += v
            for start, end, entity in pe:
                matches = [g for g in ge if g[:2] == (start, end)]
                if matches:
                    norm_n += 1
                    norm_ok += (start, end, entity) in ge
            for a, t, b in pr:
                matches = [g for g in gr if g[1] == t and {g[0], g[2]} == {a, b}]
                if matches:
                    direction_n += 1
                    direction_ok += (a, t, b) in gr
            for e in predicted_events:
                matches = [g for g in label['gold_events'] if g['event_type'] == e['event_type'] and set(g['subject_ids']) == set(e['subject_ids'])]
                if matches:
                    event_n += 1
                    event_ok += any(g.get('event_time') == e.get('event_time') for g in matches)
            high = [r for r in predicted_relations if r['confidence'] >= 0.8]
            high_n += len(high)
            high_ok += sum(relation_key(r) in gr for r in high)
        rows.append(row)
    core = [r for r in view.payload('processed/relations.json') if r['review_status'] == 'human_approved']
    metrics = {**{k: _prf(*v) for k, v in totals.items()},
               'normalization_accuracy': {'correct': norm_ok, 'total': norm_n, 'value': ratio(norm_ok, norm_n)},
               'direction_accuracy': {'correct': direction_ok, 'total': direction_n, 'value': ratio(direction_ok, direction_n)},
               'event_date_accuracy': {'correct': event_ok, 'total': event_n, 'value': ratio(event_ok, event_n)},
               'high_confidence_human_pass_rate': {'correct': high_ok, 'total': high_n, 'value': ratio(high_ok, high_n)}}
    missing = [name for name, value in metrics.items() if value.get('value', value.get('f1')) is None]
    strata = {kind: {'sampled': sum(r['stratum'] == kind for r in rows),
                     'labeled': sum(r['stratum'] == kind and r['label_status'] == 'human_labeled' for r in rows)}
              for kind in sorted({r['stratum'] for r in rows})}
    return {'run_id': view.context.run_id, 'corpus_sha256': view.manifest['artifacts']['processed/chunks.json']['sha256'],
            'status': 'evaluated' if labels else 'not_evaluated_no_human_labels', 'sample_count': len(rows),
            'labeled_sentences': len(labels), 'sampling': 'round_robin_strata_plus_all_relation_and_event_candidate_sentences_v2',
            'metrics': metrics, 'strata': strata,
            'quality_completeness': {'status': 'complete' if not missing and labels and all(v['labeled'] == v['sampled'] for v in strata.values()) else 'incomplete',
                                     'unmeasured_metrics': missing,
                                     'unlabeled_strata': [k for k, v in strata.items() if not v['labeled']],
                                     'note': 'Coverage is separate from quality; no numeric acceptance thresholds were changed.'},
            'candidate_evidence_coverage': ratio(sum(bool(r['evidence_ids']) for r in relations), len(relations)),
            'core_relation_evidence_coverage': ratio(sum(bool(r['evidence_ids']) for r in core), len(core)),
            'records': rows}
