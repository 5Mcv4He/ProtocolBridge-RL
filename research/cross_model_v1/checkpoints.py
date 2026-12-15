"""Turn a real overlong sequence into a plan for preserving detection at every reduction."""
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

from environment.activity_feedback_v1 import ShortJob
from research import reduction_paths_v4 as paths
from scripts.diagnostic_replay_v1 import replay as verify_bank
from task_families.diagnostics_v1 import bank
from task_families.fifo_subset_v1 import task
from . import exchange
from .episode import read,save,sha
from .repair import PARENT
from .transport import require

HOME = Path('experiments/cross-model-v1')
ORIGIN = HOME/'training/order.json'
OUTPUT = 'plan.json'
STARTS = ('public_11','submitted')


def origin(name):
    require(name in STARTS,'Unknown source')
    row=read(ORIGIN)
    exchange.replay(row)
    require(row['trial']=='cm1-order' and row['audit']['reward']==0,'Wrong parent')
    if name=='public_11':
        edit,test=row['trace'][9:11]
        require(edit['executed'] and edit['action']['tool']=='edit' and test['executed']
                and test['action']=={'tool':'test'} and test['observation_delivered']
                and test['observation']['status']=='FAIL','Unwitnessed edit')
        raw=edit['action']['content'].encode()
        receipt=row['public']['public-11']
    else:
        raw=row['submission'].encode()
        receipt=row['terminal']
    require(receipt['source_sha256']==sha256(raw).hexdigest() and receipt['reward']==0
            and receipt['verification_complete'] and receipt['category']=='insufficient_detection'
            and receipt['evaluation_role']==('terminal' if name=='submitted' else 'public'),
            'Wrong failure')
    return raw


def route(rows,valid):
    """Find a smallest per-step deletion bound, with a complete witness."""
    full=(1<<len(rows))-1
    require(full in valid,'Source does not detect all declared faults')
    optimum=min(m.bit_count() for m in valid)
    for cap in (1,2):
        paths_to={full:[]}
        for mask in sorted(valid,reverse=True):
            if mask not in paths_to:
                continue
            if mask.bit_count()==optimum:
                return optimum,cap,paths_to[mask]
            for n in range(1,cap+1):
                for block in combinations(paths.positions(mask),n):
                    child=mask-sum(1<<(i-1) for i in block)
                    if child in valid:
                        paths_to.setdefault(child,paths_to[mask]+[list(block)])
    raise ValueError('No feasible small-step plan')


def proof(name):
    raw=origin(name)
    z,_,_,_,capture=task.parent('detect')
    rows=task.parse(z['contract'],raw)
    require(task.deletion_only(capture,rows),'Capture mismatch')
    valid=paths.masks(z['contract'],rows,['detect'])['detect']
    limit,width,answer=route(rows,valid)
    g=paths.graph(rows,valid)
    require(limit==len(task.target('detect')) and (width==1)==g['optimal_path_from_original']
            and len(rows)>limit,'Different minimum or infeasible path')
    return dict(start=name,source=sha256(raw).hexdigest(),episode=sha(ORIGIN),minimum=limit,width=width,
                masks=(1<<len(rows))-1,sufficient=len(valid),optimal_plans_exist=True,
                single_deletion_path=g['optimal_path_from_original'],outcomes=g['outcomes'],
                witness_sha256=sha256(data(answer)).hexdigest()),answer


def data(value):
    return (json.dumps(value,separators=(',',':'))+'\n').encode()


def decode(raw,rows,width):
    """Return all checkpoints. Indices always name the immutable input."""
    require(len(raw)<=1024,'File too large')
    try:
        blocks=json.loads(raw.decode('utf-8'))
    except (ValueError,RecursionError) as e:
        raise ValueError('Invalid JSON') from e
    require(type(blocks) is list and 1<=len(blocks)<len(rows),'Invalid plan')
    active=set(range(1,len(rows)+1))
    result=[]
    for block in blocks:
        require(type(block) is list and 1<=len(block)<=width and
                all(type(i) is int and i in active for i in block) and len(set(block))==len(block),
                'Invalid or repeated original position')
        active.difference_update(block)
        require(active,'Empty checkpoint')
        result.append([rows[i-1] for i in sorted(active)])
    return result


