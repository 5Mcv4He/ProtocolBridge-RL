"""Audit passing intermediate files without changing submission or historical reward."""
from collections import Counter
from pathlib import Path

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import require
from . import (queue_results, queue_budget, capture_audit, capture_panel, capture_results, consume, host_industry,
               host_results, host_wave, production_results, sample_industry, sample_wave)

ROOT = host_results.ROOT
PIN = '63f3561751c882a16f2286339b15d5425097b6d192fc015ec6dd1347b2e0467b'


BUDGET_PIN = '2715449bfade74164f17d0852cd480a57958aa7e19e277f9b48006af54a36615'


def sources(budget):
    if budget:
        return [(queue_results,queue_budget)]
    return [(capture_results,capture_panel),(host_results,host_wave)]


def histories(archive, panel):
    if archive in (host_results,queue_results):
        pins = consume.single(consume.authenticated(archive.ROOT/'release.jsonl',archive.PIN))
    else:
        pins = archive.manifest()
    entries = panel.index()
    for job,doc in production_results.documents(archive.ROOT,entries,pins,panel):
        yield job,doc,entries[job['config']]


def events(doc):
    """Index public feedback by file digest. An offline measurement never reaches the agent."""
    trace = [e for e in doc['trace'] if e['executed']]
    edits = []
    exposed = set()
    for e in trace:
        tool = e['action']['tool']
        if tool=='edit':
            require(e['observation']['source_sha256']==fingerprint(e['action']['content']),
                    'Changed edit')
            edits.append(e)
        elif tool=='test' and e['observation_delivered']:
            result = e['observation']
            if result['status'] in ('PASS','FAIL','INVALID'):
                exposed.add(result['source_sha256'])
    return edits,exposed


def scan(prefix,*,budget=False):
    seen = set()
    for archive,panel in sources(budget):
        for job,doc,entry in histories(archive,panel):
            key = job['trial']
            require(key not in seen,'Repeated trial')
            seen.add(key)
            if archive is host_results:
                measured = archive.replay(entry[3],doc)
            else:
                measured = capture_results.stream_replay.revisions(entry,doc,prefix)
            edits,exposed = events(doc)
            limits = doc['slot']['limits']
            tests = [e['action_index'] for e in doc['trace']
                     if e['executed'] and e['action']['tool']=='test']
            checked = {e['observation']['source_sha256'] for e in doc['trace']
                       if e['executed'] and e['action']['tool']=='test'
                       and e['observation']['status'] in ('PASS','FAIL','INVALID')}
            winners = []
            for e,obs in zip(edits,measured['edits'],strict=True):
                require(e['observation']['source_sha256']==obs['source'],'Revision mismatch')
                if obs['assigned']['reward']==1:
                    action = e['action_index']
                    winners.append(dict(action=action,source=obs['source'],
                                        executed_test=obs['source'] in checked,
                                        tested=obs['source'] in exposed,
                                        actions_left=limits['actions']-action,
                                        tests_left=limits['tests']-sum(t<action for t in tests)))
            a = doc['audit']
            yield dict(trial=key,edits=len(edits),passing=winners,stop=a['stop'],reward=a['reward'],
                       lost=bool(winners and a['reward']!=1),last_edit=edits[-1]['action_index'] if edits else None)
    require(len(seen)==(48 if budget else 144),'Partial panel')


def examples(rows,prefix,*,budget=False):
    targets = {r['trial']:r for r in rows if r['lost']}
    for archive,panel in sources(budget):
        for job,doc,entry in histories(archive,panel):
            if job['trial'] not in targets:
                continue
            row = targets.pop(job['trial'])
            bank,item,slot,p = entry
            edits = {e['action_index']:e['action']['content'] for e in events(doc)[0]}
            for hit in row['passing']:
                text = edits[hit['action']]
                require(fingerprint(text)==hit['source'],'Different intermediate candidate')
                grader = bank.engine.Grade(p) if archive is host_results else bank.engine.Grade(p,prefix)
                public = sample_wave.grade(grader,type(grader).replay,text,item['file'],'public')
                require(public['reward']==1,'Intermediate pass rejected by public check')
                if archive is host_results:
                    rule = host_wave.engine.parse(p,text.encode())
                    compiled = [(rule,1,None)]
                    for k in ('alternate','direct','rewrite'):
                        compiled.append((host_wave.engine.parse(p,p.source(k).encode()),int(k=='alternate'),k))
                    src,mat = host_industry.assemble(p,compiled)
                    expected = dict(status='pass',observations=mat[2])
                else:
                    require(not bank.engine.Grade(p,prefix).policy(text),'Candidate not eligible')
                    src = capture_audit.ports.strip_comments(text)
                    mat = (capture_audit.collector_audit.material(p) if p.family=='swd'
                           else capture_audit.material(p))
                    expected = capture_audit.check(p,text,prefix)['observation']
                yield dict(task=p.name,control=row['trial']+'-edit-'+str(hit['action']),
                           trial=row['trial'],action=hit['action'],candidate=hit['source'],
                           stage='offline_edit',source=fingerprint(src),bench=fingerprint(mat[0]),
                           vectors=fingerprint(mat[1]),length=mat[2],expect=expected),mat,src
    require(not targets,'Absent trial')


def verify(info,result):
    sample_industry.verify(info,result)


def verify_rows(rows,prefix,*,budget=False):
    folder,pin = (queue_results.ROOT,BUDGET_PIN) if budget else (ROOT,PIN)
    records = consume.authenticated(folder/'intermediate-vcs.jsonl',pin)
    for (info,_,_),r in zip(examples(rows,prefix,budget=budget),records,strict=True):
        require(info.items()<=r.items(),'Revision evidence drift')
        verify(info,r)
    def opportunity(hit):
        if not hit['actions_left']:
            return 'no_action'
        return 'test_exhausted' if not hit['tests_left'] else 'both_available'

    return dict(trials=len(rows),edits=sum(r['edits'] for r in rows),
                first_pass=Counter(opportunity(r['passing'][0]) for r in rows if r['passing']),
                any_pass=sum(bool(r['passing']) for r in rows),lost=[r for r in rows if r['lost']])


def audit(prefix,*,budget=False):
    return verify_rows(list(scan(prefix,budget=budget)),prefix,budget=budget)


if __name__=='__main__':
    import argparse,json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prefix',type=Path)
    parser.add_argument('--queue-budget',action='store_true')
    args = parser.parse_args()
    print(json.dumps(audit(args.prefix,budget=args.queue_budget),indent=2))
