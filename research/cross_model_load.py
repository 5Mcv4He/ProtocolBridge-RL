"""Measure archived resource demand on matched visible inputs. Never extrapolate missing costs."""
import argparse
from collections import defaultdict
import csv
from pathlib import Path
from statistics import median

from research.cross_model_v1 import campaign, history
from research.cross_model_v1.episode import read,sha
from research.cross_model_v1.transport import require

FIELDS = ('tokens','seconds')
STATS = (min,median,max)


def rows(registry, manifest):
    mapping=history.mapping(registry,manifest)
    entries,matrix=campaign.inventory(registry)
    prior=read(registry.parent/'history-map.json')
    require(prior['registry']==mapping['registry'] and prior['origin']==mapping['history']
            and prior['builder']==sha(history.__file__),'Changed historical projection')
    matching=defaultdict(list)
    for group in mapping['groups'].values():
        if group['input_bytes']!='same_visible_inputs':
            continue
        key=group['matching_condition']
        for number in group['history_lines']:
            record=mapping['resources'][number-1]
            require(record['line']==number and group['task']==entries[key]['task_id'],'Wrong archive index')
            matching[key].append((record,group['feedback'] or 'unknown'))
    for ordinal,key in enumerate(dict.fromkeys(r['condition'] for r in matrix),1):
        entry=entries[key]
        old=matching[key]
        out=dict(ordinal=ordinal,task=entry['task_id'],kind=entry['kind'],base=entry['base'],
                 condition=key,source_lines=' '.join(map(str,sorted(r['line'] for r,_ in old))),
                 records=len(old),feedback=' '.join(sorted({arm for _,arm in old})),
                 quality_flags=sum(r['quality_hold'] is True for r,_ in old))
        for k in FIELDS:
            numbers=[r[k] for r,_ in old if r[k] is not None]
            require(all(type(x) in (int,float) and 0<=x<float('inf') for x in numbers),'Bad cost')
            out[k+'_observed']=len(numbers)
            for stat in STATS:
                out[k+'_'+stat.__name__]=stat(numbers) if numbers else None
        yield out


def export(directory,manifest,out):
    data=list(rows(directory,manifest))
    require(len({r['condition'] for r in data})==len(data),'Duplicate rows')
    with out.open('x',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(data)
    for kind in sorted({r['kind'] for r in data}):
        part=[r for r in data if r['kind']==kind and r['records']]
        print(kind,len(part),sum(r['records'] for r in part),
              {k:sum(r[k+'_median'] for r in part if r[k+'_observed']) for k in FIELDS})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('directory','manifest','out'):
        p.add_argument(name,type=Path)
    export(**vars(p.parse_args()))
