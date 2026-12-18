"""Rebuild visible files, grade opposed controls and replay one completed interaction per profile.

Run as a trusted operator in an isolated HDL environment. The callback only
reads archived public responses. There are no remote inference requests.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from . import suite,reader
from .audio_suite import require,v


def rebuild(profile,prefix):
    index = suite.index(profile)
    for trial,s in index.items():
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'input'
            m,f,_,_ = suite.materialize(profile,trial,path,prefix)
            name = m['deliverable']
            require({p.name for p in path.iterdir()}==set(f)=={'spec.md',name}
                    and m['task_id']==s['task'] and v.sha(f['spec.md'])==s['spec']
                    and v.sha(f[name])==s['initial'],'Visible input drift')
    return len(index)


def controls(profile,prefix):
    trial = next(k for k,r in suite.index(profile).items() if r['origin'] not in ('blank','design'))
    family = suite.family(profile)
    lib = suite.budget.STUDIES[family+'-budget'][0]
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        m,f,g,_ = suite.materialize(profile,trial,root/'material',prefix)
        bad = f[m['deliverable']]
        if family=='stereo':
            text = lib.c.program(g.c,'reference')
        elif family=='pin':
            text = lib.check.encode(g.c,'good')
        else:
            text = g.c.program('parallel')
        good = root/'answer'
        good.write_text(text)
        for src,y in ((bad,0),(good,1)):
            scores = suite.evaluate(profile,trial,src,root/str(y),prefix)
            for role in ('terminal','heldout'):
                require(scores[role]['reward']==y and scores[role]['source_sha256']==v.sha(src),
                        'Control mismatch')
    return trial


def replay(profile,d,prefix):
    trial = d['slot']['trial']
    require(suite.index(profile)[trial]==d['slot'],'Unbound interaction')
    def send(i,body,timeout):
        call = d['calls'][i-1]
        require(v.api.digest(body)==call['request'],'Different request')
        return call['response']
    with TemporaryDirectory() as tmp:
        out = suite.run(profile,trial,Path(tmp)/'session',send,prefix)
        require(all(out.get(k)==d.get(k) for k in ('trace','terminal','submission','audit')),
                'Replay drift')
    return trial


def check(prefix,records):
    groups = {}
    for r,d in records:
        if r['reviewed']:
            groups.setdefault(r['cohort'],[]).append((r,d))
    for profile in suite.CURRENT:
        row = dict(profile=profile,slots=rebuild(profile,prefix),controls=controls(profile,prefix))
        if profile in groups:
            candidates = groups[profile]
            doc = next((d for r,d in candidates if r['candidate']),candidates[0][1])
            row['replay'] = replay(profile,doc,prefix)
        yield row


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--prefix',type=Path,required=True)
    cli.add_argument('--bundle',type=Path)
    cli.add_argument('--sha256')
    args = cli.parse_args()
    require(bool(args.bundle)==bool(args.sha256),'Specify both bundle and checksum')
    records = reader.load(args.bundle,args.sha256) if args.bundle else []
    for result in check(args.prefix,records):
        print(json.dumps(result),flush=True)
