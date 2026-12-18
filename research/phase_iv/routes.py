"""Full designs under the amended handshake contract, isolated from the frozen pool."""
import json
from pathlib import Path
import re

from research.phase_iii import routing_study as prior
from .audio_suite import v,require
from .audio_wire import ROOT


def allocation(records):
    old = v.read(prior.ROOT/'router-qualification.json')
    tags = prior.qualifications(old)
    lookup = {r['task_id']:r for r in map(json.loads,
              Path('experiments/cross-model-v1/registry/entries.jsonl').read_text().splitlines())
              if r['task_id'] in tags}
    require(len(records)==len(tags)==len(lookup)==5,'Missing map')
    for i,(item,other) in enumerate(zip(old,records,strict=True)):
        k = item['binding']['task']
        slot = lookup[k]
        require(other['task']==k and other['initial']==slot['initial']
                and other['spec']==item['binding']['spec'] and other['verifier']==tags[k]
                and {item['control'],other['label']}==set(prior.router.half_reset.LEGAL)
                and item['source']!=other['source'] and other['initial'] not in (item['source'],other['source'])
                and other['reward']==1 and other['cases']==27 and other['checked']>0
                and other['aborted']>=0 and other['planned']==other['checked']+other['aborted']
                and min(other['primary_seconds'],other['supplement_seconds'])>0
                and all(re.fullmatch('[a-f0-9]{64}',other[h]) for h in ('receipt','seal','source')),
                'Incomplete qualification')
        require(set(other['supplement'])==set(prior.gate.ANCHORS),'Missing challenge')
        for mode,h in prior.gate.ANCHORS.items():
            rows = prior.gate._review(mode,h)[1]
            [control] = [x for x in rows if x['task']==k and x['case']==other['label']]
            require(control['source']==other['source'] and
                    control['vcs_result']==other['supplement'][mode] and
                    control['vcs_result']['status']=='pass','Different cancellation check')
        fields = dict(task=k,origin='design',initial=other['initial'],spec=other['spec'],
                      verifier=tags[k],kind='router_ownership',bank=v.api.digest(other))
        yield dict(**fields,condition=v.api.digest(fields),trial=f'router-design-{i}',
                   arm='full',feedback='category',
                   limits=vars(v.Limits(2,False,seconds=2400,tool_seconds=1800)))


if __name__=='__main__':
    rows = v.read(ROOT/'router-design-gate.json')
    print('Amended full-design entries',len(list(allocation(rows))))
