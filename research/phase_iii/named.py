"""Named literals versus positional ternary masks, same single-bit hardware."""
import json
from pathlib import Path
import re

from task_families.sampled_cell import session, verify
from .cells import conditions, controls, fingerprint, generate, require, v


def translate(cell, raw):
    if len(raw)>512 or not raw.isascii():
        return None
    try:
        terms = json.loads(raw.decode('ascii'))
    except ValueError:
        return None
    if not isinstance(terms,list) or not 1<=len(terms)<=16:
        return None
    result = []
    for term in terms:
        if type(term) is not str:
            return None
        cube = {}
        if term!='*':
            if not re.fullmatch('!?[a-z]+( !?[a-z]+)*', term):
                return None
            for item in term.split(' '):
                name = item.removeprefix('!')
                if name not in cell.pins or name in cube:
                    return None
                cube[name] = '0' if item.startswith('!') else '1'
        result.append(''.join(cube.get(pin,'-') for pin in cell.pins))
    return json.dumps(result).encode()


def encode(cell, raw):
    terms = verify.parse(cell,raw)
    require(terms is not None,'Expected valid mask')
    rows = [' '.join(('!' if bit=='0' else '')+pin for pin,bit in zip(cell.pins,term)
                     if bit!='-') or '*' for term in terms]
    return json.dumps(rows).encode()


def spec(cell):
    _, end = cell.spec().split('Each evaluation uses',1)
    return f"""# Program the {cell.kind} decision cell

Deliver only `decision.json`, the ON-set of one output. Use a JSON array of
strings. Each string is a product term over any subset of these pins:

`{' '.join(cell.pins)}`

Write the name to require high or prefix ! to require low. Separate literals
with a single space. Do not repeat pins within a term. Omit unconstrained
pins. Use "*" by itself for an unconditional term. Any matching term asserts
the output. If none match the output is zero. Use 1 to 16 terms. The file is
limited to 512 ASCII bytes. All bit combinations are specified. There is no
term-count optimization below this resource bound.

Each evaluation uses{end}"""


class Grader(session.Grader):
    def evaluate(self,path,role):
        require(v.sha(verify.BANK)==self.bank and self.source==
                {p.name:v.sha(p) for p in Path(session.__file__).parent.glob('*.py')}, 'Changed judge')
        raw = path.read_bytes()
        masks = translate(self.cell,raw)
        r = verify.judge(self.cell,masks or b'',role,self.prefix)
        return dict(r,task_id=self.cell.name,source_sha256=v.sha(path),evaluation_role=role,
                    method='named-literals-v1', bank=self.bank, verifier=self.source,
                    adapter=v.sha(__file__), normalized=fingerprint(masks.decode()) if masks else None)


def treatment(row):
    cell = generate.Cell(row['kind'])
    raw = dict(controls.examples(cell))[row['origin']]
    require(fingerprint(raw.decode())==row['initial'] and fingerprint(cell.spec())==row['spec'],
            'Different initial state')
    start = encode(cell,raw).decode()
    identity = dict(parent=row['condition'], initial=fingerprint(start), spec=fingerprint(spec(cell)),
                    adapter=v.sha(__file__))
    return dict(row, **identity, condition=v.api.digest(identity),arm='N')


def allocation(slots):
    require(len(slots)==18 and len({r['condition'] for r in slots})==18, 'Not crossed')
    for i,row in enumerate(slots):
        ordered = [row,treatment(row)]
        if (i+i//6)%2:
            ordered.reverse()
        for j,r in enumerate(ordered):
            yield dict(r,trial=f'encoding-{i:02d}-{j}')


def independent(cell, text):
    """Direct conjunction evaluation, without term conversion, on all pins."""
    words = json.loads(text)
    bad = set()
    for bits in cell.rows():
        allowed = {name if bit else '!'+name for name,bit in zip(cell.pins,bits)}
        got = any(t=='*' or set(t.split())<=allowed for t in words)
        if got!=cell.truth(bits):
            bad.add(''.join(map(str,bits)))
    return bad
