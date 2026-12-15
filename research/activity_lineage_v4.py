"""Cross-window file reuse and review candidates, using only training-side artifacts."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from research.activity_value_v3 import components
from research.trajectory_uses import load_training
from task_families.diagnostics_v3.pool import HOME, ROOT, read, require, sha


def fingerprint(raw):
    # Only integer-array artifacts have a declared whitespace-independent serialization.
    try:
        value = json.loads(raw)
    except ValueError:
        return None
    if type(value) is list and value and all(type(x) is list and all(type(y) is int for y in x) for x in value):
        return sha256(json.dumps(value,separators=(',',':')).encode()).hexdigest()


def family(base):
    kind, = [name for prefix,name in [('a2p_','ahb'),('apb_register_','apb'),('fifo_','fifo'),
             ('axil_to_apb4_','x2p'),('uart_','serial'),('spmi_','serial'),('two_channel_','timing')]
             if base.startswith(prefix)]
    return kind


def records(home):
    index = read(home/'results/inventory.json')
    manifests = {Path(item['manifest']).parent.name:item for item in index['exports']}
    trials = read(home/'results/trials.json')
    by_id = {t['trial']:t for t in trials['rows']}
    require(len(by_id)==trials['total']['starts'],'Duplicate or missing trial')
    seen = set()
    for path in sorted(home.glob('*/results.json')):
        plans = read(home/(path.parent.name+'-plan.json'))['episodes']
        rows = read(path)['rows']
        require(len(rows)==len(plans),'Interrupted group needs separate treatment')
        for plan,row in zip(plans,rows):
            eid = plan['trial_id']
            trial = by_id[eid]
            require(eid==row['trial_id'] and trial['task']==row['task_id']==plan['task_id']
                    and trial['base']==plan['base_task_id'] and trial['final']==row['final_sha256']
                    and eid not in seen and trial['submitted'] and trial['audited'],'Unbound trial')
            seen.add(eid)
            first = plan['initial_sha256']
            digest = trial['final']
            manifest = manifests.get(eid)
            category = 'withheld'
            normal = None
            if manifest:
                f = ROOT/manifest['manifest']
                require(manifest['sha256']==row['manifest_sha256'],'Unknown export')
                data, = load_training(f,manifest['sha256'])
                outcome = data['outcome']
                require(outcome['reward']==trial['reward'] and data['audit']['accepted']
                        and data['episode_id'].endswith(':'+eid) and data['task_id']==trial['task']
                        and data['task_inputs']['initial_artifact']['sha256']==first
                        and data['final_submission']['sha256']==digest
                        and data['task_inputs']['spec']['sha256']==plan['spec_sha256'],
                        'Mismatched training record')
                category = outcome['category']
                if trial['trusted']:
                    require(outcome['valid_submission'] and not outcome['infrastructure']
                            and trial['reward'] in (0,1),'Unexpected label')
                    normal = fingerprint((f.parent/data['final_submission']['file']).read_bytes())
            else:
                require(row.get('visibility') and eid=='av3-e-00','Unexpected missing exchange')
            uses = ['excluded']
            if manifest and trial['trusted']:
                uses = ['correct_delivery' if trial['reward'] else 'failure_research']
                if trial['strict_chain']:
                    require(trial['reward']==1 and 'review_public_fix' in trial['uses'],'Invalid chain')
                    require(any(a['received'] and a['status']=='FAIL' and a['sha256']!=digest
                                and b['received'] and b['status']=='PASS' and b['sha256']==digest
                                and a['action']<b['action'] for a in row['tests'] for b in row['tests']),
                            'Missing delivered failure or verified end state')
                    uses.append('retested_repair')
                if 'public_pass_to_fail' in trial['uses']:
                    uses.append('regression')
            tags = {'base:'+trial['base'], 'family:'+family(trial['base'])}
            if normal:
                tags.add('array:'+normal)
            if manifest and trial['trusted']:
                tags.add('file:'+digest)
            for test in row['tests']:
                if test['status'] in ('PASS','FAIL'):
                    tags.add('file:'+test['sha256'])
            yield dict(trial=eid,base=trial['base'],task=trial['task'],family=family(trial['base']),
                       goal=trial['goal'],condition=row['condition_sha256'],start=first,final=digest,
                       array=normal,category=category,manifest=manifest,reward=trial['reward'],uses=uses,
                       tokens=trial['tokens'],seconds=trial['seconds']),tags
    require(seen==by_id.keys() and manifests.keys()<=seen,'Window incomplete')


def summarize(rows):
    public = [r for r in rows if r['manifest']]
    correct = [r for r in rows if 'correct_delivery' in r['uses']]
    uses = Counter(u for r in rows for u in r['uses'])
    tokens = sum(r['tokens'] for r in rows)
    unique = len({r['final'] for r in correct})
    return dict(starts=len(rows),public=len(public),binary=sum(r['reward'] is not None for r in rows),
                reviewed_public_binary=len(rows)-uses['excluded'],uses=uses,
                successful_bytes=unique,successful_content=len({r['array'] or r['final'] for r in correct}),
                tokens=tokens,seconds=sum(r['seconds'] for r in rows),
                tokens_per_unique_success=round(tokens/unique) if unique else None,
                tokens_per_retested_repair=round(tokens/uses['retested_repair']) if uses['retested_repair'] else None)


def report():
    tags = {}
    rows = []
    homes = [HOME,HOME.parent/'activity-v4']
    sources = {}
    for h in homes:
        plans = [h/(path.parent.name+'-plan.json') for path in sorted(h.glob('*/results.json'))]
        for path in [h/'results/inventory.json',h/'results/trials.json',*plans,*sorted(h.glob('*/results.json'))]:
            sources[str(path.relative_to(ROOT))] = sha(path)
        for row,links in records(h):
            rows.append(row)
            tags[row['trial']] = links
    require(len(rows)==len(tags),'Trial collision')
    by_hash = defaultdict(list)
    for r in rows:
        if 'excluded' not in r['uses']:
            by_hash[r['final']].append(r['trial'])
    # Mark even cross-task byte matches. Never link all empty initial templates.
    reused = {}
    for r in rows:
        if r['start'] in by_hash:
            reused[r['trial']] = by_hash[r['start']]
            tags[r['trial']].add('file:'+r['start'])
    groups = components(tags)
    # Preserve all observations while allowing at most one positive example per byte digest.
    # Rank only within the same file. Avoid counting one implementation as several successes.
    candidates = defaultdict(list)
    for r in rows:
        if 'correct_delivery' in r['uses']:
            candidates[r['final']].append(r)
    selected = [min(items,key=lambda r:('retested_repair' not in r['uses'],r['tokens'],r['trial']))['trial']
                for items in candidates.values()]
    low_usage = [min(items,key=lambda r:(r['tokens'],r['trial']))['trial'] for items in candidates.values()]
    views = {}
    for name,ids in [('fewest_tokens',low_usage), ('retested_first',selected)]:
        subset = [r for r in rows if r['trial'] in ids]
        require(len(subset)==len({r['final'] for r in subset})==len(candidates),'Duplicate review entry')
        views[name] = dict(trials=ids,retained_tokens=sum(r['tokens'] for r in subset),
                           strict_repairs=[r['trial'] for r in subset if 'retested_repair' in r['uses']])
    for n,block in enumerate(groups):
        for r in rows:
            if r['trial'] in block:
                r['block'] = n
    require(len(selected)==len(set(selected)) and all('block' in r for r in rows),'Unbound selection')
    return dict(scope='Activity v3 and v4 only. Conservative split blocks, not independence guarantees. '
                      'No held-out outcomes. Same bytes do not imply same obligations. Costs include failed '
                      'attempts. Content normalization only removes whitespace in integer matrices.',
                source=sha(__file__),inputs=sources,totals=summarize(rows),
                by_family={k:summarize([r for r in rows if r['family']==k]) for k in sorted({r['family'] for r in rows})},
                split_blocks=groups,matching_start_and_final=reused,
                review_views=views,
                selection='Review only. Group identical accepted bytes, prefer a verified public repair, '
                          'then fewer reported tokens and trial ID. Do not split a block across evaluation '
                          'and development. No conclusions about optimization or training.',
                repeated_finals={k:v for k,v in by_hash.items() if len(v)>1},rows=rows)


if __name__=='__main__':
    print(json.dumps(report(),indent=2))
