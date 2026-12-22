"""Contract-matched start contrasts. Control comparisons use every launch, including nulls."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
from statistics import mean

from research.phase_iv6.coverage import require,freeze
from . import consume

ARMS = {'repair':('plain','reminder'),'reset':('plain','witness'),'recovery':('plain','archive')}
BASES = ('slots','handoffs','frames')


def measures(batch):
    n = len(batch)
    good = sum(x['reward']==1 for x in batch)
    zeros = sum(x['reward']==0 for x in batch)
    return dict(starts=n,success=good,failed=zeros,null=n-good-zeros,submitted=sum(x['submitted'] for x in batch),
                incomplete=sum(not x['reviewed'] for x in batch),tokens=sum(x['tokens'] for x in batch),
                generated=sum(x['output'] for x in batch),actions=sum(x['actions'] for x in batch),
                untested=sum(bool(x.get('untested')) for x in batch),repairs=sum(x['repair'] for x in batch),
                first_pass=sum(x['first']=='PASS' for x in batch),
                public_then_failed=sum(bool(x.get('pass_then_fail')) for x in batch),
                categories=Counter(x['category'] for x in batch))


def difference(cells,a,b):
    by_family = defaultdict(list)
    deltas = []
    def rate(x):
        return x['success']/x['starts']
    for row in cells:
        arms = row['measures']
        d = rate(arms[b])-rate(arms[a])
        by_family[row['family']].append(d)
        deltas.append(d)
    change = {k:mean(v) for k,v in by_family.items()}
    leave = [mean(v for k,v in change.items() if k!=held) for held in change] if len(change)>1 else []
    return dict(reference=a,intervention=b,improved=sum(x>0 for x in deltas),
                reduced=sum(x<0 for x in deltas),same=sum(x==0 for x in deltas),
                pair_weighted=mean(deltas),family_weighted=mean(change.values()),
                per_family=change,omit_family_range=[min(leave),max(leave)] if leave else None)


def matrix(rows,arms,match,arm,shared,n=3):
    buckets = defaultdict(lambda:defaultdict(list))
    for r in rows:
        buckets[match(r)][arm(r)].append(r)
    results = []
    for key,group in sorted(buckets.items()):
        require(set(group)==set(arms) and all(len(g)==n for g in group.values()),'Unbalanced cells')
        flat = [r for g in group.values() for r in g]
        require(len({r['trial'] for r in flat})==n*len(arms),'Repeated trial in matched comparison')
        base = flat[0]
        fixed = ['provider','model','family','task','runtime','limits','file','feedback','verifier']+shared
        require(all(all(r[k]==base[k] for k in fixed) for r in flat),'Changed control condition')
        for g in group.values():
            require(all(all(r[k]==g[0][k] for k in ('config','spec','initial')) for r in g),
                    'Changed arm within cell')
        results.append(dict(id=key,task=base['task'],family=base['family'],
                       measures={k:measures(g) for k,g in group.items()},
                       trials={k:sorted(x['trial'] for x in g) for k,g in group.items()}))
    require(results,'No pairs observed')
    return dict(cells=results,overall={k:measures([r for r in rows if arm(r)==k]) for k in arms},
                joint_groups=len({r['joint'] for r in rows}),families=len({r['family'] for r in rows}),
                contrasts=[difference(results,a,b) for a,b in combinations(arms,2)])


def report(rows,partial=False):
    dev = [r for r in rows if r['phase']=='V' and r['study_role']=='development'
           and '-round4-' not in r['trial']]
    changes = {}
    for bank,arms in ARMS.items():
        data = [r for r in dev if r['component']==bank]
        cut = partial and bank=='recovery'
        complete = [r for r in data if not cut or '-round3-' not in r['trial']]
        contrast = matrix(complete,arms,lambda r:r['parent_trial'],lambda r:r['arm'],['initial'],2 if cut else 3)
        if cut:
            tail = [r for r in data if '-round3-' in r['trial']]
            require(0<len(tail)<len(complete)//2,'No partial third round')
            contrast['outside_pairs'] = dict(trials=[r['trial'] for r in tail],results=measures(tail))
        changes[bank] = contrast
    selection = {r['task'] for r in dev if r['component']=='declarations'}
    require(len(selection)==24,'Wrong structural cohort')
    structures = [r for r in dev if r['task'] in selection and r['component'] in (*BASES,'declarations')]
    def structural(r):
        return r['origin'] if r['origin'] in ('design','scaffold','compound','declarations') else 'single'
    # Two different single-fault objectives per design. Keep their identities separate.
    bundles = {}
    for i in (0,1):
        policies = {k:sorted({r['origin'] for r in structures if r['task']==k and structural(r)=='single'})
                    for k in selection}
        require(all(len(v)==2 for v in policies.values()),'Wrong single fault scope')
        included = [r for r in structures if structural(r)!='single' or r['origin']==policies[r['task']][i]]
        names = ('design','declarations','scaffold','single','compound')
        bundles[str(i)] = matrix(included,names,lambda r:r['task'],structural,['spec'])
        bundles[str(i)]['single'] = {k:v[i] for k,v in sorted(policies.items())}
    return dict(contrasts=changes,ladder=bundles,unique_ladder=measures(structures),
                scope=('Recovery: two per arm, incomplete third wave outside pairs. ' if partial else '')+
                      'Other complete panels: three per arm. Ladders overlap except single. '
                      'No assumption of identical weights across dates. Family sensitivity is not a CI.')


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--sha256',required=True)
    parser.add_argument('--partial-recovery',action='store_true')
    parser.add_argument('--current',action='store_true')
    args = parser.parse_args()
    rows = list(consume.rows(args.root,args.sha256,phase='V'))
    if args.current:
        rows = [dict(r,reward=r['current_reward'],category=r['current_category'],repair=r['current_repair'])
                for r in rows]
    print(freeze(args.out,[dict(root=args.sha256,current=args.current,**report(rows,args.partial_recovery))]))
