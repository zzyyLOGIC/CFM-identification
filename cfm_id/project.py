"""Student/public starting point with one maintained reading configuration.

This prepares requests, never supplies model replies or scientific approvals.
Existing business_intake APIs retain their historical explicit defaults.
"""
from importlib.resources import files
import argparse
import json
from pathlib import Path
from . import business_intake
from .business_reading_config import ReadingConfig
from .business_dispatch import prepare_reader, inspect_methods, execute
from .method_matching import explain as explain_method_plan
from .business_case import prepare_case, execute_case
from .intake_conflict_review import review_conflict


def reading_config():
    return ReadingConfig.model_validate_json(files('cfm_id').joinpath('configuration/reading.json').read_text('utf8'))


def start(case):
    return business_intake.start_configured(case, reading_config())


def _proposes_object_network(draft):
    """A structured draft can request source inspection, never establish facts.

    Missing assignment rules often yield an OTHER hint even when the draft
    retained the object roster and peer comparison. Inspect the original
    materials with the network scope reader before trying a no-interference
    ATE reader. All claims still require its independent source check.
    """
    facts=draft.get('network_facts') if isinstance(draft,dict) else None
    if not isinstance(facts,dict):return False
    def value(key):
        claim=facts.get(key)
        return claim.get('value') if isinstance(claim,dict) else None
    network=value('network')
    nodes=network.get('nodes') if isinstance(network,dict) else None
    proposed_nodes=(isinstance(nodes,list) and bool(nodes)) or (
        isinstance(nodes,dict) and isinstance(nodes.get('from_network'),str) and bool(nodes['from_network']))
    return (isinstance(network,dict) and proposed_nodes and any(
                isinstance(value(k),dict) and bool(value(k)) for k in ('exposure','contrast')))


def _route_disputes(attempts):
    """A later independent match resolves only that field's earlier objection."""
    route_fields = {'family', 'coverage', 'target', 'facts.target', 'target_scope_crosscheck'}
    unresolved = {}
    for attempt in attempts:
        for finding in attempt.get('audit', {}).get('findings', []):
            field = finding['field']
            if field not in route_fields:
                continue
            if finding['verdict'] == 'READING_ERROR':
                unresolved[field] = finding
            elif finding['verdict'] == 'MATCH':
                unresolved.pop(field, None)
    # Coverage also summarizes source omissions. A dispute about a note
    # with independently matched route and target fields does not justify
    # asking the dispatcher to choose another method. Keep the stop intact.
    if set(unresolved)=={'coverage'} and attempts:
        from cfm_id_llm.source_role_repair import only_statement_errors
        last_audit=next((x['audit'] for x in reversed(attempts) if x.get('audit')), {})
        if only_statement_errors(last_audit):
            return []
    return list(unresolved.values())


