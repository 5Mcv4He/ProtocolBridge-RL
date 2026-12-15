"""Add the public port-field experiment to the frozen activity pool."""
from pathlib import Path
from scripts import activity_pool_v4 as pool
from task_families.io_timing_v1 import task, feedback
from task_families.io_timing_v1.task import HOME,ROOT,read,require,sha

catalog = pool.catalog
CHECK = HOME/'I/fields.json'


def _resolve(z,rows):
    if z['runtime']!=feedback.RUNNER:
        return pool._resolve(z,rows)
    profile = read(CHECK)
    require(profile['observer']==sha(feedback.__file__) and profile['results']==sha(HOME/'I/results.json')
            and profile['rows'] and z['source_files'][str(CHECK.relative_to(ROOT))]==sha(CHECK),
            'Wrong field preflight')
    engine,trial = pool._resolve(dict(z,runtime=task.RUNNER,feedback='category'),rows)
    require(engine is task,'Mismatched activity')
    feedback.bind(z)
    return feedback,trial


def review(root):
    root = Path(root)
    z = read(root/'freeze.json')
    if z['runtime']==feedback.RUNNER:
        return pool.profiles.replay(root,z,feedback)
    return pool.review(root)


def run(path,out,sudo_password=None):
    engine,eid = _resolve(read(path),catalog())
    return engine.run(path,eid,out,sudo_password)
