"""Bounded reuse of exact, independently checked mean-component calculations.

This cache stores immutable full serializations, never a scientific decision.
Every changed problem, certificate or implementation callable is a cache miss.
Decoded outputs are fresh objects. Core solvers and verifiers are unchanged.
"""
from functools import lru_cache
import json

MAX_KEY_BYTES=2_000_000


class _UncachedResult(Exception):
    """Return a verified large result without retaining it in an LRU entry."""
    pass


def serialized(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)


@lru_cache(maxsize=16)
def _checked_solve(problem_text,validate,solve,replay):
    typed=validate(json.loads(problem_text))
    certificate=solve(typed)
    encoded=serialized(certificate)
    check=_checked_replay if len((problem_text+encoded).encode('utf8'))<=MAX_KEY_BYTES else _checked_replay.__wrapped__
    if check(problem_text,encoded,validate,replay) is not True:
        raise ValueError('COMPONENT_REPLAY_FAILED')
    if len((problem_text+encoded).encode('utf8'))>MAX_KEY_BYTES:
        raise _UncachedResult(encoded)
    return encoded


@lru_cache(maxsize=32)
def _checked_replay(problem_text,certificate_text,validate,replay):
    return replay(json.loads(certificate_text),validate(json.loads(problem_text))) is True


def solve_component(engine,problem):
    text=serialized(problem)
    # Large records remain supported; avoid retaining them in process memory.
    fn=_checked_solve if len(text.encode('utf8'))<=MAX_KEY_BYTES else _checked_solve.__wrapped__
    try:encoded=fn(text,engine.validate,engine.solve,engine.replay)
    except _UncachedResult as result:encoded=result.args[0]
    return json.loads(encoded)


def replay_component(engine,certificate,problem):
    p,c=serialized(problem),serialized(certificate)
    fn=_checked_replay if len((p+c).encode('utf8'))<=MAX_KEY_BYTES else _checked_replay.__wrapped__
    return fn(p,c,engine.validate,engine.replay)


def clear():
    _checked_solve.cache_clear()
    _checked_replay.cache_clear()
