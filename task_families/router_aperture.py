"""Produce a new, unqualified specification revision from a verified word-aperture package."""
import argparse
import json
from pathlib import Path
import re
from shutil import copyfile

from .router_v2.generate import sha, verify
from .router_v4.contract import validate

OLD = 'The last supported aligned address in each range ends in ffc.'
RULE = 'The last supported word starts three bytes below the inclusive upper byte address.'
ROW = re.compile(r'^\| (\d+) \| 0x([\da-f]+)–0x([\da-f]+) \| AXI address minus 0x([\da-f]+) \|$', re.M)


def windows(text):
    rows = ROW.findall(text)
    if [i for i,*_ in rows]!=['0','1','2']:
        raise ValueError('Expected three explicit target ranges')
    out = []
    for _,first,last,subtract in rows:
        a,b = int(first,16),int(last,16)
        if a!=int(subtract,16) or not 0<=a<b<2**32 or a%4 or b%4!=3:
            raise ValueError('Incorrect endpoint or translation')
        if any(max(a,x)<=min(b,y) for x,y in out):
            raise ValueError('Overlapping ranges')
        out.append((a,b))
    return out


def conflict(text):
    return OLD in text and any(b%4096!=4095 for a,b in windows(text))


def revise(text,params):
    validate(params)
    bounds = windows(text)
    if bounds!=[(a,a+n-1) for a,n in params['windows']] or text.count(OLD)!=1:
        raise ValueError('Different contract')
    words = ', '.join(f'target {i} at 0x{b-3:08x}' for i,(_,b) in enumerate(bounds))
    return text.replace(OLD,RULE+' Last word starts by target ('+words+').')


def generate(parent,out):
    parent,out = Path(parent).resolve(),Path(out).resolve()
    if out.exists() or parent in out.parents:
        raise ValueError('Use a separate new output')
    m = verify(parent)
    name = 'tasks/'+m['task_id']+'/spec.md'
    if m['family']!='x2p_three_target_router_v5' or m['task_id']!=m['parameters']['task_id'] or name not in m['files']:
        raise ValueError('Expected a frozen three-target router')
    text = revise((parent/name).read_text(),m['parameters'])
    out.mkdir(parents=True)
    for item in m['files']:
        dest = out/item
        dest.parent.mkdir(parents=True,exist_ok=True)
        if item==name:
            dest.write_text(text)
        else:
            copyfile(parent/item,dest)
    m.update(spec_revision='word-ends-v1',spec_parent_sha256=m['files'][name],
             spec_parent_manifest_sha256=sha(parent/'family-manifest.json'),
             spec_renderer_sha256=sha(__file__),status='candidate_not_admitted')
    m['files'][name] = sha(out/name)
    (out/'family-manifest.json').write_text(json.dumps(m,indent=2,sort_keys=True)+'\n')
    return verify(out)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('parent')
    p.add_argument('out')
    args=p.parse_args()
    print(generate(args.parent,args.out)['status'])
