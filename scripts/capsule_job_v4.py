"""Execute the manifest-bound suite next to VCS. Do not replace its HDL or its interpretation."""
from hashlib import sha256
from importlib import import_module
import json
import os
from pathlib import Path
import time


def main():
    cfg = json.loads(Path('job-config.json').read_text())
    require_env = cfg.pop('environment_entry_sha256')
    env = Path(cfg['eda_env_script'])
    if sha256(env.read_bytes()).hexdigest()!=require_env:
        raise ValueError('Changed environment')
    params = json.loads(Path('selection.json').read_text())
    key = params['key']
    module = import_module('verifier.task'+key+'.campaign')
    cases = module.suite(False,params['seed'])
    if len(cases)!=params['count']:
        raise ValueError('Unexpected suite')
    work = Path('build').resolve()
    work.mkdir()
    cfg.update(execution='local',remote_root=str(work))
    f = Path('actual.json').resolve()
    f.write_text(json.dumps(cfg))
    os.environ['PB_CONFIG'] = str(f)
    source = Path('fixtures/task'+key)/(params['control']+'.sv')
    started = time.monotonic()
    result = module.grade(source,Path('grade'),cases=cases,seed=params['seed'])
    if sha256(env.read_bytes()).hexdigest()!=require_env:
        raise ValueError('Environment drift')
    Path('elapsed.json').write_text(json.dumps(dict(seconds=time.monotonic()-started,
                                                    reward=result['reward'],cases=len(result['cases']))))


if __name__=='__main__':
    main()
