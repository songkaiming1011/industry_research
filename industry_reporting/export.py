"""
报告导出模块
导出Markdown、HTML和PDF格式
"""
from typing import Optional
from pathlib import Path
from datetime import datetime
from industry_reporting.report_schema import ResearchReport, ReportSection, Evidence


def _h(value):
    import html
    return html.escape(str(value), quote=True)


def _pct(value):
    """无检查时显示 N/A，不显示 100%。"""
    return 'N/A' if value is None else f'{value * 100:.1f}%'


class ReportExporter:
    """报告导出器"""

    def __init__(self, output_dir: str = "data/industry/reports"):
        """
        初始化导出器

        Args:
            output_dir: 输出目录
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def export_markdown(
        self,
        report: ResearchReport,
        filename: Optional[str] = None
    ) -> str:
        """
        导出Markdown格式

        Args:
            report: 研究报告
            filename: 文件名

        Returns:
            文件路径
        """
        if filename is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"report_{timestamp}.md"

        filepath = self.output_dir / filename

        content = self._generate_markdown(report)

        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)

        return str(filepath)

    def export_html(
        self,
        report: ResearchReport,
        filename: Optional[str] = None
    ) -> str:
        """
        导出HTML格式

        Args:
            report: 研究报告
            filename: 文件名

        Returns:
            文件路径
        """
        if filename is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"report_{timestamp}.html"

        filepath = self.output_dir / filename

        content = self._generate_html(report)

        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(content)

        return str(filepath)

    def _generate_markdown(self, report: ResearchReport) -> str:
        """生成Markdown内容"""
        parts = []

        # 标题
        parts.append(f"# {report.title}\n\n")

        # 元信息
        parts.append(f"**行业**: {report.industry}  \n")
        parts.append(f"**公司**: {', '.join(report.companies)}  \n")
        parts.append(f"**数据截止日期**: {report.as_of_date}  \n")
        parts.append(f"**生成时间**: {report.generated_at}  \n\n")

        # 质量指标
        parts.append("---\n\n")
        parts.append("## 报告质量\n\n")
        parts.append(f"- 证据覆盖率: {_pct(report.evidence_coverage)}\n")
        parts.append(f"- 事实校验通过率: {_pct(report.fact_check_pass_rate)}\n")

        if report.pending_reviews:
            parts.append(f"- 待核查项: {len(report.pending_reviews)}个\n")

        parts.append("\n---\n\n")

        # 摘要
        parts.append("## 摘要\n\n")
        parts.append(f"{report.summary}\n\n")

        parts.append("---\n\n")

        # 各章节
        for i, section in enumerate(report.sections, 1):
            parts.append(f"## {i}. {section.title}\n\n")

            # 章节内容
            parts.append(f"{section.content}\n\n")

            # 关键事实
            if section.facts:
                parts.append("### 关键数据\n\n")
                for fact in section.facts:
                    parts.append(f"- {fact}\n")
                parts.append("\n")

            # 证据脚注
            if section.evidences:
                parts.append("### 证据来源\n\n")
                for j, evidence in enumerate(section.evidences, 1):
                    parts.append(f"{j}. **{evidence.source_document}** 第{evidence.page}页  \n")
                    parts.append(f"   置信度: {evidence.confidence:.2f}  \n")
                    parts.append(f"   匹配原因: {evidence.match_reason}  \n\n")

            # 事实校验状态
            if section.fact_checks:
                parts.append("### 事实校验\n\n")
                for check in section.fact_checks:
                    status_icon = {
                        'verified': '✓',
                        'unverified': '⚠',
                        'conflict': '✗',
                        'missing_source': '?'
                    }.get(check.status, '?')

                    parts.append(f"- {status_icon} {check.statement}: {check.status}\n")
                    if check.issues:
                        for issue in check.issues:
                            parts.append(f"  - {issue}\n")
                parts.append("\n")

            parts.append("---\n\n")

        # 待核查清单
        if report.pending_reviews:
            parts.append("## 待核查清单\n\n")
            for i, item in enumerate(report.pending_reviews, 1):
                parts.append(f"{i}. {item}\n")
            parts.append("\n")

        # 页脚
        parts.append("---\n\n")
        parts.append(f"*本报告由AI辅助生成，生成时间: {report.generated_at}*\n")

        return "".join(parts)

    def _generate_html(self, report: ResearchReport) -> str:
        """生成HTML内容"""
        parts = []

        # HTML头部
        parts.append("""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>""" + _h(report.title) + """</title>
    <style>
        body {
            font-family: "Microsoft YaHei", Arial, sans-serif;
            line-height: 1.6;
            max-width: 1000px;
            margin: 0 auto;
            padding: 20px;
            background-color: #f5f5f5;
        }
        .report {
            background: white;
            padding: 40px;
            box-shadow: 0 0 10px rgba(0,0,0,0.1);
        }
        h1 {
            color: #2c3e50;
            border-bottom: 3px solid #3498db;
            padding-bottom: 10px;
        }
        h2 {
            color: #34495e;
            margin-top: 30px;
            border-left: 4px solid #3498db;
            padding-left: 10px;
        }
        h3 {
            color: #7f8c8d;
        }
        .meta {
            background: #ecf0f1;
            padding: 15px;
            border-radius: 5px;
            margin: 20px 0;
        }
        .quality {
            background: #e8f5e9;
            padding: 15px;
            border-radius: 5px;
            margin: 20px 0;
        }
        .section {
            margin: 30px 0;
            padding: 20px;
            border: 1px solid #e0e0e0;
            border-radius: 5px;
        }
        .evidence {
            background: #fff3e0;
            padding: 10px;
            margin: 10px 0;
            border-left: 3px solid #ff9800;
        }
        .fact-check {
            padding: 10px;
            margin: 5px 0;
            border-radius: 3px;
        }
        .verified { background: #c8e6c9; }
        .unverified { background: #fff9c4; }
        .conflict { background: #ffcdd2; }
        .pending-reviews {
            background: #ffe0b2;
            padding: 15px;
            border-radius: 5px;
        }
        table {
            width: 100%;
            border-collapse: collapse;
            margin: 15px 0;
        }
        th, td {
            border: 1px solid #ddd;
            padding: 8px;
            text-align: left;
        }
        th {
            background-color: #3498db;
            color: white;
        }
        .footer {
            text-align: center;
            color: #7f8c8d;
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid #e0e0e0;
        }
    </style>
</head>
<body>
<div class="report">
""")

        # 标题和元信息
        parts.append(f"<h1>{_h(report.title)}</h1>\n")
        parts.append('<div class="meta">\n')
        parts.append(f"<strong>行业</strong>: {_h(report.industry)}<br>\n")
        parts.append(f"<strong>公司</strong>: {_h(', '.join(report.companies))}<br>\n")
        parts.append(f"<strong>数据截止日期</strong>: {_h(report.as_of_date)}<br>\n")
        parts.append(f"<strong>生成时间</strong>: {report.generated_at}\n")
        parts.append('</div>\n')

        # 质量指标
        parts.append('<div class="quality">\n')
        parts.append('<h2>报告质量</h2>\n')
        parts.append(f'<p>证据覆盖率: <strong>{_pct(report.evidence_coverage)}</strong></p>\n')
        parts.append(f'<p>事实校验通过率: <strong>{_pct(report.fact_check_pass_rate)}</strong></p>\n')
        if report.pending_reviews:
            parts.append(f'<p>待核查项: <strong>{len(report.pending_reviews)}个</strong></p>\n')
        parts.append('</div>\n')

        # 摘要
        parts.append('<h2>摘要</h2>\n')
        parts.append(f'<p>{_h(report.summary)}</p>\n')

        # 各章节（外部文本一律转义）
        for i, section in enumerate(report.sections, 1):
            parts.append('<div class="section">\n')
            parts.append(f'<h2>{i}. {_h(section.title)}</h2>\n')

            content_html = _h(section.content).replace('\n', '<br>\n')
            parts.append(f'<div>{content_html}</div>\n')

            # 关键事实
            if section.facts:
                parts.append('<h3>关键数据</h3>\n<ul>\n')
                for fact in section.facts:
                    parts.append(f'<li>{_h(fact)}</li>\n')
                parts.append('</ul>\n')

            # 证据
            if section.evidences:
                parts.append('<h3>证据来源</h3>\n')
                for j, evidence in enumerate(section.evidences, 1):
                    parts.append('<div class="evidence">\n')
                    parts.append(f'<strong>{j}. {_h(evidence.source_document)}</strong> 第{_h(evidence.page)}页<br>\n')
                    parts.append(f'检索相关性: {evidence.confidence:.2f} | ')
                    parts.append(f'匹配原因: {_h(evidence.match_reason)}\n')
                    parts.append('</div>\n')

            # 事实校验
            if section.fact_checks:
                parts.append('<h3>事实校验</h3>\n')
                for check in section.fact_checks:
                    parts.append(f'<div class="fact-check {_h(check.status)}">\n')
                    parts.append(f'<strong>{_h(check.statement)}</strong>: {_h(check.status)}<br>\n')
                    if check.issues:
                        parts.append('<ul>\n')
                        for issue in check.issues:
                            parts.append(f'<li>{_h(issue)}</li>\n')
                        parts.append('</ul>\n')
                    parts.append('</div>\n')

            parts.append('</div>\n')

        # 待核查清单
        if report.pending_reviews:
            parts.append('<div class="pending-reviews">\n')
            parts.append('<h2>待核查清单</h2>\n<ol>\n')
            for item in report.pending_reviews:
                parts.append(f'<li>{_h(item)}</li>\n')
            parts.append('</ol>\n</div>\n')

        # 页脚
        parts.append('<div class="footer">\n')
        parts.append(f'<p><em>本报告由AI辅助生成，生成时间: {report.generated_at}</em></p>\n')
        parts.append('</div>\n')

        parts.append('</div>\n</body>\n</html>')

        return "".join(parts)

    def export_summary_card(
        self,
        report: ResearchReport,
        filename: Optional[str] = None
    ) -> str:
        """
        导出一页摘要卡片

        Args:
            report: 研究报告
            filename: 文件名

        Returns:
            文件路径
        """
        if filename is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = f"summary_card_{timestamp}.md"

        filepath = self.output_dir / filename

        parts = []
        parts.append(f"# {report.title} - 摘要卡片\n\n")
        parts.append(f"**行业**: {report.industry} | ")
        parts.append(f"**公司数**: {len(report.companies)} | ")
        parts.append(f"**截止日期**: {report.as_of_date}\n\n")

        parts.append("## 核心发现\n\n")
        parts.append(f"{report.summary}\n\n")

        parts.append("## 章节概览\n\n")
        for section in report.sections:
            parts.append(f"- **{section.title}**: {len(section.evidences)}条证据\n")

        parts.append(f"\n## 质量评估\n\n")
        parts.append(f"- 证据覆盖率: {_pct(report.evidence_coverage)}\n")
        parts.append(f"- 校验通过率: {_pct(report.fact_check_pass_rate)}\n")

        if report.pending_reviews:
            parts.append(f"- ⚠️ {len(report.pending_reviews)}项待核查\n")

        with open(filepath, 'w', encoding='utf-8') as f:
            f.write("".join(parts))

        return str(filepath)


if __name__ == "__main__":
    print("报告导出模块已加载")
