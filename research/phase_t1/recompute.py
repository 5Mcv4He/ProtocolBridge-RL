"""Standard-library recomputation from public, per-case numeric records."""
import argparse
from collections import Counter,defaultdict
import csv
import json
import math
from pathlib import Path
import random
from statistics import mean,pstdev


def read(root,name):
    with (root/(name+'.csv')).open() as f:
        return list(csv.DictReader(f))


def groups(data,key):
    pools=defaultdict(list)
    for x in data:
        pools[x[key]].append(x)
    return pools


def tally(data):
    def count(k):
        return sum(int(x[k] or 0) for x in data)
    valid=[x for x in data if x['reward']!='']
    for x in data:
        assert (x['reward']!='')==(x['executable']=='1')
        if x['reward']!='':
            assert (x['reward']=='1')==(int(x['errors'])==0)
            if x['new_errors']:
                assert int(x['original'])-int(x['eliminated'])+int(x['new_errors'])==int(x['errors'])
    return dict(n=len(data),correct=count('reward'),delivered=count('delivered'),legal=count('syntax'),
          compiled=count('compiled'),valid=len(valid),cap=count('cap'),timeout=count('timeout'),
          tokens=count('length'),copied=count('output_seen'),correct_training_string=sum(x['output_seen']=='1' and x['reward']=='1' for x in valid),
          memorized_input=count('prompt_seen'),
          contract_seen=count('contract_seen'),valid_rows=sum(int(x['total'])for x in valid),
          wrong_rows=count('errors'),edge_rows=count('boundary'),edge_errors=count('boundary_errors'),
          old=count('original'),eliminated=count('eliminated'),regressed=count('new_errors'),
          regressible=sum(int(x['total'])-int(x['original'])for x in valid if x['original']),
          some_regression=sum(int(x['new_errors'] or 0)>0 for x in valid))


def population(data):
    return [x for x in data if x['level']!='G0']


def passed(x):
    return int(x['reward']=='1')


def describe(panel,data):
    g=population(data)
    result=dict(overall=tally(g),levels={k:tally(v)for k,v in groups(data,'level').items()},
                objects={k:tally(v) for k,v in groups(g,'obj').items()})
    if panel in ('pairs','orth'):
        pairs=[(x,y)for x,y in zip(g[::2],g[1::2],strict=True)]
        assert all(x['obj']==y['obj'] and x['contract']!=y['contract'] for x,y in pairs)
        result['pairs']=dict(n=len(pairs),same=sum(x['text_id']==y['text_id'] for x,y in pairs),
            both=sum(passed(x)*passed(y)for x,y in pairs))
    if panel=='blocked':
        result['multi']=sum(x['correct']>1 for x in result['objects'].values())
    if panel in ('history','legacy'):
        result['forms']={k:tally(v)for k,v in groups(g,'form').items()}
    if panel=='development':
        result['exact_train']=tally([x for x in data if x['prompt_seen']=='1'])
    for k,levels in [('rules',('G1','G3')),('cross',('G5','G6')),('repair',('G1','G2','G3'))]:
        subset=[x for x in g if x['level'] in levels]
        if subset:
            result[k]=tally(subset)
    return result


def compare(by_run,left,right,cluster='obj',draws=4000):
    """Paired difference right minus left. Cluster-resample after averaging initialization seeds."""
    scores=defaultdict(list)
    seed_diffs=[]
    wins=losses=total=0
    for a,b in zip(left,right,strict=True):
        pairs=list(zip(population(by_run[a]),population(by_run[b]),strict=True))
        differences=[]
        for x,y in pairs:
            assert all(x[k]==y[k]for k in ('i','level','obj','contract','form'))
            v=passed(y)-passed(x)
            differences.append(v)
            wins+=v==1
            losses+=v==-1
            total+=1
            scores[x[cluster]].append(v)
        seed_diffs.append(sum(differences))
    sums=[(sum(g),len(g))for g in scores.values()]
    rng=random.Random(1729)
    boot=[]
    for _ in range(draws):
        sample=rng.choices(sums,k=len(sums))
        boot.append(sum(r[0]for r in sample)/sum(r[1]for r in sample))
    boot.sort()
    return dict(left=left,right=right,clusters=len(sums),improved=wins,regressed=losses,
                paired_observations=total,seed_changes=seed_diffs,delta=(wins-losses)/total,
                cluster=cluster,interval=[boot[int(draws*p)]for p in (.025,.975)])


