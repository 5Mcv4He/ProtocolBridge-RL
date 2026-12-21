"""Complete delivered-event re-encoding, including rejected actions; never hidden grades."""
import argparse
from pathlib import Path
import json
from transformers import AutoTokenizer
from .audit import documents,load,dump,digest
from .data import SYSTEM,messages
from .lengths import stats

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('audit',type=Path);p.add_argument('model',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False)
    candidates={r['trial']:r for r in load(a.audit/'visible.jsonl')if r['candidate']}
    tokenizer=AutoTokenizer.from_pretrained(a.model,local_files_only=True,trust_remote_code=False)
    result=[];seen=set();rejected=0
    for path,n,doc in documents(Path('experiments')):
        trial=doc['slot'].get('trial')
        if trial not in candidates:continue
        assert trial not in seen;seen.add(trial)
        r=candidates[trial]
        # This explicitly defined local action/observation representation is not
        # the unavailable exact original native API token stream.
        conversation=messages(r)
        conversation[0]=dict(role='system',content=SYSTEM+' Public tool actions are JSON objects. Preserve their order and results.')
        total_assistant=0;events=0;rejected_here=0
        for event in doc.get('trace',[]):
            if not event.get('observation_delivered'):continue
            action=json.dumps(event['action'],ensure_ascii=False,separators=(',',':'))
            observation=json.dumps(event['observation'],ensure_ascii=False,separators=(',',':'))
            conversation.append(dict(role='assistant',content=action))
            conversation.append(dict(role='user',content='Tool observation: '+observation))
            total_assistant+=len(tokenizer.encode(action,add_special_tokens=False))
            events+=1;rejected_here+=not event.get('executed',False)
        tokens=tokenizer.apply_chat_template(conversation,tokenize=True,add_generation_prompt=False,return_dict=False)
        result.append(dict(trial=trial,total=len(tokens),action_content=total_assistant,
                           events=events,rejected_delivered=rejected_here))
        rejected+=rejected_here
    assert seen==set(candidates),'Missing complete candidate observations'
    summary=dict(candidates=len(result),representation='Full ordered delivered action JSON + observation, with complete spec and initial file; original rejected actions included',
      exact_original_native_api_tokens=False,private_grades_included=False,
      no_truncation=True,rejected_actions_retained=rejected,
      full_interaction=stats([r['total']for r in result]),
      action_only_supervised_tokens=sum(r['action_content']for r in result),
      contexts={str(k):dict(complete=sum(r['total']<=k for r in result),
        action_content_fraction=sum(r['action_content']for r in result if r['total']<=k)/
          max(1,sum(r['total']for r in result if r['total']<=k)))for k in (512,1024,2048,4096,8192)},
      caveat='An alternative consumer representation; no hidden vectors or internal reasoning. Action-content counts omit assistant-role markers; they are not exact native training masks.')
    dump(a.out/'summary.json',summary)
    with(a.out/'rows.jsonl').open('x')as f:
        for r in result:f.write(json.dumps(r)+'\n')
    print(json.dumps(summary))

if __name__=='__main__':main()
