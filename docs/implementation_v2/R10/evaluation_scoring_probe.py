"""Synthetic gold only: validate scoring errors without creating human annotations."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from industry_core.run_context import read_json
from industry_evaluation.extraction import extraction_evaluation
from knowledge.entity_dictionary import CanonicalDictionary

data = read_json(ROOT / 'data/industry/dictionaries/battery_entities_v1.json')
data['entities'] = [e for e in data['entities'] if e['entity_id'] in {'CATL', 'BYD'}]
dictionary = CanonicalDictionary(data, research_company_ids=['CATL', 'BYD'])
sentence = {'sentence_id': 'synthetic_fixture_sentence', 'text': '宁德时代向比亚迪供应动力电池。', 'document_id': 'synthetic_fixture_doc',
            'document_version': 'fixture', 'chunk_id': 'synthetic_fixture_chunk', 'run_id': 'synthetic_fixture_scoring'}
relation = {'relation_id': 'synthetic_fixture_relation', 'subject_id': 'CATL', 'relation_type': 'SUPPLIES', 'object_id': 'BYD',
            'evidence_ids': ['synthetic_fixture_evidence'], 'confidence': .9, 'review_status': 'candidate'}
event = {'event_id': 'synthetic_fixture_event', 'event_type': 'capacity_expansion', 'subject_ids': ['CATL'], 'event_time': '2024-06-01',
         'evidence_ids': ['synthetic_fixture_event_evidence']}
payloads = {'processed/evidence_sentences.json': [sentence], 'processed/relation_candidates.json': [relation], 'processed/relations.json': [relation],
            'processed/events.json': [event], 'processed/entity_mentions.json': {'unresolved_mentions': []},
            'processed/relation_evidence.json': [{'evidence_id': 'synthetic_fixture_evidence', 'sentence_id': sentence['sentence_id'], 'text': sentence['text']}],
            'processed/event_evidence.json': [{'evidence_id': 'synthetic_fixture_event_evidence', 'sentence_id': sentence['sentence_id']}]}
view = SimpleNamespace(context=SimpleNamespace(run_id='synthetic_fixture_scoring'),
                       manifest={'artifacts': {'processed/chunks.json': {'sha256': '0' * 64}}}, payload=lambda key: payloads[key])
# The human-shaped fields exercise the input contract only; these are not submitted reviews.
gold = {'fixture_kind': 'synthetic_fixture', 'run_id': view.context.run_id, 'corpus_sha256': '0' * 64,
        'records': [{'sentence_id': sentence['sentence_id'], 'annotator_type': 'human', 'annotator_id': 'synthetic_fixture_contract_identity',
                     'labeled_at': '2026-10-28T10:00:00+08:00',
                     'gold_entities': [{'char_start': 0, 'char_end': 4, 'entity_id': 'CATL'}, {'char_start': 5, 'char_end': 8, 'entity_id': 'CALB'}],
                     'gold_relations': [{'subject_id': 'BYD', 'relation_type': 'SUPPLIES', 'object_id': 'CATL'}],
                     'gold_events': [{**event, 'event_time': '2024-07-01'}]}]}
result = extraction_evaluation(view, dictionary, annotations=gold)
metrics = result['metrics']
assert metrics['entity']['precision'] == metrics['entity']['recall'] == metrics['entity']['f1'] == .5
assert metrics['normalization_accuracy'] == {'correct': 1, 'total': 2, 'value': .5}
assert metrics['relation']['precision'] == metrics['relation']['recall'] == metrics['relation']['f1'] == 0
assert metrics['direction_accuracy'] == {'correct': 0, 'total': 1, 'value': 0}
assert metrics['event_date_accuracy'] == {'correct': 0, 'total': 1, 'value': 0}
assert metrics['high_confidence_human_pass_rate'] == {'correct': 0, 'total': 1, 'value': 0}
output = {'fixture_kind': 'synthetic_fixture', 'human_review_performed': False, 'passed': True, 'metrics': metrics,
          'note': 'In-memory synthetic gold tests only; no labels/review records written to research inputs or snapshots.'}
with (Path(__file__).parent / 'evaluation_scoring_fixture_raw_v2.json').open('x', encoding='utf-8') as f:
    json.dump(output, f, ensure_ascii=False, indent=2)
print(json.dumps(output, ensure_ascii=False))
