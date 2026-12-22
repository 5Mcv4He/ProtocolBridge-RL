"""Read one paired session, rebuild the ledger or rerun all contrast checks."""
from argparse import ArgumentParser
from pathlib import Path
import json

from research.phase_iv6.coverage import digest, freeze, require
from . import clock_cross, clock_delivery, clock_industry, clock_progress, clock_rollover, clock_wave as wave

DATA = wave.DATA
VERSION = 'shared-clock-study-1'
PIN = 'b2fb9c2fbc6a906065a5c9664f42aa19ee3e286be959e028a52459b299d5e2bd'


def manifest():
    info = wave.consume.single(wave.consume.authenticated(DATA/'release.jsonl', PIN))
    require(info['version']==VERSION and info['plan']==wave.PLAN==digest(DATA/'enrollment.jsonl'),
            'Wrong panel')
    return info


def refs():
    return list(wave.consume.authenticated(DATA/'batches.jsonl', manifest()['batches']))


def table(name):
    require(name in ('summary','paired','collisions','industry','controls','vcs','progress','overlap'), 'Unknown table')
    return wave.consume.authenticated(DATA/(name+'.jsonl'),manifest()[name])


def trace(trial):
    manifest()
    row = wave.consume.single(r for r in wave.read(DATA/'enrollment.jsonl') if r['trial']==trial)
    entry = wave.consume.single(r for r in refs() if r['batch']==row['batch'])
    folder = DATA/'sessions'/row['batch']
    seal = folder/'seal.json'
    require(digest(seal)==entry['seal'], 'Unexpected batch')
    docs = wave.consume.authenticated(folder/'records.jsonl',json.loads(seal.read_bytes())['evidence'])
    doc = wave.consume.single(d for d in docs if d['slot']['trial']==trial)
    require(doc['slot']['trial']==row['trial'], 'Changed assignment')
    return doc


def rebuild(root,out,prefix,codec=None,prior=None,simulate=False):
    files = manifest()
    sessions = DATA/'sessions'
    batches = refs()
    checks = DATA/'checks'
    if simulate:
        checks = out/'checks'
        clock_cross.audit(sessions,batches,prefix,checks)
    require({r['batch']:digest(checks/(r['batch']+'.jsonl')) for r in batches}==files['cross'],
            'Different cross-check')
    edits = DATA/'edits'
    if simulate:
        bank = wave.clocked_entry.qualified(channels=True)
        edits = out/'edits'
        edits.mkdir()
        for ref in batches:
            clock_progress.run(sessions,checks,ref['batch'],bank,prefix,edits)
    require({r['batch']:digest(edits/(r['batch']+'.jsonl')) for r in batches}==files['edits'],
            'Changed revision evidence')
    progress = clock_progress.summarize([r for b in batches
                     for r in wave.read(edits/(b['batch']+'.jsonl'))])
    require(progress==wave.consume.single(table('progress')), 'Different intermediate outcomes')
    results = out/'results'
    clock_delivery.report(root,sessions,batches,checks,prefix,results,codec,prior)
    for name in ['summary','paired']+(['collisions'] if codec is not None else []):
        require(digest(results/(name+'.jsonl'))==files[name], 'Different '+name)
    if simulate:
        require(freeze(out/'controls.jsonl', clock_rollover.exercise(sessions,prefix))==files['controls'],
                'Changed rollover results')
        proof = clock_industry.verify_set(list(wave.read(results/'ledger.jsonl')),sessions,prefix,table('vcs'))
        require(freeze(out/'industry.jsonl',[proof])==files['industry'], 'Changed industrial evidence')


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='action', required=True)
    sub.add_parser('summary')
    sub.add_parser('trace').add_argument('trial')
    build = sub.add_parser('build')
    for key in ('root','out','prefix'):
        build.add_argument(key,type=Path)
    build.add_argument('--prior',type=Path)
    build.add_argument('--codec',type=Path)
    build.add_argument('--simulate',action='store_true')
    a = cli.parse_args()
    if a.action=='build':
        rebuild(a.root,a.out,a.prefix,a.codec,a.prior,a.simulate)
    elif a.action=='trace':
        print(json.dumps(trace(a.trial),ensure_ascii=False))
    else:
        print(json.dumps(wave.consume.single(table('summary')),indent=2))
