"""Render one plain report dict (report_builder.report_to_dict) to Markdown, self-contained HTML and a research card.

All three come from the same object, so numbers, statuses and footnotes agree. External
text is escaped; HTML has no scripts and no external resources.
"""
from __future__ import annotations

import hashlib
import html
from decimal import Decimal

RENDER_VERSION = 'report-render-v3-policy-dates'
STATUS_LABEL = {'passed': '通过', 'failed': '失败', 'insufficient': '资料不足', 'not_checked': '未检查', 'not_applicable': '不适用',
                'requires_review': '待人工确认'}
SECTION_STATUS = {'structured': '结构化事实', 'evidence_quotes': '原文摘录', 'insufficient': '资料不足', 'partial': '部分可比',
                  'candidate_events': '候选事件', 'list': '清单'}


def _pct(value):
    return 'N/A' if value is None else f'{value * 100:.1f}%'


def _md(text):
    return str(text).replace('|', '\\|').replace('\n', ' ')


def _event_date_label(fact):
    date = fact.get('event_time') or '未提供'
    return date + ('（来源公开，非生效）' if fact.get('date_basis') == 'source_publication_not_enactment_or_effective_date' else '')


def _locator(locator):
    pages = locator.get('physical_page_start'), locator.get('physical_page_end')
    if pages[0] is not None:
        return f'第 {pages[0]} 页' if pages[0] == pages[1] else f'第 {pages[0]}–{pages[1]} 页'
    return locator.get('type', '')


def _value(row):
    if row['status'] != 'computed':
        return f'— ({STATUS_LABEL.get(row["status"], row["status"])})'
    value = Decimal(row['value'])
    if row['unit'] == 'CNY':
        return f'{value / Decimal(100000000):,.2f} 亿元'
    if row['unit'] == 'ratio':
        return f'{value * 100:.2f}%'
    return f'{value} {row["unit"]}'


def footnotes(report):
    """Stable footnote numbering shared by MD/HTML/card: first appearance order."""
    order, rows = {}, []
    for section in report['sections']:
        for item in section['evidence']:
            if item['evidence_id'] not in order:
                order[item['evidence_id']] = len(order) + 1
                rows.append(item)
    return order, rows


def _quality_lines(report):
    stats = report['statistics']
    key, total = stats['key_number_claims'], stats['all_claims']
    profile = report.get('acceptance_profile')
    profile_line = (f'验收 profile：{profile}（验证链路版本，未通过 minimal/full 正式验收）' if profile == 'verification'
                    else f'验收 profile：{profile}（报告检查状态与运行验收分别记录）' if profile in {'minimal', 'full'}
                    else '验收 profile：N/A（历史报告未内嵌 profile，需按绑定运行重新生成）')
    return [profile_line,
            f'报告状态：{"数字机器检查通过" if report["state"] == "accepted" else "草稿"}' + (f'（{report["state_reason"]}）' if report['state_reason'] else ''),
            f'关键财务数字：{key["claims"]} 个 Claim，检查覆盖率 {_pct(key["check_coverage"])}，已检查通过率 {_pct(key["checked_pass_rate"])}',
            f'全部 Claim：{total["claims"]} 个，证据关联覆盖率 {_pct(total["evidence_link_coverage"])}，检查覆盖率 {_pct(total["check_coverage"])}，'
            f'已检查通过率 {_pct(total["checked_pass_rate"])}',
            f'未检查 {total["not_checked"]}，资料不足 {total["insufficient"]}，失败 {total["failed"]}，待人工确认 {total["requires_review"]}',
            f'生成模式：{report["execution"]["effective_mode"]}（请求 {report["execution"]["requested_mode"]}）']


