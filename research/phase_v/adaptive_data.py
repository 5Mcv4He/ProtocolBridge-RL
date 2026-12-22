"""Publish reviewed engineering witnesses only, excluding them from all training splits."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

from research.phase_iv6.coverage import freeze, require
from . import exposure, semantics as sem, consume, stream_product
from .adaptive_entry import BANK, DATA, gate
from .policy_audit import messages

RELEASE = '45600720c6830bfeb2c65ccd12e21fe6dba8580363eb4a955787f44399497d28'
TEMPLATE = 'adaptive-test-v1'


def examples(codec, prefix):
    encode = sem.chatml(codec)
    rows = []
    with TemporaryDirectory() as tmp:
        file = BANK.filename
        path = Path(tmp)/file
        for item, slot, p in BANK.catalog():
            start = p.source(slot['origin'])
            parents = [sem.identity(p.base.spec(), 'stimulus.json', p.base.source(k), p.family,
                                    'production-test-v1', p.base.name, 'fault_isolation')['problem']
                       for k in gate.production.STARTS]
            meta = sem.identity(p.spec(), file, start, p.family, TEMPLATE, p.name, item['activity'], parents)
            text = gate.encode(gate.witness(p))
            chat = messages(p.spec(), file, start, text)
            path.write_bytes(chat[-1]['content'].encode())
            result = gate.Grade(p, prefix).evaluate(path, 'terminal')
            require(result['reward'] == 1, 'Unverified adaptive target')
            row = sem.identify(meta, chat, encode)
            rows.append(dict(row, artifact=result['source_sha256'], task=p.name, start=slot['origin'],
                             verifier=slot['verifier'], config=item['config'], joint='production-test-v1',
                             behavior=sem.key(p.base.name, p.optima()[1]), kind='engineering_control',
                             partition='diagnostic', messages=chat))
    sem.isolate(rows, strict=True)
    return rows


def review(rows, args):
    records, summary = exposure.review(args.root, args.ids, args.codec, args.edges, args.prefix,
                                       additional=rows)
    old, before = exposure.published()
    require(summary['problems'] == old['problems'] + len(rows) and
            summary['cross_contract_labels'] == old['cross_contract_labels'] and
            summary['partition'] == old['partition'] and records[:len(before)] == before,
            'Revisit changes to earlier diagnostic boundaries')
    extra = records[len(before):]
    require(all(not r['cross_contract'] and not r['outbound'] for r in extra), 'Label overlap')
    args.out.mkdir()
    pin = freeze(args.out/'exposures.jsonl', extra)
    print(freeze(args.out/'preflight.jsonl', [dict(summary, prior=exposure.RELEASE, exposures=pin,
                                                  increment=stream_product.stats(rows))]))


def authorize(rows):
    info = consume.single(consume.authenticated(DATA/'preflight.jsonl', RELEASE))
    require(info['prior'] == exposure.RELEASE and info['tokenizer'] == sem.VOCAB and
            info['template'] == sem.TEMPLATE and info['increment'] == stream_product.stats(rows),
            'Unexpected cohort')
    checks = list(consume.authenticated(DATA/'exposures.jsonl', info['exposures']))
    expected = {r['problem']: r['approved'] for r in checks if r['template'] == TEMPLATE}
    require(len(expected) == len(checks) == len(rows) and expected == exposure.approved(rows),
            'Invalid adaptive diagnostic samples')


if __name__ == '__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('--prefix', type=Path, required=True)
    cli.add_argument('codec', type=Path)
    modes = cli.add_subparsers(dest='action', required=True)
    rebuild = modes.add_parser('review')
    for name in ('root', 'ids', 'edges', 'out'):
        rebuild.add_argument(name, type=Path)
    modes.add_parser('export').add_argument('out', type=Path)
    args = cli.parse_args()
    rows = examples(args.codec, args.prefix)
    if args.action == 'review':
        review(rows, args)
    else:
        authorize(rows)
        print(freeze(args.out, rows))
