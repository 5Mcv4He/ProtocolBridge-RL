"""Recover old X2P materials without running old code or granting native admission."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess

from task_families.package import verify

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'experiments/semantic-calibration-v1/legacy-review.json'


def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT)


def recover(row, workspace, capsule=None):
    key=row['task_id']
    prefix='tasks/'+key+'/'
    expected={'spec.md':prefix+'spec.md','bridge.sv':prefix+'workspace/bridge.sv'}
    if 'package_manifest_sha256' in row:
        if capsule is None or sha256((capsule/'family-manifest.json').read_bytes()).hexdigest()!=row['package_manifest_sha256']:
            raise ValueError('Supply matching historical package')
        manifest=verify(capsule)
        if manifest['task_id']!=key:
            raise ValueError('Mismatched task')
        files=manifest['files']
        def source(name):
            return (capsule/name).read_bytes()
        provenance={'package_manifest_sha256':row['package_manifest_sha256']}
    else:
        freeze=row.get('freeze','experiments/industrial-v3/agent/freeze.json')
        revision=(git('log','-1','--format=%H','--',freeze).decode().strip() if 'freeze' in row
                  else json.loads((ROOT/'experiments/industrial-v3/manifest.json').read_text())['source_commit'])
        files=json.loads((ROOT/freeze).read_text())['files']
        def source(name):
            return git('show',revision+':'+name)
        provenance={'commit':revision,'freeze':freeze}
    material={}
    for name,digest in files.items():
        raw=source(name)
        if sha256(raw).hexdigest()!=digest:
            raise ValueError('Historical file mismatch: '+name)
        if name in expected.values():
            material[name]=raw
    if files[expected['spec.md']]!=row['spec_sha256'] or set(material)!=set(expected.values()):
        raise ValueError('Changed specification or missing workspace')
    workspace.mkdir(parents=True)
    receipt={}
    for dest,name in expected.items():
        (workspace/dest).write_bytes(material[name])
        receipt[dest]=sha256((workspace/dest).read_bytes()).hexdigest()
        if receipt[dest]!=files[name]:
            raise ValueError('Workspace copy changed')
    return dict(task_id=key,checked_files=len(files),workspace=receipt,native_admission=False,**provenance)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task')
    parser.add_argument('workspace',type=Path)
    parser.add_argument('--capsule',type=Path)
    args=parser.parse_args()
    selected,=[r for r in json.loads(SOURCE.read_text())['checks'] if r['task_id']==args.task]
    print(json.dumps(recover(selected,args.workspace,args.capsule),indent=2))
