"""R2. Identical answer schedule across hybrid, paired repeated and a shared null repair scaffold."""
from pathlib import Path
import sys
from .panel import load,save,make,assignment,CATALOG,grade
from .queue import plan,fit,write,read,sha
from .evaluate import job

def create(root,assets):
    extra=root/'extra'
    data=load(root/'v2/hybrid.jsonl')
    dup=[];null=[]
    for a,b in zip(data[::2],data[1::2]):
        assert a['answer']==b['answer'] and a['form']=='paired' and b['form']=='design'
        n=a['object'];pin=CATALOG[n][0].split()[0]
        # Syntactically valid, constant-zero faulty control, independent of all decisions.
        x=make(n,a['index'],assignment(n,pin+' & ~'+pin),'null',a['group'],a['side'])
        assert x['answer']==a['answer'] and grade(x,x['initial'],assets/'icarus')['reward']==0
        dup.extend([a,a]);null.extend([a,x])
    held=load(root/'v2/locked.jsonl')+load(root/'v2/dev.jsonl')
    files={}
    for arm,rows in [('dup',dup),('null',null)]:
        assert not {r['prompt']for r in rows}&{r['prompt']for r in held}
        f=extra/(arm+'.jsonl')
        save(f,rows)
        files[str(f)]=sha(f)
    jobs=[]
    for i in [21,22,23]:
        for arm in ['dup','null']:
            name=arm+str(i)
            jobs.extend([fit(root,name,'../extra/'+arm,i),job(name)])
    plan(root,'r2',jobs)
    doc=read(root/'plans/r2.json')
    doc['pins'].update(files)
    write(root/'plans/r2-pinned.json',doc)
    roster=read(root/'roster.json')
    roster['repairs'].update({a+str(i):'15'for a in ('dup','null','hybrid')for i in (21,22,23)})
    write(root/'extended.json',roster)
if __name__=='__main__':create(*map(Path,sys.argv[1:]))
