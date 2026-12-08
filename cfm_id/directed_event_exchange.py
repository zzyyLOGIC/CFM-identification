"""Conditional theorem -> bound local HT receipt, with the public gate closed."""
from copy import deepcopy

from .directed_event_binding import digest, execute_reference
from .directed_event_verify import replay


def execute_local(certificate, problem, records, *, expected_records_sha256):
    if digest(records) != expected_records_sha256:
        raise ValueError('SOURCE_RECORDS_CHANGED')
    checked = replay(certificate, problem)
    # A fresh finite-sample computation uses the verified operator, never
    # substitutes sample means for the symbolic population information.
    packet = deepcopy(certificate['support_and_composition'])
    packet['records_sha256'] = expected_records_sha256
    packet['binding'] = digest({k: v for k, v in packet.items() if k != 'binding'})
    output = execute_reference(packet, problem.study, records)
    return dict(conditional_certificate_sha256=certificate['binding'],
        conditional_theorem_replay=checked, numerical_receipt=output,
        identification_scope='IF_DECLARED_PREMISES_HOLD',
        scientific_approval=False, public_pipeline_handoff=False, pfn_executed=False)
