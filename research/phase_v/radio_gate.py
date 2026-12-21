"""Associate finite readback sequences with external VIP qualification."""
from task_families.radio_repair.verify import Grade,design,ports,campaign,challenge,fingerprint,require
from research.phase_iv6.coverage import digest,read
from research.phase_iii.challenges import observation
from pathlib import Path

FAILURES = dict(header='drive',no_read_drive='drive',wrong_read_address='payload',
                parity_inverted='parity',park_not_zero='park',
                wrong_update_semantics='payload',dual='parity')


def controls():
    for p in design.objects():
        for k in design.LEGAL+design.STARTS[1:]:
            src = ports.strip_comments(p.source(k))
            require(not campaign.source_policy(src),'Control outside RTL profile')
            yield p,k,src


def inputs():
    for p,k,src in controls():
        for role in ('public','terminal','heldout'):
            mat = design.material(p,role)
            info = dict(task=p.name,control=k,parent=p.parent,stage=role,spec=fingerprint(p.spec()),
                        source=fingerprint(src),bench=fingerprint(mat[0]),frames=mat[2])
            yield info,mat,src


def verify(info,r):
    k = info['control']
    if k in design.LEGAL:
        require(observation(r)==dict(status='pass',observations=info['frames']),'Incomplete bus')
    else:
        require(r['status']=='counterexample' and r['check']==FAILURES[k] and
                0<=r['index']<info['frames'] and r['actual']!=r['expected'] and
                set(r['actual'])<={'0','1'},'Wrong bus witness')


def run(prefix):
    for info,m,src in inputs():
        r = challenge.simulate(prefix,m,src)
        verify(info,r)
        yield dict(info,**r)


def audit(opened,industrial,prefix=None,replay=False):
    for (info,m,src),row in zip(inputs(),read(opened),strict=True):
        require(info.items()<=row.items(),'Changed bus schedule or source')
        verify(info,row)
        if replay:
            require(observation(challenge.simulate(prefix,m,src))==observation(row),'Open result drift')
    prior = {r['case']:r['industrial'] for r in read(Path('experiments/phase-iv6/radio.jsonl'))}
    for (p,k,src),entry in zip(controls(),read(industrial),strict=True):
        r = entry['industrial']
        if entry['origin']!='new':
            require(prior.get(entry['origin'])==r,'Invalid previous control')
        stim,coverage = campaign.corpus(p.mode,'terminal')
        commands = str(len(stim))+'\n'+''.join(' '.join(map(str,x))+'\n' for x in stim)
        require(r['inputs']==fingerprint(commands) and r['task']==p.parent and
                (entry['control'],entry['contract'])==(k,p.name) and r['source']==fingerprint(src) and
                r['grader']==digest(Path(campaign.__file__)) and
                r['verifier']==digest(Path(campaign.__file__).with_name('tb.sv')),'VIP identity drift')
        require(all(r[stage+'_exit']==0 and r[stage+'_seconds']>0 and len(r[stage+'_sha256'])==64
                    for stage in ('compile','simulation')),'Incomplete transaction comparison')
        if k in design.LEGAL:
            require(r['category']=='pass' and r['reward']==1 and r['activity']==coverage,
                    'Incomplete legal case')
        else:
            require(r['reward']==0 and r['category'] in ('transaction_mismatch','protocol_timing_error'),
                    'Not an observed device fault')
