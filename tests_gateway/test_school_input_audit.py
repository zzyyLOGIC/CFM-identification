"""Source-preservation checks; these fixtures are not study observations."""
import pandas as pd
import pytest

from research_partial.audit_school_network_inputs import numeric_codes, summarize_frame


def fixture():
    return pd.DataFrame({
        'SCHID': [1, 1, 1], 'UID': [101, 102, 103], 'ID': ['1', '2', '2'],
        'SCHTREAT': ['(1) Treatment']*3, 'SCHRB': ['1']*3,
        'TREAT': ['(1) Treatment', '(2) Control', '(0) Neither'],
        'OUTOFBLOCK': ['(0) No']*3, 'WRISTW2': [None, 0, 1],
        'WRISTOW2': [0, 0, 1], 'SURTYPW2': [None, 0, 0],
        'ST1': [2, 1, 9], **{f'ST{i}': [None]*3 for i in range(2, 11)},
    })


def test_codes_preserve_explicit_values_not_category_order():
    values = pd.Series(pd.Categorical(['(02) Control', '(01) Treatment', None]))
    result = numeric_codes(values)
    assert result.iloc[:2].tolist() == [2, 1]
    assert pd.isna(result.iloc[2])


def test_ambiguous_and_unknown_targets_are_not_silently_resolved():
    result = summarize_frame(fixture())
    assert result['ambiguous_school_local_id_groups'] == 1
    assert result['nomination_slots']['target_matches_multiple_records'] == 1
    assert result['nomination_slots']['target_not_in_release_roster'] == 1
    assert result['unambiguous_unique_directed_links'] == 1
    assert result['unambiguous_links_without_reverse_link'] == 1
    assert result['study_rows_removed'] == 0
    assert result['causal_conclusion'] is None


def test_derived_zero_does_not_turn_missing_survey_into_response():
    result = summarize_frame(fixture())
    assert result['orange_zero_with_missing_wristband_response'] == 1
    assert result['missing_orange_derived_code'] == 0
    assert result['missing_wristband_survey_response'] == 1


def test_missing_nomination_column_is_not_an_empty_network():
    with pytest.raises(ValueError, match='ST10'):
        summarize_frame(fixture().drop(columns=['ST10']))


def test_self_links_and_repeated_slots_remain_visible():
    data = fixture()
    data.loc[0, 'ST1'] = 1
    data.loc[1, 'ST2'] = 1
    result = summarize_frame(data)
    assert result['nomination_slots']['self_nomination'] == 1
    assert result['repeated_target_slots_within_record'] == 1
    assert sum(result['nomination_slots'].values()) == 30
