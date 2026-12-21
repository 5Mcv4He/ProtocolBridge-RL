"""Download public model files only, recording upstream pin and checking weight SHA256."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from concurrent.futures import ThreadPoolExecutor

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('metadata',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--source',choices=['modelscope','hf-mirror'],default='modelscope')
    p.add_argument('--reviewed-license',type=Path)
    a=p.parse_args()
    m=json.loads(a.metadata.read_text())
    license_id=m['cardData']['license']
    if license_id not in ('apache-2.0','qwen-research'):
        assert (m['id']=='Qwen/Qwen2.5-Coder-3B-Instruct' and a.reviewed_license and
                a.reviewed_license.read_text().startswith('Qwen RESEARCH LICENSE AGREEMENT') and
                'FOR NON-COMMERCIAL PURPOSES ONLY' in a.reviewed_license.read_text())
    a.out.mkdir(parents=True,exist_ok=True)
    def fetch(f):
        name=f['rfilename']
        if '/' in name or not (name.endswith(('.json','.txt','.safetensors')) or name in ('LICENSE','NOTICE')):
            return None
        path=a.out/name
        if not path.exists():
            base=(f'https://modelscope.cn/models/{m["id"]}/resolve/master/' if a.source=='modelscope'
                  else f'https://hf-mirror.com/{m["id"]}/resolve/{m["sha"]}/')
            subprocess.run(['curl','-fL','--retry','3','--connect-timeout','15','--max-time','1800',
                            '-o',str(path)+'.partial',base+name],check=True,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            Path(str(path)+'.partial').rename(path)
        h=hashlib.sha256()
        with path.open('rb') as stream:
            for b in iter(lambda:stream.read(8*1024**2),b''): h.update(b)
        if f.get('lfs'):
            assert h.hexdigest()==f['lfs']['sha256'],(name,'upstream weight hash mismatch')
        return dict(file=name,bytes=path.stat().st_size,sha256=h.hexdigest())
    with ThreadPoolExecutor(max_workers=3)as pool:
        files=list(filter(None,pool.map(fetch,m['siblings'])))
    result=dict(id=m['id'],revision=m['sha'],license=m['cardData']['license'],
                download_source=a.source,files=files)
    if a.reviewed_license:
        result['reviewed_license_sha256']=hashlib.sha256(a.reviewed_license.read_bytes()).hexdigest()
    (a.out/'t0_identity.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))

if __name__=='__main__': main()
