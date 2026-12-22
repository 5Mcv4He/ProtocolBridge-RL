"""Why an apparent response to the requested rule can still be a faulty first edit."""
from argparse import ArgumentParser
from pathlib import Path

from research.phase_iv6.coverage import require,freeze
from research.phase_iii.challenges import observation
from . import rule_revision as review,selection_review,production_audit,industrial


def jobs(checks,prefix):
    pairs,docs = review.first_edit.inputs()
    rp = review.first_edit.response.rp
    index = {r['trials'][i]:(tuple(r['tasks']),i) for r in pairs for i in (0,1)}
    banks = {(p.name,q.name):(b,p,q) for b,p,q in rp.pairs()}
    for r,probe in zip(checks,review.selection_report.data('first'),strict=True):
        t = r['trial']
        require(t==probe['trial'],'Unmatched edit')
        if probe['first']['response']!='own' or r['first']['reward']!=0 or (
                r['first']['source']==r['final']['source']):
            continue
        text = review.first_edit.first(docs[t])[0]
        key,i = index[t]
        bank,p,q = banks[key]
        d = (p,q)[i]
        require(d.name==probe['task'] and not bank.engine.Grade(d).policy(text)
                and rp.fingerprint(text)==r['first']['source']==probe['first']['source'],'Unbound edit')
        rtl = rp.sim.ports.strip_comments(text)
        limited = rp.surfaces(bank,p,q)[i]
        if r['first']['stage']=='terminal':
            mismatch = bank.engine.Grade(d).steps.material(d,'terminal')
        else:
            gate = review.pin_report.gate
            require(r['first']['category']==review.pin_report.review.LABEL,'Unrecognized failure')
            mismatch = gate.material(d.name,True)
        for label,mat in [('limited',limited),('counterexample',mismatch)]:
            result = observation(rp.sim.challenge.simulate(prefix,mat,rtl))
            require(result['status']==('pass' if label=='limited' else 'counterexample'),'Changed evidence')
            yield dict(task=d.name,trial=t,control=t+'-'+label,delivery=rp.fingerprint(text),
                       bench=rp.fingerprint(mat[0]),vectors=rp.fingerprint(mat[1]),length=mat[2],
                       source=rp.fingerprint(rtl),expect=result),mat,rtl


def totals(rows):
    base = production_audit.industry()
    require(len(rows)==12 and len({r['trial'] for r in rows})==6,'Incomplete industry panel')
    events = []
    for a,b in zip(rows[::2],rows[1::2],strict=True):
        require(a['trial']==b['trial'] and a['delivery']==b['delivery'] and
                (a['outcome'],b['outcome'])==('pass','counterexample'),'Changed contrast')
        for row in (a,b):
            for action,tool in [('compile','VCS'),('run','simv')]:
                require(len(row[action+'_sha256'])==64 and row[action+'_seconds']>0,'Invalid receipt')
                events.append(dict(tool=tool,seconds=row[action+'_seconds']))
    increment = industrial.tally(events)
    for tool,values in increment.items():
        for k,v in values.items():
            base['total'][tool][k] = round(base['total'][tool][k]+v,4)
    return dict(root=base['root'],total=base['total'],increment=increment,first_edits=len(rows)//2,
                **{k:base[k] for k in ('submissions','trial_bound','linked_files')})


DATA = review.selection_report.release.DATA/'rule-review'
PINS = {'checks':'5dcb0fa37ae053b9f0fc4c46c4f7a2962fac3f8d27501f68dc85ecaacbc0cb0c',
        'summary':'d24e7fa35057b77b88076d7c7282344d968d51c49d3a1fbbb6ac05ece42cf6b1',
        'vcs':'4b5bc82c09f7f70f4d0928b927bcabab8be360e44d4b4e6b92479997e3123b7e'}


def load(name):
    return list(review.consume.authenticated(DATA/(name+'.jsonl'),PINS[name]))


def verify(prefix):
    checks = load('checks')
    rows = load('vcs')
    for (info,_,_),r in zip(jobs(checks,prefix),rows,strict=True):
        expected = info.pop('expect')
        require(info.items()<=r.items() and r['observation']==selection_review.policy.semantics.key(expected)
                and r['outcome']==expected['status'],'Industrial observation drift')
    return totals(rows)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('--prefix',type=Path,required=True)
    cli.add_argument('path',type=Path)
    args = cli.parse_args()
    print(freeze(args.path,[verify(args.prefix)]))
