"""Reconcile industrial calls, actual delivered bytes and frozen diagnostic evidence."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from research.phase_iv6.coverage import freeze,require,digest,read
from . import (boundary_search, channel_release, channel_repairs, channel_transfer, consume,
               latch_probe, response_report, search_entry, stereo_entry, stereo_selection)
from .channel_change import fingerprint
from .stereo_entry import DATA


def rows(tag):
    return list(read(DATA/(tag+'.jsonl')))


def synthesis():
    records = rows('synthesis')
    for (key,text),r in zip(latch_probe.cases(),records,strict=True):
        dc,structure = r['dc'],r['structure']
        require(key==r['control'] and r['files']=={'candidate.sv':fingerprint(text),
                'dc.tcl':fingerprint(latch_probe.script())} and dc['rc']==0 and
                dc['seconds']>0 and len(dc['digest'])==64,'Invalid synthesis evidence')
        if 'DONE' not in structure:
            require(r['errors']==['ELAB-366'] and 'COMPILE' not in structure,'Unexpected stop')
        else:
            require(not r['errors'] and structure['UNMAPPED']=='0' and all(structure[k]=='1'
                    for k in ('ANALYZE','LINK','COMPILE','DONE')),'Incomplete mapping')
    return records


def industry(root):
    old = response_report.industry(root)
    covered = response_report.selection_industry.prior_trials()
    for tag in ('pin-faults','selection'):
        batch, = response_report.load('../'+tag+'/industry')
        covered.update(batch['added'])
    covered.update(old['added'])
    require(len(covered)==old['trial_bound'],'Wrong base count')
    submitted = {r['trial']:r['source'] for r in consume.rows(root,old['root'],phase='V') if r['submitted']}
    sampled = set()
    total = old['total']
    additions = {}
    for tag in ('changes-vcs','vcs','search-vcs'):
        group = rows(tag)
        additions[tag] = {}
        for r in group:
            t = r['control']
            if t in submitted:
                require(submitted[t]==r.get('delivery',r.get('artifact')),'Wrong sampled file')
                sampled.add(t)
        for tool,key in [('VCS','compile'),('simv','run')]:
            require(all(r[key+'_exit']==0 and r[key+'_seconds']>0 and len(r[key+'_sha256'])==64
                        for r in group),'Missing industrial job')
            sec = sum(r[key+'_seconds'] for r in group)
            additions[tag][tool] = dict(jobs=len(group),seconds=round(sec,4))
            total[tool]['jobs'] += len(group)
            total[tool]['seconds'] = round(total[tool]['seconds']+sec,4)
    dc = synthesis()
    secs = sum(r['dc']['seconds'] for r in dc)
    additions['synthesis'] = dict(jobs=len(dc),seconds=round(secs,4),
                                   mapped=sum('DONE' in r['structure'] for r in dc))
    total['DC']['jobs'] += len(dc)
    total['DC']['seconds'] = round(total['DC']['seconds']+secs,4)
    actual = covered|sampled
    return dict(previous=old['trial_bound'],submissions=len(submitted),
                added=sorted(sampled-covered),repeat=sorted(sampled&covered),
                trial_bound=len(actual),linked_files=len({submitted[t] for t in actual}),
                structure_only=list(latch_probe.TRIALS),increment=additions,total=total)


def measurements(root,prefix=None):
    for bank in (stereo_entry.BANK,search_entry.BANK):
        bank.audit(prefix,replay=prefix is not None)
    choices = rows('search-choices')
    require(list(boundary_search.controls())==rows('search-controls'),'Program classification changed')
    signals = stereo_selection.results(rows('choices'))
    if prefix:
        channel_release.validate(root,prefix)
        for tag,run in [('repairs',channel_repairs.controls),('transfer',channel_transfer.measure),
                        ('choices',stereo_selection.measure),('search-choices',boundary_search.measure)]:
            require(list(run(prefix))==rows(tag),'Recheck failed '+tag)
        require(list(channel_repairs.sweep(root,prefix))==rows('sweep'),'Sweep drift')
    checks = rows('transfer')
    require(len({r['trial'] for r in checks})==10 and all(not any(r['optimal_hits'].values())
            and r['before'] and not r['after'] and r['samples']==24308 for r in checks),
            'Unconfirmed calibration blind spot')
    pair, = rows('standard-replay')
    require(pair['assessment']==channel_release.gate.VERSION and
            pair['candidate']['configs']==pair['baseline']['configs'] and
            pair['response_audit']['unique_responses']==4905,'Inconsistent Standard replay')
    require({r['config'] for r in choices}=={i['config'] for i,_,_ in search_entry.BANK.catalog()}
            and len(choices)==6,'Unmatched fault search')
    return dict(industry=industry(root),replay=pair['candidate']['totals'],
                catalogue_control=dict(calibration=signals,search=list(map(sum,zip(
                    *(r['success_by_budget'] for r in choices),strict=True)))),
                archived=Counter(r['intervention'] for r in checks),
                programs=len({r['fault_profile'] for r in checks}),
                ticks=len({r['positions'] for r in checks}),
                tables={p.relative_to(DATA).as_posix():digest(p) for p in sorted(DATA.rglob('*.jsonl'))
                        if p!=DATA/'accounting.jsonl'})


if __name__=='__main__':
    cli = ArgumentParser(description=__doc__)
    cli.add_argument('boundaries',type=Path,help='Predecessor joint ledger directory')
    cli.add_argument('out',type=Path)
    cli.add_argument('--prefix',type=Path,help='Repeat open checks and scripted sessions')
    a = cli.parse_args()
    print(freeze(a.out,[measurements(a.boundaries,a.prefix)]))
