"""Summarize failed deliveries and policy concentration without publishing actions."""
import csv, json, hashlib
from collections import Counter
from pathlib import Path
import sys

def export(root,dest):
    def emit(name,rows):
        with (dest/name).open('x') as out:
            writer=csv.DictWriter(out,fieldnames=list(rows[0]),lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
    stops=[]
    decisions=[]
    for receipt in sorted((root/'runs').glob('*/done.json')):
        job=json.loads(receipt.read_text())['job']
        name=job['name']
        folder=receipt.parent/'model'
        res=json.loads((folder/'result.json').read_text())
        if job['module']=='agent' and job['panel']=='train' and res['episodes']:
            raw=(folder/'steps.jsonl').read_bytes()
            assert hashlib.sha256(raw).hexdigest()==res['log']
            steps=[json.loads(row)for row in raw.splitlines()]
            counts=Counter(action for step in steps for action in step['second'])
            assert sum(counts.values())==res['episodes']
            decisions.append(dict(run=name,n=res['episodes'],a=counts[0],b=counts[1],
                max_loss_gap=max((x.get('objective_error',0)for x in steps))))
        if job['module']!='evaluate':continue
        raw=(folder/'cases.jsonl').read_bytes()
        assert hashlib.sha256(raw).hexdigest()==res['cases']
        counts=Counter()
        for line in raw.splitlines():
            row=json.loads(line)
            if row['reward'] is not None:continue
            assert row['stop'] in ('length','stop')
            counts[row['form'],row['stop'],bool(row.get('timeout')),bool(row.get('syntax'))]+=1
        for (form,stop,timeout,syntax),n in sorted(counts.items()):
            stops.append(dict(run=name,form=form,stop=stop,timeout=timeout,syntax=syntax,n=n))
    emit('failures.csv',stops)
    emit('decisions.csv',decisions)

if __name__=='__main__':export(*map(Path,sys.argv[1:]))
