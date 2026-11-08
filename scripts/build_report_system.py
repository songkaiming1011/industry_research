"""
构建报告生成系统脚本
整合所有组件生成完整研究报告
"""
import sys
from pathlib import Path

# 设置输出编码

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from retrieval.bm25_index import BM25Index
from retrieval.vector_index import VectorIndex
from retrieval.reranker import Reranker
from retrieval.hybrid_retriever import HybridRetriever
from knowledge.graph_builder import KnowledgeGraphBuilder
from knowledge.graph_queries import GraphQueries
from industry_finance.metric_calculator import MetricCalculator
from industry_reporting.fact_checker import FactChecker
from industry_reporting.report_generator import ReportGenerator
from industry_reporting.export import ReportExporter
import pandas as pd
from datetime import datetime


def build_report_system():
    """
    构建报告生成系统主流程
    """
    print("="*70)
    print("研究报告生成系统构建工具")
    print("="*70)
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    data_dir = Path("data/industry")
    processed_dir = data_dir / "processed"
    indices_dir = processed_dir / "indices"

    # 步骤1: 加载所有组件
    print("【步骤1/4】加载系统组件...")
    try:
        # 检索器
        bm25 = BM25Index()
        bm25.load_index(str(indices_dir / "bm25_index.pkl"))

        vector = VectorIndex()
        vector.load_index(str(indices_dir / "vector_index.pkl"))

        retriever = HybridRetriever(
            bm25_index=bm25,
            vector_index=vector,
            reranker=Reranker()
        )
        print(f"  ✓ 检索器已加载")

        # 图谱
        graph_builder = KnowledgeGraphBuilder(data_dir=str(data_dir))
        snapshot_files = list((data_dir / "snapshots").glob("knowledge_graph_*.pkl"))
        if snapshot_files:
            latest_snapshot = max(snapshot_files, key=lambda p: p.stat().st_mtime)
            graph = graph_builder.load_snapshot(str(latest_snapshot))
            graph_queries = GraphQueries(graph)
            print(f"  ✓ 图谱已加载")
        else:
            graph_queries = None
            print(f"  ⚠ 图谱快照未找到")

        # 财务计算器
        calculator = MetricCalculator(data_dir=str(data_dir))
        metrics_df = calculator.load_metrics()
        print(f"  ✓ 财务计算器已加载")

        # 文档片段
        chunks_df = pd.read_parquet(processed_dir / "document_chunks.parquet")
        print(f"  ✓ 文档片段已加载")

        # 事实校验器
        fact_checker = FactChecker(chunks_df=chunks_df, metrics_df=metrics_df)
        print(f"  ✓ 事实校验器已初始化")

    except Exception as e:
        print(f"✗ 加载失败: {e}")
        import traceback
        traceback.print_exc()
        return False

    # 步骤2: 创建报告生成器
    print("\n【步骤2/4】初始化报告生成器...")
    try:
        report_generator = ReportGenerator(
            graph_queries=graph_queries,
            metric_calculator=calculator,
            hybrid_retriever=retriever,
            fact_checker=fact_checker
        )
        print(f"  ✓ 报告生成器已初始化")

    except Exception as e:
        print(f"✗ 初始化失败: {e}")
        return False

    # 步骤3: 生成报告
    print("\n【步骤3/4】生成研究报告...")
    try:
        report = report_generator.generate_report(
            industry="动力电池",
            companies=["CATL", "BYD", "CALB", "EVE", "GOTION"],
            as_of_date="2023-12-31",
            use_llm=False
        )

        print(f"  ✓ 报告已生成")
        print(f"    - 标题: {report.title}")
        print(f"    - 章节数: {len(report.sections)}")
        print(f"    - 证据覆盖率: {report.evidence_coverage * 100:.1f}%")
        print(f"    - 校验通过率: {report.fact_check_pass_rate * 100:.1f}%")
        print(f"    - 待核查项: {len(report.pending_reviews)}")

    except Exception as e:
        print(f"✗ 生成失败: {e}")
        import traceback
        traceback.print_exc()
        return False

    # 步骤4: 导出报告
    print("\n【步骤4/4】导出报告文件...")
    try:
        exporter = ReportExporter(output_dir=str(data_dir / "reports"))

        # 导出Markdown
        md_file = exporter.export_markdown(report, "research_report.md")
        print(f"  ✓ Markdown已导出: {md_file}")

        # 导出HTML
        html_file = exporter.export_html(report, "research_report.html")
        print(f"  ✓ HTML已导出: {html_file}")

        # 导出摘要卡片
        card_file = exporter.export_summary_card(report, "summary_card.md")
        print(f"  ✓ 摘要卡片已导出: {card_file}")

    except Exception as e:
        print(f"✗ 导出失败: {e}")
        import traceback
        traceback.print_exc()
        return False

    # 完成总结
    print("\n" + "="*70)
    print("报告生成系统构建完成")
    print("="*70)

    print(f"\n生成的文件:")
    print(f"  1. {md_file}")
    print(f"  2. {html_file}")
    print(f"  3. {card_file}")

    print(f"\n报告摘要:")
    print(f"  - 行业: {report.industry}")
    print(f"  - 公司数: {len(report.companies)}")
    print(f"  - 章节数: {len(report.sections)}")
    print(f"  - 证据覆盖率: {report.evidence_coverage * 100:.1f}%")
    print(f"  - 校验通过率: {report.fact_check_pass_rate * 100:.1f}%")

    print(f"\n结束时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    return True


if __name__ == '__main__':
    from industry_core.cli import legacy_stage_main
    raise SystemExit(legacy_stage_main('report'))
