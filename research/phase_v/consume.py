"""Read the joint product, or recover one public Phase V transcript from a pinned build."""
from argparse import ArgumentParser
import json
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import require, read, digest


def authenticated(path, pin):
    require(path.is_file() and digest(path)==pin, 'Unexpected '+path.name)
    return read(path)


def single(rows):
    result, = rows
    return result


def rows(root, pin, **filters):
    summary = single(authenticated(root/'summary.jsonl',pin))
    def table(key):
        return authenticated(root/(key+'.jsonl'),summary['files'][key])
    for record,uses in zip(table('ledger'),table('eligibility'),strict=True):
        require(all(record.get(k)==uses[k] for k in ('trial','source','joint','phase')),
                'Eligibility mismatch')
        item = dict(record,eligibility=uses)
        if all(item.get(k)==v for k,v in filters.items()):
            yield item


def trace(root, pin, trial, development, formal=None, extra=None):
    item = single(rows(root,pin,trial=trial))
    require(item['phase']=='V','See legacy readers for historical traces')
    scope = single(authenticated(root/'summary.jsonl',pin))['scope']
    if item['study_role']=='repeat':
        require(extra is not None and scope['extra'],'Supply the repeat manifest')
        folder = extra.parent
        manifest = authenticated(extra,scope['extra'])
    elif item['study_role']=='standard':
        require(formal is not None and scope['formal'],'Supply the formal manifest')
        folder = formal.parent
        manifest = authenticated(formal,scope['formal'])
    else:
        folder = development.parent
        if item['study_role']=='calibration':
            from .consolidate import PANELS
            stem = item['component']
            folder = folder.parent/'calibration'
            manifest = authenticated(folder/(stem+'-12.jsonl'),
                                     single(h for b,h in PANELS if b.stem==stem))
        else:
            ref = single(r for r in authenticated(development,scope['development'])
                         if r['bank']==item['component'])
            manifest = authenticated(folder/ref['index'],ref['sha256'])
    batch = single(m for m in manifest if m['batch']==item['window'])
    base = folder/batch['batch']
    seal = base/'seal.json'
    require(digest(seal)==batch['seal'],'Unexpected seal')
    with seal.open() as f:
        records = authenticated(base/'records.jsonl',json.load(f)['evidence'])
    doc = single(d for d in records if d['slot']['trial']==trial)
    require(all(doc['slot'][k]==item[k] for k in ('initial','spec','verifier')) and
            all(doc['audit'][k]==item[k] for k in ('reward','submitted','requests','tokens')),
            'Transcript disagrees with index')
    if item['submitted']:
        require(fingerprint(doc['submission'])==item['source'],'Submitted version changed')
    return dict(record=item,transcript=doc)


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--sha256',required=True)
    p.add_argument('--development',type=Path,help='Include the transcript for a single Phase V trial')
    p.add_argument('--formal',type=Path)
    p.add_argument('--extra',type=Path)
    keys = ('trial','task','phase','family','domain','activity','joint','model','origin','study_role')
    for k in keys:
        p.add_argument('--'+k.replace('_','-'))
    a = p.parse_args()
    filters = {k:getattr(a,k) for k in keys if getattr(a,k) is not None}
    if a.development:
        require(set(filters)=={'trial'},'Specify one trial')
        print(json.dumps(trace(a.root,a.sha256,a.trial,a.development,a.formal,a.extra)))
    else:
        for row in rows(a.root,a.sha256,**filters):
            print(json.dumps(row))
