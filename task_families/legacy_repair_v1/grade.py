"""Grade restricted legacy repairs with the original generator, SV checker and interpreter."""
import os
from hashlib import sha256
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

from environment.ahb_admission_v1 import write_new
from environment.frozen_eda_job_v1 import Transport
from scripts.legacy_score_v1 import snapshot, verify, require, sha, read
from .source import allowed


def release_build(config, root):
    """Remove executable intermediates of this finished grade, never its inputs or logs."""
    tr = Transport(config)
    remote = read(root/'runtime.json')['remote']
    require(remote == read(root/'backend.json')['remote']
            and re.fullmatch(re.escape(tr.cfg['remote_root'])+'/[0-9a-f]{32}', remote), 'Unexpected build')
    hashes = dict(read(root/'runtime.json')['inputs'])
    hashes['bridge.sv'] = hashes.pop('candidate')
    # The SSH launcher can prefix both local logs with the same shell banner.
    last = read(root/'result.json')['cases'][-1]['name']
    prefixes = []
    for name, copy in [('compile.log', root/'compile.log'), ('simulation.log', root/last/'simulation.log')]:
        content = tr.remote('cat '+shlex.quote(remote+'/'+name))
        captured = copy.read_bytes()
        require(len(content) > 1024 and captured.endswith(content), 'Different archived log')
        prefixes.append(captured[:-len(content)])
        hashes[name] = sha256(content).hexdigest()
    require(prefixes[0] == prefixes[1], 'Inconsistent capture')
    code = """import hashlib, os, shutil
from hashlib import sha256
from pathlib import Path
root=Path(%r)
if root.resolve()!=root:raise ValueError('Invalid root')
for name,digest in %r.items():
 if hashlib.sha256((root/name).read_bytes()).hexdigest()!=digest:raise ValueError('Changed inputs')
for cwd in Path('/proc').glob('[0-9]*/cwd'):
 try:
  if cwd.parent.stat().st_uid==os.getuid() and (root in cwd.resolve().parents or cwd.resolve()==root):
   raise ValueError('Active job')
 except FileNotFoundError:pass
for name in ['csrc','simv.daidir','simv']:
 path=root/name
 if path.is_symlink() or path.resolve().parent!=root:raise ValueError('Unexpected artifact')
 if path.is_dir():shutil.rmtree(str(path))
 elif path.is_file():path.unlink()
""" % (remote, hashes)
    tr.remote('python3 -c '+shlex.quote(code), timeout=45)


def intervals(root):
    """Controller intervals include transfer and logging, not simulator CPU time."""
    def elapsed(a, b):
        delta = (b.stat().st_mtime_ns-a.stat().st_mtime_ns)/1e9
        require(delta > 0, 'Unmeasured duration')
        return delta
    cases = [root/v['name'] for v in read(root/'result.json')['cases']]
    return dict(compile_seconds=elapsed(root/'bridge.sv', root/'compile.log'),
                simulation_seconds=sum(elapsed(c/'vectors.txt', c/'simulation.log') for c in cases),
                time_basis='local_file_intervals_including_transfer')


class Historical:
    def __init__(self, folder, config, seeds, goal):
        self.folder = snapshot(folder)
        self.config = Path(config).resolve()
        self.config_hash = sha(config)
        self.goal = goal
        self.seeds = seeds
        require(set(seeds) == {'public', 'terminal', 'heldout'} and len(set(seeds.values())) == 3
                and seeds['public'] == 17 and all(type(n) is int and 0 < n < 2**31 for n in seeds.values()),
                'Separate seeds required')
        require(not {'variant','compile_cache'} & read(config).keys(), 'Non-standalone configuration')

    def grade(self, source, out, role):
        out = Path(out)
        out.mkdir(parents=True)
        seed = self.seeds[role]
        raw = Path(source).read_bytes()
        candidate = out/'bridge.sv'
        candidate.write_bytes(raw)
        digest = sha(candidate)
        result = dict(goal=self.goal, schema='historical-repair-v1', evaluation_role=role, source_sha256=digest,
                      reward=None, category='invalid_submission', verification_complete=False)
        if allowed(self.goal, raw):
            snapshot(self.folder)
            require(sha(self.config) == self.config_hash, 'Changed environment')
            tr = Transport(self.config)
            system = tr.remote("df -B1 .|tail -1|awk '{print $4}'; awk '/MemAvailable/{print $2}' /proc/meminfo;"
                               "ps -eo comm | grep -E '^(vcs|vcs1|simv|pt_shell|dc_shell|fm_shell)$' || true").split()
            require(len(system)==2 and int(system[0])>4694967296 and int(system[1])>=1048576, 'Resource guard')
            # Keep input generation and all tool selection inside the pinned campaign.
            command = """import sys
from hashlib import sha256
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from verifier.campaign import grade
grade(sys.argv[1],sys.argv[2],public=sys.argv[3]=='public',seed=int(sys.argv[4]))
"""
            start = time.monotonic()
            with (out/'controller.log').open('xb') as log:
                subprocess.run([sys.executable, '-I', '-B', '-c', command, str(candidate.resolve()),
                                str((out/'grade').resolve()), role, str(seed)], cwd=self.folder, check=True,
                               env=dict(PATH=os.environ['PATH'], HOME=os.environ['HOME'], PB_CONFIG=str(self.config)),
                               timeout=480, stdout=log, stderr=subprocess.STDOUT)
            check = verify(self.folder, out/'grade', digest, role == 'public', seed)
            require(sha(source) == sha(candidate) == digest and sha(self.config) == self.config_hash, 'Changed submission')
            result.update(**check, **intervals(out/'grade'), verification_complete=True, wall_seconds=time.monotonic()-start,
                          compile_exit=0, simulation_exit=read(out/'grade/result.json')['cases'][-1]['simulation_exit'])
            release_build(self.config, out/'grade')
        write_new(out/'result.json', result)
        return result


def replay(grader, path, role, digest):
    r = read(path/'result.json')
    require(sha(path/'bridge.sv') == digest == r['source_sha256'] and r['goal'] == grader.goal
            and r['schema'] == 'historical-repair-v1' and r['evaluation_role'] == role, 'Mismatched grade')
    if allowed(grader.goal, (path/'bridge.sv').read_bytes()):
        check = verify(grader.folder, path/'grade', digest, role == 'public', grader.seeds[role])
        require(r['verification_complete'] and check.items() <= r.items(), 'Replayed verdict differs')
    else:
        require(not (path/'grade').exists() and r['reward'] is None and r['category'] == 'invalid_submission'
                and not r['verification_complete'], 'Invalid submission received credit')
    return r
