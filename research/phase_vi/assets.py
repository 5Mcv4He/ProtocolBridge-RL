"""Local content-addressed catalog. Keep code, observations and evidence separate."""

from hashlib import sha256
from pathlib import Path
import argparse
import json
import sqlite3

from research.phase_v import registry


SCHEMAS = ('public-observation-1','public-dispatch-stop-1','transport-stop-v1','cross-model-tools-v1',
           'public-simulation-interruption-v1','revision-study-v1','truncated-call-1','public-stop-1',
           'reservation-stop-1','truncated-before-test-2','interrupted-pin-map-1','site-stop-1',
           'field-observation-stop-1','storage-stop-1','truncated-scope-1','timeout-scope-1')


def pin(text):
    return sha256(text.encode()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def documents(root):
    for f in sorted(root.rglob('*.json*')):
        if f.suffix not in ('.json', '.jsonl') or f.is_symlink():
            continue
        with f.open(encoding='utf8') as stream:
            if f.suffix == '.json':
                head = stream.read(1024)
                if not any(k in head for k in SCHEMAS):
                    continue
                stream.seek(0)
                lines = [stream.read()]
            else:
                lines = stream
            for number, line in enumerate(lines, 1):
                if any(k in line for k in SCHEMAS):
                    d = json.loads(line)
                    if isinstance(d, dict) and d.get('schema') in SCHEMAS:
                        yield f, number, d


def revisions(doc):
    file = doc['task']['deliverable']
    if file in doc['initial']:
        yield 'initial', 0, doc['initial'][file], doc.get('slot',{}).get('initial')
    for i, event in enumerate(doc['trace'], 1):
        action = event['action']
        if event['executed'] and action['tool'] == 'edit':
            yield ('edit',event.get('action_index',i),action['content'],
                   event['observation']['source_sha256'])
    if 'submission' in doc:
        yield 'submission', len(doc['trace'])+1, doc['submission'], doc['audit']['source']


def schema(db):
    db.executescript("""
    create table blob(sha text primary key, content text not null);
    create table session(id text primary key, stage, trial, family, task, contract, model,
        filename, reward, submitted, lineage, verifier, locator, line, doc);
    create table revision(id references session, kind, step, sha references blob,
        primary key(id,kind,step));
    create index reuse on revision(sha);
    """)


def build(db, root):
    schema(db)
    for group in registry.batches(latest=True)[1]:
        source=registry.ROOT/group["file"]
        require(sha256(source.read_bytes()).hexdigest()==group["sha256"],"Archive pin mismatch")
    known = {r['trial']:r for r in registry.query(latest=True)}
    total = len(known)
    for f,line,d in documents(root):
        stage = f.relative_to(root).parts[0]
        s,t,a = d.get('slot',d),d['task'],d.get('audit',{})
        if not a:
            require('submission' not in d and not d.get('submitted'), 'Unmapped outcome')
            a=dict(reward=None,submitted=False)
        trial = s['trial']
        key = stage+'/'+trial
        info = known.pop(trial) if stage=='phase-v' else {}
        if info:
            registry.check(info,d)
        task = t['task_id']
        doc = pin(json.dumps(d,sort_keys=True))
        db.execute('insert into session values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (key,stage,trial,info.get('family',s.get('kind')),task,s.get('spec') or pin(d['initial']['spec.md']),d.get('model',d.get('requested')),
                    t['deliverable'],a['reward'],int(a['submitted']),info.get('joint'),s.get('verifier'),
                    f.as_posix(),line,doc))
        last = None
        for kind,i,src,expected in revisions(d):
            h = pin(src)
            require(h == expected or (kind=='initial' and not expected),f'{key} {kind} hash mismatch')
            if kind=='submission':
                require(last==h,f'{key} delivery differs from final file')
            db.execute('insert or ignore into blob values (?,?)',(h,src))
            db.execute('insert into revision values (?,?,?,?)',(key,kind,i,h))
            last = h
    require(not known, 'Missing Phase V transcripts')
    print('Phase V authenticated', total)
    from research.phase_iv5.inventory import HISTORY, history
    for item in history():
        phase=item['phase']
        if phase=='exception':
            f=HISTORY/'index.json'
            doc=pin(json.dumps(item['evidence'],sort_keys=True))
        elif phase!='exchange':
            if db.execute("select 1 from session where stage='cross-model-v1' and trial=?",
                          (item['trial'],)).fetchone():
                continue
            path,doc=item['evidence']
            f=Path(path)
            require(pin(f.read_text())==doc and json.loads(f.read_bytes())['schema']=='pre-send-budget-stop-v1',
                    'Unclassified historical gap')
            phase='pre-send'
        else:
            continue
        db.execute('insert into session(id,stage,trial,locator,doc) values(?,?,?,?,?)',
                   (phase+'/'+item['trial'],phase,item['trial'],f.as_posix(),doc))
    frozen=HISTORY/'history.jsonl'
    for line,row in enumerate(frozen.read_text().splitlines(),1):
        r=json.loads(row)
        db.execute('insert into session values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   ('legacy/'+r['episode'],'legacy',r['episode'],None,r['task'],r['spec'],
                    r['model'],None,r['reward'],None,None,None,frozen.as_posix(),line,pin(row)))


def summary(db):
    return dict(stages=db.execute('select stage,count(*),sum(submitted),count(distinct task),'
                'count(distinct contract) from session group by stage').fetchall(),
                versions=db.execute('select kind,count(*),count(distinct sha) from revision group by kind').fetchall(),
                rtl=db.execute("select kind,count(*),count(distinct sha) from revision join session using(id) "
                               "where filename glob '*.sv' or filename glob '*.v' group by kind").fetchall(),
                sources=db.execute('select count(*) from blob').fetchone()[0])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('db',type=Path)
    args = cli.parse_args()
    work = args.db.with_suffix('.building')
    require(not args.db.exists() and not work.exists(), 'Use a fresh output')
    with sqlite3.connect(work) as db:
        build(db,Path('experiments'))
        print(json.dumps(summary(db)))
    db.close()
    work.rename(args.db)
