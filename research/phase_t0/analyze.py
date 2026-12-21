"""Paired episode and contract-cluster uncertainty; full denominators, including nulls."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import numpy as np
from scipy.stats import binomtest
from .audit import load,dump,file_digest

def wilson(k,n):
    if not n:return None
    z=1.95996398454;p=k/n;d=1+z*z/n
    center=(p+z*z/(2*n))/d
    spread=z*np.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return [float(center-spread),float(center+spread)]

def compare(base,after):
    assert {r['trial']for r in base}=={r['trial']for r in after}
    a={r['trial']:r for r in after};groups=defaultdict(list)
    for r in base:groups[r['stratum']].append(r)
    groups['primary']=[r for r in base if r['stratum']!='memory']
    report={}
    for key,rs in groups.items():
        pairs=[(r,a[r['trial']])for r in rs]
        old=[int(x['terminal']['reward']==1)for x,y in pairs]
        new=[int(y['terminal']['reward']==1)for x,y in pairs]
        better=sum(not x and y for x,y in zip(old,new));worse=sum(x and not y for x,y in zip(old,new))
        clusters=defaultdict(list)
        for (r,s),x,y in zip(pairs,old,new):clusters[r['task']].append(y-x)
        blocks=list(clusters.values());rng=np.random.default_rng(731)
        draws=[]
        for _ in range(10000):
            chosen=[blocks[i]for i in rng.integers(len(blocks),size=len(blocks))]
            draws.append(sum(map(sum,chosen))/sum(map(len,chosen)))
        report[key]=dict(n=len(rs),contracts=len(clusters),base=sum(old),trained=sum(new),
            difference=(sum(new)-sum(old))/len(rs),improved=better,regressed=worse,
            base_wilson_descriptive=wilson(sum(old),len(rs)),
            trained_wilson_descriptive=wilson(sum(new),len(rs)),
            contract_cluster_bootstrap_delta_95=list(map(float,np.quantile(draws,[.025,.975]))),
            episode_mcnemar_descriptive_p=binomtest(better,better+worse,.5).pvalue if better+worse else None)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('baseline',type=Path)
    p.add_argument('trained',type=Path,nargs='+')
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    base=list(load(a.baseline/'results.jsonl'))
    summary=json.loads((a.baseline/'summary.json').read_text())
    results={}
    for folder in a.trained:
        current=json.loads((folder/'summary.json').read_text())
        assert current['evaluation_sha256']==summary['evaluation_sha256'] and current['conditions']==summary['conditions']
        assert file_digest(folder/'results.jsonl')==current['results_sha256']
        results[folder.parent.name]=compare(base,list(load(folder/'results.jsonl')))
    report=dict(baseline=str(a.baseline),evaluation_sha256=summary['evaluation_sha256'],comparisons=results,
      uncertainty='Wilson and McNemar are descriptive episode calculations. Contract bootstrap retains repeated starts; shared family/generator correlations remain. Only two engineering sources, no population-level source-generalization significance claim.')
    dump(a.out,report)
    print(json.dumps(report))

if __name__=='__main__':main()