def direct_then_verify(case, call, *, network=None, network_focus=False, population_ate=False,
                       clarification_handoff=None, network_flow='draft_first'):
    """Preserve the draft; optionally source-audit plain ATE before native dispatch."""
    from cfm_id_llm.schemas import BusinessCase
    from cfm_id_llm.direct_answer import network_request
    from .direct_verification import verify
    from cfm_id_llm.network_files import NetworkTable
    if network_flow not in ('draft_first', 'source_first', 'source_parallel', 'joint_checked'):
        raise ValueError('UNKNOWN_NETWORK_FLOW')
    if isinstance(case,BusinessCase):
        case=case.model_dump(mode="json")
    if clarification_handoff:
        from cfm_id_llm import source_revision
        clarification_handoff, prepared = source_revision.resume(
            case, clarification_handoff, call, network=network, enabled=population_ate and not network_focus)
        if prepared is not None:
            return prepared
    if network is not None:
        from cfm_id_llm import network_file_binding
        transport_call=call
        def call(request,stage):
            if stage.startswith(('joint_source_read','joint_source_format')):
                request,binding=network_file_binding.prepare_claim_request(request,network)
                if case.get('response_language') == 'en':
                    request = dict(request, system_prompt=request['system_prompt'] +
                        '\nIn English sources, preserve the original names for the assigned intervention '
                        'and the outcome in study.treatment and study.outcome. Distinguish the offer or '
                        'assignment from actual use. Apply a refusal only to the claim the source rejects.')
                return network_file_binding.expand_claim_answer(transport_call(request,stage),binding)
            return transport_call(request,stage)
    if clarification_handoff:
        original_call=call
        def call(request,stage):
            # Context only, never a replacement for fresh reading or audit.
            # Applies to IV and DAG too, before their early reader branches.
            if stage.startswith(('joint_source','joint_audit','joint_condition_semantics')):
                request=dict(request);body=json.loads(request['user_prompt'])
                body['clarification_handoff_not_evidence']=clarification_handoff
                request['user_prompt']=json.dumps(body,ensure_ascii=False)
                request['system_prompt']+='\n这是同一研究的追问继续。核对原问题、先前目标和本次补充；仅补充资料或决定前提不改变目标。真实目标变更须按新原文保留。先前读稿不是证据或批准，仍须从全部原文独立读取和审核。'
            return original_call(request,stage)
    # An explicitly imported network is stronger routing evidence than wording
    # heuristics (e.g. "合作站" need not contain the keyword "邻居"). This only
    # chooses the existing response contract; it grants no scientific license.
    draft_request=network_request(case, network_focus=network_focus or network is not None)
    selection=None
    if (network_flow!='draft_first' and population_ate and not network_focus
            and type(network) is NetworkTable):
        from .direct_verification import bound_network
        from cfm_id_llm import network_source_plan
        bound_network(case,network)
        if network_flow=='joint_checked' and not clarification_handoff:
            from cfm_id_llm import joint_network_plan
            selection,draft=joint_network_plan.collect(case,network,call,draft_request)
        else:
            selection,draft=network_source_plan.independent(
                case,network,clarification_handoff,call,draft_request,parallel=network_flow=='source_parallel')
    else:
        draft=call(draft_request,'direct_draft')
    report=verify(case, draft, network=network, network_focus=network_focus)
    if population_ate:
        from . import joint_natural_entry
        from . import iv_natural_entry
        if selection is None and iv_natural_entry.proposed(case,draft):
            prepared=iv_natural_entry.prepare(case,report,call)
            if prepared is not None:return prepared
        from cfm_id_llm import network_source_route
        network_readers={'NETWORK_OBSERVATIONAL_EFFECTS','NETWORK_OBSERVATIONAL_POLICY',
                         'NETWORK_FINITE_POLICY','NETWORK_JOINT_MEANS','NETWORK_LOCAL_BUNDLE'}
        hints=joint_natural_entry.route_hints(draft) if selection is None else set()
        from .network_reading import object_network_case
        source_network_cue=network is not None or network_focus or object_network_case(case)
        symbolic_fallback=None
        # A symbolic answer does not make the study an abstract mean model.
        # Inspect the original network target before asking a generic reader
        # to reproduce probability/consistency derivations as user conditions.
        symbolic_network=('SYMBOLIC_MEAN_JOINT' in hints and
            (source_network_cue or _proposes_object_network(draft)))
        if 'SYMBOLIC_MEAN_JOINT' in hints and not symbolic_network:
            from . import symbolic_mean_entry
            prepared=symbolic_mean_entry.prepare(case,report,call)
            entry=(prepared or {}).get('joint_entry',{})
            if network is None or entry.get('reason_code')!='ADDITIONAL_RESTRICTIONS_NOT_EXPRESSED':
                return prepared
            # An imported object network may have been sent to the abstract
            # mean reader by a mistaken draft hint. Inspect source attributes
            # before treating its network premises as unsupported restrictions.
            # Keep the stopped attempt; a new reader must recover and audit
            # every premise from the unchanged sources, never discard extras.
            symbolic_fallback=prepared
        if (selection is not None or symbolic_network or symbolic_fallback is not None or hints.intersection(network_readers) or report.get('local_targets')
                or ((source_network_cue or _proposes_object_network(draft)) and not hints.difference({'OTHER'}))):
            # A draft can solve a different target and hint at the wrong reader.
            # Independently read scope attributes before exposing its gaps.
            from cfm_id_llm import combined_network, network_source_plan
            # A route hint alone cannot bind a roster and links to this request.
            combine_mode = combined_network.mode() if isinstance(network, NetworkTable) else 'off'
            plan=selection or network_source_plan.select(case,network,clarification_handoff,call,
                prefetch=combine_mode in ('read','both') and combined_network.offer_local_reading(hints))
            scope,pre_read,route_attempts,selected=plan.scope,plan.reading,plan.attempts,plan.reader
            if selection is not None and selected is None:
                # An unclassified attachment cannot validate an unrelated initial answer.
                r=joint_natural_entry.stop(joint_natural_entry.base(report,case),
                    'READING_RECHECK_REQUIRED','SOURCE_READER_SCOPE_UNRESOLVED',
                    '需要重新核对研究目标和分配方式，暂未执行识别。')
                r['reader_selection']=dict(reader=None,source_scope=scope,attempts=route_attempts,
                    flow=network_flow,scientific_approval=False)
                return r
            if (selected is None and scope and not report.get('independent_replay')
                    and (report.get('clarification_questions') or any(
                        (c.get('code')=='ANSWER_CONTRACT' and c.get('state')=='CONFLICT')
                        or (c.get('code')=='UNCONFIRMED_MODEL_GAP' and c.get('state')=='UNCHECKED')
                        for c in report.get('checks',[])))
                    and scope['single_question']['value'] is True
                    and scope['target']['value']=='LOCAL_CONTRAST'
                    and scope['assignment']['value']=='RANDOMIZED'):
                # A draft-level gap or malformed answer is not a source verdict.
                # The independent scope found an actual randomized local study;
                # use the existing full reader to audit the design and remaining
                # gaps before asking the user to repeat a fact already supplied.
                # This neither repairs the draft nor grants scientific approval.
                selected='NETWORK_LOCAL_BUNDLE'
            if selected is None:
                if symbolic_network:
                    from . import symbolic_mean_entry
                    prepared=symbolic_mean_entry.prepare(case,report,call)
                    if prepared is not None:
                        prepared['reader_selection']=dict(reader='SYMBOLIC_MEAN_JOINT',
                            reason='NO_SOURCE_SUPPORTED_NETWORK_REPLACEMENT',source_scope=scope,
                            attempts=route_attempts,scientific_approval=False)
                    return prepared
                if symbolic_fallback is not None:
                    symbolic_fallback['reader_selection']=dict(reader='SYMBOLIC_MEAN_JOINT',
                        reason='NO_SOURCE_SUPPORTED_NETWORK_REPLACEMENT',source_scope=scope,
                        attempts=route_attempts,scientific_approval=False)
                    return symbolic_fallback
                if scope and scope['single_question']['value'] is True and scope['target']['value']=='LOCAL_CONTRAST' and scope['assignment']['value']=='RANDOMIZED':
                    # This is the existing direct-verification network route,
                    # not one of the additional dedicated reading contracts.
                    # Keep its real verdict; do not ask finite-model questions.
                    report['reader_selection']=dict(reader='DIRECT_NETWORK_VERIFICATION',source_scope=scope,
                        attempts=route_attempts,scientific_approval=False)
                    return report
                if not hints.intersection(network_readers) and scope:
                    # An uploaded network is only a reason to inspect scope.
                    # It does not invalidate a different existing native path.
                    report['reader_selection']=dict(reader=None,source_scope=scope,
                        attempts=route_attempts,scientific_approval=False)
                    return report
                r=joint_natural_entry.stop(joint_natural_entry.base(report,case),
                    'READING_RECHECK_REQUIRED','SOURCE_READER_SCOPE_UNRESOLVED',
                    '后台尚未将原问题对应到合适的读取入口，未执行识别；不需要为入口选择问题补写研究条件。')
                r['reader_selection']=dict(source_scope=scope,attempts=route_attempts,scientific_approval=False)
                return r
            from . import observational_effect_entry,network_existing_entry,local_bundle_entry
            module=(local_bundle_entry if selected=='NETWORK_LOCAL_BUNDLE' else
                    observational_effect_entry if selected=='NETWORK_OBSERVATIONAL_EFFECTS' else
                    network_existing_entry if selected in network_existing_entry.FAMILIES else joint_natural_entry)
            def scoped_call(request,stage):
                nonlocal pre_read
                if stage=='joint_source_read' and selected==plan.reader and pre_read is not None:
                    # Single use. Repairs and changes of route must read the sources afresh.
                    answer,pre_read=pre_read,None
                    return answer
                if stage.startswith(('joint_source_audit','joint_audit_format_retry')):
                    request=network_source_route.scoped_audit(request,scope,clarification_handoff)
                return call(request,stage)
            reader_call=scoped_call
            if pre_read is not None and module is local_bundle_entry and combine_mode == 'both':
                reader_call=combined_network.with_gap_review(
                    case, scoped_call, local_bundle_entry.preview_input_gaps)
            prepared=module.prepare(case,report,reader_call)
            recovery=None
            # A source auditor can identify that the chosen contract cannot
            # express the question. Reconsider source attributes once; never
            # try methods until one happens to identify a different target.
            entry=(prepared or {}).get('joint_entry',{})
            disputes=_route_disputes(entry.get('attempts', []))
            if prepared is None or (entry.get('state')=='READING_RECHECK_REQUIRED' and disputes):
                recovery=dict(original_reader=selected,original_scope=scope,source_disputes=disputes,
                    previous_attempts=entry.get('attempts',[]))
                try:
                    raw=call(network_source_route.request(case,dict(
                        selected_reader=selected,source_disputes=disputes,
                        instruction='来源审核认为当前入口无法完整表达原问题。重新只按原文判定目标和实际安排；先前分类及审核意见都不是证据。不得改问一个较易识别的问题。'),clarification_handoff),
                        'network_source_route_recovery')
                    new_scope=network_source_route.check(case,raw,clarification_handoff)
                    new_selected=network_source_route.select(new_scope)
                    if (new_selected is None and selected=='NETWORK_LOCAL_BUNDLE'
                            and new_scope['single_question']['value'] is True
                            and new_scope['target']['value']=='LOCAL_CONTRAST'
                            and new_scope['assignment']['value']=='RANDOMIZED'
                            and not report.get('independent_replay')):
                        # Correcting UNKNOWN to randomized can select the
                        # ordinary direct path (represented by None). Retain
                        # the full local reader already checking this same
                        # target, with the corrected scope and a fresh audit.
                        new_selected='NETWORK_LOCAL_BUNDLE'
                    recovery.update(rechecked_scope=new_scope,rechecked_reader=new_selected)
                    # Corrected attributes can still select the same reader
                    # (one subgroup question was mistaken for multiple ones).
                    # Re-audit under the corrected scope once, rather than
                    # leaving the obsolete scope attached to a sound reading.
                    attributes=lambda value:{k:v['value'] for k,v in network_source_route.audit_attributes(value).items()}
                    if new_selected and (new_selected!=selected or attributes(new_scope)!=attributes(scope)):
                        selected=new_selected;scope=new_scope
                        module=(local_bundle_entry if selected=='NETWORK_LOCAL_BUNDLE' else
                            observational_effect_entry if selected=='NETWORK_OBSERVATIONAL_EFFECTS' else
                            network_existing_entry if selected in network_existing_entry.FAMILIES else joint_natural_entry)
                        def recovered_call(request,stage):
                            return scoped_call(request,stage+'_rerouted')
                        prepared=module.prepare(case,report,recovered_call)
                except (ValueError,TypeError,KeyError) as exc:
                    recovery['error']=str(exc)[:2000]
            if prepared is None:
                prepared=joint_natural_entry.stop(joint_natural_entry.base(report,case),
                    'READING_RECHECK_REQUIRED','SOURCE_READER_SCOPE_MISMATCH',
                    '原问题与本次读取入口不一致，尚未执行识别；不要求补写该入口的研究条件。')
            prepared['reader_selection']=dict(reader=selected,reason='INDEPENDENT_SOURCE_ATTRIBUTES',
                original_hints=sorted(joint_natural_entry.route_hints(draft)),source_scope=scope,
                attempts=route_attempts,scientific_approval=False)
            if selection is not None:
                prepared['reader_selection'].update(flow=network_flow,initial_reader=selection.reader,
                    prefetched_local=selection.prefetch and selection.reader=='NETWORK_LOCAL_BUNDLE')
                if network_flow=='joint_checked' and not clarification_handoff:
                    prepared['reader_selection']['proposal_check']=selection.attempts[0]
            if recovery is not None:prepared['reader_selection']['recovery']=recovery
            if symbolic_fallback is not None:
                prepared['reader_selection']['previous_symbolic_entry']=symbolic_fallback['joint_entry']
            return prepared
        from . import observational_effect_entry
        if observational_effect_entry.proposed(case,draft):
            prepared=observational_effect_entry.prepare(case,report,call)
            if prepared is not None:
                prepared['reader_selection']=observational_effect_entry.reader_selection(draft)
                return prepared
        from . import network_existing_entry
        if network_existing_entry.proposed(case,draft):
            prepared=network_existing_entry.prepare(case,report,call)
            if prepared is not None:return prepared
        from . import joint_natural_entry
        if joint_natural_entry.proposed(case,draft):
            prepared=joint_natural_entry.prepare(case,report,call)
            if prepared is not None:return prepared
    if population_ate and not network_focus:
        from . import population_ate_entry
        if population_ate_entry.eligible(report,network):
            prepared=population_ate_entry.prepare(case,report,call)
            if prepared is not None:return prepared
    return report


