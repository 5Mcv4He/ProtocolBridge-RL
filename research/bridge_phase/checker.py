"""Read-only bridge monitor. A candidate is a bounded transition table, never executable code."""
from collections import deque
from itertools import product
import json
import re

from research.cross_model_v1.episode import read,save,sha
from research.cross_model_v1.transport import require

WORDS=tuple(''.join(bits) for bits in product('01',repeat=6))


def unique(pairs):
    require(len(pairs)==len(dict(pairs)),'Duplicate key')
    return dict(pairs)


def compile_table(artifact):
    require(len(artifact)<=8192,'Large table')
    table=json.loads(artifact.decode(),object_pairs_hook=unique)
    require(isinstance(table,dict) and 1<=len(table)<=6 and '0' in table
            and set(table)<={str(i) for i in range(6)},'State identifiers')
    result={}
    for state,rules in table.items():
        require(isinstance(rules,list) and len(rules)<=32,'Rule count')
        for r in rules:
            require(isinstance(r,list) and len(r)==2 and all(isinstance(k,str) for k in r)
                    and re.fullmatch('[01-]{6}',r[0]) and (r[1]=='!' or r[1] in table),'Bad transition')
        for w in WORDS:
            result[state,w]=next((dest for mask,dest in rules
                                  if all(a=='-' or a==b for a,b in zip(mask,w))),'!')
    return result


def expected(phase,w):
    reset_n,active,ready,sel,enable,pready=map(int,w)
    if not reset_n:
        return 'idle'
    if phase=='idle':
        legal=ready and not sel and not enable
    elif phase=='setup':
        legal=not ready and sel and not enable
    else:
        legal=sel and enable and ready==pready
    if not legal:
        return '!'
    if not ready:
        return 'access'
    return 'setup' if active else 'idle'


def explore(table):
    """Enumerate the entire reachable product. Errors stop at the first invalid symbol."""
    frontier=deque([('idle','0',())])
    visited=set()
    results=dict(legal=0,illegal=0,false_alarms=0,missed=0)
    first={}
    while frontier:
        phase,node,path=frontier.popleft()
        if (phase,node) in visited:
            continue
        visited.add((phase,node))
        for w in WORDS:
            want=expected(phase,w)
            got=table[node,w]
            results['legal' if want!='!' else 'illegal']+=1
            if (want=='!')!=(got=='!'):
                key='missed' if want=='!' else 'false_alarms'
                results[key]+=1
                first.setdefault(key,path+(w,))
            elif want!='!' and (want,got) not in visited:
                frontier.append((want,got,path+(w,)))
    return dict(results,reachable_pairs=len(visited)),first


def independent(words):
    """Check an event ledger, without using the transition function."""
    issued=retired=0
    since_accept=None
    for i,w in enumerate(words):
        rn,req,r,s,e,p=map(int,w)
        if not rn:
            issued=retired=0
            since_accept=None
            continue
        pending=issued-retired
        start=since_accept==1
        if (s,e)!=(pending,int(bool(pending and not start))):
            return i
        if r!=int(not pending or (e and p)):
            return i
        if e and p:
            retired+=1
        if req and r:
            issued+=1
            since_accept=0
        if since_accept is not None:
            since_accept+=1
    return None


def check_path(table,words):
    node='0'
    for i,w in enumerate(words):
        node=table[node,w]
        if node=='!':
            return i
    return None


class Grader:
    def __init__(self,captures,reserved=None):
        self.captures=captures
        self.reserved=reserved

    def grade(self,src,out,role):
        require(role in ('public','terminal','heldout'),'Unknown role')
        source=sha(src)
        report=dict(source_sha256=source,evaluation_role=role,verification_complete=False,
                    category='invalid_submission',reward=None)
        try:
            table=compile_table(src.read_bytes())
        except (ValueError,UnicodeError,RecursionError):
            pass
        else:
            cases=self.reserved if role=='heldout' else self.captures
            require(bool(cases) and all(path and all(w in WORDS for w in path) for path in cases),
                    'Missing or invalid independent traces')
            outcomes=[independent(words) for words in cases]
            require(None in outcomes and any(t is not None for t in outcomes),'No contrast')
            errors=sum(check_path(table,words)!=t for words,t in zip(cases,outcomes))
            report['path_errors']=errors
            if role=='terminal':
                stats,_=explore(table)
                report.update(stats)
                errors+=stats['false_alarms']+stats['missed']
            report.update(reward=int(errors==0),verification_complete=True,checked=len(outcomes),
                          category='transition_mismatch' if errors else 'pass')
        require(sha(src)==source,'Candidate drift')
        out.mkdir()
        save(out/'result.json',report)
        return report
