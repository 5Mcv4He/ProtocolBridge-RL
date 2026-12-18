"""Independent acceptance and retirement ledger for constrained X2P repairs."""
from argparse import ArgumentParser
from pathlib import Path
import json
from .challenge import simulate
from .audit import fingerprint, require
from .report import STUDY, ck, load

SITE='(bpop || (state==ACCESS && pready && pwrite))'
EXTRA='10c96d42ba25224e9d2f0ab86c8467ee2dcae400f6a95d1a2117237cf4c13da3'


def cases():
    rows=load()[0]
    for key,w,r in [('single',1,1),('three',3,3),('readheavy',1,3)]:
        task=f'x2p_queue_{key}_v1_repair'
        root=Path('tasks')/task
        spec=(root/'spec.md').read_text()
        start=(root/'workspace/bridge.sv').read_text()
        require(start.count(SITE)==1 and f'Store up to {w} accepted AW' in spec and
                f'Store up to {r} accepted AR' in spec,'Contract drift')
        bench=Path(__file__).with_suffix('.sv').read_text().replace('WRITE_DEPTH',str(w))
        mat=(bench.replace('READ_DEPTH',str(r)),'',4040)
        controls={label:start.replace(SITE,expr) for label,expr in
                  [('retire','bpop'),('access',SITE),('valid','s_bvalid')]}
        for label,src in controls.items():
            yield task,label,mat,src,None
        for z in rows:
            if z['task']!=task or not z['submitted']:
                continue
            raw=ck.read(STUDY/'training'/(z['trial']+'.json'))
            src=raw['submission']
            require(raw['initial']=={'spec.md':spec,'bridge.sv':start} and
                    fingerprint(src)==z['source'] and (z['source']==EXTRA or
                    any(src in (s,s.removesuffix('\n')) for s in controls.values())),
                    'Unreviewed source')
            yield task,z['trial'],mat,src,z['category']


def run(prefix):
    for task,name,mat,src,category in cases():
        obs=simulate(prefix,mat,src)
        yield dict(task=task,case=name,source=fingerprint(src),original=category,
                   bench=fingerprint(mat[0]),**obs)
        if category=='pass' or name=='retire':
            require(obs['status']=='pass','Legal control discrepancy')
        elif category is None:
            require(obs.get('check')=='aw_credits','Unwitnessed early retirement')


if __name__=='__main__':
    p=ArgumentParser(description=__doc__)
    p.add_argument('--prefix',type=Path)
    for item in run(p.parse_args().prefix):
        print(json.dumps(item,sort_keys=True),flush=True)