def read_compact(case, call, *, on_disputes=None):
    """Read once, then recheck only disputed fields. The caller supplies the model transport."""
    from cfm_id_llm import compact_study as reader
    from cfm_id_llm.schemas import BusinessCase
    from .compact_entry import plan
    if isinstance(case,BusinessCase):
        case=case.model_dump(mode="json")
    raw=call(reader.request(case),"compact_read")
    issues=reader.inspect(raw,case)
    if issues:
        if on_disputes is not None:
            on_disputes(issues)
        focused=reader.focus(case,raw,issues)
        if focused is not None:
            raw=reader.apply_focus(raw,call(focused,"compact_focus"),issues)
    return plan(case,raw)


def confirm_compact(prepared, review, *, authority):
    """Apply only the methods admitted by a source-bound independent review."""
    from .compact_entry import complete
    return complete(prepared,review,authority=authority)


def diagnose_methods(intake, query_id, **options):
    """Read-only method view through the usual reading/source/model gates."""
    from .method_diagnostics import inspect
    return inspect(intake, query_id, **options)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    commands=p.add_subparsers(dest='command',required=True)
    commands.add_parser('config',help='Print the single maintained reading configuration')
    create=commands.add_parser('start',help='Prepare A0 from a BusinessCase JSON; makes no API call')
    create.add_argument('--input',type=Path,required=True)
    create.add_argument('--output',type=Path,required=True)
    args=p.parse_args(argv)
    if args.command=='config':
        print(reading_config().model_dump_json(indent=2));return 0
    session=start(business_intake.read_json(args.input));args.output.mkdir(parents=True,exist_ok=False)
    business_intake.save(session,args.output/'intake.json')
    business_intake.write_json(args.output/'request.json',business_intake.prepare_request(session))
    business_intake.write_json(args.output/'reading_config.json',reading_config().model_dump(mode='json'))
    print(json.dumps(dict(state='REQUEST_PREPARED',api_calls=0,output=str(args.output)),ensure_ascii=False))
    return 0


if __name__=='__main__':raise SystemExit(main())
