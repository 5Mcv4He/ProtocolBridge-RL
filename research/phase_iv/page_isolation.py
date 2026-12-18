"""Public-only timing sensitivity of interrupted candidates, never a grade."""
import argparse
from collections import Counter
from pathlib import Path

from research.phase_ii import challenge
from verification_components.rtl_interface_v1.ports import strip_comments
from . import budget, page_suite
from .audio_suite import require, fingerprint


def sampled(p):
    """Cut the combinational return path by sampling before the clock."""
    tb,vec,n = page_suite.check.steps.material(p,'public')
    tb = tb.replace('always @* begin','task compute; begin').replace(
        ' end\n initial begin',' end endtask\n initial begin').replace(
        '   #4;', "   #2; crc_next=16'h0; #1; if(check_seed) compute; #1;")
    require('always' not in tb and tb.count('endtask')==tb.count('compute; #1;')==1,
            'Observer changed')
    return tb,vec,n


def run(prefix):
    for r,d in budget.records('page-budget'):
        if d['schema']!='public-stop-1':
            continue
        p = page_suite.inventory()[r['task']]
        text = [e['action']['content'] for e in d['trace']
                if e['executed'] and e['action']['tool']=='edit'][-1]
        require(fingerprint(text)==d['trace'][-1]['observation']['source_sha256']
                and not page_suite.check.policy(text),'Changed revision')
        material = sampled(p)
        outcomes = [challenge.simulate(prefix,material,strip_comments(src))['status']
                    for src in (text,p.program('linear'),p.program('seed'))]
        require(outcomes[1:]==['pass','counterexample'],'Changed controls')
        yield r['trial'],outcomes[0]


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--prefix',type=Path)
    results = dict(run(cli.parse_args().prefix))
    print(results,Counter(results.values()))
