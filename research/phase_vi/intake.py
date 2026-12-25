"""Batch of external revisions. Only compare within the supplied problem and lineage."""
from argparse import ArgumentParser
from pathlib import Path

from .assets import pin, require
from .clocked import alphabet, observe, ports
from .pipeline import analyze, database, ingest, read, write
from .screen import scan
from .sequences import run


def intake(source,root):
    root.mkdir(exist_ok=True,parents=True)
    index=root/'index.db'
    lint=root/'screen.db'
    write(root/'input.json',dict(sha=pin(source.read_text()),version=1))
    ingest(index,source)
    scan(index.resolve(),lint,1)
    with database(index) as db:
        print(analyze(db,lint,root/'analysis'),flush=True)
        rows=[]
        counts={}
        observations=root/'clocked'
        for family,spec,key,i,h,src in db.execute("""select family,contract,id,step,sha,content
                from session join revision using(id) join blob using(sha)
                where stage='intake' order by line"""):
            require(h==pin(src),'Digest mismatch')
            sig=ports(src)
            if not sig or len(alphabet(sig))!=4:
                continue
            rows.append((family,spec,key,i,h))
            path=observations/'results'/(h+'.json')
            if not path.exists():
                write(path,dict(sha=h,**observe(src)))
            status=read(path)['status']
            counts[status]=counts.get(status,0)+1
        write(observations/'selection.json',dict(method=pin(Path(__file__).read_text()),rows=rows))
        print(counts,flush=True)
        run(db,observations,root/'tasks',incoming=True)


if __name__=='__main__':
    cli=ArgumentParser(description=__doc__)
    cli.add_argument('source',type=Path)
    cli.add_argument('output',type=Path)
    args=cli.parse_args()
    intake(args.source,args.output)
