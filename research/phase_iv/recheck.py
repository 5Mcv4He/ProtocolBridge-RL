"""Additional independent tool execution on the revised integration tests."""
from . import line_repair,page_path,boundary
from .audio_suite import fingerprint,require
from verification_components.rtl_interface_v1.ports import strip_comments
from research.phase_ii import challenge
from research.phase_iii.challenges import observation


def cases():
    # Match each real file to an alternative legal structure on the same contract.
    for slot,_,text in line_repair.starts():
        if slot['origin']!='historical_false_accept':
            continue
        p = boundary.inventory()[slot['task']]
        for name,code in [(slot['parent_trial'],text),('priority',p.program('priority'))]:
            yield p,name,code,boundary.transition.material(p,'terminal')
    seen = set()
    for p,text,row,s in page_path.interrupted():
        material = page_path.return_path.material(p,'terminal')
        yield p,row['case'],text,material
        if p.name not in seen:
            seen.add(p.name)
            yield p,'parallel',p.program('parallel'),material


def jobs(prefix):
    for p,name,code,mat in cases():
        suite = boundary if p.name.startswith('dpi_') else page_path.a
        require(not suite.check.policy(code),'Outside verified subset')
        source = strip_comments(code)
        r = observation(challenge.simulate(prefix,mat,source))
        if name in suite.c.LEGAL:
            require(r['status']=='pass' and r['observations']==mat[2],'Incomplete legal check')
        else:
            require(r['status']=='counterexample' and
                    r['check']==('alarm' if suite is boundary else 'dependency'),'Wrong failure')
        yield dict(task=p.name,label=name,source=fingerprint(source),original=fingerprint(code),
                   bench=fingerprint(mat[0]),vectors=fingerprint(mat[1]),result=r),source,mat


def audit(rows,prefix):
    import re
    from collections import Counter
    outcomes = Counter()
    for record,(expected,_,_) in zip(rows,jobs(prefix),strict=True):
        require(all(record[k]==v for k,v in expected.items()),'Different replay or source')
        require(all(re.fullmatch('[0-9a-f]{64}',record[k+'_sha256']) for k in ('compile','run'))
                and min(record[k] for k in ('compile_seconds','run_seconds','elapsed'))>0,
                'No run receipt')
        outcomes[expected['result']['status']] += 1
    require(outcomes=={'pass':6,'counterexample':7},'Missing pairs')
    return dict(outcomes=outcomes,**{k:sum(z[k] for z in rows) for k in
                                   ('compile_seconds','run_seconds','elapsed')})


if __name__=='__main__':
    import argparse
    import json
    from pathlib import Path
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--prefix',type=Path,required=True)
    args = cli.parse_args()
    print(json.dumps(audit(line_repair.v.read(page_path.ROOT/'integration-checks.json'),
                           args.prefix),indent=2))
