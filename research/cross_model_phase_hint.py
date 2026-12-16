"""Rebuild an alternative next request at the first delivered public mismatch. No continuation."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from environment.artifact_task.session_v4 import Session, save, sha
from research.bridge_phase.checker import Grader, compile_table, independent, check_path
from research.bridge_phase.generate import development
from research.cross_model_checkpoint import HOME,dump,read
from research.cross_model_v1 import exchange
from research.cross_model_v1.transport import solve,require,digest

ROOT=HOME/'paired-study/derived'


def first_public(raw):
    """Use only public captures. Return exactly one prefix, ending at the first decision discrepancy."""
    table=compile_table(raw)
    candidates=[]
    for i,path in enumerate(development()):
        want,got=independent(path),check_path(table,path)
        if want!=got:
            n=min(x for x in (want,got) if x is not None)
            candidates.append((n,i,path[:n+1],want==n))
    if not candidates:
        return None
    n,_,prefix,illegal=min(candidates)
    return dict(samples=prefix,edge=n+1,expected='reject' if illegal else 'accept',
                actual='accept' if illegal else 'reject')


class Explained(Session):
    def handle(self,action):
        obs=super().handle(action)
        if obs.get('status')=='FAIL':
            src=self.work/self.filename
            require(self.filename=='checker.json' and sha(src)==obs['source_sha256']
                    and obs['category']=='transition_mismatch','Other public failure')
            example=first_public(src.read_bytes())
            require(example is not None and sha(src)==obs['source_sha256'],'Missing bound example')
            obs['first_public_difference']=example
            save(self.out/'trace.json',self.trace)
        return obs


class StopAtChange(Exception):
    pass


def reconstruct(row):
    exchange.replay(row)
    first=next((e for e in row['trace'] if e['executed'] and e['observation_delivered']
                and e['action']['tool']=='test' and e['observation']['status']=='FAIL'),None)
    if first is None:
        return None
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        for f in ('spec.md','checker.json'):
            (root/f).write_bytes(row['initial'][f].encode())
        grader=Grader(development())
        def grade(src,dest,role):
            require(role=='public','No reserved information')
            result=grader.grade(src,dest,role)
            require(exchange.receipt(result)==row['public'][dest.name],'Different public grade')
            return result
        s=Explained(row['task'],root,root/'session',grade,20,3)
        result={}
        def send(i,body,timeout):
            previous=row['requests'][i-1]
            if digest(body)==previous['request']:
                return previous['response']
            messages=body['messages']
            for j,m in enumerate(messages):
                if m['role']!='tool':
                    continue
                observed=json.loads(m['content'])
                if 'first_public_difference' not in observed:
                    continue
                example=observed.pop('first_public_difference')
                require(observed==first['observation'],'Not first delivered mismatch')
                original=dict(m,content=json.dumps(observed,ensure_ascii=False,separators=(',',':')))
                original_body=dict(body,messages=messages[:j]+[original]+messages[j+1:])
                require(digest(original_body)==previous['request'],'Unexpected additional changes')
                result.update(candidate=observed['source_sha256'],action=first['action_index'],
                              request=i,actual=previous['request'],alternative=digest(body),example=example)
                raise StopAtChange()
            raise ValueError('No public explanation')
        try:
            solve(s,row['provider'],send,clock=lambda:0)
        except StopAtChange:
            return result
        raise ValueError('Missing next request')


def assess():
    rows={}
    for entry in read(ROOT/'inventory.json')['results']:
        if entry['branch']=='phase' and 'projection' in entry:
            path=ROOT/'training'/(entry['trial']+'.json')
            require(sha(path)==entry['projection'],'Witness projection changed')
            rows[entry['trial']]=reconstruct(read(path))
    return dict(schema='phase-public-arm-preflight-v1',source=sha(__file__),model_calls=0,
                alternative_delivered=False,rows=rows)


if __name__=='__main__':
    import sys
    dump(Path(sys.argv[1]),assess())