def to_markdown(report):
    order, notes = footnotes(report)
    out = [f'# {report["title"]}', '',
           f'- run_id：`{report["run_id"]}`；report_id：`{report["report_id"]}`',
           f'- 研究截止：{report["research_cutoff"]}；报告期：{", ".join(report["periods"])}；口径：{report["comparison_scope"]}',
           f'- 公司：{", ".join(report["company_ids"])}', '', '## 报告质量', '']
    out += [f'- {line}' for line in _quality_lines(report)] + ['']
    for number, section in enumerate(report['sections'], 1):
        out += [f'## {number}. {section["title"]}（{SECTION_STATUS.get(section["status"], section["status"])}）', '']
        out += [line for line in section['body']] + ['']
        if section['section_id'] == 'company_comparison':
            out += _md_tables(report, section)
        elif section['section_id'] in {'overview', 'risks'}:
            for item in section['evidence']:
                out.append(f'- {_md(item["quote"])}[^{order[item["evidence_id"]]}]')
            out.append('')
        elif section['section_id'] == 'industry_chain':
            for fact in section['facts']:
                out.append(f'- {fact["layer"]}：已审核 {len(fact["accepted_nodes"])} 个（{fact["accepted_status"]}）；候选 {len(fact["candidate_nodes"])} 个')
            out.append('')
        elif section['section_id'] == 'competition':
            for fact in section['facts']:
                out.append(f'- 中心性视图 {fact["view"]}：{fact["status"]}' + (f'；投影：{fact["projection"]}' if fact.get('projection') else ''))
            out.append('')
        elif section['section_id'] == 'events_policy':
            out += ['| 日期 | 类型 | 主体 | 状态 | 摘录 |', '|---|---|---|---|---|']
            for fact in section['facts']:
                if fact.get('kind') == 'policy_background':
                    out.append(f'| {fact["published_at"]}（公开） | 政策背景 | {_md(fact["title"])} | 影响未确认 | {_md(fact["quote"])} |')
                    continue
                quote = fact['evidence'][0]['quote'] if fact['evidence'] else ''
                out.append(f'| {_event_date_label(fact)} | {fact["event_type"]} | {", ".join(fact["subject_ids"])} | {fact["status"]}/{fact["review_status"]} | {_md(quote[:80])} |')
            out.append('')
        elif section['section_id'] == 'pending':
            out += [f'{i}. [{p["section_id"]}] {_md(p["item"])}' + (f'（{STATUS_LABEL.get(p["status"], p["status"])}）' if p.get('status') else '')
                    for i, p in enumerate(section['facts'], 1)] + ['']
        if section['claims']:
            summary = section['check_summary']
            out.append(f'本章 Claim {summary["claims"]} 个：通过率 {_pct(summary["checked_pass_rate"])}，资料不足 {summary["insufficient"]}，失败 {summary["failed"]}。')
            out.append('')
        out += [f'> 注：{n}' for n in section['notes']] + ([''] if section['notes'] else [])
    out += ['## 证据脚注', '']
    for item in notes:
        out.append(f'[^{order[item["evidence_id"]]}]: {_md(item["title"])}（{item["document_id"]} / {item["document_version"]}），{_locator(item["locator"])}，'
                   f'披露 {item["published_at"]}，chunk `{item["chunk_id"]}`，检索相关性 {item["relevance"] if item["relevance"] is not None else "N/A（直接选取正文）"}。{item["source_url"]}')
    out += ['', f'*{report["report_version"]} / {report["template_version"]} / {report["validator_version"]} / {RENDER_VERSION}；生成于 {report["generated_at"]}*', '']
    return '\n'.join(out)


def _md_tables(report, section):
    out = []
    for fact in section['facts']:
        out += [f'**{fact["name"]}**（{fact["period"]}，{fact["scope"]}，方向：{fact["direction"]}）', '',
                '| 公司 | 值 | 公式 | 输入 metric_id | 来源 | 输入核实 |', '|---|---|---|---|---|---|']
        for row in fact['rows']:
            inputs = ', '.join(i['metric_id'] for i in row['inputs']) or '—'
            sources = ', '.join(f'{i["source_document_id"]}' for i in row['inputs']) or '—'
            reason = '' if row['status'] == 'computed' else f'：{_md(row["reason"])}'
            out.append(f'| {row["company_id"]} | {_value(row)}{reason} | {row["expression"] or "—"} | {inputs} | {sources} | {"是" if row["inputs_verified"] else "否"} |')
        out += ['', '排名：' + (' > '.join(r['company_id'] for r in fact['ranking']) if fact['ranking'] else f'不排名（{fact["ranking_reason"]}）'), '']
    return out


