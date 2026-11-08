"""Point-in-time policy. A day-only disclosure becomes usable at day end."""
from datetime import date, datetime, time
import re
from zoneinfo import ZoneInfo

from .errors import InputError, GateError, IntegrityError

TIMEZONE = 'Asia/Shanghai'
SHANGHAI = ZoneInfo(TIMEZONE)
DAY = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def instant(value, precision=None):
    if precision not in (None, 'day', 'time'):
        raise InputError('Unknown date precision; day or time is required')
    if value is None or isinstance(value, bool):
        raise InputError('A known disclosure/cutoff date is required')
    if isinstance(value, datetime):
        parsed, day_only = value, False
    elif isinstance(value, date):
        parsed, day_only = datetime.combine(value, time()), True
    elif isinstance(value, str):
        day_only = bool(DAY.fullmatch(value))
        if not day_only and not re.match(r'^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}', value):
            raise InputError('Use an ISO calendar date or explicit timestamp')
        try:
            parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        except ValueError as exc:
            raise InputError('Date must be an ISO date or timestamp') from exc
    else:
        raise InputError('Unsupported date value')
    if precision == 'time' and day_only:
        raise InputError('Time precision requires an actual timestamp')
    if precision == 'day' or day_only:
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone(SHANGHAI)
        parsed = datetime.combine(parsed.date(), time.max, SHANGHAI)
    elif parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=SHANGHAI)
    return parsed.astimezone(SHANGHAI)


def iso_instant(value, precision=None):
    return instant(value, precision).isoformat()


def publication_available(published_at, date_precision):
    return instant(published_at, date_precision)


def require_available(available_at, research_cutoff, *, published_at=None, date_precision=None):
    available = instant(available_at)
    if published_at is not None:
        if date_precision is None:
            raise InputError('Disclosure date precision is required')
        if available < publication_available(published_at, date_precision):
            raise GateError('Fact availability predates its supporting disclosure')
    if available > instant(research_cutoff):
        raise GateError('Evidence was not available at the research cutoff')
    return available


def tightened_cutoff(context_cutoff, requested_cutoff=None):
    cutoff = instant(context_cutoff)
    if requested_cutoff is None:
        return cutoff
    requested = instant(requested_cutoff)
    if requested > cutoff:
        raise InputError('A query cutoff cannot exceed its frozen RunContext')
    return requested


def select_known_version(records, cutoff):
    """Choose the latest version known then; never backfill later restatements."""
    eligible = []
    for record in records:
        if record.get('available_at') is None:
            continue
        available = instant(record['available_at'])
        if available <= instant(cutoff):
            eligible.append((available, record))
    if not eligible:
        return None
    latest = max(t for t, _ in eligible)
    matches = [row for t, row in eligible if t == latest]
    if len(matches) != 1:
        raise IntegrityError('Ambiguous source versions at the same availability time')
    return matches[0]
