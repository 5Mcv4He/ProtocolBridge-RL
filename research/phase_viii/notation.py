"""A deliberately narrow compiler control, operating solely on solver-visible text."""
import re
from . import study, verify, stats


def translate(text):
    a,b,c,d,request = text.splitlines()
    names = [s.split()[1] for s in (a,b)]
    edits = {}
    for clause in (c,d):
        pat = re.fullmatch(r'(\w+): when (\w+) is high, use (.+)\. Otherwise use (.+)\.', clause)
        if not pat:
            pat = re.fullmatch(r'(\w+): (\w+)=1 -> (.+) \| \2=0 -> (.+)\.',clause)
        if not pat:
            return ''
        def rtl(words):
            return words.replace('not ','!').replace(' or ',' || ').replace(' and ',' && ')
        n,select,high,low=pat.groups()
        edits[n] = f'assign {n} = {select} ? ({rtl(high)}) : ({rtl(low)});'
    return '\n'.join(edits.get(n,'') for n in names)


def audit():
    result = {}
    for key in ('newa','newtable','newnatural','rarea','raretable','rarenatural'):
        queries = study.material(key)[1]['test']
        answers = [dict(id=q['id'],text=translate(q['prompt'])) for q in queries]
        metrics = stats.inventory(verify.grade(study.ALL[key].panel,'edit',answers)['rows'])
        result[key] = dict(metrics, abstain=sum(not row['text'] for row in answers))
    return result
