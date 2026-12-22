"""Independent checks built from explicit event histories, including identical monitor inputs."""
from functools import lru_cache
from itertools import product

from research.phase_ii import challenge
from research.phase_ii.audit import fingerprint,require
from research.phase_iii.challenges import observation
from verification_components.rtl_interface_v1 import ports
from . import capture, collector, collector_audit, edge_audit

ZERO = (0,0,0)


def frames(mode,shifted=True):
    # Encode complete words, with one disagreement between the two timing rules.
    # The result follows directly from the intended byte and the injected glitch.
    yield (1,0),ZERO
    if shifted:
        # A clocked receiver must align to the first low, not to reset.
        for gap in (1,2,3,5):
            yield (1,0),ZERO
            for _ in range(gap):
                yield (0,1),ZERO
            for x in [0]*36+[1]*3:
                yield (0,x),ZERO
            yield (0,1),(1,0,0)
    for phase in (1,2,3):
        for data in range(256):
            bit = data%8
            stop = int(data%5!=0)
            raw = [0]*4+sum(([data>>j&1]*4 for j in range(8)),[])+[stop]*4
            raw[4+4*bit+phase] ^= 1
            changed = int(phase==2 and mode=='center')<<bit
            value = (data^changed) if stop else 0
            for x in raw[:-1]:
                yield (0,x),ZERO
            yield (0,stop),(stop,1-stop,value)
    for cut in range(40):
        for _ in range(cut):
            yield (0,0),ZERO
        yield (1,0),ZERO
        for x in [0,1,1,1]+[0]*36+[1]*3:
            yield (0,x),ZERO
        yield (0,1),(1,0,0)


def exchanges(mode):
    # Every stored list (1+4+16+64), every non-reset event, then full drain.
    for n in range(4):
        for old in product(range(4),repeat=n):
            for mask,a,b,pop in product(range(4),range(4),range(4),range(2)):
                yield (1,3,0,0,1),ZERO
                for value in old:
                    yield (0,1,value,0,0),(1,0,0)
                taken = min(n,pop)
                capacity = 3-n+taken
                admitted = mask if mask.bit_count()<=capacity else (
                    1 if capacity==1 and mode=='prefix' else 0)
                yield (0,mask,a,b,pop),(admitted,taken,old[0] if taken else 0)
                after = old[taken:]+{0:(),1:(a,),2:(b,),3:(a,b)}[admitted]
                for x in after:
                    yield (0,0,0,0,1),(0,1,x)
                for _ in range(4-len(after)):
                    yield (0,0,0,0,1),ZERO


@lru_cache(maxsize=8)
def material(p,shifted=True):
    oracle = (lambda mode:frames(mode,shifted)) if p.family=='uart' else exchanges
    seq,expected = zip(*oracle(p.mode))
    require(tuple(capture.score.predict(p,seq))==expected,'Reference disagreement')
    tb,mem,n = edge_audit.separate(capture.score.packing.pack(p,seq,expected,839))
    if p.observer:
        # Present the same device pins under both specifications. One side must
        # reject at exactly the points of disagreement, even across adjacent faults.
        peer = capture.design.peer(p)
        split = len(seq)
        rows = mem.splitlines()
        require(n==2*split,'Unexpected monitor rows')
        opposite = list(oracle(peer.mode))
        common = opposite if peer.mode<p.mode else list(zip(seq,expected))
        overlay = []
        for x,y,(other,observed) in zip(seq,expected,common,strict=True):
            require(x==other,'Not an identical input sequence')
            overlay.append(capture.score.packing.bits(p.inputs+p.outputs,x+observed)
                           +str(int(observed!=y)))
        mem = '\n'.join(overlay+rows[split:])+'\n'
    return tb,mem,n


def check(p,src,prefix,shifted=True):
    engine = collector if p.family=="swd" else capture
    require(not engine.Grade(p,prefix).policy(src),'Invalid independent candidate')
    mat = collector_audit.material(p) if p.family=="swd" else material(p,shifted)
    r = challenge.simulate(prefix,mat,ports.strip_comments(src))
    require(r['status'] in ('pass','counterexample'),'Inconclusive independent run')
    return dict(source=fingerprint(src),vectors=fingerprint(mat[1]),cycles=mat[2],
                observation=observation(r))


def controls(prefix):
    for p in (*capture.design.objects(),*collector.design.objects()):
        legal = (collector if p.family=="swd" else capture).design.LEGAL
        for k in (*legal,'shared','opposite'):
            r = check(p,p.source(k),prefix)
            require((r['observation']['status']=='pass')==(k in legal),
                    'Independent control failed')
            yield dict(r,task=p.name,control=k)
