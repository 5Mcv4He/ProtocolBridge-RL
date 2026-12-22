"""Cross-score the first actual edit and frozen submission under both rules, offline."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import fingerprint
from research.phase_iv6.coverage import digest, freeze, read, require
from . import clock_wave as wave, first_edit, rule_response
from .clocked_bank import configuration


def grade(bank, slot, text, prefix):
    require(configuration(slot,'target.sv') in bank.cases, 'Unknown scoring condition')
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        _, _, grader, replay = bank.bind(slot, root/'inputs', prefix)
        src = root/'target.sv'
        src.write_bytes(text.encode())
        result = grader.grade(src, root/'grade', 'terminal')
        require(result==replay(grader, root/'grade', 'terminal', fingerprint(text))
                and digest(src)==result['source_sha256']==fingerprint(text),
                'Score does not match candidate')
        return dict(category=result['category'], reward=result['reward'],
                    checks=result['review']['checks'])


def compare(bank, index, job, doc, prefix):
    item, slot, (_, _, _, (meta, engine, device, left, right)) = index[job['problem']]
    side = meta['tasks'].index(device.name)
    require(item['config']==job['config'] and doc['slot']==dict(slot, trial=job['trial'])
            and meta['problems'][side]==job['problem'], 'Stale assignment')
    other = meta['problems'][1-side]
    opposite = index[other][1]
    require(slot['initial']==opposite['initial'] and slot['spec']!=opposite['spec'],
            'Not a shared starter intervention')
    stimuli = rule_response.stimuli(engine, left, right)
    text, action, prior = first_edit.first(doc)

    def evaluate(candidate):
        if candidate is None:
            return None
        probe = first_edit.probe(engine, [left, right], stimuli, side, candidate, prefix)
        own = grade(bank, slot, candidate, prefix)
        alternate = grade(bank, opposite, candidate, prefix)
        require(own['reward']!=1 or (probe['response']=='own' and alternate['reward']!=1),
                'Ambiguous assigned rule')
        require(alternate['reward']!=1 or probe['response']=='opposite', 'Ambiguous opposite rule')
        return dict(probe, assigned=own, alternate=alternate)

    first = evaluate(text)
    final = evaluate(doc.get('submission'))
    audit = doc['audit']
    require((final is not None)==audit['submitted'], 'Untracked submission')
    if final is not None:
        require(final['source']==audit['source'] and final['assigned']['reward']==audit['reward']
                and final['assigned']['category']==audit['category'], 'Changed outcome')
    return dict(job, family=item['family'], activity=item['activity'], parent=meta['parent'],
                side=side, other=other, first_action=action, tested_before=prior,
                first=first, final=final)


def audit(folder, refs, prefix, out):
    out.mkdir(parents=True)
    bank = wave.clocked_entry.qualified(channels=True)
    index = {i['key']:(i, s, p) for i, s, p in bank.catalog()}
    seen = set()
    for (key, jobs), ref in zip(wave.roster(bank), refs, strict=True):
        wave.batch(bank, folder, ref, jobs, seen, prefix)
        docs = read(folder/key/'records.jsonl')
        rows = [compare(bank, index, job, d, prefix) for job, d in zip(jobs, docs, strict=True)]
        print(key, freeze(out/(key+'.jsonl'), rows), flush=True)


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    for arg in ('folder','manifest','prefix','out'):
        cli.add_argument(arg, type=Path)
    a = cli.parse_args()
    audit(a.folder, read(a.manifest), a.prefix, a.out)