def material(name,folder):
    meta,_=proof(name)
    raw=origin(name)
    key='fifo_checkpoint_'+name+'_v1'
    spec=(PARENT/'spec.md').read_text()
    semantics=spec[spec.index('## Drive'):spec.index('The public test reports')]
    spec=f"""# Reduce a FIFO regression test without losing detection

A regression test still exposes all four listed defects, but it is longer
than necessary. Deliver an ordered deletion plan in `plan.json`. Keep each
intermediate test useful. All four faulty traces must each differ from
the legal trace at every checkpoint. Faults may look alike.

{semantics.strip()}

## Editable plan

Use a nonempty JSON array of nonempty arrays of positive integer row
numbers, at most 1024 UTF-8 bytes. Each block removes at most {meta['width']}
rows together. Use original one-based row numbers throughout. Never remove
a row twice or delete the entire test. For example, [[2],[1]] first removes
the original second row and then the original first row. This illustrates
syntax only. The surviving rows stay in their original order.

After each block, run the surviving sequence from a fresh empty state.
The final test must have exactly {meta['minimum']} rows, the minimum for
this capture. An intermediate loss of detection fails even if the final
test is sufficient. Public tests give a category. Submit explicitly.
A separate extra device does not affect the score.

## Original rows

```json
{raw.decode().strip()}
```
"""
    files={'spec.md':spec.encode(),OUTPUT:b'[]\n'}
    folder.mkdir(parents=True,exist_ok=True)
    for k,v in files.items():
        f=folder/k
        if not f.exists():
            with f.open('xb') as out:
                out.write(v)
        require(f.read_bytes()==v,'Changed visible inputs')
    return (dict(task_id=key,deliverable=OUTPUT,condition=meta,base_task_id='fifo_checker_d3_v1'),
            {k:folder/k for k in files})


class Checkpoints:
    def __init__(self,name,config,selector):
        self.meta,_=proof(name)
        self.rows=json.loads(origin(name))
        z=task.parent('detect')[0]
        require(sha(config)==z['config_sha256'] and sha(selector)==z['reserved_commitment'],'Changed roles')
        self.bank=bank.Grader(z['contract'],'detect',config,read(selector)['bit'])
        self.bank.transport=ShortJob(config)
        self.bank.sources.update({str(f):sha(f) for f in (ORIGIN,Path('research/cross_model_v1/checkpoints.py'))})

    def grade(self,source,dest,role):
        dest.mkdir(parents=True,exist_ok=False)
        raw=source.read_bytes()
        (dest/'plan-input.json').write_bytes(raw)
        result=self.evaluate(dest,role,sha(source),True)
        require(sha(source)==result['source_sha256'],'Plan changed')
        save(dest/'result.json',result)
        return result

    def replay(self,dest,role,h):
        item=self.evaluate(dest,role,h,False)
        require(item==read(dest/'result.json'),'Checkpoint receipt mismatch')
        return item

    def evaluate(self,dest,role,h,live):
        f=dest/'plan-input.json'
        require(role in bank.ROLES and sha(f)==h,'Changed role or plan')
        verdict=dict(source_sha256=h,grader_sha256=sha(__file__),evaluation_role=role,
                     capture=self.meta['source'],verification_complete=False)
        try:
            seq=decode(f.read_bytes(),self.rows,self.meta['width'])
        except ValueError:
            require(not list(dest.glob('step-*')),'Invalid plan ran')
            return dict(verdict,category='invalid_submission',reward=None)
        records=[]
        for i,rows in enumerate(seq):
            folder=dest/f'step-{i+1:02d}'
            src=folder.with_suffix('.json')
            if live:
                with src.open('xb') as out:
                    out.write(data(rows))
                self.bank.grade(src,folder,role)
            require(src.read_bytes()==data(rows),'Reordered checkpoint')
            item=verify_bank(self.bank,folder,role,sha(src))
            require(item['verification_complete'] and item['checked']==len(rows)*(7 if role=='heldout' else 6)
                    and item['compile_exit']==item['simulation_exit']==0,'Invalid pin receipt')
            records.append(item)
        require(len(set(i['evidence_sha256'] for i in records))==len(records)
                and len(list(dest.glob('step-*')))==2*len(seq),'Repeated or foreign evidence')
        # The independent reserved device is evaluated separately at each checkpoint.
        passed=all(r['reward']==1 for r in records) and len(seq[-1])==self.meta['minimum']
        verdict.update(verification_complete=True,reward=int(passed),category='pass' if passed else 'insufficient_detection',
                       checks=[dict(rows=len(rows),detected=r['detected'],archive=r['evidence_sha256'],
                                    reward=r['reward']) for rows,r in zip(seq,records)])
        return dict(verdict,**{k:sum(v[k] for v in records) for k in ('compile_seconds','simulation_seconds','checked')})


