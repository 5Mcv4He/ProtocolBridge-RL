"""Recompute three-target translation at the pins from inclusive address tables."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from verifier.task002.campaign import source_policy
from task_families.router_aperture import conflict, windows, revise, OLD
from .report import STUDY, ck, load
from .audit import fingerprint,require
from .challenge import simulate


def bounds(text):
    if OLD in text:
        return windows(text)
    rows = re.findall(r'target (\d): 0x([a-f0-9]{8})\.\.0x([a-f0-9]{8})',text)
    require([i for i,a,b in rows]==['0','1','2'],'Missing map')
    return [(int(a,16),int(b,16)) for i,a,b in rows]


def material(table, mode='original'):
    points = {0,0xfffffffc}
    for a,b in table:
        points.update((a-4,a,a+4,b-7,b-3,b+1,a^0x80000000,a+4096))
        points.update(range((a//4096+1)*4096,b+1,4096))
    vectors = []
    for addr in sorted(n for n in points if 0<=n<2**32):
        lane = offset = 0
        for i,(start,end) in enumerate(table):
            if start<=addr<=end:
                require(not lane,'Ambiguous route')
                lane,offset = 1<<i,addr-start
        for wr,mask in [(0,0),(1,0),(1,5),(1,10),(1,15),(0,0),(1,8)]:
            vectors.append(f'{addr:08x}{offset:08x}{lane*2+wr:x}{mask:x}\n')
    n = len(vectors)
    tb = Path(__file__).with_suffix('.sv').read_text().replace('TRANSFERS',str(n))
    if mode in ('stable','toggle','bubble'):
        # Differential challenge. Change just the IDLE address, preserving alignment.
        old = 's_awvalid ? addr : ~addr'
        new = "s_awvalid ? addr : (addr^32'h80000000)" if mode=='toggle' else 'addr'
        require(tb.count(old)==1,'Changed driver')
        tb = tb.replace(old,new).replace('s_arvalid ? addr : ~addr','addr')
        tb = tb.replace('s_wvalid ? datum : ~datum','datum').replace('s_wvalid ? be : ~be','be')
        if mode=='bubble':
            mark = '  {addr,offset,lane,wr,be}=vec[i];'
            require(tb.count(mark)==1,'Missing idle slot')
            tb = tb.replace(mark,'''
  s_awvalid=0;s_wvalid=0;s_arvalid=0;s_bready=0;s_rready=0;
  #4;
  if({psel,penable,s_bvalid,s_rvalid}!==0) mismatch("idle",0,{psel,penable,s_bvalid,s_rvalid});
  clk=1;#4;clk=0;
'''+mark)
    else:
        require(mode=='original','Unknown schedule')
    return tb,''.join(vectors),n


def check(src):
    with TemporaryDirectory() as tmp:
        p=Path(tmp)/'bridge.sv'
        p.write_text(src)
        require(not source_policy(p),'Outside source policy')


def targets():
    for r in load()[0]:
        if r['family'] not in {'x2p_three_target_router_v5','axil_to_apb4_router_002',
                              'x2p_three_target_router_v1','x2p_routed_retirement_v1',
                              'routed_retirement_windows_v2'}:
            continue
        branch = 'training' if r['reviewed'] else 'interruptions'
        doc = ck.read(STUDY/branch/(r['trial']+'.json'))
        text = doc['initial']['spec.md']
        require(fingerprint(text)==r['spec'],'Spec drift')
        yield r,text,doc.get('submission')


def cases(home):
    seen = set()
    for r,text,src in targets():
        table = bounds(text)
        task = r['task']
        if task not in seen and conflict(text) and home:
            seen.add(task)
            root = home/task
            m = ck.read(root/'family-manifest.json')
            revised = revise(text,m['parameters'])
            require(m['spec_parent_sha256']==r['spec'] and
                    revised==(root/'tasks'/task/'spec.md').read_text() and
                    windows(revised)==table,'Different repaired contract')
            for name in ('reference','reference_fallthrough','bad_base_mask','bad_local_bit12',
                         'bad_wrong_read_mux','bad_miss_okay','bad_wrong_write_response'):
                path = root/'fixtures/task002'/(name+'.sv')
                require(ck.sha(path)==m['files'][str(path.relative_to(root))],'Control drift')
                yield task,name,path.read_text(),table
        if src is not None:
            require(r['submitted'] and fingerprint(src)==r['source'],'Submission drift')
            yield task,r['trial'],src,table


def execute(prefix,home,mode):
    for task,key,src,table in cases(home):
        check(src)
        mat = material(table,mode)
        yield dict(case=key,task=task,source=fingerprint(src),bench=fingerprint(mat[0]),
                   vectors=fingerprint(mat[1]),**simulate(prefix,mat,src))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prefix',type=Path)
    p.add_argument('--packages',type=Path)
    p.add_argument('--mode',choices=['stable','toggle','original','bubble'],default='original')
    args=p.parse_args()
    for row in execute(args.prefix,args.packages,args.mode):
        print(json.dumps(row,sort_keys=True),flush=True)


def reconcile():
    """Join by artifact, not by receipt order. The two schedules share aligned transactions."""
    traces={}
    models={}
    tables={}
    conflicts=set()
    for r,text,src in targets():
        tables[r['task']]=bounds(text)
        if conflict(text):
            conflicts.add(r['task'])
        if src is not None:
            models[r['trial']]=r
    controls = {'reference':'pass','reference_fallthrough':'pass','bad_base_mask':'offset',
                'bad_local_bit12':'offset','bad_wrong_read_mux':'read','bad_miss_okay':'response',
                'bad_wrong_write_response':'owner'}
    expected = {(r['task'],k) for k,r in models.items()}
    expected |= {(task,k) for task in conflicts for k in controls}
    fingerprints={}
    for mode in ['original','stable','toggle','bubble']:
        path=STUDY.parents[1]/'phase-ii'/('router-'+('probe' if mode=='original' else mode)+'.jsonl')
        seen=set()
        for r in map(json.loads,path.read_text().splitlines()):
            task,k=r['task'],r['case']
            key=task,k
            tb,vec,n=material(tables[task],mode)
            require(key not in seen and key in expected and
                    (r['bench'],r['vectors'])==(fingerprint(tb),fingerprint(vec)) and
                    r['source']==fingerprints.setdefault(key,r['source']),'Different challenge')
            seen.add(key)
            if k in models:
                require(r['source']==models[k]['source'],'Wrong model submission')
            else:
                require(r.get('check',r['status'])==controls[k],'Control not discriminated')
            if r['status']=='pass':
                require(r['observations']==n,'Truncated')
            elif r['status']=='counterexample':
                require(0<=r['index']<n and r['actual']!=r['expected'],'Missing witness')
            else:
                require(r['status']=='compile_error','Unresolved execution')
            traces.setdefault(k if k in models else key,{})[mode]=r
        if mode!='bubble':
            require(seen==expected,'Missing receipt')
        else:
            require(len(seen)==2 and len({task for task,k in seen})==1 and
                    {k for task,k in seen}=={'reference','qwen-8d6607f081df26da337d-01'},
                    'Missing bubble control')
    suspect=[]
    counts=Counter()
    for k,r in models.items():
        run=traces[k]
        status=run['toggle']['status']
        counts[r['category'],status]+=1
        if status=='counterexample' and r['reward']==1:
            suspect.append(dict(trial=k,task=r['task'],source=r['source'],
                                by_mode={m:x.get('check',x['status']) for m,x in run.items()}))
    return dict(models=len(models),suspect=suspect,conflicts=sorted(conflicts),
                counts=[dict(original=a,check=b,count=n) for (a,b),n in counts.items()])
