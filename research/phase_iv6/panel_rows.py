"""Add the separate supervised evaluation windows to the joint research inventory."""
from . import baseline, matrix, panel
from .coverage import read, require


def rows(root,index,pin,seen):
    starts = {t['condition']:t for t in matrix.new_starts()}
    entries = {x['config']:x for x in panel.roster()}
    for name,records,_ in baseline.collect(root,index,pin,seen):
        for r,doc in zip(records,read(root/name/'records.jsonl'),strict=True):
            slot = doc['slot']
            key = slot['condition']
            parents = set()
            if name.startswith('wave6-std-'):
                item = entries[r['config']]
                family = item['family']
                meta = {k:item[k] for k in ('role','capability','activity','base','complexity','engineering_object')}
                meta.update(domain=item['role'],reference_trial=item['anchor'],study_role='standard')
                parents.add(item['anchor'])
            else:
                start = starts[key]
                require(start['task']==r['task'] and start['origin']==r['origin'],'Unknown task')
                family = start['family']
                base = start['parent']
                domain,ability = {
                    'finite-uart-task-v1':('serial','frame timing, capture and parity'),
                    'isolated_power_domain':('power control','drain, isolation and restoration order'),
                    'timestamp_capture':('event capture','overrun and same-cycle replacement'),
                    'stride_dma':('data movement','row stride, byte tails and stalls'),
                    'saturating_fir':('digital filtering','sample history, rounding and clipping'),
                }[family]
                role = 'observer' if start['activity'] in ('checker_design','scoreboard') else 'producer'
                meta = dict(domain=domain,base=base,role=role,activity=start['activity'],
                            capability=ability,engineering_object=base,study_role='role_comparison',
                            complexity=['synchronous','post_edge_alarm' if role=='observer' else 'driven_outputs'])
            usage = [r['disposition']]
            if r['repair']:
                usage.append('retested_repair')
            row = dict(r,phase='IV.6',cohort=name,family=family,status='followup',
                       arm=slot['arm'],usage=usage,exclude=[])
            row.update(meta)
            group = 'io_patch_av4_i_00' if family=='io_envelope' else family
            t = dict(task=r['task'],keep_together=group,file=r['file'])
            full = dict(row,trace=doc['trace'],submission=doc.get('submission'))
            yield row,(t,full,'followup',doc['initial'],parents)
