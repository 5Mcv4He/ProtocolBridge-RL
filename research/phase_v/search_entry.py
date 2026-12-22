"""Diagnostic use only. The tiny closed answer set can be swept with public tests."""
from research.phase_iv6.coverage import digest,read,require
from . import boundary_search as gate
from .stereo_entry import DATA,TextBank


class SearchBank(TextBank):
    def receipts(self):
        return [DATA/'search-open.jsonl',DATA/'search-vcs.jsonl']

    def entries(self):
        parents = sorted(info['control'] for info,_,_ in gate.examples() if info['fault'])
        for item,slot,problem in super().catalog():
            yield dict(item,parents=parents,partition='diagnostic'),slot,problem

    def catalog(self):
        path = DATA/'search-panel.jsonl'
        require(digest(path)==PIN,'Search inventory drift')
        actual = list(self.entries())
        require(list(read(path))==[dict(i,slot=s) for i,s,_ in actual],'Search task drift')
        yield from actual


PIN = '59267ef836010a3acde1859ec7d63f081b937e46968fac81f7b3dbe16f6719cc'
BANK = SearchBank(gate,'search','ca1660cf3f90b838d0e4e6f98a36975764a7d716f13d4e94bc5e5a5e4e424972','4f9c7a535135051a674884f337eed73dfb54f0d488cd5b38296d8e9bbcb74de2','stimulus.json','directed_fault_test')
