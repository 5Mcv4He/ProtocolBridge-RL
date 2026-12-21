"""Local-only IV.6 and T0 read-through, identity graph and bounded semantic audit."""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path
import unicodedata

from transformers import AutoTokenizer
from research.phase_t0.audit import load, digest, dump, file_digest, PIN
from research.phase_t0.data import validate_input_split
from research.phase_t0.lengths import encode, stats
from research.phase_t0.error_surface import PINS, PORTS, check
from task_families.stereo_ingress.contract import INPUTS, OUTPUTS
from task_families.lin_service import contract, logic
from task_families.sampled_service import contract as sampled


def fingerprint(value):
    return digest(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')))


def norm(text):
    return ' '.join(unicodedata.normalize('NFC', text).split())


def read(path):
    return json.loads(path.read_text())


def verify(root):
    public = read(Path('experiments/phase-t0/summary.json'))
    d = root / 'data/pilot-v4'
    validate_input_split(d)
    assert read(d/'manifest.json')['files'] == public['dataset']['sha256']
    for x in public['training'] + public['matrix']:
        path = root/'runs'/x['name']/'model'
        steps = list(load(path/'steps.jsonl'))
        result = read(path/'result.json')
        assert len(steps) == x['steps'] == result['steps']
        if 'optimizer_step_after' in result:
            assert result['optimizer_step_after'] == len(steps)
        assert file_digest(path/'adapters.safetensors') == x['adapter_sha256']
        assert file_digest(path/'initial.safetensors') == x['initial_sha256']
    for x in public['evaluations']:
        path = root/'runs'/x['name']/'evaluation/results.jsonl'
        assert file_digest(path) == x['output_ledger_sha256']
        assert len(list(load(path))) == 32
    path = root/'runs/formal15-online/model'
    for i, group in enumerate(load(path/'groups.jsonl')):
        assert file_digest(path/f'policy-{i:02}.safetensors') == group['policy_sha256']
        for k, item in enumerate(group['candidates']):
            receipt = read(path/f'rollout-{i:02}-{k:02}.json')
            assert all(item[x] == receipt[x] for x in ('reward','policy_sha256','generated_tokens',
                                                      'behavior_token_logprobs','prompt_tokens'))
    names = ['05','15','3']
    for key, x in zip(names, (x for x in public['models'] if x['precision']=='q4'), strict=True):
        folder = root/'models'/f'qwen-coder-{key}-q4'
        assert file_digest(folder/'model.safetensors') == x['files']['model.safetensors']['sha256']
        assert file_digest(folder/'tokenizer.json') == x['tokenizer_sha256']
    return public['models']


LIN = {c.name:c for c in [*contract.family(), *sampled.family()]}


def vector(bits):
    return int.from_bytes(bytes(bits), 'little')


@lru_cache(None)
def truth(task):
    if task in PORTS:
        c = PORTS[task]
        ins, outs, pins = INPUTS, OUTPUTS, PINS
        want = [check.isolated(c, b) for b in pins]
    else:
        c = LIN[task]
        ins, outs, pins = c.inputs, c.outputs, list(c.rows())
        want = [c.expected(b) for b in pins]
    columns = {name:vector(col) for name,col in zip(ins, zip(*pins), strict=True)}
    columns["1'b1"] = vector([1]*len(pins))
    columns["1'b0"] = 0
    expected = [vector(col) for col in zip(*want)]
    ident = fingerprint([ins,outs,len(pins),[hex(v) for v in expected]])
    return columns, outs, expected, ident


def evaluate(tree, columns):
    if isinstance(tree, str):
        return columns[tree]
    x = evaluate(tree[1], columns)
    if tree[0] == '~':
        return x ^ columns["1'b1"]
    y = evaluate(tree[2], columns)
    return {'&': x & y, '|': x | y, '^': x ^ y}[tree[0]]


def behavior(x):
    task = x['task']
    if x['file'] != 'policy.sv' or (task not in PORTS and task not in LIN):
        return 'outside_supported_domain', None
    if task in PORTS and x['spec'] != PORTS[task].spec():
        return 'different_contract', None
    if task in LIN and (not x['spec'].startswith(LIN[task].spec()) or 'one-bit wire named arrived' in x['spec']):
        return 'different_contract', None
    columns, outs, expected, ident = truth(task)
    raw = x['answer'].encode()
    try:
        trees = check.parse(raw) if task in PORTS else logic.parse(raw, LIN[task].inputs, outs)
    except logic.Invalid:
        return 'invalid', None
    if [evaluate(t, columns) for t in trees] != expected:
        return 'disagreement', None
    return 'finite_control_only', ident


def audit(root, out):
    out.mkdir(exist_ok=False, parents=True)
    dump(out/'models.json', verify(root))
    d = root/'data/audit-v1'
    assert file_digest(d/'ledger.jsonl') == PIN
    assert file_digest(d/'eligibility.jsonl') == next(load(d/'manifest.jsonl'))['uses']
    assert file_digest(d/'visible.jsonl') == read(d/'audit.json')['visible_sha256']
    ledger = {x['trial']:x for x in load(d/'ledger.jsonl')}
    eligibility = {x['trial']:x for x in load(d/'eligibility.jsonl')}
    assert len(ledger) == 13220 and ledger.keys() == eligibility.keys()
    tokenizer = AutoTokenizer.from_pretrained(root/'models/qwen-coder-15-q4', local_files_only=True)
    counters = defaultdict(Counter)
    groups = defaultdict(list)
    ids = {}
    for x in load(d/'visible.jsonl'):
        name = x['trial']
        assert name not in ids
        record = ledger[name]
        assert digest(x['spec']) == record['spec'] and digest(x['initial']) == record['initial']
        answer = x['answer']
        prompt, boundary = encode(tokenizer, x if answer else dict(x,answer=''))
        known = bool(answer) and digest(answer) == record.get('source')
        positive = eligibility[name]['outside_reserve']
        assert positive == x['candidate']
        if positive:
            assert known and record['reward'] == 1
        status, semantic = behavior(x) if positive else ('not_admitted', None)
        info = dict(contract=record['spec'], start=record['initial'], exact=fingerprint([x['spec'],x['initial']]),
                    normalized=fingerprint([norm(x['spec']),norm(x['initial'])]),
                    target=record.get('source') if known else None, clean=digest(norm(answer)) if known else None,
                    prompt=fingerprint(prompt[:boundary]), label=fingerprint(prompt[boundary:]) if known else None,
                    interaction=fingerprint([x['spec'],x['initial'],x['public_trace'],answer]),
                    behavior=semantic, evidence=status, input_tokens=boundary,
                    answer_tokens=len(prompt)-boundary if known else None,
                    classification=('candidate' if positive else 'history_only'))
        ids[name] = info
        if positive:
            counters['behavior_scope'][status] += 1
            for k in ('exact','normalized','start','target','clean','prompt','label','contract','behavior'):
                if info[k]:
                    counters[k][info[k]] += 1
            groups[x['family']].append(dict(info, joint=x['group'],task=x['task'],model=record.get('model')))
        if len(ids)%2000==0:
            print('visible',len(ids),flush=True)
    with (out/'identities.jsonl').open('x') as f:
        for name,row in ledger.items():
            info = ids.get(name,dict(classification='no_visible_session'))
            item = dict(trial=name, reviewed=row['reviewed'], model=row.get('model'), task=row.get('task'),
                        template=row.get('family'), parent=row.get('engineering_object') or row.get('reference_trial')
                        or row.get('parent_trial'), origin=row.get('origin'), joint=row['joint'],
                        eligibility=eligibility[name]['exclusions'], **info)
            counters['classification'][info['classification']] += 1
            f.write(json.dumps(item,ensure_ascii=False)+'\n')
    candidates = sum(groups.values(), [])
    def diversity(key, value):
        sets = defaultdict(set)
        for x in candidates:
            if x[key]:
                sets[x[key]].add(x[value])
        return Counter(map(len,sets.values()))
    def describe(a):
        inputs = [x['input_tokens'] for x in a]
        targets = [x['answer_tokens'] for x in a]
        return dict(n=len(a), inputs=stats(inputs), targets=stats(targets), total=sum(inputs)+sum(targets),
                    fraction=sum(targets)/(sum(inputs)+sum(targets)), tasks=len({x['task']for x in a}),
                    labels=len({x['label']for x in a}), prompts=len({x['prompt']for x in a}))
    report = dict(records=len(ledger), reviewed=sum(bool(x['reviewed']) for x in ledger.values()),
                  classifications=counters['classification'], candidates=describe(candidates),
                  distinct={k:len(v) for k,v in counters.items()}, behaviors=counters['behavior_scope'],
                  joint=Counter(x['joint'] for x in candidates), providers=Counter(x['model'] for x in candidates),
                  labels_per_behavior=diversity('behavior','label'), labels_per_input=diversity('prompt','label'),
                  specs_per_start=diversity('start','contract'), inputs_per_label=diversity('label','prompt'),
                  families={k:describe(v) for k,v in groups.items()})
    dump(out/'summary.json',report)
    print(json.dumps({k:v for k,v in report.items() if k not in ('families','candidates')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('out',type=Path)
    args = parser.parse_args()
    audit(args.root,args.out)
