"""Cross-check source readings against an attached roster and edge table.

The file fixes which records were supplied. It does not establish when the
links formed, whether they stayed fixed, or the causal role of the network.
"""

from collections import Counter


class NetworkReadingMismatch(ValueError):
    """A model-supplied network disagrees with the bound attachment."""


def check(case, report, reading):
    if not reading:
        return
    family = (reading.get('family') or {}).get('value')
    if family not in ('NETWORK_LOCAL_BUNDLE', 'NETWORK_FINITE_POLICY',
                      'NETWORK_OBSERVATIONAL_POLICY', 'NETWORK_JOINT_MEANS',
                      'NETWORK_OBSERVATIONAL_EFFECTS'):
        return
    manifest = report.get('network_manifest')
    # Unbound library callers may supply self-contained source text. A web
    # report referencing a file must not lose that file on confirmation.
    if manifest is None:
        if (str(report.get('version', '')).startswith('direct-verification/')
                and any(row.get('source_id') == 'uploaded_network'
                        for row in case.get('sources', ()))):
            raise ValueError('NETWORK_MANIFEST_REQUIRED')
        return
    if family == 'NETWORK_OBSERVATIONAL_EFFECTS':
        # This reader has positional treatment vectors in the study order.
        study = reading['facts']['study']
        net = dict(nodes=study['nodes'], edges=study['edges'],
                   undirected=True if study['graph_kind']=='SIMPLE_UNDIRECTED' else None,
                   complete=study['edge_list_complete'])
    else:
        net = reading['network']['value']
    from .direct_verification import bound_network
    table = bound_network(case, manifest)
    directed = getattr(table, 'kind', None) == 'DIRECTED'
    if directed and net['undirected'] is not False:
        raise NetworkReadingMismatch('DIRECTED_UPLOAD_WAS_CHANGED_TO_UNDIRECTED')
    if not directed and net['undirected'] is False:
        raise NetworkReadingMismatch('UNDIRECTED_UPLOAD_WAS_CHANGED_TO_DIRECTED')
    if table.completeness == 'INCOMPLETE' and net['complete'] is True:
        raise NetworkReadingMismatch('INCOMPLETE_UPLOAD_DECLARED_COMPLETE')
    if family == 'NETWORK_OBSERVATIONAL_EFFECTS' and tuple(net['nodes']) != tuple(table.nodes):
        raise NetworkReadingMismatch('POSITIONAL_NETWORK_NODE_ORDER_CHANGED')
    # Name-keyed assignments may change row order. Never discard multiplicity,
    # reverse an arrow or compare just the numbers of nodes and edges.
    def pairs(rows):
        if any(len(row) != 2 or row[0] == row[1] for row in rows):
            raise NetworkReadingMismatch('INVALID_NETWORK_EDGE')
        return Counter(map(tuple if directed else frozenset, rows))
    if Counter(net['nodes']) != Counter(table.nodes):
        raise NetworkReadingMismatch('NETWORK_DIFFERS_FROM_UPLOADED_ROSTER_OR_EDGES')
    if pairs(net['edges']) != pairs(table.edges):
        raise NetworkReadingMismatch('DIRECTED_UPLOAD_ARROWS_CHANGED' if directed
                                     else 'NETWORK_DIFFERS_FROM_UPLOADED_ROSTER_OR_EDGES')
