"""Cross-object partitions of real pin observations. Reserved controls score separately."""
from itertools import combinations
import re

from .objects import controls, LEGAL, predict, rtl, substitute

GOALS = ('detect','isolate','shortest_exchange')


def validate(c,goal):
    faults=controls(c)
    if (goal not in GOALS or (goal=='shortest_exchange' and 'depth' not in c)
            or ("base" in c and 1 not in c["transfer_bytes"]) or len(faults)<2):
        raise ValueError('Unsupported or degenerate condition')
    return faults


def reserve(c,rows,bit):
    """One independently frozen mutation, never a hidden terminal obligation."""
    text=rtl(c,'direct')
    if type(bit)!=int:
        raise ValueError('Expected exact integer selector')
    if 'depth' in c and 0<=bit<8:
        # A comparator ignores one bit in both operands.
        expr="((pop_id ^ entries[head]) & 8'h%02x)!=0"%(255^(1<<bit))
        text=substitute(text,'pop_id!=entries[head]',expr)
        projected=[[op,a & ~(1<<bit),b & ~(1<<bit)] for op,a,b in rows]
        return text,predict(c,projected,'direct')
    if 'registers' in c and 0<=bit<4:
        if not any(r['write_mask'] & (255<<(8*bit)) for r in c['registers']):
            raise ValueError('Inactive lane')
        text=text.replace('pstrb[bitnum/8]','(pstrb[bitnum/8] && bitnum/8!=%d)'%bit)
        return text,predict(c,[[a,s & ~(1<<bit),d] for a,s,d in rows],'direct')
    if 'base' in c and 3<=bit<16 and (1<<bit)<c['size']:
        text=substitute(text,'paddr=addr_q;', "paddr=addr_q & 32'h%08x;"%(0xffffffff^(1<<bit)))
        return text,tuple(v & ~(16<<bit) for v in predict(c,rows,'direct'))
    raise ValueError('Unsupported or unreachable reserved mutation')


def score(c,goal,rows,observations,bit=None):
    mutants=validate(c,goal)
    expected=[predict(c,rows,k) for k in LEGAL+mutants]
    if bit is not None:
        expected.append(reserve(c,rows,bit)[1])
    if not rows or observations!=expected or observations[0]!=observations[1]:
        raise ValueError('Missing activity or disagreement with event model')
    correct=observations[0]
    n=len(LEGAL)+len(mutants)
    hits=[s!=correct for s in observations[2:n]]
    signatures=len(set(observations[:n]))
    if bit is not None:
        # Separate evaluation: can the delivered stimulus expose an additional defect?
        passed=observations[-1]!=correct
    elif goal=='shortest_exchange':
        # A reset-empty depth d needs d pushes before its first full exchange.
        passed=len(rows)==c['depth']+1 and not any(correct) and hits[mutants.index('reject_full_exchange')]
    elif goal=='detect':
        passed=all(hits)
    else:
        passed=signatures==len(mutants)+1
    return dict(verification_complete=True,checked=len(rows)*len(observations),
                detected=sum(hits),distinct_signatures=signatures,
                reward=int(passed),category='pass' if passed else 'insufficient_detection')


def audit(c,goal,rows,log,bit=None):
    count=len(LEGAL)+len(controls(c))+int(bit is not None)
    lines=[s for s in log.splitlines() if s.startswith('PB_')]
    if (re.search(r'^Fatal|^Error-',log,re.M) or len(lines)!=len(rows)*count+1
            or lines[-1]!='PB_DONE %d %d'%(len(rows),count)):
        raise ValueError('Missing or duplicate completion')
    bank=[[] for _ in range(count)]
    for index,line in enumerate(lines[:-1]):
        i,j=divmod(index,count)
        width=9 if 'base' in c else 8
        m=re.fullmatch(r'PB_OBS %d %d ([a-fA-F0-9]{%d})'%(i,j,width),line)
        if not m:
            raise ValueError('Unknown pin, missing sample or wrong device order')
        bank[j].append(int(m[1],16))
    return score(c,goal,rows,list(map(tuple,bank)),bit)


def witness(c,goal):
    """Construct a sufficient witness or decline production, never infer equivalence from search failure."""
    faults=validate(c,goal)
    if 'registers' in c:
        # Greedily split collisions. Bounded search, no completeness claim.
        pending=set(combinations(('direct',)+faults,2))
        rows=[]
        for _ in range(8):
            best=set()
            for r in c['registers']:
                for s in (1,8,2,4,5,10,15,0):
                    for data in (0,0xffffffff,0xa55a5aa5,r['reset']^0xffffffff):
                        trial=rows+[[r['address'],s,data]]
                        traces={k:predict(c,trial,k) for k in ('direct',)+faults}
                        split={pair for pair in pending if traces[pair[0]]!=traces[pair[1]]}
                        if len(split)>len(best):
                            best,candidate=split,trial
            if not best:
                break
            rows=candidate
            pending-=best
            if not pending:
                break
    elif 'depth' in c:
        rows=[[1,i+1,0] for i in range(c['depth'])]+[[3,1,1]]
        if goal!='shortest_exchange':
            rows += [[4,0,0],[1,1,0],[3,2,1],[2,2,1],[0,0,0]]
    else:
        b=c['base']
        rows=[[b,4],[b+4,4]]
        if 1 in c['transfer_bytes']:
            rows.append([b+3,1])
    bank=[predict(c,rows,k) for k in LEGAL+faults]
    if not score(c,goal,rows,bank)['reward'] or (goal!='shortest_exchange' and len(set(bank))!=1+len(faults)):
        raise ValueError('No distinguishing witness in bounded search')
    return rows
