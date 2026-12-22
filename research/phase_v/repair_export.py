"""Operator-side extraction of genuine public failure / confirmed replacement pairs."""
from argparse import ArgumentParser
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_ii.audit import require,fingerprint
from research.phase_iv6.coverage import digest,freeze
from verification_components.rtl_interface_v1 import ports
from . import consume,preservation,policy_audit,semantics as s,suite,workbench


def extract(root,pin,index,codec,prefix,excluded):
    config_panel = {x['config'] for x in suite.roster()}
    scope = consume.single(consume.authenticated(root/'summary.jsonl',pin))['scope']
    by_name = {r['bank']:r for r in consume.authenticated(index,scope['development'])}
    configs,bindings = {},{}
    for r in consume.rows(root,pin,phase='V'):
        name = r['component']
        if (r['study_role'] not in ('development','calibration') or not r['repair']
                or not r['eligibility']['outside_panels'] or name not in preservation.CLOCKED
                or r['config'] in config_panel):
            continue
        if name in ('media','frames') and r.get('priority_check')!='pass':
            excluded['missing_priority_review'] += 1
            continue
        bank = workbench.BANKS[name]
        if name not in configs:
            configs[name] = {item['config']:(slot,p) for item,slot,p in bank.catalog()}
            if r['study_role']=='calibration':
                from .consolidate import PANELS
                folder = index.parent.parent/'calibration'
                manifest = consume.authenticated(folder/(name+'-12.jsonl'),
                        consume.single(h for b,h in PANELS if b.stem==name))
            else:
                folder = index.parent
                source = by_name[name]
                manifest = consume.authenticated(folder/source['index'],source['sha256'])
            bindings[name] = {x['batch']:(folder/x['batch'],x['seal']) for x in manifest}
        folder,seal = bindings[name][r['window']]
        require(digest(folder/'seal.json')==seal,'Evidence changed')
        records = consume.authenticated(folder/'records.jsonl',json.loads((folder/'seal.json').read_bytes())['evidence'])
        doc = consume.single(d for d in records if d['slot']['trial']==r['trial'])
        slot,p = configs[name][r['config']]
        require(doc['slot']==dict(slot,trial=r['trial']) and r['submitted'] and r['reward']==1 and
                doc['audit']['reward']==1 and r['verifier']==slot['verifier'],'Wrong binding')
        start,pos = preservation.pair(doc)
        if not start or not doc['trace'][pos-1]['observation_delivered']:
            excluded['no_delivered_pin_failure'] += 1
            continue
        answer = doc['submission']
        spec = doc['initial']['spec.md']
        require(fingerprint(answer)==r['source'] and fingerprint(spec)==slot['spec'] and
                fingerprint(doc['initial']['target.sv'])==slot['initial'],'Artifact drift')
        chat = policy_audit.messages(spec,'target.sv',start,answer)
        target = chat[-1]['content']
        grade = bank.engine.Grade(p,prefix)
        require(not any(grade.policy(t) for t in (start,target,answer)),'Unsupported content')
        with TemporaryDirectory() as name_tmp:
            path = Path(name_tmp)/'target.sv'
            for text,role,verdict in [(start,'public',0),(answer,'terminal',1),(target,'terminal',1)]:
                path.write_bytes(text.encode())
                result = grade.evaluate(path,role)
                if role=='terminal' and name in ('media','frames'):
                    from .revision import apply
                    checked = apply(r,path,dict(result,source=result['source_sha256']),prefix)
                    require(checked['reward']==verdict,'Supplemental failure after formatting')
                require(result['reward']==verdict and result['source_sha256']==fingerprint(text),
                        'Public failure or final version did not reproduce')
        material = grade.steps.material(p,'terminal')
        before,after = [preservation.outcomes(prefix,material,ports.strip_comments(text))
                        for text in (start,target)]
        require(not after,'Unstable replacement')
        if not before:
            excluded['no_terminal_difference'] += 1
            continue
        meta = s.identity(spec,'target.sv',start,r['family'],name,r['task'],r['activity'],[r['trial']])
        # The training view contains no terminal cases or private failure positions.
        yield dict(s.identify(meta,chat,codec),joint=r['joint'],trial=r['trial'],messages=chat,
                   partition='train_review',submitted_hash=r['source'],kind='observed_repair',
                   original_problem=s.key('problem-v1',spec,'target.sv',doc['initial']['target.sv']),
                   tested_version=fingerprint(start),version=r['verifier'],public_action=pos)


def release(root,pin,index,codec,prefix,out):
    excluded = Counter()
    selected = list(extract(root,pin,index,codec,prefix,excluded))
    groups = s.groups(selected)
    # One label per connected component. Never rank by hidden test behavior.
    chosen = [min(group,key=lambda r:(r['answer'],r['trial'])) for group in groups]
    out.mkdir(exist_ok=False)
    result = dict(root=pin,tokenizer=s.VOCAB,template=s.TEMPLATE,
                  excluded=excluded,pairs=len(selected),candidates=len(chosen),
                  lengths=Counter(str(next(n for n in [512,1024,2048,4096,8192,65536] if r['length']<=n))
                                  if r['length']<=65536 else 'larger' for r in chosen),
                  dimensions={k:len({r[k] for r in selected}) for k in ('initial','contract','problem','input',
                            'source','template','joint','target','label','submitted_hash')},
                  all_pairs=freeze(out/'pairs.jsonl',selected),representatives=freeze(out/'review.jsonl',chosen))
    return freeze(out/'summary.jsonl',[result])


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    for k in ('root','index','tokenizer','out'):
        parser.add_argument(k,type=Path)
    parser.add_argument('--prefix',type=Path,required=True)
    parser.add_argument('--sha256',required=True)
    args = parser.parse_args()
    print(release(args.root,args.sha256,args.index,s.chatml(args.tokenizer),args.prefix,args.out))
