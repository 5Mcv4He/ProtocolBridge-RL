"""Follow the first delivered failure through the next changed, tested version.

Only public tests qualify. Compare whole finite decision tables, never count an
unexercised edit as a repair. An additional HDL pass verifies both error sets.
"""
import argparse
from collections import Counter
from pathlib import Path
import json

from task_families.lin_service import verify as logic
from . import preservation_study as keep, service_study as service, sideband_study as joined
from . import assignment_guard as guard, suite
from .exchange import v, fingerprint, require, replay

PROFILES = ('keep-study','scope-study','join-study')


def table(profile,s,text):
    raw = text.encode()
    if profile=='keep-study':
        c = keep.pair.cells.generate.Cell(s['kind'])
        bad,_ = keep.evaluate(c,s['encoding'],text,'public')
        if bad is None:
            return None
        if s['encoding']=='S':
            sv = keep.pair.sv
            rtl = sv.render(c,sv.tree(c,raw))
        else:
            named = keep.pair.named
            rtl = named.verify.render(c,named.verify.parse(c,named.translate(c,raw)))
        return {int(x,2) for x in bad},len(c.pins),rtl,'decide',1,c
    require(profile in PROFILES and guard.allowed(raw),'Invalid service profile or operator')
    family = service.contract if profile=='scope-study' else joined.sb.verify.cat
    c = family.Contract(s['kind'],s['variant'])
    try:
        bad = set(logic.errors(c,raw))
    except logic.logic.Invalid:
        return None
    rtl = logic.circuit(c,logic.logic.parse(raw,c.inputs,c.outputs))
    return bad,len(c.inputs),rtl,'policy',len(c.outputs),c


def monitor(data):
    bad,n,rtl,module,m,c = data
    size = 1<<n
    def answer(bits):
        if module=='decide':
            return int(c.truth(bits))
        return int(''.join(map(str,map(int,c.expected(bits)))),2)
    expected = [answer(tuple(map(int,f'{i:0{n}b}'))) for i in range(size)]
    mem = ''.join(f'{(a<<1)|int(i in bad):0{m+1}b}\n' for i,a in enumerate(expected))
    inp = 'pins' if module=='decide' else ','.join(f'pins[{j}]' for j in reversed(range(n)))
    out = 'val' if module=='decide' else ','.join(f'val[{j}]' for j in reversed(range(m)))
    tb = f"""module monitor;
reg [{n-1}:0] pins;
reg [{m}:0] predicted [0:{size-1}];
wire [{m-1}:0] val;
{module} dut({inp},{out});
integer j;
initial begin
 $readmemb("input.mem", predicted);
 for(j=0;j<{size};j=j+1) begin
  pins=j; #1;
  if ((val != predicted[j][{m}:1]) !== predicted[j][0]) begin
   $display("DIVERGED %0d",j);
   $finish;
  end
 end
 $display("COMPLETE {size}");
 $finish;
end
endmodule
"""
    return (tb,mem,size),rtl


def measure(first,later):
    require(first,'No first error')
    return dict(target=min(first),cleared=min(first) not in later,
                before=len(first),removed=len(first-later),added=len(later-first),
                remaining=len(later),same=first==later,resolved=not later)


def observe(profile,d,prefix=None,simulate=False):
    r = replay(d)
    s = d['slot']
    require(s==suite.inventory(profile)[s['trial']],'Unbound intervention')
    src = d['initial'][d['task']['deliverable']]
    first = None
    z = dict(profile=profile,trial=s['trial'],object=s['kind'],condition=s['condition'],
             arm=s['arm'],reward=r['reward'],first=None,after=None,pair=None)
    for e in d['trace']:
        if not e['executed']:
            continue
        a = e['action']
        if a['tool']=='edit':
            src = a['content']
        elif a['tool']=='test':
            obs = e['observation']
            require(obs['source_sha256']==fingerprint(src),'Observed wrong file')
            if obs['status']=='INVALID':
                continue
            if first is None and (not e['observation_delivered'] or obs['status']!='FAIL'):
                continue
            if first is not None and fingerprint(src)==z['first']['source']:
                continue
            values = table(profile,s,src)
            require(values is not None and obs['status']==('FAIL' if values[0] else 'PASS'),
                    'Disagreement with public result')
            item = dict(action=e['action_index'],source=fingerprint(src),status=obs['status'],
                        errors=v.api.digest(sorted(values[0])),width=values[1])
            mat,rtl = monitor(values)
            item.update(bench=fingerprint(mat[0]),predictions=fingerprint(mat[1]),
                        rtl=fingerprint(rtl))
            if simulate:
                check = logic.challenge.simulate(prefix,mat,rtl)
                require(check['status']=='pass' and check['observations']==mat[2],'HDL mismatch')
                item['check'] = check
            if first is None:
                first = values[0]
                z['first'] = item
            else:
                z.update(after=item,pair=measure(first,values[0]))
                break
    return z


def rows(prefix=None,simulate=False):
    for profile in PROFILES:
        for name in suite.inventory(profile):
            yield observe(profile,v.read(keep.ROOT/profile/(name+'.json')),prefix,simulate)


def summary(group):
    counts = Counter(starts=len(group))
    for r in group:
        counts['delivered'] += int(bool(r['first']))
        p = r['pair']
        if not p:
            continue
        counts.update(changed=1,cleared=int(p['cleared']),same=int(p['same']),
                      tradeoff=int(p['cleared'] and p['added']>0),any_new=int(p['added']>0),
                      resolved=int(p['resolved']),success_after=int(r['reward']==1),
                      new_after_removal=int(p['added']>0 and p['removed']>0))
    return dict(counts)


def confirm(actual,recorded):
    for name in ('first','after'):
        if actual[name]:
            item = recorded[name]
            check = item['check']
            require(check['status']=='pass' and check['observations']==1<<actual[name]['width']
                    and min(check['compile_s'],check['simulation_s'])>0,'Missing HDL evidence')
            if 'check' in actual[name]:
                for k in ('observations','status'):
                    require(actual[name]['check'][k]==check[k],'Non-reproducible simulation')
            recorded = dict(recorded,**{name:{k:v for k,v in item.items() if k!='check'}})
            actual = dict(actual,**{name:{k:v for k,v in actual[name].items() if k!='check'}})
    require(actual==recorded,'Different transition or binding')


def audit(prefix=None,simulate=False):
    refs = (keep.ROOT/'decision-transitions.jsonl').read_text().splitlines()
    require(len(refs)==300,'Incomplete sample')
    for actual,line in zip(rows(prefix,simulate),refs,strict=True):
        confirm(actual,json.loads(line))
        yield actual


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--simulate',action='store_true')
    parser.add_argument('--prefix',type=Path)
    args = parser.parse_args()
    results = list(audit(args.prefix,args.simulate))
    for profile in PROFILES:
        group = [r for r in results if r['profile']==profile]
        for arm in ['all',*sorted({r['arm'] for r in group})]:
            print(profile,arm,summary([r for r in group if arm in ('all',r['arm'])]))
