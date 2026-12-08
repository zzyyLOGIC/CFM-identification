"""Read-only audit of two author-distributed replication packages.

Writes derived files only to an explicit output directory. No scientific approval,
model calls, estimator invocation, or conversion of sample means to population facts.
Run with --help; package URLs and interpretation are in REAL_NETWORK_PILOT_ZH.md.
"""
import argparse
import csv
import hashlib
import io
import json
import re
import time
import zipfile
from pathlib import Path
import numpy as np
import pandas as pd
from cfm_id_llm.network_files import load_network


def _table(z,name):
    return pd.read_stata(io.BytesIO(z.read(name)),convert_categoricals=False)


def _csv(z,name):
    return np.loadtxt(io.BytesIO(z.read(name)),delimiter=',',ndmin=2)


def microfinance(path,output):
    start=time.monotonic();z=zipfile.ZipFile(path)
    base='datav4.0/Data/'
    hh=_table(z,base+'2. Demographics and Outcomes/household_characteristics.dta')
    study=_table(z,'datav4.0/Stata Replication/data/cross_sectional.dta')
    assert not hh.hhid.duplicated().any()
    records=[]
    for name in z.namelist():
        match=re.fullmatch(re.escape(base)+r'1\. Network Data/Adjacency Matrices/adj_allVillageRelationships_HH_vilno_(\d+)\.csv',name)
        if not match:continue
        village=int(match[1]);a=_csv(z,name)
        key_name=base+f'1. Network Data/Adjacency Matrix Keys/key_HH_vilno_{village}.csv'
        keys=_csv(z,key_name).ravel()
        h=hh.loc[hh.village==village].sort_values('adjmatrix_key')
        assert a.shape==(len(keys),len(keys)) and len(h)==len(keys)
        assert np.array_equal(h.adjmatrix_key.to_numpy(),np.arange(1,len(keys)+1))
        assert np.array_equal(h.HHnum_in_village.to_numpy(),keys)
        assert np.array_equal(a,a.T) and np.isin(a,[0,1]).all() and not np.diag(a).any()
        # Use the published keys, not arithmetic guesses about household IDs.
        ids=h.hhid.astype(int).astype(str).tolist()
        folder=output/f'village_{village}';folder.mkdir(parents=True,exist_ok=True)
        with (folder/'nodes.csv').open('w',newline='',encoding='utf-8') as f:
            w=csv.writer(f);w.writerow(['node_id']);w.writerows([k] for k in ids)
        pairs=np.argwhere(np.triu(a,1)>0)
        with (folder/'edges.csv').open('w',newline='',encoding='utf-8') as f:
            w=csv.writer(f);w.writerow(['source','target']);w.writerows((ids[i],ids[j]) for i,j in pairs)
        # Completeness of causal interference is not inferred from a symmetric CSV.
        imported=load_network(folder/'nodes.csv',folder/'edges.csv',dict(kind='UNDIRECTED',
            completeness='UNKNOWN',description='Published baseline union of household relationship nominations; causal completeness not approved.'))
        assert list(imported.nodes)==ids and len(imported.edges)==len(pairs)
        mf_name=f'datav4.0/Matlab Replication/India Networks/MF{village}.csv'
        mf=_csv(z,mf_name).ravel() if mf_name in z.namelist() else None
        row=dict(village=village,nodes=len(ids),edges=len(pairs),isolates=int((a.sum(axis=1)==0).sum()),
            published_analysis_village=bool(village in study.village.values),
            outcome_vector_present=mf is not None,outcome_length_matches=mf is not None and len(mf)==len(ids),
            existing_import_passed=True,source_matrix_sha256=hashlib.sha256(z.read(name)).hexdigest(),
            source_keys_sha256=hashlib.sha256(z.read(key_name)).hexdigest())
        if row['published_analysis_village'] and mf is not None and len(mf)==len(ids):
            row['sample_adoption_mean']=float(mf.mean())
            row['published_analysis_mean']=float(study.loc[study.village==village,'mf'].iloc[0])
            row['sample_mean_agrees_with_published_table_input']=abs(row['sample_adoption_mean']-row['published_analysis_mean'])<1e-5
            row['nonleader_sample_adoption_mean']=float(mf[h.leader.to_numpy()==0].mean())
            row['nonleader_mean_agrees_with_published_table_input']=abs(row['nonleader_sample_adoption_mean']-row['published_analysis_mean'])<1e-5
        records.append(row)
    assert len(records)==75
    records.sort(key=lambda r:r['village'])
    return dict(archive_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        households=len(hh),villages=len(records),analysis_villages=len(study),
        nodes_min=min(r['nodes'] for r in records),nodes_max=max(r['nodes'] for r in records),
        total_edges=sum(r['edges'] for r in records),total_isolates=sum(r['isolates'] for r in records),
        all_imports_passed=all(r['existing_import_passed'] for r in records),
        outcome_vectors=sum(r['outcome_vector_present'] for r in records),
        seconds=round(time.monotonic()-start,3),records=records,
        causal_conclusion=None,estimation_handoff='NOT_ATTEMPTED_NO_APPROVED_CAUSAL_SPECIFICATION')


