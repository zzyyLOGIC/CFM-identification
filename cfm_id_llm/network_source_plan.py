"""Plan the network reader from evidence, before inspecting a model's proposed answer."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import PurePath

from . import combined_network, network_source_route


@dataclass
class Selection:
    scope: dict | None
    reading: dict | None
    attempts: list
    reader: str | None
    prefetch: bool


def offer_local(case):
    """Scheduling only. Extra tables can be costly to send with a speculative schema.

    A filename must never decide the method, the exposure, or what the data mean.
    Both schedules require the very same source attributes and subsequent full audit.
    """
    return not any(
        s.get('source_id') not in ('uploaded_network', 'shared_roster', 'shared_edges')
        and PurePath(s.get('label') or '').suffix.lower() in {'.csv', '.tsv', '.xlsx', '.xls'}
        for s in case['sources'])


def select(case, network, handoff, call, *, prefetch):
    """This interface deliberately has no draft argument."""
    feedback = scope = reading = None
    attempts = []
    for number in range(2):
        try:
            if prefetch and not number:
                scope, reading = combined_network.read_scope_and_local(case, network, handoff, call)
            else:
                raw = call(network_source_route.request(case, feedback, handoff),
                           'network_source_route' + ('_retry1' if number else ''))
                scope = network_source_route.check(case, raw, handoff)
            attempts.append(dict(scope=scope))
            break
        except combined_network.InvalidLocalFile as exc:
            # A valid source classification can survive a bad speculative reading.
            scope, reading = exc.verified_scope, None
            attempts.append(dict(scope=scope, discarded_local_reading=str(exc)))
            break
        except (ValueError, TypeError, KeyError) as exc:
            feedback = str(exc)[:2000]
            attempts.append(dict(error=feedback))
    reader = network_source_route.select(scope) if scope else None
    return Selection(scope, reading, attempts, reader, prefetch)


def independent(case, network, handoff, call, draft_request, *, parallel=False):
    """Only callers with a concurrent transport may opt into overlapped requests.

    Both branches finish before the result is handed to any downstream reader.
    If either fails, the usual transport error propagates. Neither branch can
    supply an answer, route, or approval in place of a failed sibling.
    """
    prefetch = combined_network.mode() in ('read', 'both') and offer_local(case)
    if not parallel:
        selection = select(case, network, handoff, call, prefetch=prefetch)
        return selection, call(draft_request, 'direct_draft')
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix='id-draft') as worker:
        draft = worker.submit(call, draft_request, 'direct_draft')
        selection = select(case, network, handoff, call, prefetch=prefetch)
        return selection, draft.result()
