"""Build an operator policy from a reviewed preflight and explicit, non-overlapping grants."""
from collections import Counter
import argparse
import json
from pathlib import Path
from . import campaign
from .episode import read,sha
from .transport import MODELS,require


def freeze(registry,bundle,check,monitor,root,authorization):
    receipt=read(check)
    require(receipt['index']==sha(registry/'index.json') and receipt['bindings']==sha(bundle)
            and receipt['source_files']==campaign.code(),'Repeat preflight on the current checkout')
    rows,matrix=campaign.inventory(registry)
    require(not root.exists(),'Select a new root for a new grant. Resume using the original policy.')
    grant=read(authorization)
    mode=grant['mode']
    require(mode in ('compatibility','paired'),'Unsupported plan')
    providers=grant['providers']
    pilot=mode=='compatibility'
    require((pilot and len(providers)==1 and set(providers)<=set(MODELS))
            or (not pilot and set(providers)==set(MODELS)),'Wrong providers')
    for k,v in providers.items():
        require(set(v)=={'max_starts','max_micro_cny','reported_tokens_stop','deadline_utc_seconds'}
                and all(type(n) is int and n>0 for n in v.values()),'Positive explicit limits required')
        require(not pilot or v['max_starts']==1,'Single compatibility slot only')
        v.update(input_micro_cny=2 if k=='deepseek' else 10,output_micro_cny=8 if k=='deepseek' else 30)
        campaign.reserve(v,Counter(),dict(max_tokens=campaign.LIMITS['output_per_response']))
    enabled=([campaign.PILOT] if pilot else sorted({s['task'] for s in matrix}))
    for s in matrix:
        if s['task'] in enabled:
            require(receipt['results'][s['condition']]['status']=='bound','Unresolved selection')
    compatibility={}
    if not pilot:
        for k in MODELS:
            folder=Path(grant['evidence'][k]).resolve()
            seal=campaign.compatibility(k,folder,rows,read(bundle))
            compatibility[k]=dict(folder=str(folder),seal=seal)
    return dict(root=str(root.resolve()),mode=mode,authorization=sha(authorization),preflight=sha(check),
                index=receipt['index'],bindings=receipt['bindings'],source_files=receipt['source_files'],
                monitor_config=sha(monitor),min_disk=2**32,min_memory=2**30,disk_reserve=200_000_000,
                enabled=enabled,providers=providers,compatibility=compatibility)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ('registry','bundle','check','monitor','root','authorization','policy'):
        parser.add_argument(k,type=Path)
    args=vars(parser.parse_args())
    path=args.pop('policy')
    doc=freeze(**args)
    with path.open('x') as f:
        json.dump(doc,f,indent=2)
        f.write('\n')
