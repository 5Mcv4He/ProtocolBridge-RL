"""Derive phase checker repairs from observed read-interface failures."""
from copy import deepcopy
from pathlib import Path
import random
from tempfile import TemporaryDirectory

from research.bridge_phase.checker import (Grader, WORDS, compile_table, expected, explore,
                                          independent, check_path)
from research.bridge_phase.probe import HERE, PARENTS, material, fingerprint
from research.cross_model_v1.episode import read, sha
from research.cross_model_v1.transport import require, digest
from research.cross_model_checkpoint import dump


def captures():
    data=read(PARENTS/'read-probe.json')
    require(data['source']==sha(HERE/'probe.py') and data['bench']==sha(HERE/'probe.sv'),
            'Stale phase probe')
    lanes=[]
    for provider in ('deepseek','qwen'):
        trial,rtl=material(provider)
        result=data['results'][provider]
        require(result['trial']==trial and result['original_sha256']==fingerprint(rtl),
                'Unbound phase probe')
        for key in ('original','researcher_probe'):
            case=result[key]
            if case['status']=='finished':
                lanes.append([''.join(map(str,e[1:])) for e in case['edges']])
    require([independent(t) for t in lanes]==[3,3,None], 'Unexpected phase observation')
    return lanes


def development():
    # Keep the original signal captures, then challenge input acceptance,
    # response replacement and cancellation independently.
    waiting=['111000','100100','110110']
    extra=[['110000'],waiting+['111111','100100','101111'],
           waiting+['111111','101000'],waiting+['000000','101000'],
           waiting+['000000','101111']]
    require([independent(x) for x in extra]==[0,None,4,None,4],'Bad directed challenge')
    return captures()+extra


def controls():
    reset=['0-----','0']
    gold={'0':[reset,['10100-','0'],['11100-','1']],
          '1':[reset,['1-010-','2']],
          '2':[reset,['1-0110','2'],['101111','0'],['111111','1']]}
    cases={'legal':gold, 'constant_accept':{'0':[['------','0']]},'constant_reject':{'0':[]}}
    # A separate exact-symbol table is obtained from the transaction ledger.
    witnesses=['','111000','111000100100']
    alt={}
    for i,prefix in enumerate(witnesses):
        path=[prefix[k:k+6] for k in range(0,len(prefix),6)]
        rules=[]
        for w in WORDS:
            if independent(path+[w]) is None:
                # Reset takes half the alphabet, compress it into one pattern.
                if w[0]=='1':
                    follow=next(k for k,x in enumerate(witnesses)
                                if all((independent(path+[w,t]) is None)==
                                       (independent([x[j:j+6] for j in range(0,len(x),6)]+[t]) is None)
                                       for t in ('101000','100100','100110')))
                    rules.append([w,str(follow)])
        alt[str(i)]=[reset,*rules]
    cases['ledger']=alt
    for name,state,index,rule in [
        ('setup_bypass','1',1,['1-0110','2']),
        ('early_completion','1',1,['1-110-','2']),
        ('ready_withdrawn','0',1,['11000-','0']),
        ('retire_on_wait','2',1,['1-0110','0']),
        ('discard_overlap','2',3,['111111','0']),
        ('reset_leak','2',0,['0-----','2']),
    ]:
        item=deepcopy(gold)
        item[state].insert(index,rule)
        cases[name]=item
    return cases


STARTS={'setup_bypass':'The monitor can miss an Access that appears before Setup.',
        'early_completion':'The monitor can miss premature upstream completion.',
        'ready_withdrawn':'The monitor can miss an idle ready violation under an active request.'}


def generate(dest,mechanism):
    require(mechanism in STARTS,'Unknown repair')
    dest=Path(dest)
    dest.mkdir(parents=True,exist_ok=False)
    origin='qwen' if mechanism=='ready_withdrawn' else 'deepseek'
    trial,source=material(origin)
    task=dict(task_id='read_phase_'+mechanism,deliverable='checker.json',public_tests=3)
    (dest/'spec.md').write_text((HERE/'spec.md').read_text()+'\n'+STARTS[mechanism]+'\n')
    dump(dest/'checker.json',controls()[mechanism])
    return dict(task=task,origin=trial,source=fingerprint(source),mechanism=mechanism,
                origin_kind='controlled_checker_mutation',initial=sha(dest/'checker.json'),
                spec=sha(dest/'spec.md'),verifier=sha(HERE/'checker.py'))


def independent_schedule(seed):
    """Create private event schedules with legal, erroneous, reset and overlap prefixes."""
    rng=random.Random(seed)
    result=[]
    # Random walks alone can miss the one bad transition from a reachable state.
    # Extend a newly sampled legal prefix in each phase by every input symbol.
    walk=random.Random(seed)
    idle=[rng.choice([w for w in WORDS if w[0]=='0'])]
    setup=idle+[rng.choice(['111000','111001'])]
    access=setup+[rng.choice(['100100','100101','110100','110101'])]
    access=access+[rng.choice(['100110','110110']) for _ in range(rng.randint(1,9))]
    for prefix in (idle,setup,access):
        result.extend(prefix+[w] for w in rng.sample(WORDS,len(WORDS)))
    rng=walk
    for _ in range(12):
        good=[]
        for i in range(16):
            allowed=[w for w in WORDS if independent(good+[w]) is None]
            valid=[w for w in allowed if w.startswith('1')]
            bad=[w for w in WORDS if w not in allowed]
            result.append(good+[rng.choice(bad)])
            good.append(rng.choice(allowed if i%5==4 else valid))
        result.append(good)
    return result


def qualify(seed):
    visible=captures()
    # Walk all one-step extensions from each phase, including a stalled and a replacement path.
    histories=[[],['111000'],['111000','100100'],['111000','100100','110110'],
               ['111000','100100','111111'],['111000','100100','011111']]
    for path in histories:
        phase='idle'
        for w in path:
            phase=expected(phase,w)
        require(phase!='!' and independent(path) is None,'Bad independent anchor')
        for w in WORDS:
            require((expected(phase,w)=='!')==(independent(path+[w]) is not None),'Inconsistent semantics')
    reserved=independent_schedule(seed)
    grader=Grader(development(),reserved)
    original=Grader(visible)
    evidence={}
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        starts=[generate(root/k,k) for k in STARTS]
        for name,rules in controls().items():
            path=root/(name+'.json')
            dump(path,rules)
            table=compile_table(path.read_bytes())
            stats,witnesses=explore(table)
            for w in witnesses.values():
                require(independent(w)!=check_path(table,w),'Unwitnessed control')
            results={role:grader.grade(path,root/(name+'-'+role),role)
                     for role in ['public','terminal','heldout']}
            want=int(name in ('legal','ledger'))
            baseline=original.grade(path,root/(name+'-captures'),'public')
            require(results['public']['reward']==want and results['terminal']['reward']==want and results['heldout']['reward']==want,
                    'Control or independent challenge failed: '+name)
            evidence[name]=dict(source=sha(path),**stats,capture_only=baseline['reward'],public=results['public']['reward'],
                                terminal=results['terminal']['reward'],challenge=results['heldout']['reward'])
    return dict(schema='read-phase-checks-v1',starts=starts,controls=evidence,
                generator=sha(__file__),probe=sha(PARENTS/'read-probe.json'),anchors=len(histories)*64,
                schedule=digest(reserved),challenge_paths=len(reserved),model_starts=0)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dest',type=Path)
    parser.add_argument('mechanism',choices=STARTS)
    args=parser.parse_args()
    print(json.dumps(generate(args.dest,args.mechanism)))
