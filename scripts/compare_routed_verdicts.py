"""Assess classification parity on existing controls, with no new EDA jobs."""
import argparse
import json
from pathlib import Path

from task_families.ahb_router_v1.audit import audit, require
from task_families.ahb_router_v1.grade import classify, read, sha
from task_families.ahb_router_v1.materials import input_rows


def compare(directory,config):
    report=audit(directory,config)
    q=Path(directory)/'evidence/controls'
    c=report['contract']
    rows=read(q/'result.json')['rows']
    for row in rows:
        log=(q/(row['label']+'.log')).read_text(errors='replace')
        t=row['reset_target']
        v=classify(log,row['execution']['exit_code'],input_rows(c,t),row['reset_phase'],
                   row['pipeline'],t,len(c['windows']))
        require(all(v[k]==row['verdict'][k] for k in ('reward','category')),
                'Classification difference on '+row['label'])
        if v['reward']==1:
            a=row['verdict']['activity']
            require(v['target_completions'] and sum(v['target_completions'])==a['monitor']
                    and v['switches']==row['verdict']['switches']
                    and v['activity']==dict(requests=a['completed'],apb_transfers=a['apb'],
                                            errors=a['errors'],wait_edges=a['wait_edges']),
                    'Activity difference on '+row['label'])
    return dict(task_id=c['task_id'],archive_sha256=report['archive_sha256'],
                matched=len(rows),script_sha256=sha(__file__))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('directory')
    parser.add_argument('config')
    print(json.dumps(compare(**vars(parser.parse_args())),indent=2))
