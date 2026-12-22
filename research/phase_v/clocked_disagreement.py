"""Review two known, byte-exact public passes on incorrect shared starters."""
from contextlib import contextmanager
from pathlib import Path
from threading import get_ident
from types import SimpleNamespace

from research.phase_ii.audit import behavior,fingerprint,require
from research.phase_iii import exchange
from . import ack_review,clocked_entry,consume,pin_report
from .channels import v
from .property_review import _LOCK
from .rule_pairs import sim


BURST = 'recovery-round1-032'


def burst_witness(c,source,prefix):
    sample = consume.single(x for x in pin_report.reduced() if x['trial']==BURST)
    require(c.name==sample['task'] and sample['delivery']==fingerprint(source),'Wrong monitor')
    receipt = consume.single(r for r in consume.authenticated(pin_report.V.directory/'reduced-vcs.jsonl',
        '25c730e00bdec962277d29a117282edf2146e8bce960017d8d5e19624d7290fd') if r['trial']==BURST)
    list(pin_report.clocked_audit.check_event(sample,receipt))
    # Reset dominates a return. All observed outputs are zero. No false alarm is allowed.
    shape = SimpleNamespace(inputs=c.inputs+c.outputs,outputs=[(1,'bad')],observer=False)
    drive = [(1,0,0,0,0,1,0,0)+(0,)*len(c.outputs)]
    bench,vectors,n = sim.edge_audit.separate(sim.pack(shape,drive,[(0,)],1))
    require(n==1 and fingerprint(bench)==sample['bench'] and fingerprint(vectors)==sample['vectors'],
            'Reset stimulus changed')
    fixed = source.replace('orphan_p = beat &&','orphan_p = !rst && beat &&')
    for text,outcome in [(source,sample['expect']),(fixed,dict(status='pass',observations=1))]:
        result = sim.challenge.simulate(prefix,(bench,vectors,n),sim.ports.strip_comments(text))
        require(sim.observation(result)==outcome,'Different reset result')
    return dict(trial=BURST,source=sample['delivery'],expected_bad=0,actual_bad=1,vectors=sample['vectors'])


def evidence(slot,source,prefix):
    bank = clocked_entry.qualified()
    item,base,params = consume.single((i,s,p) for i,s,p in bank.catalog()
                 if s=={k:z for k,z in slot.items() if k!='trial'})
    require(prefix and source==params[2] and fingerprint(source)==base['initial'],'Unreviewed candidate')
    parent = base['parent_trial']
    _,engine,c,_,_ = params[-1]
    if parent==ack_review.TRIAL:
        original = dict(trial=parent,task=c.name,spec=fingerprint(c.spec()),
                        verifier=v.api.digest(engine.engine.Grade.identity()))
        witness = ack_review.evidence(original,source,prefix,True)
    else:
        require(parent==BURST,'Unknown parent')
        witness = burst_witness(c,source,prefix)
    return dict(problem=item['key'],config=item['config'],witness=witness)


@contextmanager
def review(slot,source,prefix):
    """Scope the historical replay hook to one session. Always keep terminal reward zero."""
    thread = get_ident()
    with _LOCK:
        previous = exchange.behavior
        require(previous is behavior,'Nested review')
        def checked(events,initial,submitted,reward):
            try:
                return behavior(events,initial,submitted,reward)
            except ValueError as exc:
                if get_ident()!=thread or str(exc)!='Investigate same-byte disagreement':
                    raise
                require(submitted and reward==0 and initial==slot['initial']==events[-1]['version']
                        and {t['status'] for t in events if t.get('status') in ('PASS','FAIL')
                             and t['version']==initial}=={'PASS'},'Unresolved disagreement')
                evidence(slot,source,prefix)
                # Skip only the binary equality assertion in the process metrics.
                return behavior(events,initial,submitted,None)
        try:
            exchange.behavior = checked
            yield
        finally:
            exchange.behavior = previous


def validate(folder,meta,files,grader,replay,slot):
    try:
        return exchange.validate(folder,meta,files,grader,replay,slot)
    except ValueError as exc:
        if str(exc)!='Investigate same-byte disagreement':
            raise
    src = Path(folder)/'session/submission/target.sv'
    with review(slot,src.read_bytes().decode(),grader.prefix):
        return exchange.validate(folder,meta,files,grader,replay,slot)


def project(folder,meta,files,grader,replay):
    slot = v.read(folder/'plan.json')['slot']
    src = folder/'session/submission/target.sv'
    with review(slot,src.read_bytes().decode() if src.exists() else '',grader.prefix):
        return exchange.project(folder,meta,files,grader,replay)


def controls(prefix):
    """Public and independent verdicts on exactly the same bytes, without model turns."""
    from tempfile import TemporaryDirectory
    from .public_selection import select

    bank = clocked_entry.qualified()
    for item,slot,(_,_,draft,(_,engine,d,p,q)) in bank.catalog():
        other = q if d==p else p
        a,b = engine.engine.design.LEGAL
        for k,text,expected in [('own',d.source(b),1),('opposite',other.source(a),0),('draft',draft,0)]:
            with TemporaryDirectory() as tmp:
                root = Path(tmp)
                meta,files,grader,_ = bank.bind(slot,root/'inputs',prefix)
                session = v.start(root,meta,files,grader.grade,v.Limits(**slot['limits']))
                _,outcomes,h = select(session.handle,lambda start:[text],1)
                result = session.finalize(True)
                saved = session.out/'submission/target.sv'
                hold = grader.grade(saved,root/'reserved','heldout')
                require(fingerprint(text)==h==result['source_sha256']==hold['source_sha256']
                        and result['reward']==hold['reward']==expected,'Control failed')
                require(outcomes in (['PASS'],['FAIL']),'Missing functional outcome')
                public = int(outcomes==['PASS'])
                row = dict(problem=item['key'],config=item['config'],control=k,source=h,
                           public=public,terminal=expected,heldout=hold['reward'])
                if public!=expected:
                    require(k=='draft' and not expected,'Unexpected conflict')
                    row['evidence'] = evidence(slot,text,prefix)
                yield row


if __name__=='__main__':
    from argparse import ArgumentParser
    from research.phase_iv6.coverage import freeze
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('out',type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    print(freeze(args.out,list(controls(args.prefix))))
