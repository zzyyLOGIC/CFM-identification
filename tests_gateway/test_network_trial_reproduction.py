"""Published-network summary units and existing estimator handoff, not new Core."""
from copy import deepcopy
import hashlib
import json

import pandas as pd
import pytest

from cfm_id.dag_id_contract import as_problem
from cfm_id.dag_id_solver import identify
from research_partial import run_centola_policy_chain as chain
from research_partial.native_mean_program import execute
from research_partial.village_policy_bridge import digest


def example():
    # Source summaries, not expanded individual Bernoulli observations.
    table = pd.read_csv(chain.TABLE)
    rows = []
    for r in table.itertuples(index=False):
        for a, value in ((0, r.random_adoption_fraction), (1, r.clustered_adoption_fraction)):
            rows.append(dict(trial=int(r.trial), Topology=a, Adoption=float(value),
                network_nodes=int(r.network_nodes), degree=int(r.degree), human_participants=int(r.network_nodes)-1))
    sources = json.loads(chain.SOURCES.read_text(encoding='utf-8'))
    return rows, sources


def test_real_table_native_formula_and_existing_estimator_match_author_means():
    pytest.importorskip("pfn_pipeline._internal.estimation", reason="Optional full-team estimator; mathematical ID/replay is tested independently")
    rows, sources = example()
    p = chain.prepare(rows, sources, 'test_csv_digest')
    p = json.loads(json.dumps(p))
    result = chain.estimate(p, rows)
    assert result['existing_estimator_executed']
    assert result['random_network_mean'] == pytest.approx(.3826, abs=5e-5)
    assert result['clustered_network_mean'] == pytest.approx(.5377, abs=5e-5)
    assert result['estimate'] == pytest.approx(.15515)
    assert len(rows) == 12 and sum(r['human_participants'] for r in rows) == 1528
    assert result['uncertainty']['released'] is False
    assert result['scientific_approval'] is False and result['pfn_executed'] is False
    assert result['individual_records_fabricated'] is False


def test_drop_one_network_stops_instead_of_reweighting():
    rows, sources = example()
    with pytest.raises(ValueError, match='MATCHED_PAIR_INCOMPLETE'):
        chain.prepare(rows[:-1], sources, 'test')


def test_fake_seed_as_participant_is_rejected():
    rows, sources = example()
    rows[0]['human_participants'] += 1
    with pytest.raises(ValueError, match='INVALID_NETWORK_SUMMARY'):
        chain.prepare(rows, sources, 'test')


def test_missing_protocol_condition_stays_missing():
    rows, sources = example()
    sources['condition_evidence'][1]['status'] = 'NOT_ESTABLISHED'
    with pytest.raises(ValueError, match='SOURCE_PROTOCOL_INCOMPLETE'):
        chain.prepare(rows, sources, 'test')


@pytest.mark.parametrize('field,value', [('weighting','PARTICIPANT_COUNT'), ('first',0), ('units','number_of_people')])
def test_target_change_cannot_reuse_old_certificate(field,value):
    rows, sources = example()
    p = chain.prepare(rows,sources,'test')
    p['target'][field] = value
    p['binding'] = digest({k:v for k,v in p.items() if k != 'binding'})
    with pytest.raises(ValueError, match='TARGET_CHANGED'):
        chain.estimate(p,rows)


def test_changed_summary_requires_new_source_binding():
    rows, sources = example()
    p = chain.prepare(rows,sources,'test')
    rows[0]['Adoption'] = .7
    with pytest.raises(ValueError, match='RECORDS_CHANGED'):
        chain.estimate(p,rows)


def test_adjustment_formula_cannot_be_replaced_by_unadjusted_difference():
    p = as_problem(['A','Y','Z'], [['Z','A'],['Z','Y'],['A','Y']], [], 'A',['Y'])
    c = identify(p)
    with pytest.raises(ValueError, match='CERTIFICATE_IS_NOT_UNADJUSTED'):
        execute(p,c,first=1,second=0,data=pd.DataFrame(),provenance={})


def test_missing_data_are_not_silently_dropped_by_dataframe_mean():
    p = as_problem(['A','Y'],[['A','Y']],[],'A',['Y'])
    with pytest.raises(ValueError, match='INCOMPLETE_ESTIMATION_DATA'):
        execute(p,identify(p),first=1,second=0,
                data=pd.DataFrame({'A':[0,0,1,1],'Y':[1,2,3,float('nan')]}),provenance={})


def test_changed_source_table_requires_reaudit_before_running(tmp_path, monkeypatch):
    supplement = tmp_path/'source.pdf'; supplement.write_bytes(b'fixture source')
    sources = json.loads(chain.SOURCES.read_text(encoding='utf-8'))
    sources['supplement_sha256'] = hashlib.sha256(supplement.read_bytes()).hexdigest()
    source_file = tmp_path/'sources.json'; source_file.write_text(json.dumps(sources), encoding='utf-8')
    changed = tmp_path/'changed.csv'; changed.write_text('changed source', encoding='utf-8')
    monkeypatch.setattr(chain, 'SOURCES', source_file)
    monkeypatch.setattr(chain, 'TABLE', changed)
    with pytest.raises(ValueError, match='TRANSCRIPTION_CHANGED_REAUDIT_REQUIRED'):
        chain.run(supplement, tmp_path/'output')
    assert not (tmp_path/'output').exists()
