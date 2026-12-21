"""Shared formatting/grading; legacy target-only split retained for incident reproduction."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import tempfile
from .audit import digest, dump, load

SYSTEM = 'You implement and repair digital hardware. Follow the supplied contract exactly. Return only the complete requested file contents, without Markdown or explanation.'

def messages(row, answer=False):
    result = [dict(role='system', content=SYSTEM), dict(role='user',content=(
        row['spec']+'\n\nCurrent '+row['file']+':\n'+row['initial']+
        '\n\nReturn the complete repaired '+row['file']+' only.'))]
    if answer:
        result.append(dict(role='assistant',content=row['answer'].strip()))
    return result

def grader(row, prefix):
    if row['family'] == 'stereo_mailbox':
        from task_families.stereo_ingress import contract, check
        c = next(c for c in contract.ports() if c.name == row['task'])
        assert row['spec'] == c.spec()
        return check.Grader(c, prefix)
    if row['family'] == 'sampled_service':
        from task_families.sampled_service import contract, verify
        c = next(c for c in contract.family() if c.name == row['task'])
        assert row['spec'].startswith(c.spec()) and 'one-bit wire named arrived' not in row['spec']
        return verify.Grader(c, prefix)
    raise ValueError('Unqualified task family')

def grade(row, content, prefix, role='terminal'):
    with tempfile.TemporaryDirectory(prefix='t0-grade-') as tmp:
        path = Path(tmp)/row['file']
        path.write_text(content)
        return grader(row, prefix).evaluate(path, role)

def write_rows(path, rows):
    with path.open('x') as f:
        for row in rows:
            f.write(json.dumps(row,ensure_ascii=False)+'\n')
    return digest(path.read_bytes())

def validate_input_split(root):
    """Independently recheck artifacts, counts and problem-input isolation at consumption."""
    manifest=json.loads((Path(root)/'manifest.json').read_text())
    for name in ('train','valid','evaluation'):
        assert digest((Path(root)/(name+'.jsonl')).read_bytes())==manifest['files'][name]
    collections={name:list(load(Path(root)/(name+'.jsonl')))for name in ('train','valid','evaluation')}
    for name,items in collections.items():
        assert len(items)==manifest['counts'][name]
    train=collections['train'];valid=collections['valid']
    primary=[r for r in collections['evaluation']if r['stratum']!='memory']
    identity=lambda r:(r['spec'],r['initial'])
    assert not {identity(r)for r in train}&{identity(r)for r in primary+valid},'Exact problem-input leakage'
    assert not {r['source']for r in train}&{r['source']for r in primary+valid},'Exact target leakage'
    assert len({identity(r)for r in primary})==manifest['evaluation']['primary_n']
    cross=[r for r in primary if r['stratum']=='independent_source']
    assert not {r['group']for r in train}&{r['group']for r in cross},'Engineering-source linkage'
    return dict(train=len(train),unique_train_inputs=len({identity(r)for r in train}),
                primary=len(primary),primary_unique_inputs=len({identity(r)for r in primary}))

def unique(rows):
    seen=set()
    for row in rows:
        key=row['source']
        if key not in seen:
            seen.add(key)
            yield row

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('audit',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--prefix',type=Path,required=True)
    p.add_argument('--legacy-target-split',action='store_true')
    a=p.parse_args()
    if not a.legacy_target_split:
        p.error('The legacy target-only split leaks identical problem inputs. Use research.phase_t0.strict_data.')
    a.out.mkdir(parents=True,exist_ok=False)
    audit=json.loads((a.audit/'audit.json').read_text())
    assert digest((a.audit/'visible.jsonl').read_bytes())==audit['visible_sha256']
    rows=[r for r in load(a.audit/'visible.jsonl') if r['candidate']]
    rng=random.Random(20261221)
    stereo=[r for r in rows if r['family']=='stereo_mailbox']
    rng.shuffle(stereo)
    # Four complete contracts held out; neither their specs nor any linked artifact is used for training.
    held_tasks={'stereo_0_drop_clear','stereo_0_guard_loss',
                'stereo_1_replace_loss','stereo_1_guard_clear'}
    held=[r for r in stereo if r['task'] in held_tasks]
    held_sources={r['source'] for r in held}
    pool=list(unique(r for r in stereo if r['task'] not in held_tasks and r['source'] not in held_sources))
    # Balanced round-robin before the fixed random ordering.
    bytask={t:[r for r in pool if r['task']==t] for t in sorted({r['task'] for r in pool})}
    ordered=[q[i] for i in range(max(map(len,bytask.values()))) for q in bytask.values() if i<len(q)]
    train=ordered[:160]
    val=ordered[160:168]
    unseen=ordered[168:176]
    assert len(train)==160 and len(val)==len(unseen)==8
    combos=[next(r for r in held if r['task']==t and r['initial']!=r['answer']) for t in sorted(held_tasks)]
    for t in sorted(held_tasks):
        combos.append(next(r for r in held if r['task']==t and r['initial']!=combos[sorted(held_tasks).index(t)]['initial']))
    from task_families.sampled_service import contract
    specs={c.name:c.spec() for c in contract.family()}
    cross=[r for r in rows if r['family']=='sampled_service' and r['task'] in specs
           and r['spec'].startswith(specs[r['task']]) and 'one-bit wire named arrived' not in r['spec']]
    rng.shuffle(cross)
    selected=[]
    for r in cross:
        if (r['task'],r['initial']) not in {(s['task'],s['initial'])for s in selected}:
            selected.append(r)
        if len(selected)==8: break
    assert len(selected)==8 and all(r['group']!='stereo_mailbox'for r in selected)
    memory=train[:8]
    evaluation=[dict(r,stratum=label) for label,group in
                [('memory',memory),('same_source_unseen',unseen),('unseen_combination',combos),
                 ('independent_source',selected)] for r in group]
    assert len(evaluation)==32
    assert not ({r['source']for r in train}&{r['source']for r in val+unseen+combos+selected})
    checks=[]
    # Independent terminal and reserved execution for every selected training target.
    with (a.out/'target-rechecks.jsonl').open('x')as f:
        for i,r in enumerate(train+val+unseen+combos+selected):
            check=dict(trial=r['trial'],source=r['source'],
                       terminal=grade(r,r['answer'],a.prefix),
                       heldout=grade(r,r['answer'],a.prefix,'heldout'))
            f.write(json.dumps(check)+'\n');f.flush()
            assert check['terminal']['reward']==check['heldout']['reward']==1,(r['trial'],'target rejected')
            checks.append(check)
            if i%20==0: print('verified',i,flush=True)
    # Only visible complete examples are written to training datasets; no recheck details are embedded.
    outputs={}
    for name,values in [('train',train),('valid',val),('overfit',memory),('evaluation',evaluation)]:
        outputs[name]=write_rows(a.out/(name+'.jsonl'),values)
    state=dict(version='t0-audio-repair-1',seed=20261221,audit=audit['visible_sha256'],
               baseline='88ca4e34fd2843077c9e91717e08f7e90539b898',
               counts=dict(train=len(train),valid=len(val),evaluation=32,overfit=8),
               files=outputs,held_contracts=sorted(held_tasks),train_tasks=Counter(r['task']for r in train),
               strata=Counter(r['stratum']for r in evaluation),
               caveats=['Within-family splits share generator and reference semantics.',
                        'Only independent_source is a distinct engineering source.',
                        'Memory is not part of the independent 24-task primary denominator.',
                        'All evaluation tasks were historically public; no pretraining decontamination claim.'],
               evaluation=dict(primary_n=24,decode='greedy',temperature=0,max_new_tokens=512,
                               attempts=1,prompt='messages-v1',grade_roles=['terminal','heldout']),
               recheck_sha256=digest((a.out/'target-rechecks.jsonl').read_bytes()))
    dump(a.out/'manifest.json',state)
    print(json.dumps(state),flush=True)

if __name__=='__main__': main()
