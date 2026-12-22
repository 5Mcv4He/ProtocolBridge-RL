"""Factor a real scoreboard regression into three independently switchable edits."""
from argparse import ArgumentParser
from pathlib import Path
from types import SimpleNamespace

from research.phase_iv6.coverage import freeze,require
from . import alarm_assessment as audit

TRIAL = 'alarm-round2-001'
SOURCE = '5eda625c551d5f927dd70a5d60221662bf1e641461f50148599cc7310a7215de'
sim = audit.sim


def parent():
    case,r,d = audit.entry.consume.single(t for t in audit.decisions() if t[1]['trial']==TRIAL)
    require(case.level=='reset' and r['source']==SOURCE and not r['reward']
            and sim.fingerprint(d['submission'])==SOURCE,'Wrong parent')
    return case,d['initial']['target.sv'],d['submission']


def repair(src,mask):
    require(mask in range(8) and sim.fingerprint(src)==SOURCE,'Not the frozen fault')
    old = 'pred_value = accum;'
    new = ('if (pred_complete) ' if mask&1 else '')+'pred_value = accum'+(' ^ pixel' if mask&2 else '')+';'
    carry = '\n            accum <= pixel;'
    require(src.count(old)==src.count(carry)==1,'Unrecognized edit')
    value = src.replace(old,new)
    if mask&4:
        value = value.replace(carry,'\n            accum <= accum ^ pixel;')
    return value


def witnesses():
    # Reset followed by three legal lines. No time-varying reference state:
    # XOR over these particular traces is 1 for a single pulse, 0 for zero/two.
    io = SimpleNamespace(inputs=[(1,'rst'),(1,'valid'),(1,'sof'),(1,'eol'),(8,'pixel'),
                                 (1,'active'),(1,'bad_line'),(1,'complete'),(8,'value')],
                         outputs=[(1,'bad')],observer=False)
    cases = {'zero':(), 'previous_line':(0,), 'line_end':(4,), 'last':(14,),
             'canceling_pair':(0,14), 'last_line':(12,)}
    for key,pulses in cases.items():
        rows = [(1,0,0,0,0,0,0,0,0)]
        for i in range(15):
            final = i==14
            rows.append((0,1,int(i==0),int(i%5==4),int(i in pulses),int(i!=0),0,int(final),
                         len(pulses)%2 if final else 0))
        yield key,sim.edge_audit.separate(sim.pack(io,rows,[(0,)]*16,1))


def variants():
    case,initial,source = parent()
    old = "bad = 1'b0;"
    require(initial.count(old)==1,'Ambiguous local repair')
    yield 'starter',case,initial
    yield 'local',case,initial.replace(old,'bad = got_active | got_bad_line | got_complete;')
    for mask in range(8):
        yield 'edit'+str(mask),case,repair(source,mask)


def report(prefix):
    stimuli = dict(witnesses())
    for name,case,src in variants():
        require(not case.bank.engine.Grade(case.device).policy(src),'Rejected by preflight')
        failures = {}
        for key,mat in stimuli.items():
            obs = sim.challenge.simulate(prefix,mat,sim.ports.strip_comments(src))
            require(obs['status'] in ('pass','counterexample'),'Indeterminate functional test')
            if obs['status']=='counterexample':
                failures[key] = obs['index']
        require('zero' not in failures and 'last_line' not in failures,'Unrelated error')
        grades = {s:case.grade(src,s,prefix)['reward'] for s in ('public','terminal','heldout')}
        yield dict(parent=TRIAL,condition=name,source=sim.fingerprint(src),rule=case.level,
                   checks=grades,failed=failures,observed=list(stimuli))


def jobs(prefix):
    for name,case,src in variants():
        require(not case.bank.engine.Grade(case.device).policy(src),'Outside HDL limits')
        material = case.material('terminal')
        rtl = sim.ports.strip_comments(src)
        obs = sim.challenge.simulate(prefix,material,rtl)
        require(obs['status']==('pass' if name in ('local','edit7') else 'counterexample'),
                'Unexpected transfer result')
        yield dict(task=case.device.name,control=name,delivery=sim.fingerprint(src),
                   length=material[2],source=sim.fingerprint(rtl),bench=sim.fingerprint(material[0]),
                   vectors=sim.fingerprint(material[1]),expect=sim.observation(obs)),material,rtl


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',required=True,type=Path)
    args = cli.parse_args()
    print(freeze(args.out,list(report(args.prefix))))
