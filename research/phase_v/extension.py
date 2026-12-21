"""One extra interaction per affected configuration, independent of success."""
from research.phase_iv6.coverage import require
from . import research

STOPPED = {
    'frames':{'frames-round1-032':'423649c9fea17f1aac1789f7f444ee6a7cb5564c185c4ac35fbc7f89218f4c06'},
    'radio':{'radio-round1-005':'5a91b3d4f2df8d88b20b122134d6dcfe55974c20b29a222d1eddac3d34d426f3',
             'radio-round3-001':'bbd257b22d7b218281ad8746f6169062f0dafa134347fc816813e6388b3ce362'}
}


def fourth(bank):
    require(bank.stem in STOPPED,'Unregistered extra launch')
    pairs = {s['trial']:(i,s) for _,batch in research.blocks(bank,3) for i,s in batch}
    jobs = []
    for n,(trial,config) in enumerate(sorted(STOPPED[bank.stem].items())):
        item,slot = pairs[trial]
        require(item['config']==config,'Changed outage condition')
        jobs.append((item,dict(slot,trial=f'{bank.stem}-round4-{n:03}')))
    return bank.stem+'-round4-only',jobs


def verify(bank,rows):
    for n,(trial,config) in enumerate(sorted(STOPPED[bank.stem].items())):
        all_four = [r for r in rows if r['config']==config]
        require(len(all_four)==4 and all_four[-1]['trial']==f'{bank.stem}-round4-{n:03}'
                and [r['trial'] for r in all_four[:3] if r['interrupted']]==[trial]
                and all(r['stop']=='public_infrastructure' for r in all_four if r['trial']==trial),
                'No matching dispatch outage')
