"""Re-examine every historical retrieval with a public pass but a failed current verdict."""
from research.phase_iv6.coverage import require
from research.phase_iii.challenges import observation
from . import public_selection as policy,withdrawal
from .rule_pairs import fingerprint,sim


def jobs(rows,prefix):
    slots = {i['key']:(i,s,z) for i,s,z in policy.clocked_entry.qualified().catalog()}
    texts = {fingerprint(text):text for _,text in policy.archive()}
    for row in rows:
        answer = row['adaptive']
        if row['source']!='archive' or answer['reward']!=0 or 'PASS' not in answer['tests']:
            continue
        item,_,params = slots[row['problem']]
        _,bank,d,_,_ = params[-1]
        require(row['config']==item['config'],'Unbound candidate')
        grade = bank.engine.Grade(d,prefix)
        text = texts[answer['answer']]
        require(not grade.policy(text),'Unsupported HDL')
        rtl = sim.ports.strip_comments(text)
        check = 'withdrawal' if d.observer else 'terminal'
        for label,mat in [('public',grade.steps.material(d,'public')),
                          (check,withdrawal.material(d.name) if d.observer else grade.steps.material(d,'terminal'))]:
            result = observation(sim.challenge.simulate(prefix,mat,rtl))
            require(result['status']==('pass' if label=='public' else 'counterexample'),
                    'Different diagnosis')
            yield dict(task=d.name,problem=row['problem'],control=label,delivery=answer['answer'],
                       length=mat[2],bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),
                       source=fingerprint(rtl),expect=result),mat,rtl


def project(info,result):
    require(info.items()<=result.items() and observation(result)==info['expect'] and
            result['compile_exit']==result['run_exit']==0,'Divergence or failed tool')
    return dict({k:value for k,value in info.items() if k!='expect'},
                outcome=info['expect']['status'],observation=policy.semantics.key(info['expect']),
                **{k:result[k] for k in ('compile_sha256','run_sha256','compile_seconds','run_seconds')})
