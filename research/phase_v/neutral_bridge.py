"""Policy-neutral bus exercises. Keep protocol faults visible without exposing the mapping."""
from itertools import product

from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import require
from task_families.bridge_lifetimes import design
from . import common_feedback as common
from .common_feedback import rp,fingerprint,semantics


def schedule(router):
    """First offer an address, then perturb it. Stall on the other target only."""
    empty = (0,)*6
    for high,error in product((0,1),repeat=2):
        # Both address rules map 0xff to target 1, local 0x7f.
        # Both lane rules preserve this word and the two outer strobes.
        address = 255 if high else 1
        local = 127 if router and high else address
        select = 2 if router and high else 1
        other = 3-select
        data = 0x35616135
        idle = (0,0,0,0,0,0,0)
        request = (local,1,9,data)
        access = (0,0,0,0,select,1)+request
        resp = (0,0,1,error)+empty
        yield (1,)+(0,)*8,(0,)*10
        yield (0,1,address,0,0,0,0,0,0),(1,1,0,0)+empty
        yield (0,0,address^1,1,data,9,0,0,0),(0,1,0,0)+empty
        yield idle+(3,3),(0,0,0,0,select,0)+request
        yield idle+(other,other),access
        yield idle+(select,select if error else other),access
        yield idle+(0,0),resp
        yield (0,0,0,0,0,0,1,0,0),resp
        yield idle+(0,0),(1,1,0,0)+empty


def fixtures():
    for bank,group in common.stream():
        p = group[0]
        if p.family not in (design.PAIR,design.ROUTE):
            continue
        seq,gold = map(list,zip(*schedule(p.family==design.ROUTE)))
        for d in group:
            require(list(bank.engine.Grade(d).steps.predict(d,seq))==gold,'Disagrees with timing table')
        prior,expected,cuts = common.consensus(bank,group)
        mat = rp.sim.edge_audit.separate(rp.sim.pack(p,seq+prior,gold+expected,229))
        key = semantics.key('fixed-points-v2',fingerprint(mat[0]),fingerprint(mat[1]))
        yield bank,group,mat,dict(group=[d.name for d in group],id=key,cycles=len(seq)+len(prior),
                                  added=len(seq),cuts=len(cuts),samples=mat[2])


def jobs(prefix):
    for bank,group,mat,info in fixtures():
        for p in group:
            for arm in design.LEGAL+('late','early','compound'):
                text = p.source(arm)
                require(not bank.engine.Grade(p).policy(text),'Ineligible HDL')
                rtl = rp.sim.ports.strip_comments(text)
                r = observation(rp.sim.challenge.simulate(prefix,mat,rtl))
                if arm in design.LEGAL:
                    require(r==dict(status='pass',observations=mat[2]),'Rejects legal implementation')
                else:
                    require(r['status']=='counterexample' and r['index']==(5 if arm=='early' else 3)
                            and set(r['actual'])<={'0','1'},'Wrong fault mechanism')
                yield dict(task=p.name,control=arm,source=fingerprint(rtl),schedule=info['id'],
                           bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),
                           length=mat[2],expect=r),mat,rtl


def compare(prefix):
    db,_ = common.policy.library(common.policy.archive())
    base = common.policy.clocked_entry.qualified()
    changed = {p.name:(mat,info) for _,group,mat,info in fixtures() for p in group}
    for item,slot,p in base.catalog():
        if p[-1][2].name in changed:
            adapter = common.Comparison(base,changed,item,slot,p)
            def propose(text):
                return db.get(common.policy.interface(text),[])
            result = common.policy.run_one(adapter,adapter.item,adapter.expected,prefix,propose,3)
            yield dict(problem=item['key'],config=item['config'],contrast=adapter.item['config'],
                       schedule=adapter.info['id'],common=result)
