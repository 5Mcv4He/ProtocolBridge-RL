"""Rebuild successive studies without changing the dated release or its panel."""
from argparse import ArgumentParser
from dataclasses import dataclass
import json
from pathlib import Path

from research.phase_iv6.coverage import digest,require,read
from . import consume,field_evidence,outcomes,product,reference,release,revision


@dataclass(frozen=True)
class Snapshot:
    name: str
    manifest: str
    current: str
    report: str

    @property
    def directory(self):
        return release.DATA/self.name

    @property
    def development(self):
        return release.DEVELOPMENT.parent/self.manifest

    def validate(self):
        record = consume.single(consume.authenticated(self.directory/'current.jsonl',self.current))
        stats = consume.single(consume.authenticated(self.directory/'summary.jsonl',self.report))
        require(stats['root']==self.current and digest(self.development)==record['scope']['development']
                and record['scope']['formal']==reference.INDEX and record['scope']['extra']==field_evidence.PANEL,
                'Unmatched snapshot')
        for name in ('obligations','confirmations'):
            require(digest(self.directory/(name+'.jsonl'))==stats[name],'Changed report table')
        return record,stats

    def rebuild(self,prior,edits,prefix,root):
        summary,stats = self.validate()
        require(not root.exists(),'Use a fresh destination')
        pin = product.build(prior,edits,self.development.parent,self.development,
                            summary['scope']['development'],root/'raw',release.FORMAL,reference.INDEX,
                            release.EXTRA,field_evidence.PANEL)
        require(pin==summary['previous'],'Changed original ledger')
        if self in (BOUNDARIES,CHANNELS):
            from . import boundary_release
            require(revision.build(root/'raw',pin,prefix,root/'clocked',True)==CLOCKED.current,
                    'Predecessor changed')
            middle = root/('boundaries' if self==CHANNELS else 'revised')
            require(boundary_release.build(root/'clocked',middle,prefix)==BOUNDARIES.current,
                    'Changed boundary review')
            if self==CHANNELS:
                from . import channel_release
                require(channel_release.build(middle,root/'revised',prefix)==self.current,
                        'Changed channel review')
        else:
            require(revision.build(root/'raw',pin,prefix,root/'revised',True)==self.current,'Changed revision')
        require(outcomes.build(root/'revised',self.current,root/'results')==self.report,'Report drift')
        return stats['overall']


CLOSED = Snapshot('closed','atlas3297.jsonl',
                  '509c6b5968139538ddb10af9f4b1f088e666f43f91596e822bbd567cacdd723c',
                  '76cc3c13c74c2fa08aabefbe23747f265c3f058737c4396d814b443864b2f091')
PAIRED = Snapshot('paired','atlas3525.jsonl',
                  'e2d30f70a9de54deb8ae04628a1ed5ae42151ef97c515cd68bb2618a4a021adb',
                  '9ae87e0e3350bf91fe0c7642d85fbd0add11ea4a397b7e0621d29b644e1a49dd')
MONITOR = Snapshot('monitor','atlas3543.jsonl',
                   'a296f32f659fdd9347c8e42a8a962139c213ea81b25b911b3392439c41ef4344',
                   'fc1f49fd4a5e76af19e58b1297e4ddb3428e57cf36edd0315cb53c0eed044bab')
CONTRAST = Snapshot('contrast','atlas3597.jsonl',
                    'eebc225d02168cbe082445804a1901a4c450b583dba419f7a537d5a22f57b192',
                    '63585d5a832047ae5a6be970779e8fa237fcad046ff35bbdb633316519ee4866')
CLOCKED = Snapshot('clocked','atlas3603.jsonl',
    'b32fc94ded722697f13e54558d9c4f594eaf8562be9bf8a608976b2c8d0d33de',
    'bcb2e0301a4b19ce66cfd2de5d359eba21bc8c88dcfa348609c8f7180d2aaf96')
