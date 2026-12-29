"""Generate the reader-facing tables directly from verified evidence."""
import argparse
from research.phase_vi.assets import require
from research.phase_vi.pipeline import read
from .receipts import OUT


def ratio(a,b):
    return f'{a}/{b}' if b else '—'


def table(d):
    c = d['combined']
    yield '# 配对实验计数表'
    yield ('[实验设计](protocol.md) · [原始汇总](summary.json) · [研究解释](README.md)\n\n'
           '每个分数保留分母。两种描述顺序、同一对象的策略版本和模型种子存在关联。'
           '“四次均对”要求同一种子在完全相同的双故障初稿上，两种规格各自的两种顺序全部严格正确。')
    yield '## 直接交付'
    yield ('“功能”检查两组时序测试的外部引脚。“严格”还要求指定范围和交付格式。'
           '“修好”和“保留”分别对原来损坏和正确的初稿计数。'
           '“先消后增”指原首个错误消失，同时其他原来正确的时钟输出出现错误。'
           '表内修好和保留均采用严格判据。')
    for domain, title in [('dev','开发集'),('reserve','留出电路'),('exotic','留出电路与新门函数')]:
        yield '### '+title
        template=['|实验与训练组|功能|严格|修好|保留|双故障修好|四次均对|先消后增 / 首错消失|',
                  '|---|---:|---:|---:|---:|---:|---:|---:|']
        for key,b in sorted(d['groups'].items()):
            if ('reserve' if key.startswith('new') else 'exotic' if key.startswith('rare') else 'dev')!=domain:
                continue
            t=b['total']
            row=[key,ratio(t['functional'],t['n']),ratio(t['strict'],t['n']),
                 ratio(t['fixed'],t['damaged']),ratio(t['preserved'],t['clean']),
                 ratio(t['fixed_both'],t['both_faults']),ratio(*b['two_specs_two_orders']),
                 ratio(t['moved'],t['first_removed'])]
            template.append('|'+'|'.join(row)+'|')
        yield '\n'.join(template)
    yield '## 逐题配对变化'
    yield ('仅在损坏初稿上按种子、问题和文件摘要配对。胜为右方单独修好，负为左方单独修好。'
           '差值先在各对象内部计算，再对对象等权平均，单位为百分点。留一范围反映每次去掉一个对象的影响。')
    lines=['|左方 → 右方|配对数|胜|负|差值|留一范围|','|---|---:|---:|---:|---:|---:|']
    for key,v in sorted(d['contrasts'].items()):
        lo,hi=v['omit_one']
        lines.append(f"|{key.replace(' to ',' → ')}|{v['n']}|{v['won']}|{v['lost']}|"
                     f"{100*v['macro']:+.1f}|{100*lo:+.1f} 至 {100*hi:+.1f}|")
    yield '\n'.join(lines)
    yield '## 历史模型提交'
    yield ('每个训练种子都使用全部 91 份错误稿和 37 份正确稿。原模型仅执行一次。'
           '原始严格交付含格式要求。功能、保护与拆分按生成模块的实际行为计数。'
           '保护策略先检验原稿，再试整对改动。拆分策略还可以单独应用每处改动。')
    lines=['|组别|直接修好|直接保留|功能修好|功能保留|保护修好|保护保留|拆分修好|拆分保留|','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for key,b in sorted(d['history']['sets'].items()):
        p=d['guarded'][key.split('-')[1]]
        row=[key]
        raw=b['total']
        for t in (raw,dict(raw,fixed=raw['functional_fixed'],preserved=raw['functional_preserved']),
                  p['guard'],p['splice']):
            row.extend([ratio(t['fixed'],t['damaged']),ratio(t['preserved'],t['clean'])])
        lines.append('|'+'|'.join(row)+'|')
    yield '\n'.join(lines)
    yield '## 公开工具选择'
    yield ('每对规则顺序共用一个候选池。最后一个数字为每次查询的时钟数。每种策略最多查询两次。'
           '误选指通过公开查询但未通过独立时序检查。无通过稿也可能包含无法测量的候选。预筛全部候选使用八段时序，查询额度只计算调用公开判据的次数。')
    lines=['|组别|无通过稿 / 总数|固定修好|自适应修好|固定误选|自适应误选|自适应弃答|',
           '|---|---:|---:|---:|---:|---:|---:|']
    for key,g in sorted(d['public'].items()):
        a,b=g['fixed'],g['active']
        lines.append(f"|{key}|{a['no_confirmed_solution']}/{a['pairs']}|{a['fixed']}/{a['damaged']}|"
                     f"{b['fixed']}/{b['damaged']}|{a['false_accept']}|{b['false_accept']}|{b['abstain']}|")
    yield '\n'.join(lines)
    yield '## 资源口径'
    yield (f"有效作业 {c['jobs']}，共 {c['evaluations']} 次生成，适配器更新 {c['updates']} 步。"
           f"训练输入 {c['fit_context']}、监督目标 {c['answer_tokens']}、推理输入 {c['evaluation_context']}、"
           f"生成 {c['generated']} 个 token。中断 {d['interrupted'].get('attempts',0)} 次，"
           f"废弃训练步骤 {d['interrupted'].get('discarded_steps',0)}。上述 token 仅对应完成作业中的样本，"
           '包括已复用的前缀，不包含中断时尚未提交的计算。')
    yield ('下表采用独立作业内秒数的总和。恢复作业只计最后进程的时长。另列所有受保护进程的墙钟时长之和。'
           '这些数值不含排队、人工开发和工作区维护。')
    lines=['|分区|作业|生成条数|输出 token|进程内秒数|','|---|---:|---:|---:|---:|']
    for key,b in sorted(d['panels'].items()):
        lines.append(f"|{key}|{b['jobs']}|{b['evaluations']}|{b['generated']}|{b['seconds']:.1f}|")
    yield '\n'.join(lines)
    yield (f"受保护成功进程合计 {d['guarded_seconds']:.1f} 秒，中断进程合计 "
           f"{d['interrupted']['seconds']:.1f} 秒。两组工业抽查共 "
           f"{d['industrial']['files']+d['legacy_industrial']['files']} 份，编译 "
           f"{d['industrial']['build_s']+d['legacy_industrial']['build_s']:.2f} 秒，仿真 "
           f"{d['industrial']['simulation_s']+d['legacy_industrial']['simulation_s']:.2f} 秒。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write',action='store_true')
    path=OUT/'results.md'
    data='\n\n'.join(table(read(OUT/'summary.json')))+'\n'
    if parser.parse_args().write and not path.exists():
        with path.open('x') as f:
            f.write(data)
    require(path.read_text()==data,'Table drift')


if __name__=='__main__':
    main()
