"""Hold stimulus fixed and compare registered outputs across entire public runs."""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from . import boundary, budget, scan_suite, pixel_suite, page_suite, preserve
from .audio_suite import require, fingerprint

PROFILES = {
    'page_ingress':(page_suite,'crc_in,busy,done,bad,pending,geometry',53,
                    'rst abort valid first ack din'),
    'scan_shadow':(scan_suite,'valid,serial,a,b',34,
                   'rst compact phase op pin choose mask host_we host_sel host_data'),
    'display_boundary':(boundary,'bad,fresh',4,'rst ce wide sv sh se src known dv dh de dst'),
    'display_monitor':(pixel_suite,'bad,fresh',4,'rst ce wide sv sh se src known dv dh de dst'),
}


@dataclass(frozen=True)
class Stream:
    signature: str
    width: int
    count: int
    wrong: int
    first: dict | None


@lru_cache(maxsize=64)
def observation(kind,p):
    suite,signals,w,names = PROFILES[kind]
    tb,vec,n = suite.check.steps.material(p,'public')
    # This observer receives inputs only. Leave the original clock and drive
    # sequence intact. Compare all outputs in Python after the process exits.
    start = tb.index('   if (')
    end = tb.index('   #3 clk=0;',start)
    if kind=='page_ingress':
        # Only compare the seed before accepted body bytes. The remaining
        # 37 outputs are sampled after the edge. Zero other seed positions.
        tb = tb.replace(' integer i,j;', ' integer i,j; reg [15:0] prior;')
        start = tb.index('   if (')
        end = tb.index('   #3 clk=0;',start)
        tb = tb[:start]+'''   prior = check_seed ? crc_in : 0;
   #1 clk=1;
   #2;
   $display("S %b",{prior,busy,done,bad,pending,geometry});
'''+tb[end:]
    else:
        tb = tb[:start]+'   $display("S %b",{'+signals+'});\n'+tb[end:]
    binary = vec.splitlines()
    expected = [x[-w:] for x in binary]
    inputs = '\n'.join(x[:-w]+'0'*w for x in binary)+'\n'
    require(len(expected)==n and 'DIFF' not in tb,'Observer mismatch')
    return tb,inputs,expected


@lru_cache(maxsize=1024)
def capture(kind,p,text,prefix):
    """Operator-only replay of source admitted by the bounded module profile."""
    suite,signals,w,names = PROFILES[kind]
    if suite.check.policy(text):
        return 'invalid'
    bench,vectors,oracle = observation(kind,p)
    with TemporaryDirectory() as folder:
        d = Path(folder)
        (d/'monitor.sv').write_text(bench)
        (d/'input.mem').write_text(vectors)
        (d/'dut.sv').write_text(suite.check.ports.strip_comments(text))
        cc,run = ['iverilog'],['vvp']
        if prefix:
            prefix = Path(prefix).resolve()
            lib = prefix/'lib/ivl'
            cc,run = [prefix/'bin/iverilog','-B',lib],[prefix/'bin/vvp','-M',lib]
        kw = dict(cwd=d,timeout=10,stdin=subprocess.DEVNULL,capture_output=True,
                  text=True,env=dict(PATH=os.defpath,TMPDIR=folder))
        build = subprocess.run(cc+['-g2012','-s','monitor','-o','unit','monitor.sv','dut.sv'],**kw)
        if build.returncode:
            return 'compile_error'
        try:
            result = subprocess.run(run+['unit'],check=True,**kw)
        except subprocess.TimeoutExpired:
            return 'timeout'
    actual = re.findall(r'^S ([01xz]+)$',result.stdout,re.M)
    require(len(actual)==len(oracle) and all(len(x)==w for x in actual)
            and re.findall(r'^COMPLETE (\d+)$',result.stdout,re.M)==[str(len(actual))],'Incomplete observation')
    first = None
    masks = []
    for i,(want,got) in enumerate(zip(oracle,actual,strict=True)):
        if want==got:
            masks.append('0'*w)
            continue
        masks.append(''.join('1' if a!=b else '0' for a,b in zip(want,got,strict=True)))
        if first is None:
            first = dict(edge=i,expected=want,actual=got,order=signals)
    return Stream(hashlib.sha256(''.join(actual).encode()).hexdigest(),w,len(actual),
                  int(''.join(reversed(masks)),2),first)


