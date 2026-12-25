"""Content keyed triage for isolated, single-file synthesizable RTL. No simulation."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess

from .assets import pin, require
from verification_components.rtl_interface_v1.ports import strip_comments


def eligible(text):
    if not text.isascii() or len(text)>64000:
        return 'outside_limits'
    try:
        code = strip_comments(text)
    except ValueError:
        return 'comments'
    if not re.search(r'\bmodule\s+',code):
        return 'fragment'
    if len(re.findall(r'\bmodule\b',code))!=1:
        return 'multi_module'
    if re.search(r'[`"\\]|\$(?!(?:signed|unsigned|clog2|bits)\b)|\b(?:bind|import|export|initial|final|primitive|config|defparam|generate|forever|while)\b',code):
        return 'unsupported'
    return 'module'


def command(argv, env, cwd, timeout=10):
    start = monotonic()
    try:
        proc = subprocess.run(argv, env=env, cwd=cwd, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, errors='replace', timeout=timeout)
        status, output = proc.returncode, proc.stdout
    except subprocess.TimeoutExpired:
        status, output = None, ''
    return status,output,round(monotonic()-start,6)


def lint(src):
    env = {'PATH':os.defpath,'VERILATOR_ROOT':str(Path(os.environ['VL']).resolve()/'share/verilator')}
    iv = Path(os.environ['IV']).resolve()
    tools = {'iv':[iv/'bin/iverilog','-B',iv/'lib/ivl','-g2012','-tnull','unit.sv'],
             'vl':[Path(os.environ['VL']).resolve()/'bin/verilator_bin','--lint-only',
                   '-Wall','-Wno-fatal','unit.sv']}
    result = {}
    with TemporaryDirectory() as tmp:
        env['TMPDIR'] = tmp
        (Path(tmp)/'unit.sv').write_text(strip_comments(src))
        for key,args in tools.items():
            rc,log,seconds = command(args,env,tmp)
            messages = re.findall(r'^%(?:Warning|Error)(?:-([A-Z0-9_]+))?: unit.sv:(\d+):',log,re.M)
            issues = sorted({(label or 'ERROR',int(line)) for label,line in messages
                             if label not in ('DECLFILENAME','UNUSEDSIGNAL','EOFNEWLINE')})
            status = ('exception' if rc is None or rc<0 or 'Internal Error' in log else
                      'accepted' if rc==0 else 'rejected' if 'unit.sv:' in log else 'unknown')
            result[key] = dict(status=status,rc=rc,issues=issues,seconds=seconds,log=pin(log))
    return result


def work(pair):
    h,src = pair
    require(pin(src)==h,'Changed source')
    scope = eligible(src)
    return h,scope,json.dumps(lint(src) if scope=='module' else {},sort_keys=True)


def scan(db,out,workers=2):
    stamp = {k:pin((Path(os.environ[k])/'bin'/exe).read_bytes().hex())
             for k,exe in [('VL','verilator_bin'),('IV','iverilog')]}
    stamp['method'] = pin(Path(__file__).read_text())
    stamp['comments'] = pin(Path(strip_comments.__code__.co_filename).read_text())
    with sqlite3.connect(out) as runs,sqlite3.connect(db.as_uri()+'?mode=ro',uri=True) as src:
        runs.executescript('create table if not exists evidence(sha text primary key,scope,result);'
                           'create table if not exists provenance(name primary key,sha);')
        runs.executemany('insert or ignore into provenance values (?,?)',stamp.items())
        require(dict(runs.execute('select * from provenance'))==stamp,'New engine needs new output')
        done = {r[0] for r in runs.execute('select sha from evidence')}
        cursor = src.execute("""select sha,content from blob join (
            select sha,max(kind='submission') final,max(kind='submission' and reward=1) positive
            from session join revision using(id) where filename glob '*.sv' or filename glob '*.v'
            group by sha) using(sha) order by positive desc,final desc,sha""")
        with ThreadPoolExecutor(max_workers=workers) as pool:
            n = len(done)
            while batch:=cursor.fetchmany(64):
                require(shutil.disk_usage(out.parent).free>5*2**30,'Space guard')
                new = list(pool.map(work,(r for r in batch if r[0] not in done)))
                runs.executemany('insert into evidence values (?,?,?)',new)
                runs.commit()
                n += len(new)
                if n%1024==0 and new:
                    print(n,flush=True)
        print(dict(runs.execute('select scope,count(*) from evidence group by scope')))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('db',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('--workers',type=int,choices=(1,2),default=2)
    a = cli.parse_args()
    scan(a.db.resolve(),a.out.resolve(),a.workers)
