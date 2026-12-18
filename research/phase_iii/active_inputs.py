"""A one-to-one legal representation for the reset-disabled word experiment."""
from itertools import product
from pathlib import Path
import json
from . import witness as w
from .exchange import v,require,fingerprint


def names(c):
    require(c.cell.pins[3]=='reset' and len(set(c.cell.pins))==len(c.cell.pins),
            'Wrong receiver interface')
    return [x for x in c.cell.pins if x!='reset']


def encode(c,words):
    return json.dumps([[n for n,b in zip(c.cell.pins,bits) if b=='1'] for bits in words])+'\n'


def parse(c,raw):
    if not raw.isascii() or len(raw)>384:
        return None
    try:
        lists = json.loads(raw.decode())
    except ValueError:
        return None
    if type(lists) is not list or len(lists)!=len(w.GOALS[c.goal]):
        return None
    words = []
    for row in lists:
        if (type(row) is not list or not all(type(n) is str and n in names(c) for n in row)
                or len(row)!=len(set(row))):
            return None
        words.append(''.join('1' if n in row else '0' for n in c.cell.pins))
    return words


def spec(c):
    base = c.spec().split(' Supply exactly one concrete')[0]
    return base+f"""
In witness.json supply a JSON array with one array per requested fault,
in the order requested. In each inner array list the names of all pins
driven high, once each. Other pins are low. An empty inner array means
all low. Do not list reset. Allowed names: {' '.join(names(c))}.
Maximum 384 ASCII bytes. Read the files, edit your test, run a public test
and explicitly submit.
"""


def bijection(c):
    """Every legal single row maps back to itself. Pairing preserves order."""
    seen = set()
    for bits in product('01',repeat=len(names(c))):
        word = ''.join(bits[:3])+ '0' + ''.join(bits[3:])
        xs = [word]*len(w.GOALS[c.goal])
        text = encode(c,xs)
        require(c.parse(json.dumps(xs).encode())==parse(c,text.encode())==xs,
                'Different representation')
        seen.add(text)
    require(len(seen)==2**len(names(c)),'Duplicate mapping')
    return len(seen)


class Grader:
    def __init__(self,c,prefix=None):
        self.c = c
        self.parent = w.Grader(c,prefix)
        self.binding = dict(adapter=v.sha(Path(__file__)),parent=self.parent.source)

    def evaluate(self,path,role):
        from tempfile import TemporaryDirectory
        require(v.sha(Path(__file__))==self.binding['adapter'] and role in w.verify.MODES,
                'Unbound adapter')
        base = dict(task_id=self.c.name,source_sha256=v.sha(path),evaluation_role=role,
                    method='active-inputs-v1',verifier=v.api.digest(self.binding))
        words = parse(self.c,path.read_bytes())
        if words is None:
            return dict(base,reward=None,category='invalid_submission',verification_complete=False)
        with TemporaryDirectory() as tmp:
            translated = Path(tmp)/'witness.json'
            translated.write_bytes(json.dumps(words).encode())
            require(self.c.parse(translated.read_bytes())==words,'Bad translation')
            r = self.parent.evaluate(translated,role)
            require(r['source_sha256']==v.sha(translated) and r['reward'] in (0,1),'Unknown grade')
        return dict(r,**base,translated=r['source_sha256'])

    def grade(self,path,dest,role):
        dest.mkdir()
        f = dest/'witness.json'
        f.write_bytes(path.read_bytes())
        result = self.evaluate(f,role)
        v.save(dest/'result.json',result)
        return result

    def replay(self,dest,role,h):
        from task_families.sampled_cell.session import stable
        r = v.read(dest/'result.json')
        require(r['source_sha256']==h and stable(r)==stable(self.evaluate(dest/'witness.json',role)),
                'Different judgment')
        return r


def allocation(pool):
    for i,s in enumerate(w.allocation(list(pool.values()))):
        c = pool[s['task']]
        start = encode(c,c.parse(c.input(False).encode()))
        fields = dict(spec=fingerprint(spec(c)),initial=fingerprint(start),
                      verifier=v.api.digest(Grader(c).binding),parent_condition=s['condition'])
        alt = dict(s,**fields,condition=v.api.digest(fields),arm='N')
        for j,item in enumerate((s,alt) if i%2==0 else (alt,s)):
            yield dict(item,trial=f'active-{i:02d}-{j}')


def materialize(c,arm,root,prefix=None):
    meta,files,g,replay = w.materialize(c,root/'original',prefix)
    if arm=='A':
        return meta,files,g,replay
    require(arm=='N','Wrong representation')
    for key,text in [('spec.md',spec(c)),('witness.json',encode(c,c.parse(c.input(False).encode())))]:
        f = root/key
        if not f.exists():
            f.write_bytes(text.encode())
        require(f.read_bytes()==text.encode(),'Material drift')
        files[key] = f
    return meta,files,Grader(c,prefix),Grader.replay
