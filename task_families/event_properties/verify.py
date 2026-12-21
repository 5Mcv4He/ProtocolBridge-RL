"""A restricted clocked property language and exhaustive two-sample equivalence."""
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from random import Random
import re

from research.phase_ii import intervention as v
from research.phase_ii.audit import require
from . import contracts

ATOM = r"!?\s*(?:[a-z][a-z0-9_]*|1'b[01])"
PAIR = re.compile(rf'({ATOM})(?:\s*(&&|\|\||==|!=)\s*({ATOM}))?',re.ASCII)
STARTS = ('design','phase','trigger','check')
CONTROLS = ('reference','alternate','phase','trigger','check','compound')


@dataclass(frozen=True)
class Rule:
    trigger: tuple
    later: bool
    check: tuple

    def render(self):
        def expr(side):
            return '('+' '.join(s for s in side if s)+')'
        return expr(self.trigger)+(' |=> ' if self.later else ' |-> ')+expr(self.check)


def parse(obj,raw):
    require(len(raw)<=256 and raw.isascii(),'size or encoding')
    def expr(text):
        side = text.strip()
        if side.startswith('(') and side.endswith(')'):
            side = side[1:-1].strip()
        match = PAIR.fullmatch(side)
        require(match is not None,'expression syntax')
        left,op,right = match.groups()
        def atom(a):
            if a is None:
                return None
            sign = a.startswith('!')
            name = a[1:].strip() if sign else a.strip()
            require(name in obj.pins.split()+["1'b0","1'b1"],'unknown signal')
            return ('!' if sign else '')+name
        return atom(left),op,atom(right)
    text = raw.decode().strip().removesuffix(';')
    sides = re.split(r'(\|->|\|=>)',text)
    require(len(sides)==3,'expected a single implication')
    return Rule(expr(sides[0]),sides[1]=='|=>',expr(sides[2]))


def evaluate(side,env):
    def atom(a):
        if a.startswith('!'):
            return not atom(a[1:])
        return bool(env[a])
    a,op,b = side
    x = atom(a)
    if not op:
        return x
    y = atom(b)
    return {'==':x==y,'!=':x!=y,'&&':x and y,'||':x or y}[op]


def effect(obj,rule,x,y):
    """Compare hit, failure now and failure next, isolating one antecedent."""
    def at(side,row):
        mapping = dict(zip(obj.pins.split(),row,strict=True))
        return evaluate(side,{**mapping,"1'b0":0,"1'b1":1})
    hit = at(rule.trigger,x)
    fail = hit and not at(rule.check,y if rule.later else x)
    return hit,fail and not rule.later,fail and rule.later


def oracle(obj,x,y):
    if not obj.trigger(*x):
        return False,False,False
    if obj.later:
        return True,False,not obj.consequence(*y)
    return True,not obj.consequence(*x),False


def compare(obj,rule,role):
    require(role in ('public','terminal','heldout'),'unknown scope')
    samples = obj.vectors()
    pairs = list(product(samples,repeat=2))
    if role=='public':
        pairs = Random(2909).sample(pairs,24)
    elif role=='heldout':
        # Deliberately separate chronology, not a disjoint semantic set.
        stream = Random(8123).choices(samples,k=601)
        pairs = list(zip(stream,stream[1:]))
    wrong = [0,0,0]
    for x,y in pairs:
        a,b = oracle(obj,x,y),effect(obj,rule,x,y)
        for i in range(3):
            wrong[i] += a[i]!=b[i]
    return dict(pairs=len(pairs),hit=wrong[0],same=wrong[1],following=wrong[2])


class Grade:
    def __init__(self,obj):
        self.c = obj
        self.files = self.identity()

    @staticmethod
    def identity():
        return {str(p.relative_to(Path(__file__).parents[2])):v.sha(p)
                for p in [Path(__file__),Path(contracts.__file__)]}

    def evaluate(self,path,role):
        require(self.files==self.identity(),'property verifier drift')
        raw = path.read_bytes()
        info = dict(task_id=self.c.name,evaluation_role=role,method='bounded-property-v1',
                    source_sha256=v.sha(path),verifier=self.files)
        try:
            rule = parse(self.c,raw)
        except ValueError:
            return dict(info,category='invalid_submission',verification_complete=False,reward=None)
        diff = compare(self.c,rule,role)
        ok = not any(diff[k] for k in ('hit','same','following'))
        return dict(info,reward=int(ok),category='pass' if ok else 'transition_mismatch',
                    verification_complete=ok,differences=diff)

    def grade(self,path,dest,role):
        dest.mkdir()
        saved = dest/'property.sv'
        saved.write_bytes(path.read_bytes())
        r = self.evaluate(saved,role)
        v.save(dest/'result.json',r)
        return r

    def replay(self,dest,role,h):
        r = v.read(dest/'result.json')
        require(h==r['source_sha256'] and r==self.evaluate(dest/'property.sv',role),'Receipt drift')
        return r
