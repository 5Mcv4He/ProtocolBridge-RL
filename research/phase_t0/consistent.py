"""Training-only target-consistency intervention, retaining exact problem inputs."""
import argparse
from pathlib import Path
from transformers import AutoTokenizer
from .audit import load,dump,file_digest
from .data import write_rows
from .lengths import encode,stats

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset',type=Path)
    p.add_argument('model',type=Path)
    a=p.parse_args()
    tokenizer=AutoTokenizer.from_pretrained(a.model,local_files_only=True,trust_remote_code=False)
    rows=list(load(a.dataset/'train.jsonl'))
    representatives={task:min((r for r in rows if r['task']==task),
                             key=lambda r:len(tokenizer.encode(r['answer'])))for task in {r['task']for r in rows}}
    changed=[]
    for r in rows:
        candidate=representatives[r['task']]
        changed.append(dict(r,answer=candidate['answer'],source=candidate['source'],
            original_target_source=r['source'],target_trial=candidate['trial'],
            target_strategy='shortest verified selected training answer for this exact contract'))
    assert [(r['spec'],r['initial'])for r in rows]==[(r['spec'],r['initial'])for r in changed]
    path=a.dataset/'consistent-targets.jsonl';write_rows(path,changed)
    sizes={name:dict(complete=stats([len(t)for t,b in values]),
                    input=stats([b for t,b in values]),target=stats([len(t)-b for t,b in values]))
           for name,values in [('historical',[encode(tokenizer,r)for r in rows]),
                               ('consistent',[encode(tokenizer,r)for r in changed])]}
    report=dict(n=len(rows),unique_inputs=len({(r['spec'],r['initial'])for r in rows}),
                unique_historical_targets=len({r['source']for r in rows}),
                unique_consistent_targets=len({r['source']for r in changed}),
                source_sha256=file_digest(a.dataset/'train.jsonl'),derived_sha256=file_digest(path),
                token_statistics=sizes,selection_inputs='training only, no evaluation outputs or scores',
                fixed='initial model, seed, prompt order, steps, accumulation, LR, LoRA configuration',
                caveat='Target length and style entropy change together; not isolated causal effects.')
    dump(a.dataset/'consistent-target-plan.json',report);print(report)

if __name__=='__main__':main()
