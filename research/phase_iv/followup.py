"""Separate removal of one observed defect from terminal delivery on the revised interfaces."""
import argparse
import json
from pathlib import Path
import subprocess
from . import budget,crc_path,page_suite,edge,boundary
from .audio_suite import require,fingerprint


def review(cohort,iv,vl=None):
    for row,d in budget.records(cohort):
        files = d['initial']
        edits = [e['action']['content'] for e in d['trace']
                 if e['executed'] and e['action']['tool']=='edit']
        text = edits[-1] if edits else files['target.sv']
        key = fingerprint(text)
        if row['submitted']:
            require(text==d['submission'] and key==row['source'],'Unexpected final revision')
        result = dict(trial=row['trial'],arm=row['arm'],task=row['task'],origin=row['origin'],
                      parent=d['slot'].get('parent_trial'),submitted=row['submitted'],
                      last=key,modified=key!=row['start'],untested=row['untested'],
                      reward=row['reward'],repair=row['repair'],tokens=row['tokens'])
        if cohort=='pixel-line':
            p = boundary.inventory()[row['task']]
            base = edge.capture(row['family'],p,files['target.sv'],iv)
            require(isinstance(base,edge.Stream) and base.first,'Missing baseline deviation')
            final = edge.capture(row['family'],p,text,iv)
            yield dict(result,comparison=edge.compare(base,final))
        else:
            require(vl and cohort in ('page-path','page-revised'),'Need Verilator for CRC')
            p = page_suite.inventory()[row['task']]
            if page_suite.check.policy(text):
                yield dict(result,unavailable='outside_profile')
                continue
            try:
                probe = crc_path.inspect(iv,vl,p,text)
            except (subprocess.CalledProcessError,subprocess.TimeoutExpired) as err:
                yield dict(result,unavailable=type(err).__name__)
                continue
            require(probe['source']==key,'Different source')
            yield dict(result,dependency_observed=probe['observed'],static_warning=probe['warned'])


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('cohort',choices=('pixel-line','page-path','page-revised'))
    cli.add_argument('--iv',type=Path,required=True)
    cli.add_argument('--vl',type=Path)
    args = cli.parse_args()
    print(json.dumps(list(review(args.cohort,args.iv,args.vl)),indent=2))
