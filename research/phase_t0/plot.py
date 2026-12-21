"""Rebuild standalone loss/engineering figures from public tables or private runs."""
import argparse
import csv
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
matplotlib.rcParams['svg.fonttype']='none'
matplotlib.rcParams['svg.hashsalt']='protocolbridge-t0-v1'
import matplotlib.pyplot as plt
import numpy as np
from .audit import load

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('storage',type=Path)
    p.add_argument('out',type=Path)
    a=p.parse_args();runs=a.storage/'runs'
    public = (a.storage/'steps.csv').is_file()
    if public:
        with (a.storage/'steps.csv').open() as f:
            steps = list(csv.DictReader(f))
        doc = json.loads((a.storage/'summary.json').read_text())
        evaluations = {e['name']:e for e in doc['evaluations']}
    a.out.mkdir(parents=True,exist_ok=True)
    fig,axes=plt.subplots(1,2,figsize=(11,4.1),layout='constrained')
    for name,label,paths in [
      ('r1','Historical targets',[runs/'formal15-raw/model/steps.jsonl']),
      ('r2','Consistent targets',[runs/'formal15-consistent/model/steps.jsonl'])]:
        if public:
            rows = [dict(loss=float(x['loss'])) for x in steps if x['run']==paths[0].parents[1].name]
            assert len(rows)==152
        else:
            if not all(f.exists()for f in paths):continue
            rows=[r for path in paths for r in load(path)]
        y=np.array([r['loss']for r in rows]);x=np.arange(1,len(y)+1)
        color={'r1':'tab:orange','r2':'tab:green'}[name]
        axes[0].plot(x,y,alpha=.18,lw=.7,color=color)
        if len(y)>=8:axes[0].plot(x[7:],np.convolve(y,np.ones(8)/8,'valid'),label=label,lw=1.7,color=color)
    axes[0].set(xlabel='Optimizer update (2 examples/update)',ylabel='Answer-only training loss',
                title='Input-group split; raw + 8-update mean')
    axes[0].legend(frameon=False)
    entries=[('formal15-base','Base'),('formal15-raw-eval','Historical SFT'),
             ('formal15-consistent-eval','Consistent SFT'),('formal15-seed22-eval','Historical seed22'),
             ('formal15-online-eval','Online REINFORCE')]
    entries=[(d,label)for d,label in entries if public or (runs/d/'evaluation/summary.json').exists()]
    keys=['same_source_unseen','unseen_combination','independent_source']
    x=np.arange(3);width=.8/max(1,len(entries))
    for i,(directory,label)in enumerate(entries):
        summary=evaluations[directory] if public else json.loads((runs/directory/'evaluation/summary.json').read_text())
        axes[1].bar(x-.4+width*(i+.5),[summary['groups'][k]['correct']for k in keys],width,label=label)
    axes[1].set(xticks=x,xticklabels=['Same source\nnew starts','New rule\ncombinations','Independent\nsource'],
                ylabel='Strict functional passes / 8',ylim=(0,8.8),title='Frozen greedy pass@1; memory excluded')
    axes[1].legend(frameon=False,fontsize=8)
    for ax in axes:
        ax.spines[['top','right']].set_visible(False);ax.set_axisbelow(True);ax.grid(axis='y',alpha=.18)
    svg=a.out/'training-and-engineering.svg'
    fig.savefig(svg,metadata={'Date':None})
    text=svg.read_text().replace('<svg ','<svg role="img" aria-labelledby="t0-title t0-desc" ',1)
    offset=text.index('>',text.index('<svg '))+1
    text=text[:offset]+'''\n<title id="t0-title">Input-disjoint local training and engineering results</title>
<desc id="t0-desc">Actual answer-only training losses and frozen functional passes, with same-source, new-combination and independent-source results separated.</desc>'''+text[offset:]
    svg.write_text('\n'.join(line.rstrip()for line in text.splitlines())+'\n')
    fig.savefig(a.out/'training-and-engineering.png',dpi=180)
    plt.close(fig)

if __name__=='__main__':main()
