"""Check partial-byte cancellation independently of the serial bit counter."""
from functools import lru_cache
from itertools import groupby, product

from research.phase_iv6.coverage import require
from research.phase_ii.audit import fingerprint
from . import boundary_checks as old, consume, diversity, release, snapshots

VERSION = 'channel-change-v5'
LABEL = 'partial_byte_mismatch'
TRIAL = 'vstd-2-v-ff74e5f6e48cf7'
V = snapshots.BOUNDARIES
sim = old.sim


def targets():
    return {k:v for k,v in old.targets().items() if v[1].family=='stereo_mailbox'}


def schedules():
    # Shortest right-after-partial and ghost-left examples. Then vary the
    # direction, bit position and boundary pause with and without a saved byte.
    yield [0]*15+[1],None
    yield [1]*7+[0]+[1]*8,None
    for left,first,n,pause in product((0,8),(0,1),range(1,9),(False,True)):
        a = [0]*left+[first]*n
        yield a+[1-first]*8+[first]*8+[1-first]*8,len(a) if pause else None


def arithmetic(d,channels,pause):
    # Precompute exact byte completions by slicing contiguous channel runs.
    # These streams start with zero or one and always end with an idle check.
    serial = [int(i%3==1) for i in range(len(channels))]
    active = channels if d.mode.startswith('direct') else [0]+channels[:-1]
    commits = {}
    for ws,run in groupby(range(len(active)),key=active.__getitem__):
        indices = list(run)
        for end in indices[7::8]:
            commits[end] = (ws,sum(bit<<k for k,bit in enumerate(reversed(serial[end-7:end+1]))))
    yield (1,0,0,0,0,0),(0,0,0,0)
    saved = box = None
    lost = 0
    for i,(ws,bit) in enumerate(zip(channels,serial,strict=True)):
        prev = (int(box is not None),lost,box or 0)
        if i==pause:
            yield (0,0,1-ws,1-bit,0,0),(*prev,0)
        write = 0
        if i in commits:
            side,byte = commits[i]
            if not side:
                saved = byte
            elif saved is not None:
                if box is None or '_replace_' in d.mode:
                    write = 1
                if box is not None:
                    lost = 1
                if write:
                    box = (saved<<8)|byte
                saved = None
        yield (0,1,ws,bit,0,0),(*prev,write)
    yield (0,0,0,0,0,0),(int(box is not None),lost,box or 0,0)


@lru_cache(maxsize=16)
def material(name):
    bank,d = targets()[name]
    stream = [item for args in schedules() for item in arithmetic(d,*args)]
    seq,expected = map(list,zip(*stream))
    require(list(bank.engine.Grade(d).steps.predict(d,seq))==expected,'Serial prediction disagreement')
    return sim.edge_audit.separate(sim.pack(d,seq,expected,1))


def inputs(root):
    enrolled = {r['trial']:r for r in consume.rows(root,V.current,phase='V')
                if r['task'] in targets() and r['submitted']}
    scope = dict(V.validate()[0]['scope'],manifest=V.manifest,
                 formal_index=release.FORMAL.relative_to(release.DATA),
                 extra_index=release.EXTRA.relative_to(release.DATA))
    found = {}
    for name,doc in diversity.documents(release.DATA,scope):
        r = enrolled.pop(doc['slot']['trial'],None)
        if r:
            text = doc['submission']
            require(name==r['window'] and r['source']==fingerprint(text) and
                    r['task']==doc['slot']['task'] and doc['audit']['reward']==r['reward'],'Wrong submission')
            found.setdefault(r['task'],[]).append((r,text))
    require(not enrolled,'Missing audio submission')
    for pairs in found.values():
        yield from ((r,t) for r,t in pairs if r["reward"]==1)


def inspect(name,text,prefix):
    bank,d = targets()[name]
    return sim.run(bank,d,material(name),text,prefix)


def review(root,prefix):
    for name,(bank,d) in targets().items():
        for kind in (*bank.engine.design.LEGAL,'compound'):
            r = inspect(name,d.source(kind),prefix)
            require((r['status']=='pass')==(kind!='compound'),'Failed control '+name)
            yield dict(r,control=kind)
    for r,text in inputs(root):
        yield dict(inspect(r['task'],text,prefix),trial=r['trial'],prior=r['current_reward'],
                   role=r['study_role'],repair=r['current_repair'])


def repaired(text):
    old_line = "complete = !rst && valid && (count == 3'd7);"
    require(text.count(old_line)==1,'Changed completion gate')
    return text.replace(old_line,"complete = !rst && valid && (count == 3'd7) && (last_ws == ws);")


def jobs(root,rows):
    index = {x['trial']:x for x in rows if 'trial' in x}
    affected = {x['task'] for x in index.values() if x['status']=='counterexample'}
    passed = set()
    def job(name,key,src,expect,trial=None):
        mat = material(name)
        rtl = sim.ports.strip_comments(src)
        info = dict(task=name,control=key,source=fingerprint(rtl),length=mat[2],
                    bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),expect=expect)
        if trial:
            info.update(trial=trial,delivery=fingerprint(src))
        return info,mat,rtl
    for name,(bank,d) in targets().items():
        if name in affected:
            for label in bank.engine.design.LEGAL:
                yield job(name,label,d.source(label),dict(status='pass',observations=material(name)[2]))
    for r,text in inputs(root):
        key,name = r['trial'],r['task']
        a = index.pop(key)
        require(a['source']==r['source'] and a['task']==name,'Changed entry')
        if a['status']=='pass':
            if not a['prior'] or name not in affected or name in passed:
                continue
            passed.add(name)
        yield job(name,key,text,sim.observation(a),key)
        if key==TRIAL:
            yield job(name,'changed',repaired(text),dict(status='pass',observations=material(name)[2]))
    require(passed==affected and not index,'Missing control')


def verify(info,result):
    require(sim.observation(result)==info['expect'],'Channel check disagreement')
