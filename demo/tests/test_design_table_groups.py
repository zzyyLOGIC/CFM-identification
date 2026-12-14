"""A labelled design must remain a complete exact law, never a renormalized slice."""
import pytest
from cfm_id_llm.design_table_evidence import matches
from cfm_id_llm.design_scope_audit import AssignmentTable

def fixture():
    text='group,u,v,p\noriginal,0,0,1/4\noriginal,0,1,1/4\noriginal,1,0,1/4\noriginal,1,1,1/4\nproposal,1,1,1\n'
    case={'sources':[{'source_id':'table','text':text}]}
    reading={'network':{'value':{'nodes':['u','v']}},
             'design':{'value':{'kind':'heterogeneous_bernoulli_binary_v1','propensities':{'u':'1/2','v':'1/2'}}}}
    mapping={'source_id':'table','node_columns':{'u':'u','v':'v'},'probability_column':'p','row_filter':{'group':'original'}}
    evidence=[{'source_id':'table','quote':text}]
    return case,reading,mapping,evidence

def test_explicit_group_uses_existing_joint_probability_evaluator():
    assert matches(*fixture())

@pytest.mark.parametrize('selector',[None, {'group':'proposal'}, {'group':'missing'}])
def test_other_policy_or_unfiltered_mixture_never_matches(selector):
    case,reading,mapping,evidence=fixture();mapping['row_filter']=selector
    with pytest.raises(ValueError):matches(case,reading,mapping,evidence)

@pytest.mark.parametrize('selector',[{}, {'absent':'original'}, {'u':'1'}, {'p':'1/4'}])
def test_no_selection_by_assignment_bits_or_probabilities(selector):
    case,reading,mapping,evidence=fixture();mapping['row_filter']=selector
    with pytest.raises(ValueError,match='DESIGN_TABLE_ROW_FILTER'):matches(case,reading,mapping,evidence)

def test_incomplete_selected_law_is_not_renormalized():
    case,reading,mapping,evidence=fixture()
    case['sources'][0]['text']=case['sources'][0]['text'].replace('original,0,0,1/4\n','')
    with pytest.raises(ValueError,match='DESIGN_TABLE_NOT_COMPLETE_NORMALIZED_LAW'):
        matches(case,reading,mapping,evidence)

def test_existing_single_law_serialization_and_check_are_unchanged():
    case,reading,mapping,evidence=fixture();mapping.pop('row_filter')
    case['sources'][0]['text']=case['sources'][0]['text'].replace('proposal,1,1,1\n','')
    assert AssignmentTable.model_validate(mapping).model_dump(mode='json')==mapping
    assert matches(case,reading,mapping,evidence)

def test_bad_rows_and_missing_evidence_still_fail():
    case,reading,mapping,evidence=fixture()
    with pytest.raises(ValueError,match='DESIGN_TABLE_NOT_CITED'):matches(case,reading,mapping,[])
    case['sources'][0]['text']+='another,1\n'
    with pytest.raises(ValueError,match='DESIGN_TABLE_ROW_SHAPE'):matches(case,reading,mapping,evidence)
