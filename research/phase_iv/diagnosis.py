"""Public failing-test interventions. No terminal or reserved observer here."""
from functools import lru_cache

from . import audio_delta as bits, audio_suite, edge
from .audio_suite import require, fingerprint, v

ARMS = {'A':'category','B':'first_sample','C':'first_and_preservation',
        'D':'first_and_preservation_status'}


@lru_cache(maxsize=32)
def stimuli(kind,p):
    return [row for row,_ in edge.PROFILES[kind][0].check.steps.trace(p,'public')]


def report(slot,initial,text,prefix):
    """Run only on source that produced a real public transition mismatch."""
    kind = slot['kind']
    extended = slot['arm'] in ('C','D','E')
    if kind=='stereo_mailbox':
        p = audio_suite.inventory()[slot['task']]
        check = audio_suite.check
        obs = check.first_error(p,'public',check.parse(text.encode()))
        require(obs['status']=='counterexample','Not a public failure')
        i = obs['index']
        serial,isolated = check.table(p,'public')
        info = dict(index=i,scope=obs['check'],inputs=dict(zip(bits.c.INPUTS,(serial+isolated)[i][0])),
                    outputs_msb_first=bits.c.OUTPUTS,
                    expected=format(int(obs['expected'],16),'03b'),actual=format(int(obs['actual'],16),'03b'))
        if extended:
            summary = bits.delta(p,initial,text)
    else:
        suite,_,_,names = edge.PROFILES[kind]
        p = suite.inventory()[slot['task']]
        stream = edge.capture(kind,p,text,prefix)
        require(isinstance(stream,edge.Stream) and stream.wrong,'Missing public transition')
        first = stream.first
        i = first['edge']
        inputs = stimuli(kind,p)
        info = dict(index=i,scope='public rising edge, zero-based',input_order=names,
                    inputs_ending_here=[list(x) for x in inputs[max(0,i-3):i+1]],
                    outputs_msb_first=first['order'],expected=first['expected'],actual=first['actual'])
        if kind=='page_ingress':
            info['crc_in'] = 'first 16 bits before edge, masked to zero outside body. Other outputs after edge.'
        if extended:
            summary = edge.compare(edge.capture(kind,p,initial,prefix),stream)
    if extended:
        info['mismatched_output_bits_vs_initial'] = {k:summary[k] for k in
                                                    ('before','after','corrected','broken','retained')}
        if slot['arm']=='E':
            from .allocation import location
            info['first_new_damage_vs_initial'] = location(slot,initial,text,prefix)
            require(bool(info['first_new_damage_vs_initial'])==bool(summary['broken']),
                    'Damage and location disagree')
    return info


def attach(s,slot,*,prefix=None,recorded=None):
    """Operator recomputes. Portable playback only reconstructs messages."""
    arms = ARMS
    if 'localization' in slot:
        from . import allocation
        arms = allocation.ARMS
    require(s.actions==0 and arms[slot['arm']]==slot['feedback']
            and s.limits.status==(slot['arm']=='D'),'Unexpected intervention')
    path = s.work/s.filename
    initial = path.read_bytes().decode()
    require(fingerprint(initial)==slot['initial'] and s.task['task_id']==slot['task'],'Different start')
    if slot['arm']=='A':
        return
    handle = s.handle

    def wrapped(action):
        obs = handle(action)
        if obs.get('status')=='FAIL' and obs['category']=='transition_mismatch':
            require(action==dict(tool='test') and s.trace[-1]['observation'] is obs
                    and v.sha(path)==obs['source_sha256'],'Unbound diagnostic')
            if recorded is not None:
                info = recorded[s.actions-1]['observation']['public_sample']
            else:
                info = report(slot,initial,path.read_bytes().decode(),prefix)
                rec = v.read(s.out/f'public-{s.actions:02d}'/'result.json')
                require(rec['evaluation_role']=='public' and rec['source_sha256']==obs['source_sha256']
                        and info['index']==rec['observation']['index'],'First event drift')
            obs['public_sample'] = info
            v.save(s.out/'trace.json',s.trace)
        return obs
    s.handle = wrapped
