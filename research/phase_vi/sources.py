"""Inventory non-session inputs at the historical Git revision and triage tracked RTL."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
import sqlite3
import subprocess

from .assets import pin,require,schema
from .pipeline import database,write
from .screen import scan

CUT='495861025335178'


def catalog(index,out):
    out.mkdir(parents=True,exist_ok=True)
    paths=subprocess.check_output(['git','ls-tree','-r','--name-only','-z',CUT]).decode().split('\0')
    inputs=[p for p in paths if Path(p).suffix in ('.sv','.v','.vh','.svh','.tcl','.sdc','.lib','.vcd','.saif')]
    archive=out/'sources.db'
    report={}
    with database(index) as old,sqlite3.connect(archive) as db:
        if not db.execute('select name from sqlite_master where name="session"').fetchone():
            schema(db)
        seen={r[0] for r in old.execute('select sha from blob')}
        matrix=old.execute("""select filename,count(distinct id),count(distinct sha),
            count(distinct case when kind='submission' then sha end)
            from session left join revision using(id) group by filename order by filename""").fetchall()
        report['deliverables']=matrix
        material={}
        for name in inputs:
            src=Path(name)
            require(not src.is_symlink(),'Unexpected link')
            text=src.read_bytes().decode()
            material[name]=pin(text)
            if src.suffix not in ('.sv','.v'):
                continue
            k=pin(text)
            db.execute('insert or ignore into blob values (?,?)',(k,text))
            db.execute('insert or ignore into session(id,stage,filename,doc) values(?,?,?,?)',
                       (name,'repository',src.name,k))
            db.execute('insert or ignore into revision values (?,?,?,?)',(name,'initial',0,k))
        require(not subprocess.run(['git','diff','--quiet',CUT,'--',*inputs]).returncode,
                'Historical inputs changed')
        write(out/'materials.json',material)
        counts=Counter(Path(p).suffix for p in inputs)
        report['files']=counts
        rtl=set(x[0] for x in db.execute('select sha from blob'))
        report.update(rtl=len(rtl),shared=len(rtl & seen),additional=len(rtl-seen))
    scan(archive.resolve(),out/'lint.db',1)
    with database(out/'lint.db') as checks:
        report['screen']=dict(checks.execute('select scope,count(*) from evidence group by scope'))
    write(out/'inventory.json',report)
    return report


if __name__=='__main__':
    cli=ArgumentParser(description=__doc__)
    cli.add_argument('index',type=Path)
    cli.add_argument('out',type=Path)
    args=cli.parse_args()
    print(catalog(args.index,args.out))
