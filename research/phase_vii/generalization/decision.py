"""Use the original four-decision update and output contract with a frozen plan."""
import sys
import json
from pathlib import Path
from research.phase_vii.learn import run,sha

if __name__=='__main__':
    folder=Path(sys.argv[1])
    cfg=json.loads(Path(sys.argv[2]).read_bytes())
    assert cfg['code']==sha(Path(__file__))
    run(folder,folder.parent/cfg['dataset'],cfg)