# ---------- HTML ----------

CSS = """body{font-family:"Microsoft YaHei","PingFang SC","Noto Sans CJK SC",sans-serif;line-height:1.6;max-width:1100px;margin:0 auto;padding:24px;color:#222}
h1{border-bottom:3px solid #2b6cb0;padding-bottom:8px}h2{border-left:4px solid #2b6cb0;padding-left:8px;margin-top:32px}
table{border-collapse:collapse;width:100%;margin:12px 0;font-size:14px}th,td{border:1px solid #ccc;padding:6px;text-align:left;vertical-align:top}
th{background:#edf2f7}.status{display:inline-block;padding:1px 8px;border-radius:10px;font-size:12px;background:#e2e8f0}
.insufficient,.failed{background:#fed7d7}.passed{background:#c6f6d5}.requires_review,.partial,.draft{background:#fefcbf}
.quality{background:#f7fafc;border:1px solid #e2e8f0;padding:12px}blockquote{margin:6px 0;padding:4px 12px;border-left:3px solid #a0aec0;color:#4a5568}
.fn{font-size:13px}sup a{text-decoration:none}"""


def _e(value):
    return html.escape(str(value), quote=True)


def bar_svg(fact):
    """Inline SVG bar chart for one metric table; missing values are labeled, not drawn as 0."""
    rows = fact['rows']
    values = [(r['company_id'], Decimal(r['value'])) for r in rows if r['status'] == 'computed']
    width, bar_h, gap = 520, 22, 8
    height = len(rows) * (bar_h + gap) + 30
    top = max((abs(v) for _, v in values), default=Decimal(1)) or Decimal(1)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{_e(fact["name"])} {_e(fact["period"])}" width="{width}" height="{height}">',
             f'<title>{_e(fact["name"])}（{_e(fact["period"])}）</title>']
    for i, row in enumerate(rows):
        y = 10 + i * (bar_h + gap)
        parts.append(f'<text x="0" y="{y + 16}" font-size="13">{_e(row["company_id"])}</text>')
        if row['status'] == 'computed':
            length = int(300 * abs(Decimal(row['value'])) / top)
            parts.append(f'<rect x="80" y="{y}" width="{max(length, 1)}" height="{bar_h}" fill="#4299e1"></rect>')
            parts.append(f'<text x="{86 + length}" y="{y + 16}" font-size="12">{_e(_value(row))}</text>')
        else:
            parts.append(f'<text x="80" y="{y + 16}" font-size="12" fill="#c53030">无可比值（{_e(STATUS_LABEL.get(row["status"], row["status"]))}）</text>')
    parts.append('</svg>')
    return ''.join(parts)