def controls(name):
    meta,answer=proof(name)
    broken=[[6],[5,7]] if name=='public_11' else answer[::-1]
    legal=[[6,7],[5]] if name=='public_11' else answer
    seq=json.loads(origin(name))
    require(decode(data(answer),seq,meta['width'])[-1]==decode(data(broken),seq,meta['width'])[-1],
            'Final input should match')
    yield 'empty',[],None
    yield 'duplicate',[[1],[1]],None
    yield 'oversize',[list(range(1,meta['width']+2))],None
    yield 'unfinished',answer[:1],0
    yield 'intermediate_loss',broken,0
    yield 'complete',answer,1
    if legal!=answer:
        yield 'alternate',legal,1


def design():
    cases={}
    for name in STARTS:
        cases[name]=dict(condition=proof(name)[0],
                         challenges={key:dict(source=sha256(data(v)).hexdigest(),expect=want,
                                             builds=len(v) if want is not None else 0)
                                     for key,v,want in controls(name)})
    return dict(cases=cases,source=sha(__file__),bank=sha(bank.__file__),graph=sha(paths.__file__),
                parent_sweep=sha(task.sweep.PROOF),model_requests=0,
                scope='Separate regression plans. Each valid checkpoint runs two legal RTL checkers and four '
                      'functional controls. A failed intermediate checkpoint cannot be rescued by the final test.')


def challenge(name,config,selector,folder,before=None):
    g=Checkpoints(name,config,selector)
    results={}
    for key,blocks,want in controls(name):
        path=folder/name/key
        raw=data(blocks)
        if before and not path.exists():
            before(len(blocks) if want is not None else 0)
            path.parent.mkdir(parents=True,exist_ok=True)
            src=path.with_suffix('.json')
            with src.open('xb') as out:
                out.write(raw)
            g.grade(src,path,'terminal')
        value=g.replay(path,'terminal',sha256(raw).hexdigest())
        require(value['reward']==want and value['verification_complete']==(want is not None),'Bad control')
        if key=='intermediate_loss':
            require(value['checks'][-1]['reward']==1 and any(
                c['reward']==0 for c in value['checks'][:-1]),'Wrong failure cause')
        if key=='unfinished':
            require(value['checks'][0]['reward']==1,'Confounded length control')
        results[key]=value
    return results


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination',type=Path)
    dest=p.parse_args().destination
    for name in STARTS:
        material(name,dest/name)


def review_masks(config,archive):
    """Project only public capture positions onto an independently archived pin sweep."""
    sweep=task.sweep
    z,_,_,_,full=sweep.parent('detect')
    proof_file=read(sweep.PROOF)
    require(sweep.execute(config,archive)==proof_file,'Unverified mask archive')
    log=archive/'evidence/grade/simulation.log'
    passed=set()
    for line in log.read_text().splitlines():
        if line.startswith('PB_MASK '):
            _,number,word=line.split()
            mask=int(number)
            _,traces=sweep.unpack(mask,int(word,16))
            # The sweep replay above already checks legal traces and the independent ledger.
            if all(t!=traces[0] for t in traces[2:]):
                passed.add(mask)
    records={}
    for name in STARTS:
        info,_=proof(name)
        rows=task.parse(z['contract'],origin(name))
        indices=[]
        cursor=0
        for row in rows:
            j=full.index(row,cursor)
            indices.append(j)
            cursor=j+1
        matches={m for m in range(1,1<<len(rows))
                 if sum(1<<j for i,j in enumerate(indices) if m>>i&1) in passed}
        require(matches==paths.masks(z['contract'],rows,['detect'])['detect']
                and paths.graph(rows,matches)['outcomes']==info['outcomes'],'Pin/path mismatch')
        records[name]=dict(projected_masks=info['masks'],sufficient=len(matches),outcomes=info['outcomes'])
    return dict(archive=proof_file['archive'],projection=records)
