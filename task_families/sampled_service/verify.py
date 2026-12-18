"""Full 11-bit truth surface, plus focused witnesses on both sides of the join."""
from pathlib import Path
from tempfile import TemporaryDirectory
from task_families.lin_service import verify as core,logic
from task_families.sampled_cell import verify as rx
from research.phase_ii.audit import require,fingerprint
from research.phase_ii import intervention as v
from . import contract as cat


def identity():
    return dict(files={f.name:v.sha(f) for f in Path(__file__).parent.glob('*.py')},
                service=core.identity(),lines=v.sha(rx.BANK),receiver=v.sha(Path(rx.__file__)),
                timing=v.sha(Path(rx.settling.__file__)),execution=v.sha(Path(core.challenge.__file__)),
                specification=v.sha(Path(cat.generate.__file__)))


def predict(c,raw,role):
    require(role in rx.MODES,'Unknown role')
    err = core.errors(c,raw)
    n = 1<<len(c.inputs)
    order = range(n)
    if role=='heldout':
        order = (i^(i>>1) for i in order)
    elif role=='terminal':
        order = reversed(order)
    for i,j in enumerate(order):
        if j in err:
            a,b = err[j]
            return dict(status='counterexample',index=i,check='decision',
                        expected=str(core.code(a)),actual=str(core.code(b)))
    return dict(status='pass',observations=n)


class Grader(core.Grader):
    def __init__(self,c,prefix=None):
        super().__init__(c,prefix)
        self.files = identity()

    def evaluate(self,path,role):
        c = self.c
        require(identity()==self.files and role in rx.MODES,'Unbound verification')
        meta = dict(task_id=c.name,evaluation_role=role,source_sha256=v.sha(path),
                    method='sampled-admission-v1',verifier=v.api.digest(self.files))
        raw = path.read_bytes()
        try:
            expected = predict(c,raw,role)
        except logic.Invalid:
            return dict(meta,reward=None,category='invalid_submission',verification_complete=False)
        rtl = core.circuit(c,logic.parse(raw,c.inputs,c.outputs))
        tb = cat.monitor(c,role)
        obs = core.challenge.simulate(self.prefix,tb,rtl)
        require({k:z for k,z in obs.items() if k not in ('compile_s','simulation_s')}==expected
                and v.sha(path)==meta['source_sha256'],'Unconfirmed waveform')
        good = obs['status']=='pass'
        return dict(meta,reward=int(good),category='pass' if good else 'transition_mismatch',
                    verification_complete=good,bench=fingerprint(tb[0]),emitted=fingerprint(rtl),
                    checked=tb[-1] if good else obs['index']+1,observation=obs)


def challenge(c):
    errors = {k:core.errors(c,cat.program(c,k).encode()) for k in cat.GOOD+cat.NEGATIVE}
    require(all(not errors[k] for k in cat.GOOD) and all(errors[k] for k in cat.NEGATIVE),
            'Vacuous or rejected control')
    require(len({tuple(sorted(row.items())) for row in errors.values()})==7,'Repeated behavior')
    require(all((i&7)==6 for i in errors['fast_assumed']) and
            all((i&7)==4 for i in errors['late_only']),'Wrong aperture')
    require(all(i%8 in (0,1,2,3,6) for i in errors['management']),'Not disabled')
    require(set(errors['both'])-set(errors['policy']) and
            set(errors['both'])-set(errors['fast_assumed']),'Masked combination')
    return errors


def controls(prefix=None):
    for c in cat.family():
        errors = challenge(c)
        g = Grader(c,prefix)
        with TemporaryDirectory() as tmp:
            f = Path(tmp)/'policy.sv'
            for k in cat.GOOD+cat.NEGATIVE:
                f.write_text(cat.program(c,k))
                for role in rx.MODES:
                    r = g.evaluate(f,role)
                    require(r['reward']==int(k in cat.GOOD),'Wrong detection')
                    yield dict(r,control=k,disagreements=len(errors[k]))
