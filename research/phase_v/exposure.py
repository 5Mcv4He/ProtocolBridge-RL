"""Quarantine incoming diagnostic problems before any labels or sessions are exported."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from itertools import chain
from pathlib import Path

from research.phase_iv6.coverage import require,freeze
from . import containment as c,production_audit as manufacturing,stream_pairs,stream_product
from . import consume,semantics as sem
from .snapshots import BOUNDARIES as V

RELEASE = 'ffa92a1477a6266bf039f5434aa069a8b743d17c05c4e3848e9ddc84c1a3a626'
BASE = '1a2231fe0b49a9179371b197d0e930c1bcc222eebe83c0b1415cfaf53687b4e2'
FIELDS = ('source','template','contract','spec','initial','problem','normalized','input','prompt',
          'target','text_label','label')


def incoming():
    for meta,p,slot,bank in chain(stream_pairs.roster(),manufacturing.roster()):
        if bank in (stream_pairs.STREAMS,stream_pairs.PROBES):
            answers = {text for _,text in stream_product.controls(p,bank.engine)}
        else:
            answers = manufacturing.accepted(p)
        spec,start = p.spec(),p.source(meta['start'])
        require(answers and meta['spec']==sem.key(spec) and meta['initial']==sem.key(start)
                and meta['verifier']==slot['verifier'],'Unbound diagnostic case')
        yield meta,[manufacturing.messages(spec,meta['file'],start,text) for text in sorted(answers)]


class Surface:
    """Deduplicate only for search. Preserve every owner and normalized text variant."""
    def __init__(self):
        self.owners = defaultdict(set)
        self.readers = defaultdict(set)
        self.labels = {}
        self.prompts = {}
        self.text = defaultdict(set)
        self.answers = defaultdict(set)

    def add(self,owner,chat,encode):
        prompt,answer,label = c.fields(chat,encode)
        pid = sem.key(prompt)
        self.readers[pid].add(owner)
        self.prompts[pid] = prompt
        self.text[pid].add(sem.normal(chat[1]['content']))
        if answer:
            self.labels[label] = answer
            self.owners[label].add(owner)
            self.answers[label].add(sem.normal(chat[2]['content']))
        return pid,label


def contacts(source,dest):
    hits = defaultdict(set)
    for key,pid in c.matches(source.labels,dest.prompts):
        hits[key,pid].add('tokens')
    for key,answers in source.answers.items():
        for answer in answers:
            if answer:
                for pid,strings in dest.text.items():
                    if any(answer in text for text in strings):
                        hits[key,pid].add('text')
    for (key,pid),methods in sorted(hits.items()):
        yield key,pid,len(source.labels[key]),sorted(methods)


def previous(baseline):
    original = consume.single(consume.authenticated(V.directory/'partition.jsonl',BASE))
    require(original['root']==V.current,'Different historical snapshot')
    edges = list(consume.authenticated(baseline,original['edges']))
    require(len(edges)==original['links'],'Incomplete partition')
    return original,edges


def approved(rows):
    groups = defaultdict(list)
    for row in rows:
        require(row['kind']=='engineering_control' and row['partition']=='diagnostic',
                'Incorrect control role')
        groups[row['problem']].append(sem.key(row))
    return {key:sem.key(sorted(values)) for key,values in groups.items()}


def review(root,ids,codec,baseline,prefix,*,additional=(),alternatives=None):
    original,edges = previous(baseline)
    pin = c.metadata(V)['identities']
    historical = {r['trial']:r for r in consume.authenticated(ids,pin)}
    extras,parents = c.supplement(root,V.current,review=True,monitor=True,contrast=True,
                                  clocked=True,escape=True,boundaries=True)
    require(c.partition(root,ids,iter(edges),parents,V)==original['partition'],'Changed isolation')
    encode = sem.chatml(codec)
    old,new = Surface(),Surface()
    index = defaultdict(set)
    seen = set()
    for owner,chat in chain(c.samples(root,V),extras):
        require(owner not in seen,'Repeated prior owner')
        seen.add(owner)
        pid,label = old.add(owner,chat,encode)
        prior = historical.get(owner)
        if prior:
            require(prior['prompt']==pid and prior.get('label',label)==label,'History drift')
            for k in FIELDS:
                if k in prior:
                    index[k,prior[k]].add(owner)
        else:
            identity = sem.identify({},chat,encode)
            identity['input'] = sem.key(chat[:2])
            for k in ('input','prompt','target','text_label','label'):
                index[k,identity[k]].add(owner)
    require(historical.keys()<=seen,'Missing history')
    exported = stream_product.examples(encode,prefix)+manufacturing.examples(encode,prefix)
    # Optional increments are reviewed together with the entire frozen bank.
    additions = list(additional)
    exported.extend(additions)
    sem.isolate(exported,strict=True)
    expected = approved(exported)
    report,contracts = {},{}
    holds = set()
    def extra_chats(row):
        chat = row['messages']
        yield chat
        if alternatives is not None:
            for other in alternatives(row):
                require(other[:2]==chat[:2] and len(other)==3 and other[2]['role']=='assistant',
                        'Alternative changed the input')
                yield other

    for meta,chats in chain(incoming(),((r,extra_chats(r)) for r in additions)):
        pid = meta['problem']
        require(pid not in seen and pid not in report,'Duplicate problem')
        contracts[pid] = meta['template'],meta['contract']
        matches = defaultdict(set)
        labels = set()
        for chat in chats:
            prompt,label = new.add(pid,chat,encode)
            row = dict(meta,input=sem.key(chat[:2]),prompt=prompt,label=label,
                       target=sem.key(chat[2]['content']),text_label=sem.key(sem.normal(chat[2]['content'])))
            labels.add(label)
            for k in FIELDS:
                if (k,row[k]) in index:
                    matches[k].update(index[k,row[k]])
        holds.update(set().union(*matches.values()))
        report[pid] = dict(problem=pid,config=meta['config'],source=meta['source'],template=meta['template'],
                           labels=len(labels),targets=sem.key(sorted(labels)),direct=matches,
                           approved=expected.pop(pid),
                           role='diagnostic',inbound=defaultdict(set),outbound=defaultdict(set))
    for source,dest,field in ((old,new,'inbound'),(new,old,'outbound')):
        for key,pid,length,methods in contacts(source,dest):
            owners,readers = source.owners[key],dest.readers[pid]
            prior,fresh = (owners,readers) if source is old else (readers,owners)
            holds.update(prior)
            bucket = ('short/' if length<8 else 'long/')+'+'.join(methods)
            for problem in fresh:
                report[problem][field][bucket].update(prior)
    require(not expected,"Unreviewed exports")
    # A canonical answer can solve several inputs, including different contracts.
    shared = Counter()
    across = Counter()
    cross_labels = 0
    for owners in new.owners.values():
        if len(owners)>1:
            shared.update(owners)
        if len({contracts[k] for k in owners})>1:
            cross_labels += 1
            across.update(owners)
    internal = list(contacts(new,new))
    after = c.partition(root,ids,edges,parents|holds,V)['whole']
    before = original['partition']['whole']
    require(set(after['remaining'])<=set(before['remaining']),'Removed historical protection')
    rows = []
    counts = defaultdict(Counter)
    contacts_by_id = {}
    for problem,r in report.items():
        r.update(shared_labels=shared[problem],cross_contract=across[problem])
        for field in ('direct','inbound','outbound'):
            for reason,owners in r[field].items():
                counts[field][reason] += 1
                contact = sem.key(sorted(owners))
                contacts_by_id[contact] = sorted(owners)
                r[field][reason] = contact
        rows.append(r)
    return rows,dict(root=V.current,base=BASE,identities=pin,tokenizer=sem.VOCAB,template=sem.TEMPLATE,
                     historical=len(historical),prior_controls=len(seen)-len(historical),problems=len(rows),
                     owners_per_label=Counter(len(group) for group in new.owners.values()),
                     cross_contract_labels=cross_labels,internal_matches=len(internal),
                     unique_labels=len(new.labels),by_problem=counts,direct_trials=len(holds&historical.keys()),
                     contacts=contacts_by_id,exported=stream_product.stats(exported),
                     prior_candidates=before['after'],partition=after)


def published():
    folder = V.directory.parent/'session'
    summary = consume.single(consume.authenticated(folder/'preflight.jsonl',RELEASE))
    require(summary['base']==BASE and summary['root']==V.current and
            summary['identities']==c.metadata(V)['identities'] and
            summary['template']==sem.TEMPLATE and summary['tokenizer']==sem.VOCAB,
            'Different identity or tokenizer version')
    rows = list(consume.authenticated(folder/'exposures.jsonl',summary['exposures']))
    require(len(rows)==len({r['problem'] for r in rows})==summary['problems'] and
            all(r['role']=='diagnostic' for r in rows),'Incomplete exposure review')
    return summary,rows


def authorize(rows,template):
    """Compare all authorized variants, including metadata, before publishing any bytes."""
    summary,reviewed = published()
    expected = {r['problem']:r['approved'] for r in reviewed if r['template']==template}
    require(expected and approved(rows)==expected,'Diagnostic export is missing, changed or unreviewed')
    return summary['exposures']


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    for name in ('root','identities','codec','edges','prefix','out'):
        cli.add_argument(name,type=Path)
    args = cli.parse_args()
    rows,stats = review(args.root,args.identities,args.codec,args.edges,args.prefix)
    args.out.mkdir(parents=True)
    pin = freeze(args.out/'exposures.jsonl',rows)
    print(freeze(args.out/'preflight.jsonl',[dict(stats,exposures=pin)]))
