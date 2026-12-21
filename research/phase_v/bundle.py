"""Share only frozen control builds. Observe each instance's first discrepancy."""
from itertools import groupby
import re
from research.phase_ii import challenge
from research.phase_ii.audit import fingerprint,require
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import read


def assemble(controls):
    """One bench, one DUT instance per control. Never accept agent text here."""
    first,(tb,vec,n),_ = controls[0]
    require(all(a['task']==first['task'] and m==(tb,vec,n) for a,m,src in controls),
            'Different simulations cannot share a control build')
    instance = next(z for z in tb.splitlines() if z.startswith('target device('))
    decl = next(z for z in tb.splitlines() if z.endswith(' actual;'))
    declarations,checks,reports,sources = [],[],[],[]
    for i,(info,m,src) in enumerate(controls):
        ports = instance.replace('target device',f'control{i} dut{i}').replace('actual',f'actual{i}')
        declarations += [decl.replace('actual',f'actual{i}'),ports,f'integer seen{i} = 0;']
        sources.append(src.replace('module target(',f'module control{i}(',1))
        require(sources[-1]!=src,'Unexpected control interface')
        checks.append(f"""if (!seen{i} && answer !== actual{i}) begin
        $display("PROBE {i} DIFF %0d pins %b %b",i,answer,actual{i});
        seen{i} = 1;
    end""")
        reports.append(f'if (!seen{i}) $display("PROBE {i} COMPLETE {n}");')
    tb = tb.replace(decl,'\n'.join(declarations)).replace(instance,'')
    before,tail = tb.split('if(answer!==actual) begin')
    _,after = tail.split('#1 clk=1;')
    tb = before+'\n'.join(checks)+'\n    #1 clk=1;'+after
    tb = tb.replace('$display("COMPLETE','\n'.join(reports)+'\n  $display("COMPLETE')
    return '\n'.join(sources),(tb,vec,n)


def parse(log,count,n):
    hits = {}
    for line in log.splitlines():
        if line.startswith('PROBE '):
            _,i,detail = line.split(' ',2)
            require(i.isdecimal() and int(i) not in hits,'Duplicate control result')
            hits[int(i)] = observation(challenge.interpret(detail,n))
    require(set(hits)==set(range(count)) and challenge.interpret(log,n)['status']=='pass',
            'Missing control or batch result')
    return [hits[i] for i in range(count)]


def groups(gate):
    for name,family in groupby(gate.examples(('terminal',)),lambda e:e[0]['task']):
        entries = list(family)
        src,m = assemble(entries)
        yield dict(task=name,control='group',stage='terminal',length=m[2],
                   source=fingerprint(src),bench=fingerprint(m[0]),vectors=fingerprint(m[1]),
                   members=[a for a,_,_ in entries]),m,src


def verify(gate,info,r):
    require(r['status']=='pass' and r['observations']==info['length'],'Incomplete simulation')
    for member,result in zip(info['members'],r['outcomes'],strict=True):
        gate.verify(member,result)


def audit(gate,opened,industrial,prefix=None,replay=False):
    terminal = {}
    for (info,m,src),r in zip(gate.examples(),read(opened),strict=True):
        require(info.items()<=r.items(),'Wrong source or stimuli')
        gate.verify(info,r)
        if replay:
            require(observation(challenge.simulate(prefix,m,src))==observation(r),'Open drift')
        if info['stage']=='terminal':
            terminal[info['task'],info['control']] = observation(r)
    for (info,m,src),row in zip(groups(gate),read(industrial),strict=True):
        require(info.items()<=row.items() and all(row[k+'_exit']==0 and
                row[k+'_seconds']>0 and re.fullmatch('[a-f0-9]{64}',row[k+'_sha256'])
                for k in ('compile','run')),'Stale or incomplete batch')
        verify(gate,info,row)
        for a,result in zip(info['members'],row['outcomes'],strict=True):
            require(terminal.pop((a['task'],a['control']))==result,'Industrial drift')
    require(not terminal,'Missing comparisons')
