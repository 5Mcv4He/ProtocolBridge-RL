"""Select actual RTL across outcome strata and reconstruct terminal pin checks."""
from collections import defaultdict
from hashlib import sha256
from research.phase_ii.audit import require,fingerprint
from research.phase_ii import challenge
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import read
from verification_components.rtl_interface_v1 import ports
from . import workbench
from .channels import v

ELIGIBLE = ('paths','services','bridges','media','frames','slots','handoffs','cones')


def select(rows,components=ELIGIBLE):
    pools = defaultdict(list)
    for r in rows:
        if r['component'] in components and r['category'] in ('pass','transition_mismatch'):
            require(r['submitted'] and r['reward']==int(r['category']=='pass'),'Missing submission')
            pools[r['component'],r['family'],r['activity']=='scoreboard',r['reward']].append(r)
    for key,pool in sorted(pools.items()):
        r = min(pool,key=lambda z:sha256(('audit-v1/'+z['trial']).encode()).hexdigest())
        yield {k:r[k] for k in ('component','family','trial','source','task','reward','config','window')}


def replay(folder,sample,prefix):
    banks = {}
    for job in sample:
        name = job['component']
        require(name in (*ELIGIBLE,'supervisors'),'Unrecognized task kind')
        if name not in banks:
            banks[name] = {i['config']:(s,p) for i,s,p in workbench.BANKS[name].catalog()}
        slot,p = banks[name][job['config']]
        base = folder if (folder/job['window']).is_dir() else folder.parent/'calibration'
        matches = [d for d in read(base/job['window']/'records.jsonl')
                   if d['slot']['trial']==job['trial']]
        doc, = matches
        require(doc['slot']==dict(slot,trial=job['trial']) and slot['task']==job['task']
                and slot['kind']==job['family'] and fingerprint(doc['submission'])==job['source']
                and doc['terminal']['reward']==job['reward'],'Wrong artifact')
        g = workbench.BANKS[name].engine.Grade(p,prefix)
        require(not g.policy(doc['submission']) and v.api.digest(g.files)==slot['verifier'],
                'Different policy or verifier')
        rtl = ports.strip_comments(doc['submission'])
        require(not g.policy(rtl),'Unexpected source after comment removal')
        m = g.steps.material(p,'terminal')
        fresh = challenge.simulate(prefix,m,rtl)
        require(fresh['status']==('pass' if job['reward'] else 'counterexample'),'Terminal disagreement')
        info = dict(job,control=job['trial'],delivery=job['source'],source=fingerprint(rtl),
                    bench=fingerprint(m[0]),vectors=fingerprint(m[1]),length=m[2],opened=fresh)
        yield info,m,rtl


def verify(info,r):
    require(all(info[k]==r[k] for k in ('bench','vectors','source')) and
            observation(info['opened'])==observation(r),'Cross-tool disagreement')


def check_panel(rows,folder,prefix,receipts):
    """Enrollment at 666 predates the other 76 slots and the four frame starts."""
    rows = list(rows)
    require(len(rows)==746 and len({r['trial'] for r in rows})==746,'Wrong enrollment')
    earlier = [r for r in rows if r['component']!='frames' and
               (r['component']!='slots' or r['window']=='slots-round1-pilot')]
    jobs = list(select(earlier))
    require(len(earlier)==666 and len(jobs)==45,'Changed risk strata')
    for (a,m,rtl),r in zip(replay(folder,jobs,prefix),read(receipts),strict=True):
        require(all(a[k]==r[k] for k in a if k!='opened') and
                observation(a['opened'])==observation(r['opened']) and
                all(r[k+'_seconds']>0 and r[k+'_exit']==0 and len(r[k+'_sha256'])==64
                    for k in ('compile','run')),'Industrial sample drift')
        verify(a,r)
    return len(jobs)


if __name__=='__main__':
    from argparse import ArgumentParser
    from pathlib import Path
    parser = ArgumentParser(description=__doc__)
    for k in ('rows','folder','receipts'):
        parser.add_argument(k,type=Path)
    parser.add_argument('--prefix',type=Path)
    args = parser.parse_args()
    from research.phase_iv6.coverage import digest
    require(digest(args.rows)=='5c0510627a6e54c2f9b46d307f2d9b65cebec2848a9221a0f6361b23f2886200'
            and digest(args.receipts)=='986693535c4df8040986721cf857b4c0496ccff87efb7971849b8474e2edc770',
            'Unrecognized review')
    print(check_panel(read(args.rows),args.folder,args.prefix,args.receipts))


def first_round(rows):
    """One delivery per occupied family, role and outcome cell in the first formal permutation."""
    from .suite import roster,schedule
    items = roster()
    actual = {r['trial']:r for r in rows}
    require(len(rows)==len(actual)==len(items),'Incomplete permutation')
    for i,s in list(schedule(items))[:len(items)]:
        row = actual[s['trial']]
        require(row['config']==i['config'] and row['study_role']=='standard' and
                row['component']==i.get('bank','legacy-panel'),'Unknown panel trial')
    return list(select(rows,(*ELIGIBLE,'supervisors')))


def check_first(rows,folder,prefix,receipts):
    sample = first_round(rows)
    for (a,m,rtl),r in zip(replay(folder,sample,prefix),read(receipts),strict=True):
        require(all(a[k]==r[k] for k in a if k!='opened') and
                observation(a['opened'])==observation(r['opened']) and
                all(r[k+'_seconds']>0 and r[k+'_exit']==0 and len(r[k+'_sha256'])==64
                    for k in ('compile','run')),'Industrial sample drift')
        verify(a,r)
    return len(sample)