def compare(begin,end):
    if not isinstance(begin,Stream) or not isinstance(end,Stream):
        return dict(unavailable=[x if isinstance(x,str) else None for x in (begin,end)])
    require((begin.width,begin.count)==(end.width,end.count),'Not comparable')
    w = begin.width
    def at(mask,index):
        return mask>>(w*index)&((1<<w)-1)
    edge = begin.first['edge'] if begin.first else None
    a,b = begin.wrong,end.wrong
    return dict(before=a.bit_count(),after=b.bit_count(),corrected=(a&~b).bit_count(),
                broken=(b&~a).bit_count(),retained=w*begin.count-(a|b).bit_count(),
                changed=begin.signature!=end.signature,edge=edge,
                first_fixed=at(b,edge)==0 if edge is not None else None)


def review(d,prefix):
    kind = d['slot']['kind']
    suite = PROFILES[kind][0]
    p = suite.inventory()[d['slot']['task']]
    seq = dict(preserve.versions(d))
    def stream(i):
        return capture(kind,p,seq[i],prefix)
    changes = []
    timeouts = []
    cursor = 0
    failed = False
    for e in d['trace']:
        if not e['executed']:
            continue
        i = e['action_index']
        if i in seq:
            if failed and seq[i]!=seq[cursor]:
                changes.append(dict(compare(stream(cursor),stream(i)),prior_edit=cursor,edit=i))
                failed = False
            cursor = i
        elif e['action']['tool']=='test':
            obs = e['observation']
            require(obs['source_sha256']==fingerprint(seq[cursor]),'Different version')
            if obs['status']=='ENV_ERROR':
                require(d['schema']=='public-stop-1' and d['interruption']['action']==i,
                        'Unexpected interrupted simulation')
                continue
            sample = stream(cursor)
            if sample=='timeout':
                # The regular test ends at its first discrepancy. A replay
                # without early exit can stall at a later input.
                require(obs['status']=='FAIL' and obs['category']=='transition_mismatch',
                        'Unresolved replay of a passing or invalid revision')
                timeouts.append(i)
            elif isinstance(sample,Stream):
                require(obs['status']==('FAIL' if sample.wrong else 'PASS'),'Public result drift')
            else:
                require(obs['status']==('FAIL' if sample=='compile_error' else 'INVALID'),'Build drift')
            failed = obs['status']=='FAIL' and e['observation_delivered']
    end = stream(cursor) if d['audit']['submitted'] else None
    whole = compare(stream(0),end) if end is not None else None
    return dict(trial=d['slot']['trial'],changes=changes,delivery=whole,
                signal=end.signature if isinstance(end,Stream) else None,
                **({'unresolved_after_mismatch':timeouts} if timeouts else {}))


def census(reviews):
    z = Counter()
    for r in reviews:
        if r['delivery'] and 'broken' in r['delivery']:
            z['scorable_final'] += 1
            z['worse_somewhere'] += int(bool(r['delivery']['broken']))
        for x in r['changes']:
            z['edits'] += 1
            if 'unavailable' in x:
                z['unavailable'] += 1
                continue
            z['same_behavior'] += int(not x['changed'])
            if x['first_fixed']:
                z['first_fixed'] += 1
                z['damage'] += int(bool(x['broken']))
                z['full_public'] += int(not x['after'])
    z['distinct_streams'] = len({r['signal'] for r in reviews if r['signal']})
    return z


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('study',choices=['scan-budget','pixel-budget','page-budget'])
    cli.add_argument('--prefix',type=Path)
    args = cli.parse_args()
    reviews = [review(d,args.prefix) for _,d in budget.records(args.study)]
    print(json.dumps(dict(summary=census(reviews),records=reviews),indent=2))
