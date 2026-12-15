"""Admit a repair only after the archived bridge control and an exhaustive local challenge."""
from hashlib import sha256
from pathlib import Path

from environment.ahb_admission_v1 import write_new
from scripts.legacy_family_v3 import plan as family_plan
from .campaign import Grader, replay
from .pins import dependencies
from .sites import DIR, HOME, ROOT, TARGETS, accepts, fixture, choices, read, require, sha

FAMILY = HOME/'family-plan.json'


def controls(key):
    good = fixture(key,True).encode()
    parts = choices(key)
    for i,raw in enumerate(parts):
        ok = raw==good or (key=='002' and b'prdata[target*32+:32]' in raw)
        # Both antecedents are measured, not inferred from a successful final value.
        roles = ['public','heldout','terminal'] if raw in (parts[0],good) else ['terminal']
        for role in roles:
            yield f'choice-{i}-{role}',role,raw,int(ok)
    yield 'scope','public',good+b'\ninitial $finish;\n',None


def design(key, config, legacy, selector):
    deps = dependencies()
    for path in [DIR+'gate.py',DIR+'campaign.py','task_families/legacy_repair_v1/grade.py',
                 'scripts/legacy_score_v1.py','scripts/legacy_material_v1.py']:
        deps[path] = sha(ROOT/path)
    require(read(FAMILY)==family_plan(legacy),'Different frozen campaign')
    return dict(key=key,config=sha(config),legacy=sha(legacy),family=sha(FAMILY),
                selector=sha(selector),sources=deps,window=sha(HOME/'window.json'),
                controls=[dict(label=k,role=r,source=sha256(b).hexdigest(),expected=y)
                          for k,r,b,y in controls(key)],
                scope='One finite site. Real pin checks on every expression. Full fresh frozen campaign '
                      'on every pin-positive terminal input. Reject all out-of-site edits. Public and heldout '
                      'are independent pin variations only. Stop this profile on incomplete or mismatched observations.')


def qualify(plan, original, jobs):
    key = plan['key']
    require(plan['family']==sha(FAMILY) and original['plan']==sha(FAMILY)
            and plan['legacy']==read(FAMILY)['config'] and plan['window']==sha(HOME/'window.json')
            and all(sha(ROOT/n)==digest for n,digest in plan['sources'].items()),'Changed sources')
    pair = original['jobs']
    bad = TARGETS[key][1]
    coverage = pair['reference']['coverage']
    require(set(pair)=={'reference',bad} and pair['reference']['reward']==1 and pair[bad]['reward']==0
            and pair[bad]['failed_case'] and not coverage['missing'] and coverage['required']==coverage['observed']
            and pair[bad]['source']==sha256(fixture(key).encode()).hexdigest()
            and pair['reference']['source']==sha256(fixture(key,True).encode()).hexdigest(),
            'Missing original functional controls')
    expected = list(controls(key))
    require(len(jobs)==len(plan['controls'])==len(expected),'Missing challenge')
    archives = set()
    for (label,role,raw,y),control,row in zip(expected,plan['controls'],jobs):
        digest=sha256(raw).hexdigest()
        require(control==dict(label=label,role=role,source=digest,expected=y)
                and row['source_sha256']==digest and row['goal']==bad and row['evaluation_role']==role
                and row['reward']==y and row['verification_complete']==(y is not None),'Wrong challenge '+label)
        if y is None:
            require(row['category']=='invalid_submission' and 'handoff' not in row and 'campaign' not in row,
                    'Executed forbidden material')
            continue
        pins = row['handoff']
        require(pins['role']==role and pins['source']==digest and pins['checked_edges']==100
                and pins['compile_exit']==pins['simulation_exit']==0
                and pins['reward']==y==int(pins['violations']==0) and pins['archive'] not in archives,
                'Unexpected pin result')
        archives.add(pins['archive'])
        if key=='003' and digest==pair[bad]['source']:
            require(pins['premature_accepts']>0,'No early acceptance')
        require(('campaign' in row)==(role=='terminal' and y==1),'Missing independent evaluation')
        if 'campaign' in row:
            full = row['campaign']
            require(full['source']==digest and full['cases']==pair['reference']['cases']
                    and full['checked']>0 and full['suite']!=pair['reference']['suite']
                    and full['cross']==coverage['required'],'Missing fresh coverage')


def launch(key, folder, workspace, config, legacy, selector, before):
    plan_file = HOME/('site-'+key+'-pin2-plan.json')
    plan = design(key,config,legacy,selector)
    require(read(plan_file)==plan,'Unfrozen challenge')
    proof = HOME/('family-'+key+'.json')
    grader = Grader(key,workspace,config,legacy,read(selector))
    folder.mkdir(parents=True,exist_ok=True)
    jobs = []
    for label,role,raw,y in controls(key):
        dest = folder/label
        if not dest.exists():
            before(2)
            src = folder/(label+'.sv')
            with src.open('xb') as stream:
                stream.write(raw)
            grader.grade(src,dest,role)
        result = replay(grader,dest,role,sha256(raw).hexdigest())
        print(key,label,result['reward'],flush=True)
        require(result['reward']==y,'Unexpected result '+label)
        jobs.append(result)
    qualify(plan,read(proof),jobs)
    return dict(plan=sha(plan_file),original=sha(proof),jobs=jobs)
