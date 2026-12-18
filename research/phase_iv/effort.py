"""Disjoint evidence panels for engineering effort, excluding paid-agent timings."""
import json
from . import suite
from .audio_suite import v,require


def builds(rows):
    # Some captures reuse a fixed executable. Count measured builds only once.
    seen = {}
    seconds = 0
    for key,compile_s,run_s in rows:
        require(len(key)==64 and min(compile_s,run_s)>0 and
                seen.setdefault(key,compile_s)==compile_s,'Conflicting compilation receipts')
        seconds += run_s
    return dict(builds=len(seen),runs=len(rows),compile_s=sum(seen.values()),run_s=seconds)


def controls(rows):
    return dict(runs=len(rows),compile_s=sum(r['compile_seconds'] for r in rows),
                run_s=sum(r['run_seconds'] for r in rows))


def audit():
    def data(stem):
        return v.read(suite.budget.ROOT/(stem+'.json'))
    memory = data('dram')
    probes = builds([(z['build'],z['build_s'],z['simulation_s']) for z in data('audio').values()]
                    +[(z['build'],*z['seconds']) for z in
                      [data('scan'),*data('flash'),*data('display').values()]]
                    +[(z['build'],memory['build_s'],z['remote_s']) for z in memory['runs']])
    groups = []
    for label,(_,name) in suite.GATES.items():
        suite.admission(label)
        if label!='pin':
            groups.append(data(name))
    pin = data('atpg')
    routes = data('router-design-gate')
    return dict(probes=probes,
                open_hdl=controls([r for group in groups for r in group['open']]),
                vcs_hdl=controls([r for group in groups for r in group['industrial']]),
                patterns={k:dict(runs=len(pin[k]),seconds=sum(r['seconds'] for r in pin[k]))
                          for k in ('industrial','open')},
                router_qualification={k:sum(z[k] for z in routes)
                                      for k in ('primary_seconds','supplement_seconds')})


if __name__=='__main__':
    print(json.dumps(audit(),indent=2))
