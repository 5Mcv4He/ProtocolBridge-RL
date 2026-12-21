"""Problem identity before sampling, token checks after formatting, finite behavior after execution."""
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from functools import cached_property
import json
import unicodedata

from research.phase_iv6.coverage import digest,require

# Plain system/user/assistant branch at Qwen2.5-Coder-1.5B-Instruct 2e1fd39.
VOCAB = 'c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539'
TEMPLATE = '959e7f1d9a1b7641a6d6ce05ca97b75c7894fcb66cbe5a040406458fb1128ee4'


def key(*parts):
    return sha256(json.dumps(parts,sort_keys=True,ensure_ascii=False,
                             separators=(',',':'),allow_nan=False).encode()).hexdigest()


def normal(text):
    # Collision detector only. Never use normalized text to grade a submission.
    return ' '.join(unicodedata.normalize('NFC',text).split())


def identity(spec,file,initial,source,template,contract,objective,parents=()):
    require(all(isinstance(x,str) and x for x in (spec,file,source,template,contract,objective))
            and isinstance(initial,str),'Incomplete problem')
    return dict(source=source,template=template,contract=contract,objective=objective,
                parents=sorted(set(parents)),file=file,spec=key(spec),initial=key(initial),
                problem=key('problem-v1',spec,file,initial),normalized=key(normal(spec),file,normal(initial)))


def chatml(root):
    from tokenizers import Tokenizer
    path = Path(root)/'tokenizer.json'
    require(digest(path)==VOCAB and digest(path.with_name('tokenizer_config.json'))==TEMPLATE,
            'Unexpected vocabulary or chat template')
    codec = Tokenizer.from_file(str(path))
    def encode(messages):
        require([m['role'] for m in messages] in (['system','user'],['system','user','assistant']),
                'Unrecognized role sequence')
        text = ''.join('<|im_start|>'+m['role']+'\n'+m['content']+'<|im_end|>\n' for m in messages)
        if len(messages)==2:
            text += '<|im_start|>assistant\n'
        return codec.encode(text,add_special_tokens=False).ids
    return encode


def encoded(messages,encode):
    require(len(messages)==3 and messages[-1]['role']=='assistant','Expected one full answer')
    prompt = encode(messages[:2])
    tokens = encode(messages)
    n = len(prompt)
    require(n and tokens[:n]==prompt and len(tokens)>n,'Changed generation boundary')
    return dict(prompt=key(prompt),label=key(tokens[n:]),length=len(tokens),answer=len(tokens)-n)


def identify(problem,messages,encode):
    answer = messages[-1]['content']
    return dict(problem,input=key(messages[:-1]),target=key(answer),text_label=key(normal(answer)),
                **encoded(messages,encode))


def groups(rows,fields=('problem','normalized','input','prompt','target','text_label','label')):
    """Connected components. Two disjoint pairs may be joined by a third record."""
    parent = list(range(len(rows)))
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    owners = {}
    for i,row in enumerate(rows):
        for field in fields:
            value = row[field]
            require(bool(value),'Empty split key')
            old = owners.setdefault((field,value),i)
            a,b = sorted((root(old),root(i)))
            parent[b]=a
    found = defaultdict(list)
    for i,r in enumerate(rows):
        found[root(i)].append(r)
    return list(found.values())


def isolate(rows,strict=False):
    """Validate a proposed split. Parent problems cannot cross the split."""
    by_problem = {}
    for group in groups(rows):
        require(len({x['partition'] for x in group})==1,'Input or label crosses partition')
        for r in group:
            by_problem[r['problem']] = r['partition']
    ancestry = {}
    for row in rows:
        for ancestor in row['parents']:
            split = ancestry.setdefault(ancestor,by_problem.get(ancestor,row['partition']))
            require(row['partition']==split,'Parent crosses partition')
    if strict:
        for group in groups(rows,('source','template','joint','behavior','initial')):
            require(len({x['partition'] for x in group})==1,'Shared origin, template, draft or function')


@dataclass(frozen=True)
class Space:
    """Ordered legal binary inputs. Bit i is the result on row i, LSB first."""
    inputs: tuple
    outputs: tuple
    rows: tuple

    def __post_init__(self):
        require(self.rows and len(set(self.rows))==len(self.rows) and all(
            len(row)==len(self.inputs) and set(row)<={0,1} for row in self.rows),'Bad finite domain')
        require(self.inputs and self.outputs and len(set(self.inputs+self.outputs))==
                len(self.inputs+self.outputs),'Duplicate signal')

    def pack(self,values):
        data = tuple(values)
        require(len(data)==len(self.rows) and all(len(v)==len(self.outputs)
                and set(v)<={0,1} for v in data),'Unexpected response shape')
        return self.columns(data)

    @staticmethod
    def columns(values):
        return tuple(int(''.join(str(int(x)) for x in reversed(col)),2)
                     for col in zip(*values,strict=True))

    @cached_property
    def interface(self):
        return key(self.inputs,self.outputs,self.rows)

    @cached_property
    def pins(self):
        return self.columns(self.rows)

    def run(self,trees):
        mask = (1<<len(self.rows))-1
        inputs = dict(zip(self.inputs,self.pins,strict=True))
        inputs.update({"1'b0":0,"1'b1":mask})
        def evaluate(node):
            if isinstance(node,str):
                return inputs[node]
            x = evaluate(node[1])
            if node[0]=='~':
                return mask^x
            y = evaluate(node[2])
            return {'&':x&y,'|':x|y,'^':x^y}[node[0]]
        require(len(trees)==len(self.outputs),'Missing driver')
        return tuple(map(evaluate,trees))

    def signature(self,columns):
        require(len(columns)==len(self.outputs) and all(0<=x<1<<len(self.rows) for x in columns),
                'Incomplete or out-of-domain output')
        return key('ordered-binary-v1',self.interface,[hex(x) for x in columns])

    def diagnose(self,want,before,after):
        """Trusted offline side only. Return error sets, never alter the environment reward."""
        for x in (want,before,after):
            self.signature(x)
        def difference(cols):
            mask = 0
            for a,b in zip(want,cols,strict=True):
                mask |= a^b
            return mask
        def indices(mask):
            return [i for i in range(len(self.rows)) if (mask>>i)&1]
        old,new = difference(before),difference(after)
        size = len(self.rows)
        return dict(total=size,correct=size-new.bit_count(),fraction=(size-new.bit_count())/size,
                    before=indices(old),errors=indices(new),fixed=indices(old&~new),
                    regressed=indices(new&~old),preserved=size-(old|new).bit_count(),
                    by_output={k:(a^b).bit_count() for k,a,b in zip(self.outputs,want,after,strict=True)})
