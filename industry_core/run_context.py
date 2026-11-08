"""Versioned configuration and source-file code identity, independent of cwd."""
from __future__ import annotations

import hashlib
import json
import ntpath
from pathlib import Path, PurePosixPath

from .date_policy import TIMEZONE, iso_instant
from .errors import InputError, IntegrityError
from .schemas import SCHEMA_VERSION, MODES, RunContext, plain
from .state_policy import forbid_secrets


def canonical_bytes(value):
    forbid_secrets(value)
    try:
        return (json.dumps(plain(value), sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(',', ':')) + '\n').encode('utf-8')
    except (TypeError, ValueError) as exc:
        raise InputError('Object is not valid canonical JSON') from exc


def digest_bytes(value):
    return hashlib.sha256(value).hexdigest()


def file_hash(path):
    try:
        with Path(path).open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()
    except OSError as exc:
        raise IntegrityError('Required input file cannot be read') from exc


def within(root, relative):
    if not isinstance(relative, str) or not relative:
        raise InputError('A nonempty relative path is required')
    portable = relative.replace('\\', '/')
    if ntpath.splitdrive(portable)[0] or PurePosixPath(portable).is_absolute():
        raise InputError('Absolute artifact paths are prohibited')
    if any(part in {'..', ''} for part in portable.split('/')):
        raise InputError('Path traversal/empty path components are prohibited')
    base = Path(root).resolve()
    target = (base / portable).resolve()
    if not target.is_relative_to(base) or target == base:
        raise InputError('Path escapes its configured root')
    return target


def read_json(path):
    try:
        with Path(path).open(encoding='utf-8-sig') as stream:
            return json.load(stream, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite JSON')))
    except FileNotFoundError as exc:
        raise IntegrityError('Required JSON input is missing') from exc
    except (UnicodeError, ValueError) as exc:
        raise InputError('Input is not valid UTF-8 JSON') from exc


def code_manifest(root):
    """No Git is required: hash source and runtime config, without their contents."""
    root = Path(root).resolve()
    rows = []
    import os
    for directory, folders, names in os.walk(root):
        folders[:] = [f for f in folders if not f.startswith('.venv') and f not in {'.git', '__pycache__', '.pytest_cache', 'data', 'docs', 'logs', 'results', 'models'}]
        for name in names:
            path = Path(directory) / name
            if path.suffix in {'.py', '.sh', '.yaml', '.yml', '.json', '.ini', '.txt'} or name in {'.env.example', '.gitignore'}:
                rows.append({'path': path.relative_to(root).as_posix(), 'sha256': file_hash(path)})
    rows.sort(key=lambda row: row['path'])
    return {'code_version': 'sha256:' + digest_bytes(canonical_bytes(rows)), 'files': rows}


CONFIG_KEYS = frozenset({'schema_version', 'industry_id', 'company_ids', 'data_root', 'research_cutoff', 'timezone', 'report_periods', 'comparison_scope', 'manifest', 'metrics', 'metric_catalog', 'reviewed_relations', 'dictionary', 'model_directory', 'embedding_model_id', 'embedding_revision', 'retrieval', 'acceptance_profile', 'configured_model', 'build_mode', 'parser_version', 'chunker_version', 'prompt_version', 'report_template_version', 'financial_reviews', 'evaluation_inputs'})


def load_research_config(path):
    path = Path(path).resolve()
    config = read_json(path)
    if not isinstance(config, dict):
        raise InputError('Research config must be an object')
    forbid_secrets(config)
    if set(config) - CONFIG_KEYS:
        raise InputError('Unknown research configuration fields')
    required = CONFIG_KEYS - {'configured_model', 'model_directory', 'financial_reviews', 'evaluation_inputs'}
    if required - set(config):
        raise InputError('Required research configuration fields are missing')
    if config['schema_version'] != SCHEMA_VERSION or config['timezone'] != TIMEZONE:
        raise InputError('Unsupported research schema/timezone')
    config['research_cutoff'] = iso_instant(config['research_cutoff'])
    if config['build_mode'] not in MODES or config['acceptance_profile'] not in {'verification', 'minimal', 'full'}:
        raise InputError('Invalid research mode/profile')
    for field in ('company_ids', 'report_periods'):
        items = config[field]
        if not isinstance(items, list) or not items or not all(isinstance(v, str) and v for v in items) or len(set(items)) != len(items):
            raise InputError(f'{field} must contain distinct, explicit IDs/periods')
    if not isinstance(config['data_root'], str) or not config['data_root']:
        raise InputError('data_root is required')
    # data_root may intentionally be outside the config directory, e.g. ../../data.
    config['data_root'] = str((path.parent / config['data_root']).resolve())
    for field in ('manifest', 'metrics', 'metric_catalog', 'reviewed_relations', 'dictionary'):
        within(config['data_root'], config[field])
    for field in ('financial_reviews', 'evaluation_inputs'):
        if config.get(field) is not None:
            within(config['data_root'], config[field])
    config['config_path'] = str(path)
    return config


def context_from_config(config, *, run_id, code_version, created_at, embedding_files_hash, acceptance_config_hash, supplemental_inputs_hash=None):
    root = Path(config['data_root'])
    return RunContext(
        run_id=run_id, schema_version=SCHEMA_VERSION, industry_id=config['industry_id'],
        company_ids=config['company_ids'], research_cutoff=config['research_cutoff'],
        timezone=config['timezone'], report_periods=config['report_periods'],
        comparison_scope=config['comparison_scope'], build_mode=config['build_mode'],
        document_manifest_hash=file_hash(within(root, config['manifest'])),
        financial_data_hash=file_hash(within(root, config['metrics'])),
        dictionary_hash=file_hash(within(root, config['dictionary'])),
        reviewed_relations_hash=file_hash(within(root, config['reviewed_relations'])),
        code_version=code_version, parser_version=config['parser_version'],
        chunker_version=config['chunker_version'], embedding_model_id=config['embedding_model_id'],
        embedding_revision=config['embedding_revision'], embedding_files_hash=embedding_files_hash,
        retrieval_config=config['retrieval'], prompt_version=config['prompt_version'],
        report_template_version=config['report_template_version'],
        configured_model=config.get('configured_model'), created_at=created_at, run_status='created',
        acceptance_profile=config['acceptance_profile'], acceptance_config_hash=acceptance_config_hash,
        supplemental_inputs_hash=supplemental_inputs_hash,
    )
