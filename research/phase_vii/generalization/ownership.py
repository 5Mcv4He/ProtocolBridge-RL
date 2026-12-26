"""Full-file portability repair from nine actual split-driver failures."""
import json
import gzip
import re
from . import repeat_edges as edge,edge_cases,contracts,systems,probes
from .holdout import REPORT
from ..archive import save
from research.phase_vi.assets import pin,require
from research.phase_vi.screen import lint


def edit(name,trial,src,c):
    if name=='queue':
        return edge_cases.patch(c,src)
    if name in ('finite_ahb_apb_v1','stereo_mailbox'):
        return re.sub(r'(?m)^ *(?:strobe_r|valid_bit_count) <= .+;\n','',src)
    require(name=='qualified_edge','Unexpected mechanism')
    if trial=='recovery-round2-040':
        return src.replace("      progress = 2'd0;\n",'').replace('event_now = accept_change','event_now = !rst && accept_change')
    before,after=re.split(r'(?=always(?:_ff)? @\(posedge clk\))',src)
    fields=['state_bit'] if trial=='supervisors-round3-075' else ['state_bit','pending']
    decl='logic '+', '.join(n+'_saved' for n in fields)+';\n'
    pre,body=before.split('always_comb')
    after,sep,tail=after.partition('assign bad')
    for field in fields:
        after=re.sub(r'\b'+field+r'\b',field+'_saved',after)
        if field+' = '+field+';' in body:
            body=body.replace(field+' = '+field+';',field+' = '+field+'_saved;')
        else:
            body=body.replace('end else begin','end else begin\n      '+field+' = '+field+'_saved;',1)
    return pre+decl+'always_comb'+body+after+sep+tail


def examples():
    rejected=[]
    for key in ['driver-rejection','risk-rejection']:
        with gzip.open(REPORT/(key+'.ndjson.gz')) as stream:
            rejected.extend(v['source'] for v in map(json.loads,stream))
    families={c.name:(m,c) for m,c,k in edge.tasks()}
    with gzip.open(REPORT/'edge-history.ndjson.gz') as stream:
        for row in map(json.loads,stream):
            if row['source'] not in rejected:
                continue
            p=REPORT.parents[1]/'phase-v'/row['path']
            src=json.loads(p.read_text().splitlines()[row['line']-1])['submission']
            require(pin(src)==row['source'],'Changed proposal')
            m,c=families[row['task']]
            fixed=edit(c.family,row['trial'],src,c)
            fields=sorted(set(re.findall(r'\b(\w+)\s*<=',src))&set(re.findall(r'\b(\w+)\s*=[^=]',src)))
            require(fields and src!=fixed,'No driver edit')
            yield row,m,c,src,fixed,fields


def tags(src):
    vl=lint(src)['vl']
    return sorted({t for t,j in vl['issues']}),vl['status']


def controls():
    out=[]
    for row,m,c,src,fixed,fields in examples():
        old,_=tags(src)
        after,vl=tags(fixed)
        require('BLKANDNBLK' in old and vl=='accepted' and not
            {'BLKANDNBLK','MULTIDRIVEN','MULTIDRIVENPROC','ALWCOMBORDER'}.intersection(after),
            'Unresolved drivers '+row['trial']+str(after))
        checks=[systems.check(contracts.verifier(m,c),fixed,k)['category'] for k in ('public','terminal','heldout')]
        evidence=edge.inspect(fixed,edge.repeated(m,c))
        require(checks==['pass']*3 and not evidence['errors'],'Fault in edited control '+row['trial'])
        out.append(dict(trial=row['trial'],source=pin(src),fixed=pin(fixed),fields=fields,previous=old,
                        lint=after,checks=checks,repeated=evidence))
    require(len(out)==9,'Missing drivers')
    return out


def industrial():
    for row,m,c,src,fixed,fields in examples():
        ports,grid,width,_=edge.repeated(m,c)
        lines=grid[:384]
        tb,vec=probes.bench(ports,lines)
        tb=tb.replace('module test;', 'module monitor;').replace('"inputs"','"input.mem"')
        obs,_=probes.observe(ports,fixed,lines)
        expected=[r[-width:] for r in lines]
        require(obs==expected,'Waveform drift')
        if c.family!='queue':
            yield dict(object=c.name,label='edit',source=pin(fixed),bench=pin(tb),vectors=pin(vec),
                       edges=len(lines),errors=0,expected=pin(str(expected)),open=pin(str(obs))),fixed,tb,vec


if __name__=='__main__':
    rows=controls()
    save(REPORT/'ownership.ndjson.gz',rows)
    print(len(rows))


def review(get,simulate):
    fixes=get('ownership.ndjson.gz')
    receipts=get('owner-vcs.ndjson.gz')
    require(len(fixes)==9 and len(receipts)==7 and
            all(r['open']==r['industrial']==r['expected'] for r in receipts),'Missing repaired traces')
    cohort={r['source'] for k in ('risk','driver') for r in get(k+'-rejection.ndjson.gz')}
    require(cohort=={r['source'] for r in fixes} and
            {r['fixed'] for r in fixes}=={r['source'] for r in receipts+get('contrast-vcs.ndjson.gz')
                                         if r['source'] in {f['fixed'] for f in fixes}},
            'Repair identity')
    if simulate:
        require(controls()==fixes,'Portability drift')
        for m,*_ in industrial():
            rec,=[r for r in receipts if r['source']==m['source']]
            require(all(rec[k]==v for k,v in m.items()),'Changed fixed stimulus')
    return dict(originals=len(cohort),edits=len(fixes),new_industrial=len(receipts))
