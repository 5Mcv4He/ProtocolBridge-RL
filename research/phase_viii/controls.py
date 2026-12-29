"""Exercise all gate labels, faults, mixtures, full frame stimuli and counterexamples."""
from . import tasks, boundary, oracle, verify, curriculum, reserve, challenge, shortcut


def evidence():
    return dict(labels=oracle.validate(tasks.training()),
                variants=oracle.validate(tasks.diversity()),
                mixed=oracle.validate(curriculum.mixed()),
                framed=curriculum.framed('full', True)[1],
                dev=verify.qualify('dev'), reserve=verify.qualify('reserve'),
                transactions=reserve.controls(), exotic=verify.qualify('exotic'),
                witnesses=challenge.audit())


def diagnostics():
    return dict(transfer=boundary.audit(), blind=shortcut.report(),
                training=oracle.inventory({**tasks.training(), **tasks.diversity(), **curriculum.mixed()}))


if __name__=='__main__':
    from .receipts import OUT, save
    c = evidence()
    save(OUT/'controls.ndjson.gz',[c])
    print({name:len(x) for name,x in c.items()})
