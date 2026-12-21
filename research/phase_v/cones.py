"""Gate the same combinational functions via enumeration, SAT, DC and Formality."""
from pathlib import Path
from subprocess import run,DEVNULL
from tempfile import TemporaryDirectory
from time import monotonic
import os
from research.phase_ii import challenge
from research.phase_ii.audit import fingerprint,require
from task_families.cone_repair.verify import Grade,design,score


def scripts():
    root = Path('verifier/bitfold_synth')
    return {k:(root/k).read_text().replace('bitfold','target') for k in ('dc.tcl','proof.tcl')}


PROOF = """read_verilog -sv reference.sv
rename target gold
read_verilog -sv candidate.sv
rename target gate
proc
opt
check -assert
select -assert-none t:$dlatch t:$dff t:$adff
miter -equiv -flatten gold gate test
hierarchy -top test
opt
sat -prove trigger 0 -show-inputs
"""


def sat(tool,ref,text):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for k,src in [('candidate.sv',text),('reference.sv',ref),('flow.ys',PROOF)]:
            (root/k).write_text(src)
        start = monotonic()
        result = run([str(Path(tool).resolve()),'-Q','-s','flow.ys'],cwd=tmp,
                     timeout=45,stdin=DEVNULL,capture_output=True,text=True)
        seconds = monotonic()-start
    yes = result.stdout.count('SAT proof finished - no model found: SUCCESS!')
    no = result.stdout.count('SAT proof finished - model found: FAIL!')
    require(result.returncode==0 and yes+no==1,'Inconclusive SAT check')
    return dict(equivalent=bool(yes),seconds=seconds,log=fingerprint(result.stdout),
                script=fingerprint(PROOF))


def controls():
    for c in design.objects():
        for k in design.LEGAL+design.STARTS[2:]:
            src = c.source(k)
            require(not Grade(c).policy(src),'Illegal source')
            ref = c.source('direct' if k=='alternate' else 'alternate')
            yield c,k,src,ref


def opened(prefix,tool):
    for c,k,src,ref in controls():
        formal = sat(tool,ref,src)
        good = k in design.LEGAL
        require(formal['equivalent']==good,'SAT mismatch')
        tests = {}
        for role in score.STAGES:
            mat = score.material(c,role)
            result = challenge.simulate(prefix,mat,src)
            check(result,mat,good)
            tests[role] = dict(outcome=result,bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]))
        yield dict(task=c.name,control=k,spec=fingerprint(c.spec()),source=fingerprint(src),
                   reference=fingerprint(ref),sat=formal,tests=tests)


def check(r,m,good):
    if good:
        require(r['status']=='pass' and r['observations']==m[2],'Incomplete enumeration')
    else:
        require(r['status']=='counterexample' and r['check']=='pins'
                and r['expected']==m[1].splitlines()[r['index']][-5:]
                and len(r['actual'])==5 and set(r['actual'])<={'0','1'}
                and r['expected']!=r['actual'],'Unexpected counterexample')


def audit(opened,industrial,prefix=None,replay=False):
    from research.phase_iv6.coverage import read
    from research.phase_iii.challenges import observation
    from functools import lru_cache
    material = lru_cache(None)(score.material)
    fixed = {k:fingerprint(s) for k,s in scripts().items()}
    for (c,k,src,ref),a,b in zip(controls(),read(opened),read(industrial),strict=True):
        require(a['task']==c.name==b['task'] and a['control']==k==b['control'] and
                a['source']==fingerprint(src) and a['reference']==fingerprint(ref)
                and a['spec']==fingerprint(c.spec()),'Changed cone')
        good = k in design.LEGAL
        proof = a['sat']
        require(proof['equivalent'] is good and proof['script']==fingerprint(PROOF) and
                proof['seconds']>0 and len(proof['log'])==64,'Wrong open comparison')
        for role in score.STAGES:
            m = material(c,role)
            test = a['tests'][role]
            require(test['bench']==fingerprint(m[0]) and test['vectors']==fingerprint(m[1]),
                    'Changed enumeration')
            check(test['outcome'],m,good)
            if replay:
                got = challenge.simulate(prefix,m,src)
                require(observation(got)==observation(test['outcome']),'Simulation drift')
        require(b['files']==dict(fixed,**{'candidate.sv':a['source'],'reference.sv':a['reference']})
                and all(b[t]['rc']==0 and b[t]['seconds']>0 and len(b[t]['digest'])==64
                        for t in ('dc','fm')),'Changed industrial comparison')
        mapped = b['structure']
        require(all(mapped[t]=='1' for t in ('ANALYZE','ELABORATE','LINK','DESIGN','COMPILE','WRITE','DONE'))
                and mapped['REGISTERS']==mapped['UNMAPPED']=='0' and int(mapped['CELLS'])>0,
                'Incomplete mapping')
        r = b['proof']
        require(r['equivalent'] is good and r['category']==('pass' if good else 'not_equivalent')
                and ((r['passing_points']==5 and r['verification_complete'] and r['failing_points']==0)
                     if good else r['failing_points']>0),'Unresolved industrial comparison')
