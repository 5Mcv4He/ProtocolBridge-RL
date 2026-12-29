"""Rebuild compact human-readable paired tables from the validated evidence."""
from .handoff_report import OUT, report
from research.phase_vi.assets import require
import sys


def render(data):
    cost = data['combined']
    intr = data['interrupted']
    lines = [
        '# 同一模块两处控制逻辑的配对结果', '',
        '[研究设计与复验](README.md) · [逐次统计](summary.json)', '',
        f"完成 {cost['jobs']} 个本地作业，含 {cost['updates']:,} 次参数更新与 "
        f"{cost['evaluations']:,} 个确定性解码。训练输入 {cost['fit_context']:,} token，"
        f"训练标签 {cost['answer_tokens']:,}，评测输入 {cost['evaluation_context']:,}，"
        f"生成 {cost['generated']:,}。完成作业的进程内计时共 {cost['seconds']:.1f} 秒。"
        f"另有 {intr['jobs']} 次保护中止，耗时 {intr['seconds']:.1f} 秒，"
        f"已记录 {intr['decoded']} 条输出（{intr['generated']:,} token）。"
        f"其中 {intr['reproduced']} 次保留的输出与最终记录前缀一致。"
        f"断点续用 {intr['reused']} 条（{intr['reused_tokens']:,} token），已含在完成数中。"
        f"去掉续用部分后，完成与中止合计记录了 {cost['generated']+intr['generated']-intr['reused_tokens']:,} 个生成 token。", '',
        '## 按交付方式和训练条件拆分', '',
        '每个分母计实际回答。双序把同题的两种规格排列合成一对，要求两次都严格通过。'
        '功能通过允许剥去单层代码围栏，严格通过还要求输出格式和修改范围正确。'
        '基线只跑一次，训练条件合并两次初始化。', '',
        '| 组别 | 严格通过 | 功能通过 | 无错保留 | 单错修复 | 双错修复 | 双序严格通过 |',
        '|---|---:|---:|---:|---:|---:|---:|']
    for name, r in data['groups'].items():
        b = r['by']
        def rate(k, v='strict'):
            return f"{b[k][v]}/{b[k]['n']}" if b[k]['n'] else '—'
        cells = [name, rate('all'), rate('all', 'passed'), rate('clean'), rate('single'),
                 rate('double'), f"{r['both_orders']}/{r['pairs']}"]
        lines.append('| ' + ' | '.join(cells) + ' |')
    lines.extend(['', '## 原始回答的行为变化', '',
                  '每道可测题比较两条固定轨迹上各个时钟沿的输出，按问题统计。'
                  '首错消失后，其他时刻仍可能出错。“出现回归”只计首错消失且新增其他错误的情形。'
                  '列出的修复只要求功能通过。', '',
                  '| 面板 | 可测 / 总数 | 破坏无错稿 / 可测无错稿 | 修好 / 可测错稿 | 首错消失 | 仍失败 | 出现回归 |',
                  '|---|---:|---:|---:|---:|---:|---:|'])
    for k, b in data['changes'].items():
        lines.append(f"| {k} | {b['measured']}/{b['n']} | {b['clean_broken']}/{b['clean']} | "
                     f"{b['repaired']}/{b['damaged']} | {b['first_removed']} | {b['first_only']} | {b['tradeoff']} |")
    lines.extend(['', '## 公开测试和受保护编辑', '',
                  '同一面板内复用所有训练组和原始问题。增减以允许剥去代码围栏的原始功能结果为基准。'
                  '双序复用对方的候选，不能当成两次独立的成功。误放行计公开测试通过、独立轨迹失败。'
                  '测试数按单次决策累加，实际执行有确定性缓存。', '',
                  '| 面板 | 规则 | 通过 | 新增 | 损失 | 双序都通过 | 双序结果相异 | 误放行 / 放行 | 测试数 |',
                  '|---|---|---:|---:|---:|---:|---:|---:|---:|'])
    for k, variants in data['public'].items():
        for method, groups in variants.items():
            b = groups['all']
            accepted = f"{b['false_accept']}/{b['accepted']}" if b['accepted'] else '—'
            lines.append(f"| {k} | {method} | {b['passed']}/{b['n']} | {b['won']} | {b['lost']} | "
                         f"{b['both_orders']}/{b['n']//2} | {b['discordant']} | {accepted} | {b['tests']} |")
    lines.extend(['', '## 延长公开测试是否有帮助', '',
                  '固定候选顺序和预算，复用同一批模型回答。加长版从 11 拍扩到 779 拍，'
                  '加入所有 256 对相邻命令，每对从复位开始。不能覆盖更长历史。'
                  '末列为每次判定逻辑上需要的总拍数，未对实际编译和轨迹缓存折算。', '',
                  '| 面板 | 规则 | 短测试通过 | 长测试通过 | 长测试误放行 / 放行 | 长测试丢失原正确稿 | 短 / 长测试拍数 |',
                  '|---|---|---:|---:|---:|---:|---:|'])
    for k, variants in data['long'].items():
        for method in ('guard', 'repair', 'pair'):
            b = variants[method]['all']
            a = data['public'][k][method]['all']
            short, long = data['public_clocks']
            lines.append(f"| {k} | {method} | {a['passed']}/{a['n']} | {b['passed']}/{b['n']} | "
                         f"{b['false_accept']}/{b['accepted']} | {b['lost']} | "
                         f"{a['tests']*short:,} / {b['tests']*long:,} |")
    lines += ['', '## 追加的整稿提醒实验', '',
              '同一份源码仅替换末尾八个 token。普通提醒要求保留信号和端口名，结构提醒要求保留 begin 和 end。'
              '每组 64 个回答，其中 48 个含错。胜负按结构提醒相对于普通提醒的严格结果统计。', '',
              '| 对象 | 普通可测 | 结构可测 | 普通严格通过 | 结构严格通过 | 普通修好 | 结构修好 | 胜 / 负 |',
              '|---|---:|---:|---:|---:|---:|---:|---:|']
    for k, b in data['reminders']['effects'].items():
        lines.append(f"| {k} | {b['ports_measured']} | {b['blocks_measured']} | {b['ports_strict']} | "
                     f"{b['blocks_strict']} | {b['ports_damaged_pass']} | {b['blocks_damaged_pass']} | "
                     f"{b['won']} / {b['lost']} |")
    return '\n'.join(lines)+'\n'


if __name__ == '__main__':
    path = OUT / 'tables.md'
    table = render(report())
    if sys.argv[1:] == ['--write']:
        with path.open('x', encoding='utf-8') as out:
            out.write(table)
    else:
        require(path.read_text(encoding='utf-8') == table, 'Report drift')
