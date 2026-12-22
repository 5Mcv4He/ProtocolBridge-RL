"""After a public pin failure, compare the tested bytes to the submitted revision."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import subprocess

from research.phase_ii.audit import require,fingerprint
from research.phase_iv6.coverage import read,freeze,digest
from verification_components.rtl_interface_v1 import ports
from . import reset_review,edge_audit,consume

CLOCKED = reset_review.SOURCES+('supervisors',)


def outcomes(prefix,material,src):
    # Use exactly the same sampling instants, report every mismatching sample.
    tb,inputs,n = edge_audit.separate(material)
    marker = '      $finish;'
    require(tb.count(marker)==1 and tb.count('$finish;')==2,'Unrecognized monitor')
    tb = tb.replace(marker,'')
    lib = prefix.resolve()/'lib/ivl'
    with TemporaryDirectory() as td:
        wd = Path(td)
        (wd/'input.mem').write_text(inputs)
        (wd/'monitor.sv').write_text(tb)
        (wd/'dut.sv').write_text(src)
        for cmd in ([prefix.resolve()/'bin/iverilog','-B',lib,'-g2012','-s','monitor',
                     '-o','unit','monitor.sv','dut.sv'],
                    [prefix.resolve()/'bin/vvp','-M',lib,'unit']):
            r = subprocess.run(cmd,cwd=wd,timeout=15,check=True,capture_output=True,
                               stdin=subprocess.DEVNULL,text=True,env={'PATH':os.defpath,'TMPDIR':td})
    lines = [s.strip() for s in r.stdout.splitlines() if s.startswith(("DIFF ","COMPLETE "))]
    require(lines and lines.pop()==f'COMPLETE {n}','Simulation did not complete')
    bad = set()
    for line in lines:
        tag,index,key,want,got = line.split()
        i = int(index)
        require(tag=='DIFF' and key=='pins' and want!=got and 0<=i<n and i not in bad,
                'Unexpected pin report')
        bad.add(i)
    return bad


def compare(n,before,after):
    require(before and all(0<=i<n for i in before|after),'No original terminal mismatch')
    return dict(samples=n,before=len(before),after=len(after),first=min(before),
                removed_first=min(before) not in after,corrected=len(before-after),
                regressed=len(after-before),unchanged_good=n-len(before|after),
                first_new=min(after-before,default=None),net_reduction=len(before)-len(after),
                before_map=fingerprint(str(sorted(before))),after_map=fingerprint(str(sorted(after))))


def pair(d):
    # Select the first actual public pin failure, not the best edit along the way.
    stage = d['initial']['target.sv']
    for pos,e in enumerate(d['trace'],1):
        if not e['executed']:
            continue
        a,o = e['action'],e['observation']
        if a['tool']=='edit':
            stage = a['content']
        if a['tool']=='test' and o.get('category')=='transition_mismatch':
            require(o['status']=='FAIL' and fingerprint(stage)==o['source_sha256'],'Stale public result')
            return stage,pos
    return None,None


def inspect(rows,folder,prefix):
    from . import workbench
    catalogs,docs = {},{}
    for r in rows:
        name = r['component']
        if name not in CLOCKED or r['study_role']=='standard':
            continue
        if name not in catalogs:
            catalogs[name] = {i['config']:(s,p) for i,s,p in workbench.BANKS[name].catalog()}
        slot,p = catalogs[name][r['config']]
        if r['window'] not in docs:
            directory = folder/{'calibration':'calibration','repeat':'supplement',
                                'development':'development'}[r['study_role']]
            docs = {r['window']:{d['slot']['trial']:d for d in
                    read(directory/r['window']/'records.jsonl')}}
        doc = docs[r['window']][r['trial']]
        require(doc['slot']==dict(slot,trial=r['trial']) and
                fingerprint(doc['initial']['target.sv'])==r['initial'] and
                all(doc['audit'][k]==r[k] for k in ('source','submitted','reward')),
                'Wrong trial')
        src,pos = pair(doc)
        job = {k:r[k] for k in ('trial','family','activity','task','origin','source','reward')}
        if not src:
            yield dict(job,status='no_public_pin_failure')
            continue
        job.update(start=fingerprint(src),test_action=pos)
        if not r['submitted']:
            yield dict(job,status='unsubmitted')
            continue
        end = doc['submission']
        require(fingerprint(end)==r['source'],'Changed delivery')
        if r['category'] not in ('pass','transition_mismatch'):
            yield dict(job,status='unscorable_pins',category=r['category'])
            continue
        g = workbench.BANKS[name].engine.Grade(p,prefix)
        require(not g.policy(src) and not g.policy(end),'Unapproved solver input')
        mat = g.steps.material(p,'terminal')
        # A first-mismatch monitor can terminate before a later zero-time
        # loop. Do not count a truncated full-map replay as a functional result.
        stage = 'before'
        try:
            first = outcomes(prefix,mat,ports.strip_comments(src))
            stage = 'after'
            last = first if src==end else outcomes(prefix,mat,ports.strip_comments(end))
        except subprocess.TimeoutExpired as exc:
            yield dict(job,status='incomplete_replay',stage=stage,tool=Path(exc.cmd[0]).name,
                       seconds_limit=exc.timeout,bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]))
            continue
        require((not last)==bool(r['reward']),'Staggered final result differs')
        job.update(bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),changed=src!=end)
        if not first:
            yield dict(job,status='not_reproduced')
        else:
            yield dict(job,status='compared',**compare(mat[2],first,last))


def metrics(rows):
    compared = [r for r in rows if r['status']=='compared']
    fixed = [r for r in compared if r['removed_first']]
    return dict(population=len(rows),status=Counter(r['status'] for r in rows),pairs=len(compared),
                changed=sum(r['changed'] for r in compared),removed=len(fixed),
                introduced=sum(bool(r['regressed']) for r in fixed),
                residual=sum(bool(r['after']) for r in fixed),full=sum(not r['after'] for r in fixed),
                improved=sum(r['net_reduction']>0 for r in compared))


if __name__=='__main__':
    p = ArgumentParser(description=__doc__)
    for k in ('root','folder','out'):
        p.add_argument(k,type=Path)
    p.add_argument('--prefix',type=Path,required=True)
    p.add_argument('--sha256',required=True)
    a = p.parse_args()
    trials = consume.rows(a.root,a.sha256,phase='V')
    result = list(inspect(trials,a.folder,a.prefix))
    print(metrics(result))
    print(freeze(a.out,result))
