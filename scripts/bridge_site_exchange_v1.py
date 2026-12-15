"""Include both independent builds in v9 without changing a frozen exporter or an old export."""
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from scripts import native_exchange
from task_families.bridge_sites_v1.sites import require, read, sha


def count(grades):
    total = 0
    for row in grades:
        if 'compile_seconds' not in row:
            continue
        require(row['schema']=='bridge-site-v1' and row['verification_complete']
                and row['evaluation_role'] in ('public','terminal') and 'handoff' in row,
                'Unexpected site evidence')
        full = row['evaluation_role']=='terminal' and row['reward']==1
        require(('campaign' in row)==full and row['compile_calls']==1+int(full),
                'Missing terminal or counted a public campaign')
        total += row['compile_calls']
    return total


def export(path, runs, out):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        work = Path(tmp)/'export'
        native_exchange.export(path,runs,work)
        meta = read(work/'manifest.json')
        name = 'training/rollouts.jsonl'
        example, = [json.loads(s) for s in (work/name).read_text().splitlines()]
        trial, = read(path)['trials']
        root = Path(runs)/trial['trial_id']
        grades = [read(f) for f in sorted((root/'session').glob('public-*/result.json'))]
        grades.append(read(root/'result.json')['terminal'])
        require(example['episode_id']==sha(path)+':'+trial['trial_id']
                and len(grades)==example['resources']['public_test_calls']+1,'Trial binding differs')
        example['resources']['compile_calls_training'] = count(grades)
        (work/name).write_text(json.dumps(example,ensure_ascii=False,separators=(',',':'))+'\n')
        meta['files'][name] = sha(work/name)
        meta.update(base_exporter_sha256=meta['exporter_sha256'],exporter_sha256=sha(__file__))
        native_exchange.write(work/'manifest.json',meta)
        shutil.copytree(work,out)
    return dict(records=1,manifest_sha256=sha(out/'manifest.json'))
