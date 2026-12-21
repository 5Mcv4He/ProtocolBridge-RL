"""One new interaction for each verified dispatch outage, irrespective of scores."""
from research.phase_iv6.coverage import require
from . import research

STOPPED = {
    'frames':('frames-round1-032','423649c9fea17f1aac1789f7f444ee6a7cb5564c185c4ac35fbc7f89218f4c06'),
    'radio':('radio-round1-005','5a91b3d4f2df8d88b20b122134d6dcfe55974c20b29a222d1eddac3d34d426f3')
}


def fourth(bank):
    require(bank.stem in STOPPED,'Unregistered extra launch')
    trial,config = STOPPED[bank.stem]
    (item,slot), = [(i,s) for _,batch in research.blocks(bank,1)
                    for i,s in batch if s['trial']==trial]
    require(item['config']==config,'Changed outage condition')
    return bank.stem+'-round4-only',[(item,dict(slot,trial=bank.stem+'-round4-000'))]


def verify(bank,rows):
    trial,config = STOPPED[bank.stem]
    all_four = [r for r in rows if r['config']==config]
    require(len(all_four)==4 and all_four[-1]['trial']==bank.stem+'-round4-000'
            and [r['trial'] for r in all_four[:3] if r['interrupted']]==[trial]
            and all_four[0]['stop']=='public_infrastructure','No matching dispatch outage')
