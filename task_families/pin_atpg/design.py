"""Parallel pin faults of small decode, steering, and arithmetic cones."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product

from research.phase_ii.audit import require


@dataclass(frozen=True)
class Cone:
    name: str
    role: str
    pins: tuple
    outputs: tuple
    gates: tuple

    @property
    def sites(self):
        return tuple(product(self.pins+self.outputs,'01'))

    def netlist(self):
        ports = 'input '+','.join(self.pins)+',output '+','.join(self.outputs)
        lines = [f'module {self.name}({ports});']
        nodes = [g[1] for g in self.gates if g[1] not in self.outputs]
        if nodes:
            lines.append(' wire '+','.join(nodes)+';')
        lines.extend(f" {g[0]} cell_{n}({','.join(g[1:])});" for n,g in enumerate(self.gates))
        return '\n'.join(lines+['endmodule',''])

    def read(self,pat,fault=None):
        values = dict(zip(self.pins,map(int,pat),strict=True))
        if fault and fault[0] in self.pins:
            values[fault[0]] = int(fault[1])
        for op,name,*inputs in self.gates:
            xs = [values[k] for k in inputs]
            values[name] = int({'not':not xs[0],'and':all(xs),'or':any(xs),
                                'xor':sum(xs)%2,'xnor':1-sum(xs)%2}[op])
        if fault and fault[0] in self.outputs:
            values[fault[0]] = int(fault[1])
        return ''.join(str(values[k]) for k in self.outputs)


def make(name,role,pins,outputs,logic):
    c = Cone('dft_'+name,role,tuple(pins.split()),tuple(outputs.split()),
             tuple(tuple(g.split()) for g in logic.split(';')))
    nodes = set(c.pins)
    for op,d,*args in c.gates:
        require(d not in nodes and set(args)<=nodes and not set(args)&set(c.outputs),
                'Port reused internally or unknown wire')
        nodes.add(d)
    require(set(c.outputs)<=nodes,'Missing driver')
    return c


def targets():
    yield make('lane','write lane admission','low high valid busy','lo hi err',
        'not i busy;and ok i valid;and lo ok low;and hi ok high;and err busy valid')
    yield make('grant','three-way fixed priority grant','r0 r1 r2 enable','g0 g1 g2 idle',
        'not n0 r0;not n1 r1;not n2 r2;and g0 enable r0;and g1 enable n0 r1;'
        'and g2 enable n0 n1 r2;and idle n0 n1 n2')
    yield make('adder','signed two-bit adder with carry and overflow','a0 a1 b0 b1 cin','s0 s1 carry ov',
        'xor x a0 b0;and c a0 b0;and d x cin;or mid c d;xor y a1 b1;and e a1 b1;'
        'and f y mid;or high e f;xor s0 x cin;xor s1 y mid;or carry e f;xor ov mid high')
    yield make('route','two-way packet steering with parity reject','valid addr d0 d1 par','left right fault',
        'xor odd d0 d1 par;not even odd;not low addr;and left valid even low;'
        'and right valid even addr;and fault odd valid')
    yield make('iso','isolation and bypass multiplexer','a b sel iso clamp','data loss',
        'not n sel;and u n a;and v sel b;or mux u v;not active iso;and x mux active;'
        'and y iso clamp;or data x y;xor diff mux clamp;and loss iso diff')
    yield make('cmp','tag match and class override','t0 t1 a0 a1 global_en allow','hit miss',
        'xnor l t0 a0;xnor h t1 a1;and eq l h;or yes eq global_en;not no yes;'
        'and hit yes allow;and miss no allow')
    yield make('dec','one-hot decoder with inhibit and poison','a b inhibit poison','o0 o1 o2 o3 err',
        'not na a;not nb b;not go inhibit;not safe poison;and ok go safe;'
        'and o0 ok na nb;and o1 ok a nb;and o2 ok na b;and o3 ok a b;and err go poison')
    yield make('merge','two producers, credit, and tie choice','req0 req1 space prefer','go0 go1 wait_any',
        'not a req0;not b req1;not np prefer;or first b np;or second a prefer;'
        'and go0 space req0 first;and go1 space req1 second;not full space;'
        'or demand req0 req1;and wait_any full demand')


@lru_cache(maxsize=16)
def masks(c):
    rows = {}
    for bits in product('01',repeat=len(c.pins)):
        word = ''.join(bits)
        want = c.read(word)
        rows[word] = sum(1<<i for i,z in enumerate(c.sites) if c.read(word,z)!=want)
    return rows


def full(c):
    return (1<<len(c.sites))-1


@lru_cache(maxsize=16)
def optimum(c):
    """Branch on a least-supported uncovered fault. Each branch must cover it."""
    m = masks(c)
    choices = [[x for x in m if m[x]&(1<<i)] for i in range(len(c.sites))]
    require(all(choices),'Undetectable site')
    @lru_cache(maxsize=None)
    def solve(todo):
        if not todo:
            return ()
        group = min((z for i,z in enumerate(choices) if todo&(1<<i)),key=len)
        return min(((x,)+solve(todo&~m[x]) for x in group),key=lambda r:(len(r),r))
    return solve(full(c))


def vectors(c,mode):
    if mode=='blank':
        return ''
    word = list(optimum(c))
    if mode=='omit':
        word.pop()
    elif mode=='long':
        word.append(next(x for x in masks(c) if x not in word))
    elif mode=='reverse':
        word.reverse()
    else:
        require(mode in ('good','expected'),'Unknown pattern mode')
    rows = [(x,c.read(x)) for x in word]
    if mode=='expected':
        x,y = rows[0]
        rows[0] = x,str(1-int(y[0]))+y[1:]
    return ''.join(x+' '+y+'\n' for x,y in rows)
