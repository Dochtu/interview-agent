"""Coalesce overlapping executions in one API worker."""

from functools import wraps
from inspect import signature
from threading import Lock
from weakref import WeakValueDictionary

_guard = Lock()
_operations = WeakValueDictionary()


def serialize_session_operation(func):
    bind = signature(func).bind

    @wraps(func)
    def run(*args, **kwargs):
        arguments = bind(*args, **kwargs).arguments
        key = (func, arguments["session_id"])
        # Authentication opened a read transaction. Release it before waiting so
        # queued duplicates cannot exhaust the pool or reuse a stale snapshot.
        arguments["db"].rollback()
        with _guard:
            lock = _operations.get(key)
            if lock is None:
                lock = _operations[key] = Lock()
        with lock:
            return func(*args, **kwargs)

    return run
