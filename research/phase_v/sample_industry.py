"""Cross-tool submission sampling. Keep program prediction separate from simulated pin checks."""
from research.phase_ii import challenge
from research.phase_ii.audit import fingerprint
from research.phase_iii.challenges import observation
from research.phase_iv6.coverage import require
from task_families.sample_history import fixture
from verification_components.rtl_interface_v1 import ports
from . import sample_wave


def sample(pairs,probe='screen'):
    seen = set()
    for job,doc in pairs:
        a = doc['audit']
        if a['reward'] is None or a['category']=='compile_error':
            continue
        gap = a['reward']==0 and any(r['reward']==1 and r['source_sha256']==a['source']
                                     for r in doc['public'].values())
        key = job['role'],job['family'],a['reward']
        if gap or key not in seen or job['stem']==probe:
            seen.add(key)
            yield job,doc,'terminal'
            if gap:
                yield job,doc,'public'


def examples(folder,entries,prefix,study=None):
    yield from stimuli(sample_wave.sessions(folder,entries,study),entries,prefix,fixture,'screen')


def stimuli(documents,entries,prefix,bench,probe):
    for job,doc,stage in sample(documents,probe):
        bank,item,slot,device = entries[job['config']]
        src = doc['submission']
        require(fingerprint(src)==doc['audit']['source'],'Unmatched candidate')
        if job['stem']==probe:
            words,labels = bench.design.parse(device,src.encode())
            material,rtl = bench.bench(device,[words])
            facts = bench.design.classify(device,words,labels)
            require(int(all(facts.values()))==doc['audit']['reward'],'Changed report')
            expected = 'pass'
        else:
            grader = bank.engine.Grade(device,prefix)
            require(not grader.policy(src),'Unqualified candidate')
            rtl = ports.strip_comments(src)
            material = grader.steps.material(device,stage)
            expected = 'pass' if stage=='public' or doc['audit']['reward'] else 'counterexample'
        result = challenge.simulate(prefix,material,rtl)
        require(result['status']==expected,'Drift before industrial review')
        info = dict(task=slot['task'],control=job['trial']+'-'+stage,trial=job['trial'],
                    stage=stage,delivery=fingerprint(src),source=fingerprint(rtl),
                    bench=fingerprint(material[0]),vectors=fingerprint(material[1]),
                    length=material[2],expect=observation(result))
        yield info,material,rtl


def verify(info,r):
    require(info['expect']==observation(r) and all(r[k+'_exit']==0 and
            r[k+'_seconds']>0 and len(r[k+'_sha256'])==64 for k in ('compile','run')),
            'Incomplete or contradictory industrial receipt')


def split_examples(folder,entries,prefix):
    """Exercise all judgeable split programs, including repeated fixed stimuli."""
    from research.phase_iv6.coverage import read
    from . import sample_split
    for batch,jobs in sample_split.blocks(entries):
        for j,d in zip(jobs,read(folder/'sessions'/batch/'records.jsonl'),strict=True):
            a = d['audit']
            if a['reward'] is None:
                continue
            job = entries[j['config']][3]
            words,labels = job.parse(d['submission'].encode())
            material,rtl = fixture.bench(job.base,[words])
            table,distinct = sample_split.decode(job,words,material)
            require(a['source']==fingerprint(d['submission']) and
                    int(table==labels if job.parent else distinct)==a['reward'],
                    'Split decision mismatch')
            result = challenge.simulate(prefix,material,rtl)
            require(result['status']=='pass','Pin replay disagreement')
            info = dict(task=j['slot']['task'],control=j['trial']+'-terminal',trial=j['trial'],
                        stage='terminal',delivery=a['source'],source=fingerprint(rtl),
                        bench=fingerprint(material[0]),vectors=fingerprint(material[1]),
                        length=material[2],expect=observation(result))
            yield info,material,rtl
