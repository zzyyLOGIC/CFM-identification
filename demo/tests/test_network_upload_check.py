"""The model cannot replace the roster or links, even with a matching audit."""
from copy import deepcopy
from dataclasses import asdict, replace
import json

import pytest

from cfm_id import joint_natural_entry as flow, local_bundle_entry, network_upload_check
from cfm_id_llm import local_bundle_reading as reader, network_file_binding
from cfm_id_llm.network_files import DirectedNetworkTable
from cfm_id_llm.compact_study import digest
from demo.tests.test_information_scope_audit import source_audit
from demo.tests.test_local_bundle_entry import fixture


def _report(draft, table):
    return dict(version='direct-verification/24', draft=draft, draft_sha256=digest(draft),
                network_manifest=table.manifest(), checks=[])


def test_reversing_an_uploaded_arrow_is_not_a_row_reorder(tmp_path):
    case, draft, table, s = fixture(tmp_path)
    table = DirectedNetworkTable(**asdict(table))
    case['sources'] = [table.source() if c['source_id']=='uploaded_network' else c
                       for c in case['sources']]
    report = _report(draft, table)
    net = s['network']['value']
    net.update(undirected=False)
    net['edges'].reverse()
    network_upload_check.check(case, report, s)
    net['edges'][0].reverse()
    with pytest.raises(ValueError, match='DIRECTED_UPLOAD_ARROWS_CHANGED'):
        network_upload_check.check(case, report, s)


def test_partial_attachment_cannot_be_used_as_a_complete_network(tmp_path):
    case, draft, table, s = fixture(tmp_path)
    table = replace(table, completeness='INCOMPLETE')
    case['sources'] = [table.source() if c['source_id']=='uploaded_network' else c
                       for c in case['sources']]
    with pytest.raises(ValueError, match='INCOMPLETE_UPLOAD_DECLARED_COMPLETE'):
        network_upload_check.check(case, _report(draft, table), s)
    s['network']['value']['complete'] = False
    network_upload_check.check(case, _report(draft, table), s)


@pytest.mark.parametrize('family', ('NETWORK_LOCAL_BUNDLE','NETWORK_FINITE_POLICY',
                                    'NETWORK_OBSERVATIONAL_POLICY','NETWORK_JOINT_MEANS',
                                    'NETWORK_OBSERVATIONAL_EFFECTS'))
def test_attachment_checked_independently_of_audit(tmp_path, family):
    case,draft,table,wire = fixture(tmp_path)
    report = _report(draft,table)
    net = wire['network']['value']
    s = dict(family=dict(value=family), network=wire['network'])
    if family == 'NETWORK_OBSERVATIONAL_EFFECTS':
        s['facts'] = dict(study=dict(**net,graph_kind='SIMPLE_UNDIRECTED',edge_list_complete=True))
    audit = dict(findings=[dict(field='network',verdict='MATCH')])
    net['edges'].reverse()
    net['edges'][0].reverse()
    flow.base(report,case,s,audit)
    net['edges'][-1] = net['edges'][0].copy()
    with pytest.raises(network_upload_check.NetworkReadingMismatch,match='NETWORK_DIFFERS'):
        flow.base(report,case,s,audit)
    with pytest.raises(ValueError,match='MANIFEST_REQUIRED'):
        flow.base(dict(report,network_manifest=None),case,s,audit)


@pytest.mark.parametrize('fixed', [True,False])
def test_missing_edge_repairs_only_one_field_then_requires_audit(tmp_path,fixed):
    case,draft,table,wire=fixture(tmp_path)
    bad=deepcopy(wire)
    bad['network']['value']['edges'].pop()
    calls=[]

    def call(request,stage):
        calls.append(stage)
        if stage=='joint_source_read':
            return deepcopy(bad)
        if stage=='joint_source_read_retry1':
            req,binding=network_file_binding.prepare_claim_request(request,table)
            body=json.loads(req['user_prompt'])
            assert set(body['output_schema']['properties']['updates']['properties'])=={'network'}
            update=deepcopy(bad['network'])
            if fixed:
                update['value'].update(nodes={'from_network':table.token},edges={'from_network':table.token})
                update['evidence']=[dict(source_id='uploaded_network',quote=table.source()['text'])]
            response=dict(binding=body['repair_binding'],updates=dict(network=update))
            return network_file_binding.expand_claim_answer(response,binding)
        assert stage=='joint_source_audit_retry1'
        restored=deepcopy(wire)
        restored['network']['evidence']=[dict(source_id='uploaded_network',quote=table.source()['text'])]
        checked=reader.inspect(case,restored)
        return source_audit(case,checked,reader.fields(checked))

    r=local_bundle_entry.prepare(case,_report(draft,table),call)
    assert calls==['joint_source_read','joint_source_read_retry1']+(['joint_source_audit_retry1'] if fixed else [])
    e=r['joint_entry']
    assert not r['backend_called'] and not r['estimation_handoff_allowed']
    if fixed:
        assert e['state']=='REVIEW_REQUIRED'
        assert e['attempts'][-1]['field_repair']['paths']==['network']
        assert e['reading']['targets']==reader.inspect(case,wire)['targets']
        assert e['reading']['network']['value']['edges']==wire['network']['value']['edges']
    else:
        assert e['state']=='READING_RECHECK_REQUIRED'
        assert not r.get('condition_review') and not r['clarification_questions']
