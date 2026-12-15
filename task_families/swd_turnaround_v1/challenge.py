"""Truth-table audit of the complete two-atom assertion fragment, with real hardware checks elsewhere."""
from itertools import product
import operator

from .property import GOAL, parse, schedule, require


def functions():
    # Truth tables have twelve positions. Park and last never coincide.
    vectors = [(p,t,d&1,d>>1,0,1) for p,t in ((0,0),(1,0),(0,1)) for d in range(4)]
    atoms = {}
    for k,name in enumerate(('park','last','oe','line_bit',"1'b0","1'b1")):
        bits = tuple(x[k] for x in vectors)
        atoms[name] = bits
        atoms['!'+name] = tuple(1-v for v in bits)
    terms = dict(atoms)
    for a,b in product(atoms,repeat=2):
        for op,fn in [('||',operator.or_),('&&',operator.and_),('==',operator.eq),('!=',operator.ne)]:
            terms[a+' '+op+' '+b] = tuple(map(fn,atoms[a],atoms[b]))
    for t in terms:
        parse(('('+t+') |=> ('+t+');').encode())
    return terms


def index(row):
    reset,park,packed,last = row
    require(park+last<=1 and packed in range(4),'Invalid verification interface')
    return packed+4*park+8*last


def audit(packets):
    rows,due,errors = schedule(packets,GOAL)
    tables = functions()
    truth = set(tables.values())
    hits = set(due)
    require(len(hits)==len(due) and len(set(errors))==len(errors),'Duplicate events')
    enabled = [(k,index(row)) for k,row in enumerate(rows) if not row[0]]
    require({i for k,i in enabled}==set(range(12)),'Missing marker combination')
    ok = [t for t in truth if all(bool(t[i])==(k in hits) for k,i in enabled)]
    require(ok==[(0,)*4+(1,)*8],'Incorrect trigger admitted')
    survivors = {}
    for step in (0,1):
        allowed = set()
        for t in truth:
            fails = [k+step for k in due if not rows[k+step][0] and not t[index(rows[k+step])]]
            if fails==errors:
                allowed.add(t)
        survivors[step] = allowed
    require(not survivors[0] and survivors[1]=={t for t in truth if t[:4]==(1,0,1,0)},
            'Ambiguous clock or incomplete OE coverage')
    return dict(terms=len(tables),truth_tables=len(truth),function_pairs=2*len(truth)**2,
                triggers=len(ok),same_clock=len(survivors[0]),next_clock=len(survivors[1]),
                next_clock_on_gaps=len({t[:4] for t in survivors[1]}),
                checked=len(rows),hits=len(due),errors=len(errors))
