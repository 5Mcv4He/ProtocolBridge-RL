"""Research-only amendment to a frozen three-target grading capsule.

A success requires the unchanged, role-specific industrial suite plus both
independent pin checks on the submitted bytes. No result caching across roles.
"""
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from environment.control_bank import bundle
from research.phase_ii import challenge
from . import router
from .exchange import v, require, fingerprint
from .receiver import ROOT

ANCHORS = {
    'cancel_aw':'a0151ce3802b175002684eb5d72b62b22ff60ac83c2c68bbd9101cd7bf0ada57',
    'cancel_w':'f7d257f1206bf7ed52885bd4b30a32a512d2ec9d722da60831f8034e25e67bce',
}


@lru_cache(maxsize=2)
def _review(mode, digest):
    p = ROOT/(mode+'.json')
    require(v.sha(p)==digest, 'Unrecognized qualification record')
    rows = v.read(p)
    return router.review(rows,mode),rows


def bank_hash(sources):
    with TemporaryDirectory() as tmp:
        paths = []
        for i,source in enumerate(sources):
            p = Path(tmp)/f'{i}.sv'
            p.write_bytes(source.encode())
            paths.append(p)
        text = bundle(paths)
    return fingerprint(router.once(text,
        'initial if(!$value$plusargs("variant=%d",selection)) selection=0;',
        'initial begin if(!$value$plusargs("variant=%d",selection)) $fatal; '
        '$display("BANK %0d",selection); end'))


def qualification(backend):
    backend.check()
    root = backend.package
    key = backend.task['task_id']
    spec,table = router.contract(root)
    fixtures = root/'fixtures/task002'
    base = {p.stem:p.read_text() for p in fixtures.glob('*.sv')}
    bound = {}
    for mode,anchor in ANCHORS.items():
        require(v.sha(ROOT/(mode+'.json'))==anchor, 'Qualification drift')
        plans,rows = _review(mode,anchor)
        plan = plans[key]
        require(plan['package']==backend.manifest_sha256 and table==plan['table']
                and fingerprint(spec+router.NOTE)==plan['revised'],'Unmatched contract')
        if mode=='cancel_aw':
            sources = base
        else:
            sources = {k:base[k] for k in router.half_reset.LEGAL}
            sources.update({k:s for k,s,_ in router.mutants(base['reference'])})
        ctrls = sorted((r for r in rows if r['task']==key and 'selection' in r),
                       key=lambda r:r['selection'])
        require({r['case'] for r in ctrls}==set(sources) and
                all(fingerprint(sources[r['case']])==r['source'] for r in ctrls),
                'Control set drift')
        digest = bank_hash([sources[r['case']] for r in ctrls])
        require(all(r['bank']==digest for r in ctrls), 'Compiled control bank mismatch')
        bound[mode] = dict(bank=digest,receipt=anchor)
    return dict(task=key,profile='router-ownership-1',parent=backend.manifest_sha256,
                spec=fingerprint(spec+router.NOTE),controls=bound,
                adapter=v.sha(Path(__file__)),generator=v.sha(Path(router.__file__)),
                parser=v.sha(Path(challenge.__file__)),roles=backend.input_sha256.copy())


def confirm(folder,source,material):
    tb,vectors,n = material
    r = v.read(folder/'result.json')
    require(r['compile_exit']==r.get('run_exit')==0 and min(r['compile_seconds'],r['run_seconds'])>0
            and r['source']==source==v.sha(folder/'dut.sv')
            and r['bench']==v.sha(folder/'monitor.sv')==fingerprint(tb)
            and r['vectors']==v.sha(folder/'input.mem')==fingerprint(vectors)
            and r['compile_sha256']==v.sha(folder/'compile.log')
            and r['run_sha256']==v.sha(folder/'run.log'), 'Unbound supplementary run')
    actual = challenge.interpret((folder/'run.log').read_text(errors='replace'),n)
    require(actual['status'] in ('pass','counterexample') and actual.items()<=r.items(),
            'Inconclusive pin evidence')
    return actual


class Guard:
    def __init__(self,backend,review,execute):
        self.backend = backend
        self.review = review
        self.execute = execute
        self.binding = qualification(backend)
        spec,table = router.contract(backend.package)
        self.spec = spec+router.NOTE
        self.jobs = router.challenges(table)

    def combine(self,dest,role,h):
        require(qualification(self.backend)==self.binding, 'Qualification changed')
        original = self.review(self.backend,dest/'original',role,h)
        require(original['evaluation_role']==role and original['source_sha256']==h
                and v.sha(dest/'candidate.sv')==h, 'Wrong primary result')
        result = dict(original,ownership=v.api.digest(self.binding),supplement={})
        if original['reward']==1:
            require(original['verification_complete'] and original['category']=='pass',
                    'Unverified primary')
            for mode,material in self.jobs.items():
                z = confirm(dest/mode,h,material)
                result['supplement'][mode] = v.sha(dest/mode/'result.json')
                if z['status']=='counterexample':
                    result.update(reward=0,category='transaction_functional_error',
                                  verification_complete=False)
        else:
            require(not any((dest/mode).exists() for mode in self.jobs), 'Unbound extension')
        return result

    def grade(self,src,dest,role):
        require(qualification(self.backend)==self.binding and role in self.backend.inputs,
                'Unknown condition')
        h = v.sha(src)
        dest.mkdir()
        path = dest/'candidate.sv'
        path.write_bytes(src.read_bytes())
        original = self.backend.grade(path,dest/'original',role)
        require(original==self.review(self.backend,dest/'original',role,h), 'Primary drift')
        if original['reward']==1:
            text = path.read_text()
            require(fingerprint(text)==h, 'Source not lossless')
            router.aperture.check(text)
            for mode,material in self.jobs.items():
                self.execute(dest/mode,text,material)
                # Transcript-only transports may retain submitted material remotely.
                # The grader records exactly the bytes sent, then checks run hashes.
                for name,body in zip(('dut.sv','monitor.sv','input.mem'),(text,*material[:2])):
                    copy = dest/mode/name
                    if not copy.exists():
                        copy.write_bytes(body.encode())
        result = self.combine(dest,role,h)
        require(v.sha(src)==h,'Changed live file')
        v.save(dest/'result.json',result)
        return result

    def replay(self,dest,role,h):
        r = self.combine(dest,role,h)
        require(r==v.read(dest/'result.json'),'Replay disagreement')
        return r
