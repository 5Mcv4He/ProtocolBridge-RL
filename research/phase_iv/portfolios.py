"""Production yield of overlapping repair panels, retaining actual costs and exclusions."""
import argparse
from collections import Counter
import json
from . import allocation,budget
from .audio_suite import require


def collect(source):
    """Use only the prospective union. A trial can be charged to several policies."""
    labels = ('coverage','low_tokens','recovery')
    members = {k:[] for k in labels}
    union = []
    for row,d in budget.records(source+'-local'):
        names = d['slot']['policies']
        require(names and len(names)==len(set(names)) and set(names)<=set(labels),'Unknown panel')
        union.append(row)
        for name in names:
            members[name].append(row)
    for panel in members.values():
        starts = Counter((r['task'],r['start']) for r in panel)
        require(len(starts)==18 and set(starts.values())=={3} and
                len({(r['task'],r['start'],r['arm']) for r in panel})==54 and
                {r['arm'] for r in panel}==set(allocation.ARMS),'Missing paired repair')
    require(len({r['trial'] for r in union})==len(union),'Duplicate launch')
    return dict(members,union=union)


def rates(rows):
    result = {k:sum(r[k] for r in rows) for k in
              ('tokens','candidate','repair','submitted','untested','requests')}
    result.update(launches=len(rows),judged=sum(r['reward'] is not None for r in rows),
                  contracts=len({r['task'] for r in rows}),
                  distinct_success_files=len({r['source'] for r in rows if r['candidate']}),
                  session_seconds=round(sum(r['seconds'] for r in rows),3))
    for k in ('candidate','repair'):
        result[k+'_per_million'] = round(1e6*result[k]/result['tokens'],3)
        result[k+'_per_session_hour'] = round(3600*result[k]/result['session_seconds'],3)
    return result


def evaluate(series):
    require(series and len(set(series))==len(series),'Repeat source')
    parts = {s:collect(s) for s in series}
    def pool(keys):
        return {name:rates([r for s in keys for r in parts[s][name]])
                for name in parts[series[0]]}
    tables = dict(all_sources=pool(series),sources={s:pool([s]) for s in series})
    if len(series)>1:
        tables['omit_one'] = {s:pool([t for t in series if t!=s]) for s in series}
    return tables


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('series',choices=allocation.SEEDS,nargs='+')
    print(json.dumps(evaluate(cli.parse_args().series),indent=2))
