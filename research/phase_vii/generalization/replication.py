"""External replication of joint repairs. Hold the assistance text fixed and move it."""
from importlib import import_module
import itertools
import os
import sys
from pathlib import Path
from collections import Counter
from .paired import request,extract
from .systems import statement,invert,check
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import write,read


SITES={
 'sampled_receiver':[
 ('full','!rst','occupied','Assert full with rst low and occupied high.'),
 ('lost','put','!ack','Indicate loss with put high, full high and ack low.')],
 'page_ingress':[
 ('done','busy','!begin_page','Assert when busy high, cancel low, valid high, pos equal to 4 and begin_page low.'),
 ('full','!rst','occupied','Assert full with rst low and occupied high.')],
 'window_watchdog':[
 ('pending','!clear_state','sticky','Assert with clear_state low and sticky high.'),
 ('irq','pending','!mask','Assert irq when pending high and mask low.')],
 'qualified_edge':[
 ('state_bit','!clear_state','level','Assert when clear_state low and level high.'),
 ('event_now','change','pin','Assert if clear_state low, change high and pin high.')],
 'stereo_mailbox':[
 ('lost','!rst','flag','Report lost with rst low and flag high.'),
 ('collision','channel','!take','Assert when complete_byte, channel, have_left and occupied are high and take is low.')],
 'display_monitor':[
 ('active','!rst','running','Set high with rst low and running high.'),
 ('sample','!rst','valid','Assert with rst low, valid high and at least one of running or sof high.')],
 'axil_to_apb4_queue_003':[
 ('penable','psel','waiting','Assert if psel high and waiting high.'),
 ('rerr','rvalid','failed','Indicate error when rvalid high and failed high.')],
 'burst_audit':[
 ('orphan','beat','!owned[rid]','Assert with rst low, beat high, and owned bit for rid low.'),
 ('last','valid','err','Assert with valid high and either more bit for rid low or err high.')]
}
GROUPS=['capture_handoff','event_supervision','framed_capture','response_slots']


def systems():
    seen=set()
    for group in GROUPS:
        d=import_module('task_families.'+group+'.design')
        grader=import_module('task_families.'+group+'.verify').Grade
        for c in d.objects():
            if c.family in seen or c.observer:
                continue
            seen.add(c.family)
            yield group,c,grader(c,Path(os.environ.get('IV','.'))),d.LEGAL
    require(seen==set(SITES),'Panel drift')


def build(validate=False):
    tests=[]
    controls=[]
    for group,c,g,legal in systems():
        obj=c.family
        ref=c.source(legal[0])
        def compare(src,ok):
            if validate:
                docs=[check(g,src,k) for k in ('terminal','heldout')]
                require(all(x['reward']==int(ok) and (ok or x['category']=='transition_mismatch')
                            for x in docs),str((obj,pin(src),[x['category'] for x in docs])))
                controls.append(dict(object=obj,expected=ok,sha=pin(src),scores=docs))
        for k in legal:
            compare(c.source(k),True)
        sites=SITES[obj]
        dst=[s[0] for s in sites]
        lines=[statement(ref,k) for k in dst]
        notes=[s[0]+" requirement. "+s[-1] for s in sites]
        dummy=['Use device requirements.']*2
        spec=c.spec().split('Submit ')[0].split('module target')[0].strip()
        for axes in itertools.product((0,1,2),repeat=2):
            if axes==(0,0):
                continue
            src=ref
            drafts=[]
            for line,site,idx in zip(lines,sites,axes):
                patch=invert(line,site[idx]) if idx else line
                src=src.replace(line,patch)
                drafts.append(patch)
            compare(src,False)
            if not all(axes):
                continue
            for mode in ('system','guided','distant','terms'):
                info=spec+'\n'+src
                assist=notes
                if mode=='system':
                    assist=dummy
                if mode=='distant':
                    info=spec+'\n'+'\n'.join(notes)+'\n'+src
                    # Relocate, rather than duplicate, the same note tokens.
                    x=request(dst,['',''],drafts,info).replace('\n\nassign ','\nassign ')
                else:
                    if mode=='terms':
                        assist=[s.replace(' high',' asserted').replace(' low',' deasserted') for s in notes]
                    x=request(dst,assist,drafts,info)
                tests.append(dict(id=f'{obj}/{axes[0]}{axes[1]}/{mode}',object=obj,group=group,
                     source=pin(src),mode=mode,prompt=x))
        if validate:
            print(obj,len(controls),flush=True)
    return dict(test=tests,controls=controls)


def grade(outputs):
    tasks=build()['test']
    contexts={c.family:(g,c.source(l[0])) for _,c,g,l in systems()}
    cache={}
    rows=[]
    for t,r in zip(tasks,outputs,strict=True):
        require(r['id']==t['id'],'Lost response')
        g,src=contexts[t['object']]
        dst=[s[0] for s in SITES[t['object']]]
        patches=extract(r['text'],dst,src)
        e=dict(id=t['id'],passed=False,category='format')
        if patches:
            for signal,new in zip(dst,patches):
                src=src.replace(statement(src,signal),new)
            h=pin(src)
            if h not in cache:
                cache[h]=[check(g,src,k) for k in ('terminal','heldout')]
            a,b=cache[h]
            e.update(sha=h,passed=a['reward']==b['reward']==1,category=a['category']
                if a['category']==b['category'] else 'disagreement',scores=[a['reward'],b['reward']])
        rows.append(e)
    return dict(rows=rows)


if __name__=='__main__':
    job=Path(sys.argv[1])
    if len(sys.argv)>2:
        write(job,build(True))
    else:
        result=grade(read(job/'result.json')['rows'])
        print(job.name,Counter(r['id'].split('/')[-1] for r in result['rows'] if r['passed']))
        write(job/'grade.json',result)
