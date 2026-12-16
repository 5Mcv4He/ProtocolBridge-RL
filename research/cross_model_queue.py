"""Independent historical 003 replay. Decode the public port trace without design internals."""
import argparse
from collections import Counter,deque
from hashlib import sha256
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import subprocess

from research.cross_model_v1 import registry as reg
from research.cross_model_checkpoint import HOME,read,sha,dump,require,campaign

TASK='axil_to_apb4_queue_003'
BENCH=Path(__file__).with_suffix('.sv')
SPEC=Path('tasks')/TASK/'spec.md'
FIX=Path('fixtures/task003')


def archive(manifest):
    items=campaign.lines(HOME/'registry/history.jsonl')
    first,h=next(iter(reg.inventories(Path('.'),reg.INVENTORY,manifest)))
    out={}
    excluded={}
    for i,r in enumerate(items,1):
        if r['task']==TASK and r['manifest']!=h:
            excluded[str(i)]='other_exchange'
    for i,r in enumerate(reg.load_training(first,h),1):
        if r['task_id']!=TASK:
            continue
        old=items[i-1]
        require(old['line']==i and old['episode']==r['episode_id'] and old['manifest']==h and
                old['task']==TASK and old['reward']==r['outcome']['reward'] and old['spec']==sha(SPEC),
                'Archived contract mismatch')
        if not r.get('final_submission'):
            excluded[str(i)]='no_final_file'
            continue
        meta=r['final_submission']
        path=first.parent/meta['file']
        require(path.resolve().is_relative_to(first.parent.resolve()) and sha(path)==meta['sha256']
                and path.suffix=='.sv','Unbound archived source')
        out[str(i)]=path.read_bytes()
    return out,excluded


def run(raw,compiler,runtime,baseline=False,variants=(1,4,8,9)):
    # Restricted to the pinned 003 archive and trusted controls. No general candidate entry.
    bench=BENCH.with_name("cross_model_queue_baseline.sv") if baseline else BENCH
    code=re.sub(rb'//[^\n]*|/\*.*?\*/',b'',raw,flags=re.S)
    require(not re.search(rb'[$`#]|\b(initial|final|import|export|bind|force|program|interface)\b',code)
            and len(re.findall(rb'\bmodule\b',code))==1,'Review archived RTL first')
    with TemporaryDirectory() as tmp:
        (Path(tmp)/'dut.sv').write_bytes(raw)
        subprocess.run([*compiler,'-s','tb','-g2012','-o','sim','dut.sv',bench.resolve()],
                       cwd=tmp,capture_output=True,check=True,timeout=20)
        records=[]
        for k in ((1,4) if baseline else variants):
            text=subprocess.run([*runtime,'sim',f'+variant={k}'],cwd=tmp,
                                capture_output=True,text=True,check=True,timeout=15).stdout
            records.append(observe(text))
        return dict(source=sha256(raw).hexdigest(),runs=records)


