"""Bindings for two independently scheduled UART paths on archived versions."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import os

from task_families.uart_frame import design,verify
from verifier.uart_tx import campaign_v5
from .assets import pin,require
from .pipeline import database
from .review import rows


def versions(db):
    for frame in design.targets():
        if frame.role!='tx':
            continue
        group={}
        for kind in ('indexed','accept','live'):
            rtl=design.source(frame,kind)
            group[pin(rtl)]=[rtl,kind,[]]
        query="""select sha,content,id,kind,step from session join revision using(id)
            join blob using(sha) where filename='uart_tx.sv' and task=? order by id,kind,step"""
        for h,rtl,key,role,step in db.execute(query,(frame.parent,)):
            require(pin(rtl)==h,'Changed version')
            group.setdefault(h,[rtl,None,[]])[2].append([key,role,step])
        for src,control,parents in group.values():
            yield frame,src,control,parents


def audit(db):
    results=Counter()
    report={(r['task'],r['sha']):r for r in rows('uart')}
    with TemporaryDirectory() as d:
        path=Path(d)/'uart_tx.sv'
        for frame,src,control,parents in versions(db):
            record=report.pop((frame.parent,pin(src)))
            require(record['parents']==parents and record['control']==control,'Broken ancestry')
            path.write_bytes(src.encode())
            opened=verify.Tx(frame,Path(os.environ['IV'])).evaluate(path,'terminal')
            require(record['opened']=={k:opened[k] for k in ('category','reward')},'Changed open outcome')
            ind=record['vip']
            if ind['reward']==1:
                require([ind[k] for k in ('accepted','adjacent','busy','stop_boundary')]==
                        [256,255,256*(28 if frame.parity else 25),256],'Missing VIP activity')
            if control:
                require(ind['reward']==opened['reward']==int(control in design.LEGAL),'Bad control')
            if 'verifier' in ind:
                tb=Path(campaign_v5.__file__).with_name('tb_v5.sv')
                require(ind['verifier']==pin(tb.read_text()),'Changed terminal bench')
            results[control or 'historical',opened['reward'],ind['reward']]+=1
    require(not report,'Unbound reports')
    return results


if __name__=='__main__':
    cli=ArgumentParser(description=__doc__)
    cli.add_argument('index',type=Path)
    with database(cli.parse_args().index) as db:
        print(audit(db))
