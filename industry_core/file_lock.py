"""Exclusive local operation locks; never remove a lock created by another process."""
from contextlib import contextmanager
from pathlib import Path
import uuid

from .errors import GateError, IntegrityError


@contextmanager
def exclusive_lock(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    identity = uuid.uuid4().hex
    try:
        with path.open('x', encoding='ascii') as stream:
            stream.write(identity)
    except FileExistsError as exc:
        raise GateError('The selected operation is already locked; stale locks require explicit inspection') from exc
    try:
        yield
    finally:
        if path.read_text(encoding='ascii') != identity:
            raise IntegrityError('Operation lock ownership changed')
        path.unlink()
