"""Input-group split revision: no primary spec+initial overlap, before any new training."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import random
from .audit import load,dump,digest
from .data import unique,write_rows,grade

def key(r):return (r['spec'],r['initial'])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('audit',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--prefix',type=Path,required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    audit=json.loads((a.audit/'audit.json').read_text())
    assert digest((a.audit/'visible.jsonl').read_bytes())==audit['visible_sha256']
    rows=[r for r in load(a.audit/'visible.jsonl')if r['candidate']]
    rng=random.Random(20261222)
    stereo=[r for r in rows if r['family']=='stereo_mailbox'];rng.shuffle(stereo)
    held_tasks={'stereo_0_drop_clear','stereo_0_guard_loss','stereo_1_replace_loss','stereo_1_guard_clear'}
    held=[r for r in stereo if r['task']in held_tasks]
    groups=defaultdict(list)
    for r in stereo:
        if r['task']not in held_tasks:groups[r['task']].append(r)
    valid=[];unseen=[];reserved_inputs=set()
    for task,g in sorted(groups.items()):
        keys=sorted({key(r)for r in g},key=lambda x:digest(x[0]+'\0'+x[1]))
        # Hash-only input selection; never consult model behavior.
        for collection,k in [(unseen,keys[0]),(valid,keys[1])]:
            collection.append(next(r for r in g if key(r)==k))
            reserved_inputs.add(k)
    combos=[]
    for task in sorted(held_tasks):
        options=[r for r in held if r['task']==task]
        first=options[0];combos.append(first)
        combos.append(next(r for r in options if key(r)!=key(first)))
    from task_families.sampled_service import contract
    specs={c.name:c.spec()for c in contract.family()}
    cross=[r for r in rows if r['family']=='sampled_service'and r['task']in specs
           and r['spec'].startswith(specs[r['task']])and'one-bit wire named arrived'not in r['spec']]
    rng.shuffle(cross);selected=[]
    for r in cross:
        if key(r)not in {key(s)for s in selected}:selected.append(r)
        if len(selected)==8:break
    assert len(unseen)==len(valid)==len(combos)==len(selected)==8
    reserved_sources={r['source']for r in held+valid+unseen+selected}
    pool=list(unique(r for r in stereo if r['task']not in held_tasks and key(r)not in reserved_inputs
                     and r['source']not in reserved_sources))
    bytask={t:[r for r in pool if r['task']==t]for t in sorted(groups)}
    ordered=[g[i]for i in range(max(map(len,bytask.values())))for g in bytask.values()if i<len(g)]
    train=ordered[:160];assert len(train)>=100,(len(train),'Insufficient genuine targets after isolation')
    memory=train[:8]
    evaluation=[dict(r,stratum=label)for label,g in [('memory',memory),('same_source_unseen',unseen),
                ('unseen_combination',combos),('independent_source',selected)]for r in g]
    primary=[r for r in evaluation if r['stratum']!='memory']
    assert not {key(r)for r in train}&{key(r)for r in valid+primary}
    assert not {r['source']for r in train}&{r['source']for r in valid+primary}
    assert not {r['group']for r in train}&{r['group']for r in selected}
    assert len({key(r)for r in primary})==24
    outputs={}
    for name,g in [('train',train),('valid',valid),('overfit',memory),('evaluation',evaluation)]:
        outputs[name]=write_rows(a.out/(name+'.jsonl'),g)
    with(a.out/'target-rechecks.jsonl').open('x')as f:
        for i,r in enumerate(train+valid+primary):
            check=dict(trial=r['trial'],source=r['source'],
                       terminal=grade(r,r['answer'],a.prefix),heldout=grade(r,r['answer'],a.prefix,'heldout'),
                       initial=grade(r,r['initial'],a.prefix))
            assert check['terminal']['reward']==check['heldout']['reward']==1
            f.write(json.dumps(check)+'\n');f.flush()
            if i%25==0:print('rechecked',i,flush=True)
    manifest=dict(version='t0-audio-repair-2-input-groups',seed=20261222,
      audit=audit['visible_sha256'],counts=dict(train=len(train),valid=8,overfit=8,evaluation=32),files=outputs,
      held_contracts=sorted(held_tasks),train_tasks=Counter(r['task']for r in train),
      unique_train_inputs=len({key(r)for r in train}),unique_train_initials=len({r['initial']for r in train}),
      train_unique_outputs=len({r['source']for r in train}),train_functions=8,
      strata=Counter(r['stratum']for r in evaluation),primary_unique_inputs=24,
      split_assertions=dict(no_primary_input_overlap=True,no_validation_input_overlap=True,
                            no_primary_answer_hash_overlap=True,independent_source_group_disjoint=True),
      evaluation=dict(primary_n=24,decode='greedy',temperature=0,max_new_tokens=512,attempts=1,
                      prompt='messages-v1',grade_roles=['terminal','heldout']),
      caveats=['Within-family contracts still share generator/reference semantics.',
               'Training records are not equally many distinct problem inputs.',
               'Revision1 remains a development result; its same-source unseen label is invalid.',
               'This revision is frozen before new baseline evaluation and both new SFT runs.'],
      recheck_sha256=digest((a.out/'target-rechecks.jsonl').read_bytes()))
    dump(a.out/'manifest.json',manifest);print(json.dumps(manifest),flush=True)

if __name__=='__main__':main()
