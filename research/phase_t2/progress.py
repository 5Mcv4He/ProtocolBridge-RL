"""Bounded, dependency-free progress checks. Never read reserved cases before the batch completes."""
from pathlib import Path
from collections import Counter
import sys,json,time

def read(f):return json.loads(f.read_text())

def status(p,tags):
    jobs={j['name']:j for tag in tags for j in read(p/'plans'/(tag+'.json'))['jobs']}
    summaries={}
    counts=Counter()
    for k,j in jobs.items():
        d=p/'runs'/k
        if not (d/'done.json').exists():continue
        y=read(d/'model/result.json')
        counts[j['module']]+=1
        if j['module']=='fit':
            summaries[k]=(y['nonzero'],y['tokens'],round(y['seconds']))
        if j['module']=='evaluate':
            m=y['metrics']
            summaries[k]=[m[f][0]for f in ('local','paired','foreign','design','all-paired','all-matched','all-multi','all-equiv','all-wordstable','all-blind')]
        if j['module']=='learn':
            summaries[k]=[y['steps'],y.get('samples',0),y.get('preference_wins')]
        if j['module']=='agent':
            summaries[k]=y['scores'] if 'scores'in y else [y['steps'],y['episodes'],y['passed'],y['informative']]
    last=read_line(p/'journal')
    print(len(summaries),'/',len(jobs),dict(counts),last['status'],last['job'])
    if not any(j.get('panel')=='locked' for j in jobs.values()) or len(summaries)==len(jobs):
        for k,v in list(summaries.items())[-8:]:print(k,v)

def read_line(f):return json.loads(f.read_text().splitlines()[-1])

if __name__=='__main__':status(Path(sys.argv[1]),sys.argv[2:])
