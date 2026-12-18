"""Paired launch and truth-table contrasts. A missing submission is never a correct row."""
from . import cells, receiver, named
from .exchange import replay, require, v


def named_row(data):
    row = replay(data)
    cell = cells.generate.Cell(row['kind'])
    require(data['initial']['spec.md']==named.spec(cell), 'Different contract')
    def errors(text):
        raw = named.translate(cell, text.encode())
        if raw is None:
            return None
        bad = named.independent(cell,text)
        require(bad==cells.failures(cell,raw.decode()),'Inconsistent interpretation')
        return bad
    text = data['initial']['decision.json']
    original = errors(text)
    require(original,'No initial error')
    for e in data['trace']:
        if not e['executed']:
            continue
        a = e['action']
        if a['tool']=='edit':
            text = a['content']
        if a['tool']=='test':
            bad = errors(text)
            require(e['observation']['status']==('INVALID' if bad is None else 'FAIL' if bad else 'PASS'),
                    'Public counterexample drift')
    final = errors(data['submission']) if row['submitted'] else None
    require(row['reward']==(None if final is None else int(not final)), 'Changed terminal decision')
    return dict(row, remaining=None if final is None else len(final),
                introduced=None if final is None else len(final-original),
                corrected=None if final is None else len(original-final),
                start_errors=len(original), hints=0, repeated_hints=0)


def paired(rows):
    groups = {}
    for row in rows:
        key = (row['kind'],row['origin'])
        arm = row['arm']
        case = groups.setdefault(key,{})
        require(arm not in case,'Repeated arm')
        case[arm] = row
    require(len(groups)==18 and all(set(d)=={'A','B'} or set(d)=={'A','N'}
                                  for d in groups.values()), 'Incomplete pairs')
    complete = []
    for d in groups.values():
        a = d['A']
        b = d.get('B',d.get('N'))
        require(a['condition']==b.get('parent',b['condition']) and a['limits']==b['limits']
                and a['start_errors']==b['start_errors'], 'Unmatched start')
        if None not in (a['remaining'],b['remaining']):
            complete.append((a,b))
    return dict(paired_valid=len(complete),
                fewer_remaining=sum(b['remaining']<a['remaining'] for a,b in complete),
                more_remaining=sum(b['remaining']>a['remaining'] for a,b in complete),
                fewer_introduced=sum(b['introduced']<a['introduced'] for a,b in complete),
                more_introduced=sum(b['introduced']>a['introduced'] for a,b in complete))


def read_pairs(root, encoded=False):
    slots = list(receiver.assignment())
    plan = list((named.allocation if encoded else cells.pair)(slots))
    require({p.stem for p in root.glob('*.json')}=={s['trial'] for s in plan},'Unplanned cohort')
    seen = set()
    rows = []
    for slot in plan:
        data = v.read(root/(slot['trial']+'.json'))
        require(slot==data['slot'], 'Treatment drift')
        for call in data['calls']:
            key = call['response']['id']
            require(key not in seen, 'Duplicated conversation')
            seen.add(key)
        rows.append(named_row(data) if slot['arm']=='N' else cells.analyze(data))
    return rows


if __name__=='__main__':
    for study in ('pairs','encoding'):
        root = receiver.ROOT/study
        if not root.exists():
            continue
        rows = read_pairs(root,study=='encoding')
        for arm in sorted({r['arm'] for r in rows}):
            print(study,arm,receiver.summary([r for r in rows if r['arm']==arm]))
        print(paired(rows))