BOUNDARIES = Snapshot('pin-faults','atlas3603.jsonl',
    '8c5f914d306742261d49426ac191ead3e5ccc1aa722c5ead422a174c38e288d7',
    '7badc1e00daa823da41d2bd709b974cf1b8589abd8abbf6b4257af64f507219a')
CHANNELS = Snapshot('channel-change','atlas3603.jsonl',
    '3fe822f7d389476817afd27eb2931204a19249bd315194d362965e73952bc97d',
    '2d8dd8017f7f6fe6462e3cebf06a8773fce13150b2b720cf3e7d20e583c1dcdb')
VERSIONS = {s.name:s for s in (CLOSED,PAIRED,MONITOR,CONTRAST,CLOCKED,BOUNDARIES,CHANNELS)}


def backfill():
    """Authenticate the entire missing suffix and prove the preceding enrollment is identical."""
    data = release.DATA
    older = list(consume.authenticated(release.DEVELOPMENT,release.DEV_PIN))
    report,stats = CLOSED.validate()
    newer = list(read(CLOSED.development))
    require(older[:-1]==newer[:-1] and older[-1]['bank']==newer[-1]['bank']=='recovery'
            and older[-1]['partial'] and newer[-1]['replications']==3,'Changed study enrollment')
    def refs(x):
        return list(consume.authenticated(CLOSED.development.parent/x['index'],x['sha256']))
    prefix = refs(older[-1])
    full = refs(newer[-1])
    require(full[:len(prefix)]==prefix and len(full)==16 and len(prefix)==14,'Modified earlier windows')
    from . import interruptions,research,workbench
    expected = list(consume.authenticated(data/'not-launched.jsonl',
        'b6ab90e11a25b2853cb0f13387c0d3cd5a10c820f8597d61fb7e7c54855c1630'))
    actual,results,seen = [],[],set()
    for j,((key,pairs),ref) in enumerate(zip(research.blocks(workbench.BANKS['recovery'],3),full,strict=True)):
        require(key==ref['batch'],'Window order mismatch')
        rows,_ = interruptions.verify_batch(CLOSED.development.parent,ref,pairs,seen)
        if j>=len(prefix):
            results.extend(rows)
            for item,slot in pairs:
                actual.append(dict(arm=slot['arm'],batch=key,config=item['config'],parent=slot['parent_trial'],
                                   reason='resource_guard',status='not_launched',task=slot['task'],trial=slot['trial']))
    require(actual==expected and all(r['reviewed'] for r in results),'Pending jobs not fully covered')
    before = release.audit(data/'results')['overall']
    after = stats['overall']
    for k in ('tokens','requests','submitted','reviewed'):
        require(after[k]-before[k]==sum(r[k] for r in results),'Increment disagrees with '+k)
    return dict(complete=len(results),trials=[r['trial'] for r in results],overall=after)


if __name__=='__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('version',choices=VERSIONS)
    cmd = parser.add_subparsers(dest='action',required=True)
    show = cmd.add_parser('summary')
    show.add_argument('--axis')
    get = cmd.add_parser('trace')
    get.add_argument('root',type=Path)
    get.add_argument('trial')
    build = cmd.add_parser('build')
    for name in ('prior','edits','root'):
        build.add_argument(name,type=Path)
    build.add_argument('--prefix',type=Path,required=True)
    args = parser.parse_args()
    s = VERSIONS[args.version]
    summary,stats = s.validate()
    if args.action=='build':
        backfill()
        result = s.rebuild(args.prior,args.edits,args.prefix,args.root)
    elif args.action=='trace':
        result = consume.trace(args.root/'revised',s.current,args.trial,s.development,release.FORMAL,release.EXTRA)
    else:
        result = stats['axes'][args.axis] if args.axis else dict(overall=stats['overall'],
            original=summary['added'],changes=stats['moves'],resources=summary['resources'])
    print(json.dumps(result,ensure_ascii=False,indent=2))
