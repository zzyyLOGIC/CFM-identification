"""Input provenance checks for the two opt-in assumptions and roster-backed examples."""
import pytest

from demo.backend.engine import Engine
from demo.backend.study_choices import append_choices


def test_selected_assumptions_are_separate_from_the_study():
    case = dict(business_question='What changed?', sources=[dict(source_id='study', text='Site records')])
    append_choices(case, [])
    assert len(case['sources']) == 1
    append_choices(case, ['consistency'])
    declaration = case['sources'][1]
    assert declaration['source_id'] == 'user_input_assumptions'
    assert 'actual assignment' in declaration['text'] and 'finite' not in declaration['text']
    assert 'random' not in declaration['text']
    with pytest.raises(ValueError, match='DATA_SOURCE_ID_COLLISION'):
        append_choices(case, ['finite_means'])


@pytest.mark.parametrize('choices', [None, 'consistency', ['randomization'], ['finite_means'] * 2, [True]])
def test_choices_cannot_introduce_protocol_facts_or_duplicate_declarations(choices):
    with pytest.raises(ValueError, match='INVALID_COMMON_ASSUMPTIONS'):
        append_choices(dict(business_question='问题是什么？', sources=[]), choices)


def test_network_examples_share_normal_file_intake_without_text_copies(tmp_path):
    engine = Engine(tmp_path)
    examples = [x for x in engine.examples if x.get('network_files')]
    assert len(examples) >= 9
    for x in examples:
        text = '\n'.join(s['text'] for s in x['case']['sources'])
        assert '[["' not in text and '—' not in text
        payload = dict(question=x['case']['business_question'], example_id=x['id'], synthetic=True)
        preview = engine.preview_uploads('test', dict(payload, use_example_network=True))
        assert preview['receipt']['ready'] and preview['network']['edges'] > 0
        ids = [s['source_id'] for s in preview['sources']]
        assert ids.count('uploaded_network') == ids.count('shared_edges') == 1
        without = engine.preview_uploads('test', dict(payload, use_example_network=False))
        assert not without['network']
        assert not any(s['source_id'] in {'shared_roster','uploaded_network','shared_edges'}
                       for s in without['sources'])
    assert engine.calls == 0