def observe(text):
    lines=[x for x in text.splitlines() if x.startswith('Q ')]
    require(len(lines)==1104 and text.splitlines().count('COMPLETE')==1,'Incomplete trace')
    seen=Counter()
    def finish(error):
        return dict(first=error,edge=t,observed=seen,trace=sha256(('\n'.join(lines)+'\n').encode()).hexdigest())
    def v(x):
        return None if re.search('[xz]',x) else int(x,16)
    reset=False
    for t,line in enumerate(lines):
        tag,index,*signals=line.split()
        require(tag=='Q' and int(index)==t and len(signals)==28,'Bad pin count')
        (rst,av,ar,addr,wv,wr,data,mask,rv,rr,ra,bv,br,bs,dv,dr,rd,rs,sel,en,write,
         address,payload,lanes,prot,ready,rdata,err)=map(v,signals)
        # Response codes are printed as binary, not hex.
        bs,rs=(None if x is None else (x//16)*2+x%16 for x in (bs,rs))
        if not rst:
            if reset and (sel,en,bv,dv)!=(0,0,0,0):
                return finish('reset_outputs')
            if not reset and t:
                seen['cancel_'+state]+=1
                if pending[0] or pending[1]:
                    seen['cancel_write_credits']+=1
            pending=[deque() for _ in range(3)]
            ages=[0]*3
            state='idle'
            prefer_read=True
            response=None
            asserted=False
            reset=True
            continue
        reset=False
        if any(x not in (0,1) for x in (ar,wr,rr,sel,en,bv,dv)):
            return finish('unknown_control')
        if state!='response' and (bv or dv):
            return finish('premature_response')
        if state in ('idle','response') and (sel or en):
            return finish('unscheduled_apb')
        # Count available credit before retirement, so accepting on the next
        # cycle is legal when the queue was previously full.
        open_before=[len(q)<2 for q in pending]
        if state=='idle':
            read_eligible=bool(pending[2])
            write_eligible=bool(pending[0] and pending[1])
            if read_eligible or write_eligible:
                if read_eligible and write_eligible:
                    seen['tie_read' if prefer_read else 'tie_write']+=1
                is_write=write_eligible and (not read_eligible or not prefer_read)
                prefer_read=is_write
                address_goal=pending[0][0] if is_write else pending[2][0]
                word,strobe=pending[1][0] if is_write else (None,0)
                state='setup'
        elif state in ('setup','access'):
            if (sel,en)!=(1,int(state=='access')):
                return finish('phase')
            if write!=is_write:
                return finish('arbitration')
            if address!=address_goal:
                return finish('write_address' if is_write else 'read_address')
            if is_write and payload!=word:
                return finish('write_data')
            if lanes!=strobe or prot!=0:
                return finish('strobe_or_protection')
            if state=='setup':
                setup_payload=payload
                state='access'
            elif payload!=setup_payload:
                return finish('unstable_payload')
            elif not ready:
                seen['wait']+=1
            else:
                state='response'
                response=(t,2 if err else 0,rdata)
                asserted=False
                seen['apb_write' if is_write else 'apb_read']+=1
                if err:
                    seen['write_error' if is_write else 'read_error']+=1
        else:
            start,code,value=response
            if (dv if is_write else bv):
                return finish('response_owner')
            if not (bv if is_write else dv):
                if asserted or t-start>=16:
                    return finish('dropped_or_missing')
            else:
                asserted=True
                if (bs if is_write else rs)!=code or (not is_write and rd!=value):
                    return finish('response_payload')
                if (br if is_write else dr):
                    for ch in ((0,1) if is_write else (2,)):
                        pending[ch].popleft()
                    seen['retired']+=1
                    state='idle'
                else:
                    seen['response_stall']+=1
        # Retirement above permits same-edge credit reuse. Selection was based
        # on the prior queues, so new offers cannot bypass into Setup.
        for ch,(valid,accept,item) in enumerate(((av,ar,addr),(wv,wr,(data,mask)),(rv,rr,ra))):
            q=pending[ch]
            if valid and accept:
                if ch==2 and len(q)==1 and state=='response':
                    seen['late_ar']+=1
                if ch==2 and dv and dr:
                    seen['same_edge_ar']+=1
                if len(q)>=2:
                    return finish('overflow_'+str(ch))
                q.append(item)
                ages[ch]=0
                seen['accepted_'+str(ch)]+=1
            elif valid and open_before[ch]:
                ages[ch]+=1
                if ages[ch]>=16:
                    return finish('accept_deadline_'+str(ch))
            else:
                ages[ch]=0
    require(state=='idle' and not any(pending),'Incomplete drain')
    return finish(None)


PARENT='8b69498cc57ace906f524d874c6c3bff2f81d35a1383f72a7a1ad805deb21e2f'


def variants(raw):
    require(sha256(raw).hexdigest()==PARENT,'Unrecognized predecessor')
    old=raw.decode()
    shift='ar_head   <= ~ar_head;'
    pop="ar_count <= ar_count - 2'd1;"
    require(old.count(shift)==2 and old.count(pop)==1,'Unexpected priority logic')
    for head,count,label in ((1,0,'head'),(0,1,'occupancy'),(1,1,'both')):
        code=old.replace(shift,'') if head else old
        replacement=("ar_count <= (s_arvalid && s_arready) ? ar_count : ar_count - 2'd1;"
                     if count else pop)
        yield label,code.replace(pop,replacement+(' '+shift if head else '')).encode()


def probe(manifest,compiler,runtime):
    submissions,excluded=archive(manifest)
    controls={p.stem:p.read_bytes() for p in sorted(FIX.glob('*.sv'))}
    require(len(controls)==17 and len(submissions)==15 and len(excluded)==7,'Unexpected domain')
    results={}
    for name,raw in {**controls,**submissions}.items():
        original=run(raw,compiler,runtime,True)
        revised=run(raw,compiler,runtime)
        require(revised['source']==original['source'] and revised['runs'][:2]==original['runs'],
                'Changed original trace')
        results[name]=revised
    adjustments={k:run(src,compiler,runtime) for k,src in variants(submissions['77'])}
    return dict(schema='queue-read-lifecycle-v1',spec=sha(SPEC),history=sha(HOME/'registry/history.jsonl'),
                observer=sha(Path(__file__)),original=sha(BENCH.with_name('cross_model_queue_baseline.sv')),
                revised=sha(BENCH),variants=[1,4,8,9],records=results,excluded=excluded,
                investigator=adjustments,model_starts=0,new_rewards=0)


def verify(data):
    require(data['observer']==sha(__file__) and data['original']==sha(BENCH.with_name('cross_model_queue_baseline.sv'))
            and data['revised']==sha(BENCH) and data['spec']==sha(SPEC) and
            data['history']==sha(HOME/'registry/history.jsonl') and data['variants']==[1,4,8,9],
            'Unmatched probe configuration')
    group=data['records']
    controls={p.stem:sha(p) for p in FIX.glob('*.sv')}
    require(all(group[k]['source']==h for k,h in controls.items()) and group['77']['source']==PARENT,
            'Unmatched public controls')
    require(set(group)==set(controls)|{str(i) for i in range(63,82) if i not in (63,64,68,69)}
            and len({v['source'] for v in group.values()})==len(group),'Unmatched panel')
    for label,r in group.items():
        require(len(r['runs'])==4 and all(0<=v['edge']<=1103 for v in r['runs']),'Incomplete trace')
        errors=[v['first'] for v in r['runs']]
        require((not any(errors))==(label in ('reference','reference_shift','71')),'Changed panel outcome')
        require((not any(errors[:2]))==(label in ('reference','reference_shift','71','77','bad_read_pointer')),
                'Baseline changed')
        if not any(errors):
            for item in r['runs']:
                counts=Counter(item['observed'])
                require(item['edge']==1103 and counts['retired']+2==counts['apb_write']+counts['apb_read']
                        and all(counts[k]>0 for k in ('read_error','write_error','tie_read','tie_write',
                            'wait','response_stall','cancel_access','cancel_setup','cancel_response')),
                        'Incomplete coverage')
            require(all(r['runs'][2]['observed'][k]>0 for k in ('late_ar','same_edge_ar')),
                    'Missing read-credit interaction')
    outcomes={k:[v['first'] for v in r['runs']] for k,r in data['investigator'].items()}
    require(outcomes=={'head':[None,None,'phase','phase'],
                       'occupancy':[None,None,'read_address','read_address'],
                       'both':[None]*4},'Changed repair sensitivity')
    return dict(compiles=len(group)*2+3,simulations=6*len(group)+12,
                initial_control_misses=1,new_control_misses=0,historical_submissions=15)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path)
    args=parser.parse_args()
    out=HOME/'paired-study/queue-replay.json'
    if args.manifest:
        report=probe(args.manifest,['iverilog'],['vvp'])
        verify(report)
        dump(out,report)
    print(verify(read(out)))
