"""Twelve working system contracts. Two real, independently observable control sites per system."""
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import re
import sys
from research.phase_vi.assets import require,pin
from research.phase_vi.pipeline import write
from .curriculum import instruction

# Each entry: output, condition to invert early, condition to invert late, optional local engineering note.
TARGETS={
 'queue':[
 ('put','!clear','push','Only enqueue with clear low, push high and space. A simultaneous get frees space at count 3.'),
 ('get','!clear','pop','Dequeue when clear low, pop high and count nonzero. There is no bypass.')],
 'router_ownership':[
 ('put','!clear','grant','Accept if clear low, grant high, any request, and count below 3 or get asserted.'),
 ('get','valid','take','Pop when any bit is set in the intersection of the valid and take masks.')],
 'token_fanout':[
 ('accept','!rst','put','Accept if rst low, put high, any dest bit and either owed zero or all owed destinations sent now.'),
 ('sent','rst','ready','Output zero in reset, else the intersection of ready and owed.')],
 'packet_merge':[
 ('take','!rst','allow','Forward the choice mask when rst low and allow high, else zero.'),
 ('end_out','take','last','Assert when take overlaps the last mask on any bit.')],
 'spmi':[
 ('commit','!fault','!drop_word','Assert commit exactly when finish high, fault low and drop_word low.'),
 ('drop_word','!fault','!take','Drop when finish high, fault low, full high and take low.')],
 'lin_service':[
 ('commit','!fault','!drop_word','Publish on finish with no fault and no dropped word.'),
 ('fault','finish','octet','Signal fault only on finish when octet differs from the bitwise complement of reduced.')],
 'uart_spool':[
 ('launch','pending','!busy','Launch when pending high and busy low.'),
 ('accept','!clear','put','Accept while clear low and put high, provided the slot is empty or launch high.')],
 'bus_controller':[
 ('ready','active','allow','Assert ready exactly when rst low, active high, select high, enable high and allow high.'),
 ('commit','!err','write_q','Only commit with ready high, err low and write_q high.')],
 'swd':[
 ('retry','done','!error','Request retry when done high, error low and ack equals 2.'),
 ('word_out','done','!error','Output payload on done with no error and ack equal to 1. Output zero otherwise.')],
 'finite_ahb_apb_v1':[
 ('active','!rst','SETUP','Active iff rst low and state is SETUP or ACCESS.'),
 ('hrdata','!error_q','!write_q','Output returned only outside reset in RESP for a read without error, zero otherwise.')],
 'axil_to_apb4_decoupled_004':[
 ('done','penable','pready','Complete with penable high and a nonzero intersection of psel and pready.'),
 ('awready','!rst','!have_a','Accept addresses with rst low, state IDLE and have_a low.')],
 'axil_to_apb4_router_002':[
 ('failure','psel','perr','Fail when psel overlaps perr on at least one bit.'),
 ('wready','!rst','!have_w','Ready for data when rst low, state IDLE and have_w low.')]
}
SUITES='transaction_paths stream_ownership frame_commit clocked_services read_collector bridge_lifetimes'.split()


def targets():
    seen=set()
    for family in SUITES:
        design=import_module('task_families.'+family+'.design')
        grade=import_module('task_families.'+family+'.verify').Grade
        for c in design.objects():
            if c.observer or c.family in seen:
                continue
            seen.add(c.family)
            yield family,c,grade(c,Path(os.environ.get('IV','.'))),design.LEGAL
    require(seen==TARGETS.keys(),'Source selection drift')


def statement(source,signal):
    m,=re.findall(r'^assign '+signal+r' = [^;]+;',source,re.M)
    return m


def invert(stmt,signal):
    head,body=stmt.split(' = ',1)
    change=signal[1:] if signal.startswith('!') else (
        '~'+signal if signal in ('ready','valid','take','last','octet','pready','perr','psel') else '!'+signal)
    require(body.count(signal)==1,stmt)
    return head+' = '+body.replace(signal,change)


def check(grader,src,role):
    require(bool(os.environ.get('IV')),'Provide the Icarus prefix in IV')
    with TemporaryDirectory() as td:
        path=Path(td)/'target.sv'
        path.write_text(src)
        r=grader.evaluate(path,role)
    return dict(reward=r['reward'],category=r['category'],source=pin(src),
                vectors=r.get('vectors'),bench=r.get('bench'))


def panel(validate=False):
    rows=[]
    receipts=[]
    for family,c,grader,legal in targets():
        ref=c.source(legal[0])
        spec=c.spec().split('Submit ')[0].split('module target')[0].strip()
        tests={}
        if validate:
            for good in legal:
                tests[good]=[check(grader,c.source(good),r) for r in ('terminal','heldout')]
                require(all(t['reward']==1 for t in tests[good]),c.name)
        for dst,front,back,note in TARGETS[c.family]:
            expected=statement(ref,dst)
            for locus,word in [('front',front),('back',back)]:
                wrong=invert(expected,word)
                src=ref.replace(expected,wrong)
                key=dst+'-'+locus
                if validate:
                    tests[key]=[check(grader,src,r) for r in ('terminal','heldout')]
                    require(all(t['category']=='transition_mismatch' for t in tests[key]),(c.name,key,tests[key]))
                for info in ('system','note'):
                    context=spec if info=='system' else note
                    prompt=(context+'\n'+src+'\n'+instruction(dst))
                    rows.append(dict(id=c.name+'-'+key+'-'+info,object=c.family,contract=c.name,group=family,
                        signal=dst,rule=info,locus=locus,source=pin(src),prompt=prompt))
        receipts.append(dict(contract=c.name,reference=pin(ref),grader=grader.files,controls=tests))
        if validate:
            print(c.name,len(tests),flush=True)
    return dict(test=rows,controls=receipts)


if __name__=='__main__':
    write(Path(sys.argv[1]),panel(True))