def to_html(report):
    order, notes = footnotes(report)
    ref = lambda evidence_id: f'<sup><a href="#fn{order[evidence_id]}" id="ref{order[evidence_id]}">[{order[evidence_id]}]</a></sup>'
    out = ['<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">',
           '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:">',
           f'<title>{_e(report["title"])}</title><style>{CSS}</style></head><body>',
           f'<h1>{_e(report["title"])}</h1>',
           f'<p>run_id <code>{_e(report["run_id"])}</code> · report_id <code>{_e(report["report_id"])}</code><br>研究截止 {_e(report["research_cutoff"])} · '
           f'报告期 {_e(", ".join(report["periods"]))} · 口径 {_e(report["comparison_scope"])} · 公司 {_e(", ".join(report["company_ids"]))}</p>',
           f'<div class="quality"><h2>报告质量 <span class="status {"passed" if report["state"] == "accepted" else "draft"}">{"通过验收" if report["state"] == "accepted" else "草稿"}</span></h2><ul>']
    out += [f'<li>{_e(line)}</li>' for line in _quality_lines(report)] + ['</ul></div>']
    for number, section in enumerate(report['sections'], 1):
        out.append(f'<h2>{number}. {_e(section["title"])} <span class="status {_e(section["status"])}">{_e(SECTION_STATUS.get(section["status"], section["status"]))}</span></h2>')
        out += [f'<p>{_e(line)}</p>' for line in section['body']]
        if section['section_id'] == 'company_comparison':
            for fact in section['facts']:
                out.append(f'<h3>{_e(fact["name"])}（{_e(fact["period"])}，{_e(fact["scope"])}）</h3>{bar_svg(fact)}')
                out.append('<table><tr><th>公司</th><th>值</th><th>公式</th><th>输入 metric_id</th><th>来源</th><th>输入核实</th></tr>')
                for row in fact['rows']:
                    reason = '' if row['status'] == 'computed' else f'<br><small>{_e(row["reason"])}</small>'
                    out.append(f'<tr><td>{_e(row["company_id"])}</td><td>{_e(_value(row))}{reason}</td><td>{_e(row["expression"] or "—")}</td>'
                               f'<td>{_e(", ".join(i["metric_id"] for i in row["inputs"]) or "—")}</td><td>{_e(", ".join(i["source_document_id"] for i in row["inputs"]) or "—")}</td>'
                               f'<td>{"是" if row["inputs_verified"] else "否"}</td></tr>')
                out.append('</table><p>排名：' + _e(' > '.join(r['company_id'] for r in fact['ranking']) if fact['ranking'] else f'不排名（{fact["ranking_reason"]}）') + '</p>')
        elif section['section_id'] in {'overview', 'risks'}:
            out += [f'<blockquote>{_e(item["quote"])}{ref(item["evidence_id"])}</blockquote>' for item in section['evidence']]
        elif section['section_id'] == 'industry_chain':
            out.append('<table><tr><th>层级</th><th>已审核节点</th><th>状态</th><th>候选节点数</th></tr>')
            out += [f'<tr><td>{_e(f["layer"])}</td><td>{_e(", ".join(f["accepted_nodes"]) or "—")}</td><td>{_e(f["accepted_status"])}</td><td>{len(f["candidate_nodes"])}</td></tr>' for f in section['facts']]
            out.append('</table>')
        elif section['section_id'] == 'competition':
            out.append('<table><tr><th>视图</th><th>状态</th><th>投影</th></tr>')
            out += [f'<tr><td>{_e(f["view"])}</td><td>{_e(f["status"])}</td><td>{_e(f.get("projection") or "—")}</td></tr>' for f in section['facts']]
            out.append('</table>')
        elif section['section_id'] == 'events_policy':
            out.append('<table><tr><th>日期</th><th>类型</th><th>主体</th><th>状态</th><th>摘录</th></tr>')
            out += [f'<tr><td>{_e(_event_date_label(f))}</td><td>{_e(f["event_type"])}</td><td>{_e(", ".join(f["subject_ids"]))}</td>'
                    f'<td>{_e(f["status"])}/{_e(f["review_status"])}</td><td>{_e(f["evidence"][0]["quote"][:80] if f["evidence"] else "")}</td></tr>' for f in section['facts'] if f.get('kind') != 'policy_background']
            out.append('</table>')
            out += [f'<p>政策背景：{_e(f["title"])}（公开日期 {_e(f["published_at"])}；影响未确认）</p><blockquote>{_e(f["quote"])}</blockquote>'
                    for f in section['facts'] if f.get('kind') == 'policy_background']
        elif section['section_id'] == 'pending':
            out.append('<ol>' + ''.join(f'<li>[{_e(p["section_id"])}] {_e(p["item"])}' + (f' <span class="status {_e(p["status"])}">{_e(STATUS_LABEL.get(p["status"], p["status"]))}</span>' if p.get('status') else '') + '</li>' for p in section['facts']) + '</ol>')
        if section['claims']:
            out.append('<details><summary>本章 Claim 与检查</summary><table><tr><th>Claim</th><th>类型</th><th>状态</th><th>问题</th></tr>')
            out += [f'<tr><td>{_e(c["text"])}</td><td>{_e(c["claim_type"])}</td>'
                    f'<td><span class="status {_e(c["check_status"])}">{_e(STATUS_LABEL.get(c["check_status"], c["check_status"]))}</span></td>'
                    f'<td>{_e("; ".join(c["issues"]))}</td></tr>' for c in section['claims']]
            out.append('</table></details>')
        out += [f'<p><small>注：{_e(n)}</small></p>' for n in section['notes']]
    out.append('<h2>证据脚注</h2><ol class="fn">')
    for item in notes:
        n = order[item['evidence_id']]
        out.append(f'<li id="fn{n}">{_e(item["title"])}（{_e(item["document_id"])} / {_e(item["document_version"])}），{_e(_locator(item["locator"]))}，'
                   f'披露 {_e(item["published_at"])}，chunk <code>{_e(item["chunk_id"])}</code>，检索相关性 {_e(item["relevance"] if item["relevance"] is not None else "N/A（直接选取正文）")}。'
                   f'<br><small>{_e(item["source_url"])}</small> <a href="#ref{n}">↩</a></li>')
    out.append(f'</ol><p><small>{_e(report["report_version"])} / {_e(report["template_version"])} / {_e(report["validator_version"])} / {RENDER_VERSION}；生成于 {_e(report["generated_at"])}</small></p></body></html>')
    return '\n'.join(out)


