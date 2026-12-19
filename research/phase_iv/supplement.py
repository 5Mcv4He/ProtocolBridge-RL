"""Audit the coverage extension separately against the previous portable bundle."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path

from . import budget,coverage,delivery,scorecard,interrupted
from .audio_suite import require,v

ROOT = budget.ROOT


def records(bundle,path):
    seen = set()
    with path.open() as f:
        for item,line in zip(coverage.inventory(bundle),f,strict=True):
            d = json.loads(line)
            require(d['slot']==item['slot'],'Order or profile mismatch')
            interrupted.check(d,seen)
            row = budget.entry(item['profile'],d)
            key = delivery.configuration(d['slot'],row['file'])
            require(item['config']==key,'Configuration mismatch')
            yield item,scorecard.trial(dict(row,config=key),d),d


def totals(rows):
    return {k:sum(r[k] for r in rows) for k in
            ('requests','tokens','cache','output','reviewed','submitted','untested','accepted',
             'failed','unjudged','effective_repair')} | dict(starts=len(rows))


def audit(bundle,path,seal,started,elapsed):
    rows = []
    by = defaultdict(list)
    stops = []
    ids = set()
    for item,row,d in records(bundle,path):
        ids.update(c["response"]["id"] for c in d["calls"])
        if row["interrupted"]:
            stops.append(item)
        rows.append(row)
        by[item['reason'],item['profile']].append(row)
    counts = totals(rows)
    require(counts['starts']==306 and
            len({r['config'] for r in rows})==306,'Incomplete extension')
    require(counts['reviewed']+sum(r['interrupted'] for r in rows)==306,'Missing status')
    p = coverage.protocol()
    require(counts['requests']<=p['max_requests'] and counts['tokens']<=p['token_stop']
            and 2*counts['tokens']+6*counts['output']<=p['fee_stop_micro'],'Exceeded limit')
    require(len(stops)==1 and stops[0]['reason']=='untried','Wrong interruption')
    original = stops[0]
    extra = ROOT/'coverage-finish.json'
    doc = v.read(extra)
    slot = original['slot']
    require(doc['slot']==dict(slot,trial='finish-'+slot['trial']),'Changed recovery condition')
    interrupted.check(doc,ids)
    recovery = budget.entry(original['profile'],doc)
    require(not recovery['interrupted'] and len(ids)==counts['requests']+recovery['requests'],
            'Missing or repeated recovery')
    final_null = counts['unjudged']-int(recovery['reward'] is not None)
    s = scorecard.summarize(rows)
    # This is a coverage audit, not a replacement for the joint isolation graph.
    del s['keep_together']
    return dict(protocol=p,seal=seal,started=started,elapsed=elapsed,sha256=v.sha(path),
                current=dict(configurations=1471,untried=0,previously_judged=1165,
                             ever_judged=1471-final_null,null_only=final_null),
                separate_recovery=dict(original=slot['trial'],sha256=v.sha(extra),
                    result=totals([scorecard.trial(dict(recovery,config=original['config']),doc)])),
                all=s,groups={k:{name:totals(group) for (label,name),group in by.items() if label==k}
                              for k in ('untried','followup')})


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundle',type=Path)
    args = parser.parse_args()
    stored = v.read(ROOT/'coverage.json')
    actual = audit(args.bundle,ROOT/'coverage.jsonl',stored['seal'],stored['started'],stored['elapsed'])
    require(actual==stored,'Changed extension')
    print(json.dumps(actual['current']))
