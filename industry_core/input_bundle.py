"""Frozen build inputs and late, run-bound validation inputs. No live-file reinterpretation."""
import json
from pathlib import Path

from .errors import GateError, InputError, IntegrityError
from .run_context import canonical_bytes, digest_bytes, file_hash, read_json, within
from .schemas import SCHEMA_VERSION, valid_hash
from .state_policy import forbid_secrets

BUILD_INPUT_ARTIFACT = 'logs/build_inputs.json'
VALIDATION_INPUT_ARTIFACT = 'evaluation/input_bundle.json'
ROLES = frozenset({'development_questions', 'acceptance_questions', 'extraction_labels', 'answer_reviews', 'report_reviews', 'browser_reviews'})
REPO = Path(__file__).resolve().parents[1]


def public_config(config):
    return {k: v for k, v in config.items() if k != 'config_path' and not k.startswith('_')}


def build_inputs(config):
    roles = ('manifest', 'metrics', 'metric_catalog', 'dictionary', 'reviewed_relations', 'financial_reviews', 'evaluation_inputs')
    files = {}
    for role in roles:
        if config.get(role):
            files[role] = {'path': config[role], 'sha256': file_hash(within(config['data_root'], config[role]))}
    return {'schema_version': SCHEMA_VERSION, 'workflow_contract': 'report_then_accept_v1',
            'configuration': public_config(config), 'files': files}


def verify_build_inputs(view, config):
    if not view.has(BUILD_INPUT_ARTIFACT) or view.context.supplemental_inputs_hash is None:
        raise GateError('Historical runs cannot enter the new acceptance continuation workflow')
    frozen = view.payload(BUILD_INPUT_ARTIFACT)
    if digest_bytes(canonical_bytes(frozen)) != view.context.supplemental_inputs_hash:
        raise IntegrityError('Frozen build input bundle changed')
    if frozen.get('workflow_contract') != 'report_then_accept_v1' or public_config(config) != frozen['configuration']:
        raise GateError('Research configuration changed after report generation')
    if build_inputs(config) != frozen:
        raise GateError('A frozen build input changed after report generation')
    return frozen


def frozen_build_file(store, context, role):
    if context.supplemental_inputs_hash is None:
        return None
    frozen = read_json(store._staging(context.run_id) / BUILD_INPUT_ARTIFACT)['payload']
    if digest_bytes(canonical_bytes(frozen)) != context.supplemental_inputs_hash:
        raise IntegrityError('Build inputs do not match RunContext')
    row = frozen['files'].get(role)
    if row is None:
        return None
    path = within(store.data_root, row['path'])
    if file_hash(path) != row['sha256']:
        raise IntegrityError('Supplemental input changed during construction')
    return read_json(path)


def _captured(payload, *, origin, source_sha256=None):
    forbid_secrets(payload)
    content = canonical_bytes(payload)
    return {'origin': origin, 'source_sha256': source_sha256, 'payload_sha256': digest_bytes(content),
            'payload_json': content.decode('utf-8')}


def validation_input_bundle(view, config, *, manifest_path=None):
    root, inputs = view.data_root, {}
    synthetic = all(s['provenance_kind'] == 'synthetic_fixture' for s in view.payload('processed/sources.json'))
    default_paths = {'development_questions': root / 'evaluation/retrieval_dev_questions_v1.json',
                     'acceptance_questions': REPO / 'config/industry/retrieval_acceptance_questions_v1.json',
                     'report_reviews': root / 'evaluation/report_reviews_v1.json',
                     'browser_reviews': root / 'evaluation/browser_reviews_v1.json'}
    for role, path in default_paths.items():
        if path.is_file():
            inputs[role] = _captured(read_json(path), origin='default:' + role, source_sha256=file_hash(path))
    if synthetic:
        for role, split, query in [('development_questions', 'development', 'synthetic_fixture CATL'),
                                    ('acceptance_questions', 'acceptance', view.context.company_ids[0] + ' products fixture')]:
            payload = {'question_set_version': 'synthetic_fixture_' + split, 'split': split,
                       'questions': [{'question_id': 'fixture_' + split, 'query': query, 'company_ids': list(view.context.company_ids),
                                      'label_status': 'unlabeled', 'relevant_chunk_ids': []}]}
            inputs[role] = _captured(payload, origin='synthetic_fixture')
    path = Path(manifest_path) if manifest_path is not None else (within(root, config['evaluation_inputs']) if config.get('evaluation_inputs') else None)
    version, manifest_hash = 'default_unlabeled_v1', None
    if path is not None:
        manifest = read_json(path)
        if (set(manifest) - {'schema_version', 'input_set_version', 'inputs'} or manifest.get('schema_version') != SCHEMA_VERSION
                or not isinstance(manifest.get('input_set_version'), str) or not manifest['input_set_version'].strip()
                or not isinstance(manifest.get('inputs'), dict) or set(manifest['inputs']) - ROLES):
            raise InputError('Invalid versioned validation input manifest')
        version, manifest_hash = manifest['input_set_version'], file_hash(path)
        for role, entry in manifest['inputs'].items():
            if not isinstance(entry, dict) or set(entry) != {'path', 'sha256'}:
                raise InputError('Every validation input needs its relative path and expected SHA-256')
            valid_hash(entry['sha256'], 'validation input hash')
            source = within(root, entry['path'])
            if file_hash(source) != entry['sha256']:
                raise IntegrityError('Validation input hash mismatch')
            inputs[role] = _captured(read_json(source), origin=entry['path'], source_sha256=entry['sha256'])
    return {'schema_version': SCHEMA_VERSION, 'run_id': view.context.run_id, 'input_set_version': version,
            'manifest_sha256': manifest_hash, 'report_id': view.payload('reports/report.json')['report_id'],
            'report_sha256': view.manifest['artifacts']['reports/report.json']['sha256'], 'inputs': inputs}


def frozen_validation_inputs(view):
    if not view.has(VALIDATION_INPUT_ARTIFACT):
        return None
    bundle = view.payload(VALIDATION_INPUT_ARTIFACT)
    if (bundle['run_id'] != view.context.run_id or bundle['report_id'] != view.payload('reports/report.json')['report_id']
            or bundle['report_sha256'] != view.manifest['artifacts']['reports/report.json']['sha256']):
        raise IntegrityError('Validation inputs refer to a different report or run')
    result = {}
    for role, item in bundle['inputs'].items():
        if role not in ROLES:
            raise InputError('Unknown frozen validation input role')
        value = json.loads(item['payload_json'])
        if digest_bytes(canonical_bytes(value)) != item['payload_sha256']:
            raise IntegrityError('Frozen validation payload hash mismatch')
        result[role] = value
    return result
