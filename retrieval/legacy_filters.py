"""Shared hard filters for the legacy indices: ID-set company match and publication cutoff."""
import ast
import json


def company_set(value):
    if value is None:
        return frozenset()
    if isinstance(value, (list, tuple, set, frozenset)):
        return frozenset(str(v) for v in value)
    text = str(value).strip()
    if not text or text.lower() == 'nan':
        return frozenset()
    for parser in (json.loads, ast.literal_eval):
        try:
            parsed = parser(text)
        except (ValueError, SyntaxError):
            continue
        if isinstance(parsed, (list, tuple, set)):
            return frozenset(str(v) for v in parsed)
        return frozenset({str(parsed)})
    return frozenset(part.strip() for part in text.replace(';', ',').split(',') if part.strip())


def match_filters(metadata, filters):
    if filters.get('company_ids'):
        if not company_set(metadata.get('company_ids')) & set(filters['company_ids']):
            return False
    if filters.get('source_types') and metadata.get('source_type') not in filters['source_types']:
        return False
    if filters.get('as_of_date'):
        # Availability is the disclosure date; an unknown date cannot pass a cutoff.
        published = metadata.get('publish_date')
        if not published or str(published)[:10] > str(filters['as_of_date'])[:10]:
            return False
    return True
