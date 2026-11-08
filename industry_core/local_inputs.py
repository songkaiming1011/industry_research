"""Resolve all declared local rebuild inputs before creating any output."""
from .errors import InputError, IntegrityError
from .input_bundle import ROLES
from .run_context import file_hash, read_json, within
from .schemas import SCHEMA_VERSION, valid_hash


def collect_local_inputs(config):
    root = config['data_root']
    paths = {config[k] for k in ('manifest', 'metrics', 'metric_catalog', 'dictionary', 'reviewed_relations',
                                'financial_reviews', 'evaluation_inputs') if config.get(k)}
    expected = {}
    for source in read_json(within(root, config['manifest']))['documents']:
        from .schemas import SourceDocument
        SourceDocument.from_dict(source)
        if source['local_path'] in expected and expected[source['local_path']] != source['sha256']:
            raise IntegrityError('Conflicting source hashes for the same local path')
        paths.add(source['local_path'])
        expected[source['local_path']] = source.get('sha256')
    if config.get('evaluation_inputs'):
        manifest = read_json(within(root, config['evaluation_inputs']))
        if (set(manifest) - {'schema_version', 'input_set_version', 'inputs'}
                or manifest.get('schema_version') != SCHEMA_VERSION
                or not isinstance(manifest.get('input_set_version'), str) or not manifest['input_set_version'].strip()
                or not isinstance(manifest.get('inputs'), dict) or set(manifest['inputs']) - ROLES):
            raise InputError('Invalid versioned validation input manifest')
        for entry in manifest['inputs'].values():
            if not isinstance(entry, dict) or set(entry) != {'path', 'sha256'}:
                raise InputError('Validation inputs require a relative path and SHA-256')
            valid_hash(entry['sha256'], 'validation input hash')
            paths.add(entry['path'])
            if entry['path'] in expected and expected[entry['path']] not in (None, entry['sha256']):
                raise IntegrityError('Conflicting hashes for the same input')
            expected[entry['path']] = entry['sha256']
    evaluation = within(root, 'evaluation')
    if evaluation.is_dir():
        paths.update(p.relative_to(root).as_posix() for p in evaluation.rglob('*') if p.is_file())
    if config.get('model_directory'):
        model = within(root, config['model_directory'])
        if not model.is_dir():
            raise IntegrityError('Configured local model directory is missing')
        paths.update(p.relative_to(root).as_posix() for p in model.rglob('*') if p.is_file())
    records = []
    for relative in sorted(paths):
        if relative.replace('\\', '/').split('/')[0] in {'runs', 'llm_cache'}:
            raise InputError('Processed run outputs and model caches are not raw rebuild inputs')
        digest = file_hash(within(root, relative))
        if expected.get(relative) is not None and expected[relative] != digest:
            raise IntegrityError('Declared local input hash mismatch')
        records.append({'path': relative, 'sha256': digest})
    return records
