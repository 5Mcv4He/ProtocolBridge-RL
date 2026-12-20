"""Account for an incomplete tool message after observed actions. No retry or submit."""
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iii.exchange import v, require, fingerprint
from research.phase_iv import bench


def replay(doc,seen):
    slot,meta,calls = doc['slot'],doc['task'],doc['calls']
    require(doc['schema']=='truncated-scope-1' and doc['model']=='deepseek-flash'
            and doc['provider']=='deepseek' and 'instrument' in slot
            and not {'reserved','submission','heldout','reference'} & doc.keys()
            and doc['terminal']==dict(reward=None,category='agent_incomplete')
            and meta['task_id']==slot['task'] and set(doc['initial'])=={meta['deliverable'],'spec.md'}
            and fingerprint(doc['initial']['spec.md'])==slot['spec']
            and fingerprint(doc['initial'][meta['deliverable']])==slot['initial'],'Changed partial run')
    costs = []
    tests = set()

    def send(i,body,timeout):
        item = calls[i-1]
        m = item['response']
        require(i==len(costs)+1 and item['request']==v.api.digest(body)
                and m['id'] not in seen and m['model']==doc['model'] and
                not any(c['message'].get('reasoning_content') for c in m['choices']), 'Receipt mismatch')
        seen.add(m['id'])
        costs.append(v.api.metering(m))
        return m

    def public(src,out,role):
        r = doc['public'][out.name]
        require(role=='public' and out.name not in tests and r['source_sha256']==v.sha(src),
                'Public grade mismatch')
        tests.add(out.name)
        return r

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = {name:root/name for name in doc['initial']}
        for k,f in files.items():
            f.write_bytes(doc['initial'][k].encode())
        s = v.start(root,meta,files,public,v.Limits(**slot['limits']))
        try:
            bench.solve(s,slot,send,lambda:0,bench.port.delivered(slot,doc['trace']))
        except ValueError as error:
            require(str(error)=='Unfinished function list','Unexpected exception')
        else:
            raise ValueError('Missing partial call')
        require(len(calls)==len(costs)==s.request and not s.submitted and s.trace==doc['trace']
                and s.tests==len(tests) and set(doc['times'])==set(doc['public'])==tests
                and all(x['role']=='public' and x['seconds']>0 for x in doc['times'].values())
                and calls[-1]['response']['choices'][0]['finish_reason']=='length'
                and costs[-1][1]==slot['limits']['output'],'Wrong truncation boundary')
    expected = dict(starts=1,requests=len(calls),tokens=sum(t[2] for t in costs),
                    actions=len(doc['trace']),tests=len(tests),submitted=False,source=None,
                    stop='truncated_call',category='agent_incomplete',reward=None,
                    server_models=[doc['model']])
    require(doc['audit']==expected,'Accounting drift')
    return expected
