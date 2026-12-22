"""One observed implementation is also a fault. Compare before and after one simultaneous event."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import freeze,require
from . import cancellation as sim,consume,release
from .supervisor_entry import SUPERVISORS as bank

FAMILY = 'qualified_edge_both_'
TRIALS = ('supervisors-round1-025','supervisors-round1-034','supervisors-round3-046')
FILE = 'bafed0f4cd2628f4069cac4da825e733c36ec4c354b7f97fefa929f0ff25c97a'


def task(mode):
    return consume.single(p for p in bank.engine.design.objects()
                          if p.name==FAMILY+mode+'_scoreboard_v1')


def witness(mode,ack):
    p = task(mode)
    # Initial reset, three high samples, then observe without another tick.
    seq = [(1,0,0,0,0,0),(0,1,1,1,0,0),(0,1,1,1,0,0),(0,1,1,1,ack,0),(0,1,0,1,0,0)]
    observed = [(0,0,0,0)]*3+[(0,1,0,0),(1,0,1,1)]
    clear = ack and mode=='clear'
    expected = observed[:-1]+[(1,0,0,0)] if clear else observed
    require(list(bank.engine.Grade(p).steps.predict(p,seq))==expected,'Disagreement on device pins')
    io = SimpleNamespace(inputs=p.inputs+p.outputs,outputs=[(1,'bad')],observer=False)
    drive = [a+b for a,b in zip(seq,observed,strict=True)]
    return sim.edge_audit.separate(sim.pack(io,drive,[(0,)]*4+[(int(clear),)],1))


def examples():
    candidate = task('clear').source('acknowledge')
    require(fingerprint(candidate)==FILE,'Wrong counterfactual file')
    for mode in ('set','clear'):
        p = task(mode)
        for ack in (0,1):
            for k,text in [('delivery',candidate),('alternate',p.source(bank.engine.design.LEGAL[1]))]:
                m = witness(mode,ack)
                bad = k=='delivery' and mode=='clear' and ack
                expect = (dict(status='counterexample',index=4,check='pins',expected='1',actual='0')
                          if bad else dict(status='pass',observations=5))
                rtl = sim.ports.strip_comments(text)
                yield dict(task=p.name,control=k+str(ack),delivery=fingerprint(text),expect=expect,
                           length=m[2],source=fingerprint(rtl),bench=fingerprint(m[0]),
                           vectors=fingerprint(m[1])),m,rtl


def confirm(root,prefix):
    from .conflicts import verify
    seen = set()
    for r in consume.rows(root,release.CURRENT,phase='V'):
        if r['trial'] in TRIALS:
            require(r['task']==task('set').name and r['source']==FILE and r['current_reward']==1
                    and not r['eligibility']['outside_panels'],'Misbound or unisolated answer')
            seen.add(r['trial'])
    require(seen==set(TRIALS),'Missing successful trial')
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'target.sv'
        path.write_bytes(task('clear').source('acknowledge').encode())
        for mode in ('set','clear'):
            g = bank.engine.Grade(task(mode),prefix)
            for role in ('terminal','heldout'):
                x = g.evaluate(path,role)
                require(x['source_sha256']==FILE and x['reward']==int(mode=='set'),'Different grading')
                yield dict(trials=TRIALS,mode=mode,stage=role,reward=x['reward'],source=FILE)
    for info,m,rtl in examples():
        result = sim.challenge.simulate(prefix,m,rtl)
        verify(info,result)
        yield dict(info,status=result['status'])


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('root',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    print(freeze(args.out,confirm(args.root,args.prefix)))