def costs(root):
    curves=groups(read(root,'curves'),'run')
    states=groups(read(root,'checkpoints'),'run')
    costs={r['run']:r for r in read(root,'resources')}
    fits={}
    for r in read(root,'training'):
        name=r['run']
        g=curves[name]
        s=states[name]
        for k,key in [('n','steps'),('tokens','tokens'),('labels','answers')]:
            assert sum(int(x[k])for x in g)==int(r[key])
        assert int(s[-1]['step'])-int(s[0]['step'])==int(r['steps'])
        assert s[0]['adapters']!=s[-1]['adapters'] and float(s[-1]['from_start'])>0
        avg=sum(float(x['loss'])*int(x['n'])for x in g)/int(r['steps'])
        assert math.isclose(avg,float(r['loss']))
        t=float(r['active_s'])
        fits[name]=dict(steps=int(r['steps']),changed=int(r['nonzero']),tokens=int(r['tokens']),
            answers=int(r['answers']),tps=int(r['tokens'])/t,supervised_tps=int(r['answers'])/t,
            wall=float(costs[name]['wall_s']),peak=int(costs[name]['mlx']),start=float(s[0]['valid']),
            valid=float(s[-1]['valid']),loss=avg)
    return fits


def online(root):
    by_group=groups(read(root,'groups'),'run')
    samples=groups(read(root,'samples'),'run')
    result={}
    for entry in read(root,'online'):
        name=entry['run']
        groups0=by_group[name]
        draws=groups(samples[name],'group')
        assert len(samples[name])==int(entry['samples'])==4*len(groups0)
        last=entry['start']
        updates=0
        graded=0
        blocks=defaultdict(Counter)
        for j,g in enumerate(groups0):
            assert last==g['before'] and int(g['group'])==j
            group=draws[str(j)]
            assert len(group)==4
            values=[]
            b=blocks[j//48]
            for x in group:
                b['samples']+=1
                assert abs(float(x['nll'])+float(x['mean_logp']))<.08
                if x['reward']=='':
                    b['null']+=1
                    assert x['value']==x['adv']==''
                    continue
                v=int(x['reward'])
                assert v==int(int(x['errors'])==0)
                b['pass']+=v
                b['wrong']+=1-v
                b['boundary_misses']+=int(x['boundary_errors'])>0
                if name in ('o1-dense','o1-smoke','o1-proof'):
                    v=.5*v+.5-.25*(int(x['errors'])/int(x['total'])+int(x['boundary_errors'])/int(x['boundary']))
                assert math.isclose(v,float(x['value']),abs_tol=1e-8)
                b['value_sum']+=v
                values.append(v)
            graded+=len(values)
            assert len(values)==int(g['valid'])
            assert bool(int(g['eligible']))==(len(set(values))>1)
            if not int(g['eligible']):
                b['null_groups' if not values else 'singleton' if len(values)==1 else 'uniform']+=1
            else:
                b['mixed']+=1
            objective=0
            for x in group:
                if not x['value'] or len(values)<2:
                    assert not x['adv']
                    continue
                coeff=1 if name=='o1-mean' else len(values)/(len(values)-1)
                a=coeff*(float(x['value'])-mean(values))
                assert math.isclose(a,float(x['adv']),abs_tol=1e-8)
                objective+=a*float(x['nll'])/len(values)
            assert abs(objective-float(g['observed_objective']))<1e-6
            if g['grad_l2']:
                updates+=1
                assert abs(objective-float(g['loss']))<1e-4
                assert abs(min(1.,float(g['grad_l2']))-float(g['clipped_l2']))<1e-5
            assert int(g['step'])==updates
            assert (last!=g['after'])==(float(g['delta_l2'])>0)
            b['changed']+=last!=g['after']
            last=g['after']
        assert last==entry['final'] and int(entry['steps'])==updates
        assert int(entry['nonzero'])==sum(x['changed']for x in blocks.values())
        result[name]=dict(draws=len(samples[name]),graded=graded,updates=updates,blocks=blocks,
                          totals=sum(blocks.values(),Counter()))
    return result


def planned(report,by_run,key):
    seeds=(21,22,23)
    def effect(tag,left,right,keep=None):
        if all(n in by_run for n in left+right):
            data=by_run if keep is None else {n:[x for x in by_run[n] if keep(x)] for n in set(left+right)}
            report['effects'][key+'-'+tag]=compare(data,left,right)
    if key in ('final','blocked','native','development'):
        prefix={'final':'f-','blocked':'b-','native':'n-','development':''}[key]
        warm=prefix+'canonical-15-21'+('-s96' if not prefix else '')
        def continuation(method):
            return prefix+'o1-'+method+('' if prefix else '-s96' if method=='continue' else '-g192')
        for method in ('strict','mean','dense','continue'):
            effect('warm-'+method,[warm],[continuation(method)])
        for a,b in [('strict','dense'),('strict','mean'),('continue','dense'),('continue','strict')]:
            effect('o1-'+a+'-'+b,[continuation(a)],[continuation(b)])
    if key in ('final','blocked','development','orth','pairs'):
        prefix={'final':'f-','blocked':'b-'}.get(key,'')
        suffix={'development':'-s288','orth':'-s288-orth','pairs':'-s288-pairs'}.get(key,'')
        a,b=[[f'{prefix}r2-{arm}-{i}{suffix}'for i in seeds]for arm in ('canonical','neutral')]
        effect('long-canonical-neutral',a,b)
        if key in ('final','blocked'):
            effect('long-unseen-rules',a,b,lambda x:x['level'] in ('G1','G3'))
            effect('long-other-objects',a,b,lambda x:x['level'] in ('G5','G6'))
    if key in ('development','final'):
        def arm(name):
            return [(('f-' if key=='final' else '')+name+f'-15-{i}'+
                   ('-s96' if key=='development' else ''))for i in seeds]
        effect('fixed-pool-mixed',arm('fixed-a')+arm('fixed-b'),arm('mixed')*2)
        effect('repairs-crossed-aligned',arm('crossed'),arm('aligned'),lambda x:x['level'] in ('G1','G2','G3'))
        for a,b in [('low24','canonical'),('mid48','fourbugs'),('mid48','twoforms'),('fourbugs','canonical')]:
            effect('rules-'+a+'-'+b,arm(a),arm(b),lambda x:x['level'] in ('G1','G3'))


def matched(root):
    """Descriptive contrast. Follow blocked.build's first occurrence rule, retaining failures."""
    original=groups(read(root,'cases-final'),'run')
    shared=groups(read(root,'cases-blocked'),'run')
    table={}
    for name,g in shared.items():
        rows=original['f-'+name[2:]]
        by_contract=groups(rows,'contract')
        base=[by_contract[x['contract']][0] for x in g]
        assert len({x['contract'] for x in g})==len(g)==124
        assert all((a['level'],a['obj'])==(b['level'],b['obj']) for a,b in zip(base,g,strict=True))
        scores={}
        for tag,levels in [('known_objects',('G1','G3')),('other_objects',('G5','G6'))]:
            pairs=[(passed(x),passed(y)) for x,y in zip(base,g,strict=True) if y['level'] in levels]
            scores[tag]=dict(n=len(pairs),original=sum(x for x,y in pairs),shared=sum(y for x,y in pairs),
                             gained=sum(x<y for x,y in pairs),lost=sum(x>y for x,y in pairs))
        table[name[2:]]=scores
    return table


def summarize(root):
    report=dict(training=costs(root),panels={},effects={})
    if all((root/f'cases-{x}.csv').exists() for x in ('final','blocked')):
        report['matched']=matched(root)
    if (root/'online.csv').exists():
        report['online']=online(root)
    meta={x['run']:x for x in read(root,'evaluation')}
    for f in sorted(root.glob('cases-*.csv')):
        key=f.stem[6:]
        by_run=groups(read(root,f.stem),'run')
        results={}
        for name,g in by_run.items():
            assert len(g)==int(meta[name]['n'])
            assert sum(int(x['length'])for x in g)==int(meta[name]['generated_tokens'])
            assert [int(x['i'])for x in g]==list(range(len(g)))
            results[name]=describe(key,g)
        report['panels'][key]=results
        planned(report,by_run,key)
        if key=='legacy' and (root/'legacy-links.csv').exists():
            links=read(root,'legacy-links')
            for name,g in by_run.items():
                assert len(links)==len(g)
                subset=[x for x,y in zip(g,links,strict=True) if y['parent_shared']==y['earlier_start_shared']=='0']
                results[name]['distinct_upstream']={k:tally(v) for k,v in groups(subset,'form').items()}
        if key not in ('final','blocked','development','history','legacy','rewritten'):
            continue
        def runs(arm):
            if key=='legacy':
                return [f'legacy-{arm}-{i}' for i in (21,22,23)]
            if key=='history':
                return [f'h1-{arm}-{i}-s112' for i in (21,22,23)]
            return [dict(final='f-',blocked='b-',development='',rewritten='')[key]+arm+f'-15-{i}'+
                    ('-s96' if key=='development' else '-rewritten' if key=='rewritten' else '')for i in (21,22,23)]
        contrasts=[('repair',x)for x in ('reference','feedback','design')] if key in ('history','legacy') else [
             ('canonical',arm)for arm in ('mixed','fixed-a','fixed-b','low24','mid48','low24multi',
                 'dedup','format','easyfirst','hardfirst','hybrid','shared')]+[('low24','low24multi'),('mid48','fourbugs'),('mid48','twoforms'),('crossed','aligned')]
        for a,b in contrasts:
            left,right=runs(a),runs(b)
            if all(x in by_run for x in left+right):
                report['effects'][key+'-'+a+'-'+b]=compare(by_run,left,right,'contract' if key in ('history','legacy') else 'obj')
    assert set(meta)=={name for panel in report['panels'].values()for name in panel}
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('tables',type=Path)
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    summary=summarize(a.tables)
    for panel,items in summary['panels'].items():
        for name,k in items.items():
            x=k['overall']
            print(panel,name,x['correct'],'/',x['n'],'valid',x['valid'])
    if a.out:
        with a.out.open('x') as stream:
            json.dump(summary,stream,indent=2)
