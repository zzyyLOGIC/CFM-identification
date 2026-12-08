"""Bind an ordered source contrast to unchanged native effect certificates.

No scientific condition, source mean or exposure definition changes. Native
DIRECT/TOTAL proofs stay canonical; only their exact linear target is negated.
"""
from copy import deepcopy
from fractions import Fraction as F
from cfm_id_llm.compact_study import digest
from .native_evidence import payload


def bind(target, native_proof):
    expected = {}
    weights = dict(zip(target['node_order'], target['unit_weights']))
    first, second = target['first'], target['second']
    if first == second or not target['population']:
        raise ValueError('ORDERED_OBSERVATIONAL_TARGET_REQUIRED')
    for node in target['population']:
        for end, sign in ((first, 1), (second, -1)):
            key = (node, *end)
            expected[key] = expected.get(key, F(0)) + sign*F(weights[node])
    expected = {k:v for k,v in expected.items() if v}
    actual = {}
    for term in native_proof['terms']:
        key = (term['node_id'], term['own_treatment'], term['exposure_state'])
        if key in actual:
            raise ValueError('DUPLICATE_NATIVE_OBSERVATIONAL_TERM')
        actual[key] = F(term['coefficient'])
    sign = -1 if first[0] == 0 and second[0] == 1 else 1
    if {k:sign*v for k,v in actual.items()} != expected:
        raise ValueError('OBSERVATIONAL_ORDERED_TERMS_MISMATCH')
    proof = deepcopy(native_proof)
    if sign == 1:
        return proof, None
    for term in proof['terms']:
        term['coefficient'] = str(-F(term['coefficient']))
    proof['identified_functional'] = '(-1) * (' + native_proof['identified_functional'] + ')'
    proof['target_fingerprint'] = digest(dict(version='ordered-observational-target/1',
        target=target, native_target=native_proof['target_fingerprint'], terms=proof['terms']))
    receipt = dict(version='ordered-observational-contrast/1', multiplier='-1',
        target_sha256=digest(target), native_proof_sha256=digest(native_proof), ordered_proof=proof)
    return proof, receipt


def certificate(method, target, inquiry, answer):
    native = payload(answer)
    proof, orientation = bind(target, native['result']['proofs'][0])
    result = dict(kind='EXISTING_OBSERVATIONAL_EFFECT', operation=method, target=deepcopy(target),
        native_inputs=payload(inquiry), native_outcome=native,
        identified_functional=proof['identified_functional'])
    if orientation is not None:
        result['contrast_orientation'] = orientation
    return result


def ordered_proof(certificate):
    """Rebuild the direction binding; caller must also replay native evidence."""
    native = certificate['native_outcome']['result']['proofs']
    if len(native) != 1:
        raise ValueError('SINGLE_OBSERVATIONAL_TARGET_REQUIRED')
    proof, orientation = bind(certificate['target'], native[0])
    if certificate.get('contrast_orientation') != orientation:
        raise ValueError('OBSERVATIONAL_DIRECTION_RECEIPT_MISMATCH')
    if certificate['identified_functional'] != proof['identified_functional']:
        raise ValueError('OBSERVATIONAL_ORDERED_FORMULA_MISMATCH')
    return proof
