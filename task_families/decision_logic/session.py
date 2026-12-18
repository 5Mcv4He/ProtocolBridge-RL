"""Use the LIN assignment parser with the sampled receiver's analog boundary and monitor."""
from hashlib import sha256
from pathlib import Path
from task_families.lin_service import logic
from task_families.sampled_cell import session as base,verify
from research.phase_ii import intervention as v
from research.phase_ii.audit import require,fingerprint


def spec(cell):
    _,rest = cell.spec().split('Each evaluation uses',1)
    return f"""# Program the {cell.kind} decision cell

Deliver only decision.sv, one continuous assignment to decision:
assign decision = expression;
All inputs and the output are one-bit wires. Available inputs:
{' '.join(cell.pins)}

Use only those inputs, 1'b0, 1'b1, bitwise ~ & ^ | and parentheses.
Use standard bitwise precedence. Parenthesize nested complements.
No module, comments, intermediate variables or other statements.
At most 2048 ASCII bytes and 160 tokens including assignment and semicolon.
All input combinations are specified. There is no size optimization below
this bound.

Each evaluation uses{rest}"""


def convert(cell,masks):
    terms = verify.parse(cell,masks)
    require(terms is not None,'Cannot translate invalid source')
    parts = []
    for term in terms:
        pins = [name if x=='1' else '~'+name for x,name in zip(term,cell.pins,strict=True) if x!='-']
        parts.append('('+' & '.join(pins)+')' if pins else "1'b1")
    return 'assign decision = '+' | '.join(parts)+';\n'


def tree(cell,raw):
    try:
        return logic.parse(raw,cell.pins,['decision'])[0]
    except logic.Invalid:
        return None


def errors(cell,node):
    if node is None:
        return None
    return {''.join(map(str,bits)) for bits in cell.rows()
            if cell.truth(bits)!=logic.evaluate(node,dict(zip(cell.pins,bits,strict=True)))}


def render(cell,node):
    # Only names from the fixed pin list and reserialized bit expressions enter the tool.
    count = len(cell.pins)
    names = ','.join(cell.pins)
    return (f'module decide(input [{count-1}:0] pins, output b);\nwire {names};\n'
            f'assign {{{names}}}=pins;\nassign b = {logic.render(node)};\nendmodule\n')


def identity():
    return dict(receiver={f.name:v.sha(f) for f in Path(base.__file__).parent.glob('*.py')},
                logic=v.sha(Path(logic.__file__)),adapter=v.sha(Path(__file__)),
                characterization=v.sha(verify.BANK),simulation=v.sha(Path(verify.challenge.__file__)),
                timing=v.sha(Path(verify.settling.__file__)))


class Grader:
    def __init__(self,cell,prefix=None):
        self.cell = cell
        self.prefix = prefix
        self.binding = identity()

    def evaluate(self,path,role):
        require(self.binding==identity() and role in verify.MODES,'Unbound logic grade')
        cell = self.cell
        raw = path.read_bytes()
        node = tree(cell,raw)
        fields = dict(task_id=cell.name,source_sha256=sha256(raw).hexdigest(),evaluation_role=role,method='receiver-assignment-v1',
                      verifier=v.api.digest(self.binding))
        if node is None:
            return dict(fields,reward=None,category='invalid_submission',verification_complete=False)
        bad = errors(cell,node)
        bench = verify.material(cell,role)
        rtl = render(cell,node)
        n = bench[-1]
        expected = dict(status='pass',observations=n)
        if bad:
            for j in range(n):
                index = {'public':j,'terminal':n-1-j,'heldout':j^(j>>1)}[role]
                word = format(index,f'0{len(cell.pins)}b')
                if word in bad:
                    target = cell.truth(tuple(map(int,word)))
                    expected = dict(status='counterexample',index=j,check='decision',
                                    expected=str(target),actual=str(1-target))
                    break
        r = verify.challenge.simulate(self.prefix,bench,rtl)
        require({k:z for k,z in r.items() if k not in ('compile_s','simulation_s')}==expected
                and bool(bad)==(r['status']=='counterexample'),'Simulation disagrees with table')
        require(v.sha(path)==fields['source_sha256'],'Live source changed')
        return dict(fields,category='transition_mismatch' if bad else 'pass',reward=int(not bad),
                    verification_complete=not bad,checked=r['index']+1 if bad else n,
                    bench=fingerprint(bench[0]),source_rtl=fingerprint(rtl),observation=r)

    def grade(self,path,dest,role):
        dest.mkdir()
        copy = dest/'decision.sv'
        copy.write_bytes(path.read_bytes())
        r = self.evaluate(copy,role)
        v.save(dest/'result.json',r)
        return r

    def replay(self,dest,role,h):
        r = v.read(dest/'result.json')
        require(r['source_sha256']==h and base.stable(r)==base.stable(
            self.evaluate(dest/'decision.sv',role)),'Logic receipt drift')
        return r
