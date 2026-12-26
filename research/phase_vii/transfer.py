"""Follow-up roles after matching accuracy did not transfer to choosing a diagnostic."""
from pathlib import Path
import sys
from .binding import bind
from .evidence import cases
from research.phase_vi.pipeline import read, write


def transfer(panel, new):
    data = bind(panel)
    train = data['train']
    # Exactly 160 steps of 4. Alternate complete balanced minibatches by task.
    train['both'] = [row for i in range(160) for row in
                     train['binding' if i%2 else 'select'][i*4:i*4+4]]
    test = data['test']
    for mode in ('direct','reverse','select','chain'):
        test['scan-'+mode] = [q for row in new for q in cases(row,mode)]
    return data


if __name__=='__main__':
    source, new, out = map(Path,sys.argv[1:])
    write(out,transfer(read(source),read(new)))
