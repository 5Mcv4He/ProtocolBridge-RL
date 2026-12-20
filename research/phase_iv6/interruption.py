"""Audit the short, pre-grade storage stops without issuing a replacement call."""
from pathlib import Path
from tempfile import TemporaryDirectory
from research.phase_iii import observe,reader
from research.phase_iii.exchange import v,require,fingerprint
from research.phase_iv import bench,diagnosis


class NotSent(Exception):
    pass


def replay(doc,seen):
    slot,meta,calls = doc['slot'],doc['task'],doc['calls']
    attempt = doc['stage']=='public_guard'
    require(doc['schema']=='storage-stop-1' and doc['model']=='deepseek-flash'
            and doc['provider']=='deepseek' and doc['stage'] in ('public_guard','request_guard')
            and not {'reserved','submission','heldout','reference'} & doc.keys()
            and doc['terminal']==dict(reward=None,category='agent_incomplete')
            and meta['task_id']==slot['task'] and set(doc['initial'])=={meta['deliverable'],'spec.md'}
            and fingerprint(doc['initial']['spec.md'])==slot['spec']
            and fingerprint(doc['initial'][meta['deliverable']])==slot['initial'],
            'Changed storage stop')
    actions = []
    hits = []
    def send(i,body,timeout):
        if i==len(calls)+1:
            require(not attempt, 'Unexpected continuation')
            raise NotSent
        item = calls[i-1]
        m = item['response']
        require(i==len(hits)+1 and item['request']==v.api.digest(body)
                and m['id'] not in seen and m['model']==doc['model'] and
                not any(c['message'].get('reasoning_content') for c in m['choices']), 'Receipt mismatch')
        seen.add(m['id'])
        hits.append(v.api.metering(m))
        actions.extend([i]*len(v.api.calls(m)[0]))
        return m

    interrupted = []
    def guard(src,out,role):
        interrupted.append((v.sha(src),role))
        raise AssertionError('Recorded guard stop')

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        files = {name:root/name for name in doc['initial']}
        for k,f in files.items():
            f.write_bytes(doc['initial'][k].encode())
        s = v.start(root,meta,files,guard,v.Limits(**slot['limits']))
        try:
            if 'instrument' in slot:
                reason = bench.solve(s,slot,send,lambda:0)
            else:
                if 'line_study' in slot or 'localization' in slot:
                    diagnosis.attach(s,slot,recorded=doc['trace'])
                else:
                    observe.attach(s,slot)
                reason = v.solve(s,send,lambda:0)
        except NotSent:
            reason = 'request_guard'
        require(reason==('public_infrastructure' if attempt else 'request_guard')
                and len(calls)==len(hits)>0 and not s.submitted and s.tests==int(attempt)
                and interrupted==([(s.trace[-1]['observation']['source_sha256'],'public')]
                                  if attempt else []), 'Wrong stop boundary')
        for e,i in zip(s.trace,actions,strict=True):
            e['observation_delivered'] = i<len(calls)
        require(s.trace==doc['trace'], 'Changed activity')
    expected = dict(starts=1,requests=len(calls),tokens=sum(t[2] for t in hits),
                    actions=len(actions),tests=int(attempt),submitted=False,source=None,
                    stop=doc['stage'],category='infrastructure_storage',reward=None,
                    server_models=[doc['model']])
    require(doc['audit']==expected,'Storage accounting drift')
    return expected


def entry(doc,planned,seen):
    stalled = doc['schema']=='timeout-scope-1'
    partial = stalled or doc['schema']=='truncated-scope-1'
    if partial:
        from .partial import replay as review
        a = review(doc,seen)
    else:
        a = replay(doc,seen)
    slot = doc['slot']
    signals = reader.signals(dict(doc,schema='public-stop-1') if stalled else doc if partial else dict(doc,public={},schema='public-stop-1' if a['tests'] else doc['schema']))
    first = next((e['observation']['status'] for e in doc['trace']
                  if e['executed'] and e['action']['tool']=='test' and partial),'NONE')
    signals['disposition'] = 'interrupted'
    metering = [c['response']['usage'] for c in doc['calls']]
    return dict(a,**signals,config=planned['config'],provider=doc['provider'],model=doc['model'],
                trial=slot['trial'],family=slot['kind'],object=slot['task'],task=slot['task'],
                condition=slot['condition'],spec=slot['spec'],limits=slot['limits'],arm=slot['arm'],
                origin=slot['origin'],feedback=slot['feedback'],cohort=planned['profile'],
                activity='pattern_repair' if slot['kind']=='pin_atpg' else 'module_repair',
                file=doc['task']['deliverable'],start=slot['initial'],keep_together=slot['kind'],
                request_seconds=sum(c['seconds'] for c in doc['calls']),
                seconds=doc['seconds'],grade_seconds=sum(t['seconds'] for t in doc.get('times',{}).values()),
                usage=['interruption'],
                exclude=[a['category']],repair=False,interrupted=True,reviewed=False,candidate=False,
                output=sum(x['completion_tokens'] for x in metering),
                cache=sum(x['prompt_cache_hit_tokens'] for x in metering),
                first=first,untested=False)
