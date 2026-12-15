"""Replay existing archive, SDK and specific submitted-file proofs. Never launch a new job."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from task_families.capsule_repair_v1 import task, pins, acceptance
from task_families.capsule_repair_v1.task import HOME, ROOT, read, sha, require, full


def violation(shape, folder, case):
    require(case['simulation_exit']==0 and not case['vip_protocol_errors'],'Unexpected simulator or VIP failure')
    error = 'AXI read data mismatch' if shape['key']=='002' else 'Request capacity exceeded'
    # In the frozen three-slot queue, double release also starves a later grant.
    # Demand that exact completed prefix and bind it to the independent pin test.
    if shape['task']=='x2p_queue_three_v1':
        error = 'Registered FIFO grant/setup missing'
        text = (folder/case['name']/'simulation.log').read_text()
        events = [s for s in text.splitlines() if s.startswith(('PBQ_GRANT ','PBQ_CHECK ','PBQ_ERROR '))]
        require(len(events)==6 and events[1::2]==['PBQ_CHECK checked=1','PBQ_CHECK checked=2','PBQ_ERROR '+error]
                and events[4]=='PBQ_GRANT write=1 both=0 aw=2 w=2 ar=0' and
                all(e.startswith('PBQ_GRANT write=1 ') for e in events[::2]),'Unexpected grant sequence')
    require(error in case['failures'] or error in case['timing_failures'],
            'Negative stopped on a different violation')
    return error


def review(key,package,records,config,transport,seeds,phases):
    shape = full.description(package)
    require(shape['task']==key and shape in read(full.PLAN)['cohorts'],'Unknown capsule')
    witnesses = []
    faults = []
    for control in shape['controls']:
        path = records/'campaigns'/key/control
        proof = full.execute(package,config,transport,seeds,control,path)
        require(proof==read(HOME/'campaigns'/(key+'-'+control+'.json')),'Changed reference or mutant')
        folder = path/'evidence/grade'
        cases = read(folder/'result.json')['cases']
        if proof['reward']==0:
            faults.append(proof['source'])
            witnesses.append(violation(shape,folder,cases[-1]))
    matrix = pins.gate(package,transport,phases,records/'repair-pins')
    require(matrix==read(pins.DEST/(key+'.json')),'Altered expression matrix')
    if key=='x2p_queue_three_v1':
        bad, = faults
        _,options = pins.variants(package)
        original, = [b for b in options.values() if sha256(b).hexdigest()==bad]
        require(original.endswith(b'\n'),'Unexpected boundary')
        probes = [j for j in matrix if j['source'] in {bad,sha256(original[:-1]).hexdigest()}]
        require(len(probes)==3 and all(j['premature']==1 and j['accepted_aw']==4 and
                j['stalled_b']>0 for j in probes),'Unconfirmed early release')
    row,files,_,_ = task.material(key)
    require(task.create(package)[0]==read(task.GATES/(key+'.json')),'Mismatched material')
    g = task.Grader(package,config,transport,seeds,phases)
    i = read(task.FAMILY)['challenges'].index(key)
    work = records/('capsdk-'+str(i))/('archive'+str(i))
    sdk = acceptance.verify(work,acceptance.impl.script(key),g)
    require(sdk==read(task.SDK/(key+'.json')) and sdk['terminal']['reward']==0,'Changed SDK challenge')
    sample = acceptance.representative(key)
    tested = key==sample
    if tested:
        path = records/'suitetest'/key
        job = task.replay(g,path/'terminal','terminal',sha(path/'bridge.sv'))
        receipt = dict(gate=row['gate_sha256'],job=job)
        acceptance.positive(key,receipt)
        require(receipt==read(acceptance.POSITIVE/(key+'.json')),'Changed end-to-end positive')
    meta,deps = acceptance.eligible(key)
    return dict(base=key,task=meta['task_id'],negative=witnesses,pin_jobs=len(matrix),
                sdk=sdk['events'],terminal_control=sample,positive_replayed_here=tested,
                dependencies=len(deps),new_runs=0)


def audit(args):
    packages = {full.description(p)['task']:p for p in args.packages}
    require(len(packages)==len(args.packages) and set(packages)==set(full.PAIRS),'Need all seven capsules')
    ordered = {k:packages[k] for k in read(task.FAMILY)['challenges']}
    require(full.plan(ordered,args.config,args.transport,args.seeds)==read(full.PLAN)
            and pins.inputs(ordered,args.transport,args.phases)==read(pins.PLAN),'Unmatched qualification')
    return dict(source=sha(__file__),jobs=[review(k,p,args.records,args.config,args.transport,args.seeds,args.phases)
                                          for k,p in ordered.items()])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ['records','config','transport','seeds','phases']:
        parser.add_argument(field,type=Path)
    parser.add_argument('packages',nargs=7,type=Path)
    print(json.dumps(audit(parser.parse_args()),indent=2))
