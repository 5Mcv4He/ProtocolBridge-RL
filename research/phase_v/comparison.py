"""Compare complete Quick or Standard panels. Only trusted operators read session folders."""
from argparse import ArgumentParser
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean

from research.phase_iv6.coverage import read,digest,require,freeze
from research.phase_iv6.stability import repeats
from . import consume,reference,suite,revision,panel_receipts


def valid_result(row):
    reward = row['reward']
    return (type(row['submitted']) is bool and
            (reward is None or (row['submitted'] and type(reward) is int and reward in (0,1))))


def read_panel(root,items,model,prefix=None,recheck=None,*,channels=False,boundaries=False):
    """Local operator files, not proof of service identity. No network or missing-slot retries."""
    from . import boundary_release, channel_release
    layer = channel_release if channels else boundary_release if boundaries else None
    require(model.strip() and root.is_dir(),'Missing service label or results')
    seen, models = set(), set()
    if recheck:
        recheck.mkdir(parents=True)
    for item,slot in suite.schedule(items):
        trial = slot['trial']
        folder = root/trial
        plan = json.loads((folder/'plan.json').read_bytes())
        require(plan==dict(slot=dict(item['slot'],trial='custom-'+item['key']),enrollment=suite.PIN),
                'Different experiment plan')
        row = consume.single(read(folder/'current.jsonl'))
        require(row.get('assessment')==(layer.gate.VERSION if layer else None),
                'Different assessment protocol')
        stop = json.loads((folder/'stop.json').read_bytes())
        require(item['key']==row['key'] and valid_result(row)
                and row['submitted'] is stop['submitted'],'Wrong submission')
        calls = panel_receipts.receipts(folder,seen,models)
        raw_grade = panel_receipts.replay(folder,item,calls)
        panel_receipts.verdict(item,raw_grade,row,boundaries,channels)
        if row['submitted']:
            src = folder/'session/submission'/item['file']
            require(digest(src)==row['source'],'Submitted bytes changed')
            if recheck:
                raw = suite.evaluate(item,src,recheck/trial,prefix)
                check = layer.apply if layer else revision.apply
                checked = check(slot,src,raw,prefix)
                require(checked['source']==row['source'] and checked['reward']==row['reward']
                        and checked['category']==row['category']
                        and checked.get('boundary_check')==row.get('boundary_check')
                        and checked.get('channel_check')==row.get('channel_check'),
                        'Independent score mismatch')
        yield dict(row,trial=trial,config=item['config'],model=model,provider='operator',
                   returned_model=next(iter(models)),requests=len(calls))


def response_audit(rows):
    labels = {r['returned_model'] for r in rows}
    require(len(labels)==1,'Missing or mixed response model')
    return dict(returned_model=labels.pop(),unique_responses=sum(r['requests'] for r in rows))


def summarize(rows,items):
    expected = {slot['trial']:item for item,slot in suite.schedule(items)}
    by = defaultdict(list)
    for r in rows:
        require(r['trial'] in expected,'Unknown or duplicate slot')
        item = expected.pop(r['trial'])
        require(item['config']==r['config'] and valid_result(r),'Misaligned result')
        by[r['config']].append(r)
    require(not expected and len({(r['provider'],r['model']) for r in rows})==1,
            'Missing slots or mixed service')
    def stats(group):
        n = len(group)
        hits = sum(r['reward']==1 for r in group)
        binary = sum(r['reward'] is not None for r in group)
        return dict(starts=n,success=hits,submitted=sum(r['submitted'] for r in group),
                    binary=binary,null=n-binary,per_start=hits/n,per_binary=hits/binary if binary else None)
    return dict(model=rows[0]['model'],totals=stats(rows),repeat=repeats(rows),
                configs={k:stats(v) for k,v in by.items()})


def compare(a,b,items):
    first,second = (summarize(data,items) for data in (a,b))
    def delta(item):
        k = item['config']
        return second['configs'][k]['per_start']-first['configs'][k]['per_start']
    weighted = {}
    for attr in ('domain','family','engineering_object','group','activity','origin','file'):
        groups = defaultdict(list)
        for i in items:
            groups[i[attr]].append(delta(i))
        effect = {k:mean(g) for k,g in groups.items()}
        weighted[attr] = dict(equal=mean(effect.values()),groups=effect)
    return dict(panel=suite.PIN,baseline=first,candidate=second,delta_per_start=mean(map(delta,items)),
                changes=weighted)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('sessions',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--model',required=True)
    cli.add_argument('--quick',action='store_true')
    cli.add_argument('--prefix',type=Path)
    cli.add_argument('--recheck',type=Path,help='Fresh directory for open rescoring')
    cli.add_argument('--channels',action='store_true',help='Use channel-change-v5')
    cli.add_argument('--boundaries',action='store_true',help='Require control-boundaries-v4 sessions')
    args = cli.parse_args()
    items = suite.roster(args.quick)
    keys = {i['config'] for i in items}
    current = [r for r in reference.load(channels=args.channels)[1] if r['config'] in keys]
    other = list(read_panel(args.sessions,items,args.model,args.prefix,args.recheck,boundaries=args.boundaries,channels=args.channels))
    report = compare(current,other,items)
    if args.boundaries or args.channels:
        from . import boundary_checks, channel_change
        report['assessment'] = channel_change.VERSION if args.channels else boundary_checks.VERSION
        report['response_audit'] = response_audit(other)
    print(freeze(args.out,[report]))
