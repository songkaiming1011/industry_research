"""Optional cloud LLM for wording only. Credentials come from the environment; nothing is logged.

The model receives only selected evidence and program-computed facts, and must return
answer/claims/citation_ids/uncertainties/follow_up_questions as strict JSON.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass

from industry_core.errors import IndustryError

PROMPT_VERSION = 'qa-evidence-bound-v1'
RESPONSE_KEYS = frozenset({'answer', 'claims', 'citation_ids', 'uncertainties', 'follow_up_questions'})
CLAIM_KEYS = frozenset({'text', 'citation_ids', 'claim_type', 'fact_ids'})
CLAIM_TYPES = frozenset({'text_fact', 'metric', 'relation', 'risk', 'interpretation'})
SYSTEM_PROMPT = (
    '你是行业研究助理，只能依据用户消息中提供的证据和程序计算的事实回答。'
    '不得引入证据之外的公司、客户、市场份额或数字；财务数字只能引用 facts 中给出的值，不得自行计算或改写。'
    '每条结论必须列出支持它的 citation_ids（只能使用给出的 ID）。证据不足时直接说明不足。'
    '只输出一个 JSON 对象，键为 answer、claims、citation_ids、uncertainties、follow_up_questions；'
    'claims 每项包含 text、citation_ids、claim_type（text_fact/metric/relation/risk/interpretation）、fact_ids。'
)


class LLMError(IndustryError):
    code = 'llm_failure'


@dataclass(frozen=True)
class LLMSettings:
    provider: str
    base_url: str
    model: str
    api_key_env: str
    timeout_seconds: float = 20.0
    max_retries: int = 1
    total_timeout_seconds: float = 45.0
    temperature: float = 0.0
    max_output_tokens: int = 800

    def generation_parameters(self):
        return {'temperature': self.temperature, 'max_output_tokens': self.max_output_tokens, 'response_format': 'json_object'}

    def describe(self):
        return {'provider': self.provider, 'base_url': self.base_url, 'model': self.model, 'api_key_env': self.api_key_env,
                'timeout_seconds': self.timeout_seconds, 'max_retries': self.max_retries,
                'total_timeout_seconds': self.total_timeout_seconds, **self.generation_parameters()}


def settings_from_config(config):
    """Read optional model settings; the key itself is never part of the config."""
    model = config.get('configured_model')
    if not model:
        return None
    options = dict(config.get('retrieval', {}).get('llm', {}))
    return LLMSettings(provider=options.get('provider', 'dashscope_compatible'),
                       base_url=options.get('base_url', 'https://dashscope.aliyuncs.com/compatible-mode/v1'),
                       model=model, api_key_env=options.get('api_key_env', 'QWEN_API_KEY'),
                       timeout_seconds=float(options.get('timeout_seconds', 20)), max_retries=int(options.get('max_retries', 1)),
                       total_timeout_seconds=float(options.get('total_timeout_seconds', 45)),
                       temperature=float(options.get('temperature', 0)), max_output_tokens=int(options.get('max_output_tokens', 800)))


def build_messages(question, intent, evidence_rows, facts):
    payload = {'question': question, 'intent': intent,
               'evidence': [{'id': e['id'], 'text': e['text']} for e in evidence_rows],
               'facts': facts}
    return [{'role': 'system', 'content': SYSTEM_PROMPT},
            {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}]


def parse_response(content):
    """Strict schema; anything else is a failure that triggers fallback."""
    try:
        data = json.loads(content)
    except (TypeError, ValueError) as exc:
        raise LLMError('Model output is not valid JSON') from exc
    if not isinstance(data, dict) or set(data) != RESPONSE_KEYS:
        raise LLMError('Model output keys differ from the response schema')
    if not isinstance(data['answer'], str) or not data['answer'].strip():
        raise LLMError('Model answer is empty')
    for key in ('citation_ids', 'uncertainties', 'follow_up_questions'):
        if not isinstance(data[key], list) or not all(isinstance(v, str) for v in data[key]):
            raise LLMError(f'{key} must be a list of strings')
    if not isinstance(data['claims'], list):
        raise LLMError('claims must be a list')
    for claim in data['claims']:
        if not isinstance(claim, dict) or set(claim) != CLAIM_KEYS:
            raise LLMError('Claim keys differ from the response schema')
        if not isinstance(claim['text'], str) or claim['claim_type'] not in CLAIM_TYPES:
            raise LLMError('Invalid claim text/type')
        for key in ('citation_ids', 'fact_ids'):
            if not isinstance(claim[key], list) or not all(isinstance(v, str) for v in claim[key]):
                raise LLMError(f'claim {key} must be a list of strings')
    return data


class OpenAICompatibleClient:
    """POST {base_url}/chat/completions. Errors never include the key or raw response."""

    def __init__(self, settings, *, transport=None, clock=time.monotonic):
        self.settings = settings
        self._transport = transport or self._http
        self._clock = clock

    def available(self):
        return bool(os.environ.get(self.settings.api_key_env))

    def _http(self, url, headers, body, timeout):
        import httpx
        response = httpx.post(url, headers=headers, json=body, timeout=timeout)
        if response.status_code >= 400:
            raise LLMError(f'Model service returned HTTP {response.status_code}')
        return response.json()

    def complete(self, messages):
        key = os.environ.get(self.settings.api_key_env)
        if not key:
            raise LLMError(f'Environment variable {self.settings.api_key_env} is not set')
        body = {'model': self.settings.model, 'messages': messages, 'temperature': self.settings.temperature,
                'max_tokens': self.settings.max_output_tokens, 'response_format': {'type': 'json_object'}}
        headers = {'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'}
        url = self.settings.base_url.rstrip('/') + '/chat/completions'
        started = self._clock()
        attempts, last = [], None
        for attempt in range(self.settings.max_retries + 1):
            remaining = self.settings.total_timeout_seconds - (self._clock() - started)
            if remaining <= 0:
                break
            t = self._clock()
            try:
                raw = self._transport(url, headers, body, min(self.settings.timeout_seconds, remaining))
                content = raw['choices'][0]['message']['content']
                parsed = parse_response(content)
                attempts.append({'attempt': attempt + 1, 'status': 'ok', 'seconds': round(self._clock() - t, 3)})
                usage = raw.get('usage') or {}
                return parsed, {'attempts': attempts, 'model_reported': raw.get('model'), 'response_id': raw.get('id'),
                                'usage': {k: usage.get(k) for k in ('prompt_tokens', 'completion_tokens', 'total_tokens')}}
            except LLMError as exc:
                last = exc
                attempts.append({'attempt': attempt + 1, 'status': 'invalid_or_http_error', 'error': str(exc), 'seconds': round(self._clock() - t, 3)})
                if 'HTTP 4' in str(exc) and 'HTTP 429' not in str(exc):
                    break
            except Exception as exc:  # timeouts, connection errors, malformed envelopes
                last = LLMError(f'{type(exc).__name__}')
                attempts.append({'attempt': attempt + 1, 'status': 'transport_error', 'error': type(exc).__name__, 'seconds': round(self._clock() - t, 3)})
        error = LLMError(str(last) if last else 'Total model time budget exhausted')
        error.attempts = attempts
        raise error