def research_card(report):
    """One page: conclusions, at least two actual comparisons when available, sources, pending items."""
    from .report_builder import _excerpt
    order, notes = footnotes(report)
    sections = {s['section_id']: s for s in report['sections']}
    comparisons = []
    for fact in sections['company_comparison']['facts']:
        computed = [r for r in fact['rows'] if r['status'] == 'computed']
        if len(computed) >= 2:
            comparisons.append(f'{fact["name"]}（{fact["period"]}）：' + '；'.join(f'{r["company_id"]} {_value(r)}' for r in computed)
                               + ('；排名 ' + ' > '.join(r['company_id'] for r in fact['ranking']) if fact['ranking'] else f'；不排名（{fact["ranking_reason"]}）'))
    lines = [f'# 研究卡：{report["title"]}', '',
             f'run_id `{report["run_id"]}` · report_id `{report["report_id"]}` · 截止 {report["research_cutoff"]} · 状态 {"数字机器检查通过" if report["state"] == "accepted" else "草稿"}', '',
             '## 结论', '']
    for key in ('industry_chain', 'competition', 'company_comparison', 'events_policy'):
        lines.append(f'- **{sections[key]["title"]}**：{sections[key]["body"][0]}')
    risk_quotes = sections['risks']['evidence'][:2]
    for item in risk_quotes:
        quote = _excerpt(item['quote'], 90)
        suffix = '…' if len(quote) < len(item['quote']) else ''
        lines.append(f'- **风险**：{quote}{suffix}[^{order[item["evidence_id"]]}]')
    lines += ['', '## 实际比较', '']
    if len(comparisons) >= 2:
        lines += [f'- {c}' for c in comparisons[:4]]
    else:
        lines.append(f'- 资料不足：可比较的指标 {len(comparisons)} 项，少于 2 项；不足原因见报告“公司比较”章。')
        lines += [f'- {c}' for c in comparisons]
    lines += ['', '## 报告质量', ''] + [f'- {line}' for line in _quality_lines(report)[:4]]
    pending = report['pending_items']
    lines += ['', f'## 待核查（共 {len(pending)} 项，前 5 项）', ''] + [f'- [{p["section_id"]}] {p["item"][:80]}' for p in pending[:5]]
    lines += ['', '## 来源', '']
    used = {item['evidence_id'] for item in risk_quotes}
    lines += [f'[^{order[i["evidence_id"]]}]: {i["title"]}，{_locator(i["locator"])}，披露 {i["published_at"]}' for i in notes if i['evidence_id'] in used]
    return '\n'.join(lines) + '\n'


def export_bundle(report):
    """Return {name: (media_type, bytes)} plus a manifest of sha256 per file for this report_id."""
    files = {f'{report["report_id"]}.md': ('text/markdown', to_markdown(report).encode('utf-8')),
             f'{report["report_id"]}.html': ('text/html', to_html(report).encode('utf-8')),
             f'{report["report_id"]}_card.md': ('text/markdown', research_card(report).encode('utf-8'))}
    manifest = {name: {'media_type': media, 'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)} for name, (media, data) in files.items()}
    return files, {'report_id': report['report_id'], 'run_id': report['run_id'], 'render_version': RENDER_VERSION, 'files': manifest}