def gossip(path,output):
    outer=zipfile.ZipFile(path);z=zipfile.ZipFile(io.BytesIO(outer.read('Supplementary/Final_Data.zip')))
    d=_table(z,'Final_Data/data/karnataka_cell_rct.dta')
    # Many released village IDs are intentionally absent. Preserve this fact;
    # source row numbers track provenance but are NOT invented village IDs.
    missing_ids=int(d.villageid.isna().sum())
    d.insert(0,'source_row',np.arange(1,len(d)+1))
    # Exactly the original Table 1 Panel A sample and regression, not a PFN proxy.
    used=d.loc[d.flierVillage==0].copy()
    names=['gossip','elder','num_seeds','gossip_miss','gossip_ct','both_miss','elder_miss','elder_ct']
    assert not used[['CallsReceived',*names]].isna().any().any()
    x=np.column_stack([np.ones(len(used)),used[names].to_numpy()]);y=used.CallsReceived.to_numpy()
    coef,_,rank,_=np.linalg.lstsq(x,y,rcond=None)
    assert rank==x.shape[1]
    resid=y-x@coef;bread=np.linalg.inv(x.T@x)
    cov=bread@(x.T@(resid[:,None]**2*x))@bread*len(y)/(len(y)-x.shape[1])
    se=np.sqrt(np.diag(cov))
    # Compare against the author's output stored in the same source archive.
    table=z.read('Final_Data/tables/Table_RCT_A_2_1_v2.tex').decode()
    expected={label:float(re.search(re.escape(label)+r' & ([\d.\-]+)',table)[1]) for label in ('Gossip Treatment','Elder Treatment')}
    assert abs(coef[1]-expected['Gossip Treatment'])<0.0005
    assert abs(coef[2]-expected['Elder Treatment'])<0.0005
    used.to_csv(output/'gossip_analysis_sample.csv',index=False)
    return dict(archive_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        released_records=len(d),original_analysis_records=len(used),columns=d.columns.tolist(),
        missing_village_ids=missing_ids,network_record_join_ready=missing_ids==0,
        policy_counts={k:int(used[k].sum()) for k in ('gossip','elder','random')},
        original_sample_rule='flierVillage == 0',outcome='CallsReceived',
        raw_outcome_min=float(y.min()),raw_outcome_max=float(y.max()),
        gossip_minus_random=float(coef[1]),gossip_hc1_se=float(se[1]),
        elder_minus_random=float(coef[2]),elder_hc1_se=float(se[2]),
        author_table_coefficients=expected,author_table_coefficients_reproduced=True,
        role='Reference OLS replication only, not current PFN execution or identification certificate',
        causal_conclusion=None,estimation_handoff='NOT_ATTEMPTED_VILLAGE_POLICY_TARGET_NOT_CURRENT_FOUR_ARMS')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--microfinance',type=Path,required=True)
    parser.add_argument('--gossip',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=False)
    report=dict(microfinance=microfinance(args.microfinance,args.output),gossip=gossip(args.gossip,args.output),
                project_llm_calls=0,scientific_approval=False)
    (args.output/'audit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({k:{a:b for a,b in v.items() if a not in ('records','columns')} for k,v in report.items() if isinstance(v,dict)},indent=2))
