"""Probe a missing Standard response with independent expected pins and another simulator."""
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import require
from . import consume, registry, path_review, workbench

TRIAL = 'vstd-4-v-6a84431f05de3b'
PIN = '7e2627441a84721be082f975bcf71a7f9635c7d487d62a276d25ca7eb8a04025'


def examples():
    episode = registry.trace(TRIAL)
    doc,row = episode['transcript'],episode['record']
    last = doc['trace'][-1]
    text = [e['action']['content'] for e in doc['trace'] if e['executed'] and e['action']['tool']=='edit'][-1]
    require(row['submitted'] is False and row['reward'] is None and not row['reviewed']
            and last['observation']['status']=='ENV_ERROR' and
            registry.fingerprint(text)==doc['interruption']['source']==last['observation']['source_sha256'],
            'Different interruption')
    bank = workbench.BANKS['paths']
    _,slot,p = consume.single(x for x in bank.catalog() if x[0]['config']==row['config'])
    require(slot['verifier']==doc['slot']['verifier'] and slot['task']==doc['slot']['task'],
            'Unknown grader')
    for scope,material in [('public',path_review.paths.score.material(p,'public')),
                           ('terminal',path_review.paths.score.material(p,'terminal')),
                           ('witness',path_review.material(p))]:
        for name in ('ring','shift','ordering','candidate'):
            raw = text if name=='candidate' else p.source(name)
            require(not bank.engine.Grade(p,None).policy(raw),'Rejected source')
            src = path_review.paths.ports.strip_comments(raw)
            yield dict(task=p.name,trial=TRIAL,control=scope+'-'+name,scope=scope,variant=name,
                       file=registry.fingerprint(raw),source=registry.fingerprint(src),
                       bench=registry.fingerprint(material[0]),vectors=registry.fingerprint(material[1]),
                       length=material[2]),material,src


def verify(info,r):
    require(all(r[k]==info[k] for k in ('source','bench','vectors')) and all(r[k+'_exit']==0 and r[k+'_seconds']>0 and
            len(r[k+'_sha256'])==64 for k in ('compile','run')),'Invalid simulation')
    status = observation(r)['status']
    require(status in ('pass','counterexample'),'Missing observation')
    if info['variant']!='candidate':
        require((status=='pass')==(info['variant']!='ordering'),'Control did not separate')


def audit():
    records = consume.authenticated(registry.ROOT/'unsubmitted/router.jsonl',PIN)
    results = {}
    for (info,_,_),r in zip(examples(),records,strict=True):
        require(info.items()<=r.items(),'Different input')
        verify(info,r)
        results[info['control']] = observation(r)
    return results


RESET_PIN = '6b30a43a55df1028aa5cd73ea350464742a4aaaaff1259acd0ebaec1fa0b1a28'


def isolate():
    """Warm up on an actual reset edge, then separately perturb take and response data."""
    _,(bench,_,n),candidate = next(x for x in examples() if x[0]['variant']=='candidate')
    # Exercise both suspect predicates separately and together. No submitted file is changed.
    a = '(data != got_payload)'
    b = "(data != 8'b00000000)"
    require(candidate.count(a)==candidate.count(b)==1,'Unexpected candidate')
    variants = {'original':candidate,
                'gate_comparison':candidate.replace(a,"((eligible ? data : 8'd0) != got_payload)"),
                'drop_extra':candidate.replace(b,"1'b0")}
    variants['both'] = variants['gate_comparison'].replace(b,"1'b0")
    variants['control'] = next(x[2] for x in examples() if x[0]['variant']=='ring')
    # Skip checking only the warm-up cycle. Check all-zero observed device outputs.
    require(bench.count('if(answer!==actual)')==1,'Bench drift')
    tb = bench.replace('if(answer!==actual)','if(i>0 && answer!==actual)')
    require('stimulus[28:21], stimulus[20:19]' in bench,'Changed packing')
    for case,data,take in [(0,0,0),(1,0,2),(2,1,0)]:
        # 42 input bits and one comparison bit. Data bit zero lies at bit 22.
        warm = 1<<42
        drive = warm | (data<<22) | (take<<20)
        vec = f'{warm:043b}\n'+f'{drive:043b}\n'*(n-1)
        for name,src in variants.items():
            yield dict(task='router_ownership_rotate_scoreboard_v1',trial=TRIAL,
                       control=f'isolated-{case}-{name}',data=data,take=take,variant=name,
                       source=registry.fingerprint(src),bench=registry.fingerprint(tb),
                       vectors=registry.fingerprint(vec),length=n), (tb,vec,n),src


def isolated():
    records = consume.authenticated(registry.ROOT/'unsubmitted/reset.jsonl',RESET_PIN)
    for (info,_,_),r in zip(isolate(),records,strict=True):
        require(info.items()<=r.items(),'Different reset intervention')
        verify_reset(info,r)
        yield info['control'],observation(r)


def verify_reset(info,r):
    verify(dict(info,variant='candidate'),r)
    if info['variant']=='control':
        require(r['status']=='pass','Nonzero expected output on reset')
