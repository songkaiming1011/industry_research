"""Reproduce the industry system acceptance audit without rewriting business data.

Run: python scripts/audit_industry_system.py --ui --rebuild --legacy
Results and subprocess logs are saved under docs/audit_20261022.
An exit code of 1 means that at least one acceptance requirement failed.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import importlib.metadata
import inspect
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import networkx as nx
import pandas as pd

from ingestion.pdf_parser import PDFParser
from ingestion.html_parser import HTMLParser, CSVParser
from industry_finance.metric_calculator import MetricCalculator
from industry_finance.competitive_score import CompetitiveScore
from industry_reporting.fact_checker import FactChecker
from industry_reporting.research_qa import ResearchQA
from industry_reporting.report_generator import ReportGenerator
from industry_reporting.export import ReportExporter
from industry_visualization.competition_graph import CompetitionGraphVisualizer
from knowledge.graph_builder import KnowledgeGraphBuilder
from knowledge.graph_queries import GraphQueries
from retrieval.bm25_index import BM25Index
from retrieval.vector_index import VectorIndex
from retrieval.hybrid_retriever import HybridRetriever


class Audit:
    def __init__(self, output: Path):
        self.output = output
        self.output.mkdir(parents=True, exist_ok=True)
        self.checks = []
        self.observations = {}

    def check(self, name: str, stage: int, passed: bool, expected, actual):
        self.checks.append(dict(name=name, stage=stage,
                                status="PASS" if passed else "FAIL",
                                expected=expected, actual=actual))
        print(f"{'PASS' if passed else 'FAIL'} stage {stage}: {name}")

    def run_core(self):
        dependency_text = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
        required = {"streamlit", "plotly", "networkx", "pyarrow"}
        declared = {line.split(">=")[0].split("==")[0].strip()
                    for line in dependency_text.splitlines() if line.strip() and not line.startswith("#")}
        self.check("runtime_dependencies_declared", 0, required <= declared,
                   sorted(required), sorted(required - declared))
        hardcoded = []
        for filename in ["config.py", "config_llm.py"]:
            tree = ast.parse((ROOT / filename).read_text(encoding="utf-8-sig"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    for target in node.targets:
                        if isinstance(target, ast.Name) and (target.id.endswith("_TOKEN") or target.id.endswith("_API_KEY")):
                            value = node.value.value.strip()
                            if value and not any(w in value.lower() for w in ["your_", "placeholder", "example", "here"]):
                                hardcoded.append(dict(file=filename, line=node.lineno, variable=target.id))
        self.check("no_hardcoded_credentials", 0, not hardcoded,
                   "credentials read from environment; values never printed", hardcoded)
        data = ROOT / "data/industry"
        manifest = pd.read_csv(data / "manifest.csv").fillna("")
        chunks = pd.read_parquet(data / "processed/document_chunks.parquet")
        relations = pd.read_parquet(data / "processed/relations_candidates.parquet")
        companies = pd.read_csv(data / "financials/companies.csv")
        company_ids = companies.company_id.tolist()
        self.check("five_companies", 1, len(companies) >= 5, ">=5", len(companies))
        self.check("implementation_document_count", 1, len(manifest) >= 20,
                   ">=20 (implementation stage 1)", len(manifest))
        self.check("final_document_count", 10, len(manifest) >= 50,
                   ">=50 (detailed design 11.6)", len(manifest))
        raw_files = [p for p in (data / "documents").rglob("*") if p.is_file()]
        missing = [row.document_id for row in manifest.itertuples()
                   if not (data / row.file_path).is_file()]
        placeholders = manifest.loc[manifest.url.str.contains("xxx", case=False), "document_id"].tolist()
        orphan_ids = sorted(set(chunks.document_id) - set(manifest.document_id))
        self.observations["dataset"] = dict(manifest_rows=len(manifest),
            raw_files=len(raw_files), chunks=len(chunks), chunk_documents=chunks.document_id.nunique(),
            metrics=len(pd.read_csv(data / "financials/financial_metrics.csv")), relation_candidates=len(relations),
            missing_raw_documents=missing, placeholder_urls=placeholders,
            chunks_without_manifest=orphan_ids)
        self.check("original_files_exist", 1, not missing, "all manifest files exist", missing)
        self.check("sources_are_resolvable", 1, not placeholders, "no placeholder URLs", placeholders)
        self.check("chunk_manifest_consistency", 2, not orphan_ids, "all chunks registered", orphan_ids)
        metadata = dict(document_id="audit_doc", title="宁德时代2023年年度报告",
                        source_type="年报", company_ids='["CATL"]')
        # Missing files must fail explicitly, and real file bytes must be read.
        try:
            mock_paras = PDFParser().parse(str(self.output / "missing.pdf"), metadata)
            missing_rejected = False
        except (FileNotFoundError, ValueError):
            mock_paras = []
            missing_rejected = True
        self.check("missing_pdf_rejected", 2, missing_rejected, "explicit failure",
                   dict(returned_paragraphs=len(mock_paras), missing_rejected=missing_rejected))
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            for suffix, parser, contents, marker in [
                ("html", HTMLParser(), "<html><body><p>AUDIT_REAL_HTML_7391</p></body></html>", "AUDIT_REAL_HTML_7391"),
                ("csv", CSVParser(), "name,value\nAUDIT_REAL_CSV_7391,12\n", "AUDIT_REAL_CSV_7391")]:
                path = base / f"real.{suffix}"
                path.write_text(contents, encoding="utf-8")
                actual_text = " ".join(p["text"] for p in parser.parse(str(path), metadata))
                self.check(f"real_{suffix}_content_parsed", 2, marker in actual_text,
                           f"read {marker} from file", actual_text)
        self.check("chunk_ids_unique", 2, not chunks.chunk_id.duplicated().any(),
                   "unique IDs", int(chunks.chunk_id.duplicated().sum()))
        builder = KnowledgeGraphBuilder(data_dir=str(self.output / "graph_scratch"))
        snapshot = max((data / "snapshots").glob("knowledge_graph_*.pkl"), key=lambda p: p.stat().st_mtime)
        graph = builder.load_snapshot(str(snapshot))
        standard_companies = sorted(set(company_ids) & set(graph.nodes))
        pending = [n for n in graph.nodes if str(n).startswith("pending_")]
        reviewed = int(relations.status.isin(["reviewed", "approved", "verified", "confirmed"]).sum())
        competition_edges = [(u, v) for u, v, attr in graph.edges(data=True)
                             if attr.get("relation_type") in ["competitor", "COMPETES_WITH"]]
        self.observations["graph"] = dict(nodes=len(graph), edges=graph.number_of_edges(),
            standard_companies=standard_companies, pending_nodes=len(pending),
            reviewed_relations=reviewed, competition_edges=competition_edges,
            statuses=relations.status.value_counts().to_dict(),
            relation_types=relations.relation_type.value_counts().to_dict())
        self.check("all_companies_have_standard_graph_nodes", 4,
                   set(company_ids) <= set(graph), company_ids, standard_companies)
        self.check("thirty_reviewed_core_relations", 3, reviewed >= 30, ">=30", reviewed)
        self.check("competition_network_has_relations", 4, bool(competition_edges), ">=1", competition_edges)
        queries = GraphQueries(graph)
        self.check("catl_graph_drilldown", 4, bool(queries.get_node_relations("CATL")),
                   "company has evidence backed relations", queries.get_node_relations("CATL"))
        # The filter must not reintroduce excluded edges through an induced subgraph.
        fixture = nx.DiGraph()
        fixture.add_edge("A", "B", relation_type="supplier", confidence=1)
        fixture.add_edge("B", "C", relation_type="supplier", confidence=1)
        fixture.add_edge("A", "C", relation_type="competitor", confidence=1)
        builder.graph = fixture
        filtered = builder.filter_graph(relation_types=["supplier"])
        actual_types = [d["relation_type"] for _, _, d in filtered.edges(data=True)]
        self.check("graph_relation_filter", 4, set(actual_types) <= {"supplier"},
                   "supplier only", actual_types)
        viz = CompetitionGraphVisualizer(fixture)
        figures = [viz.create_competition_network(["A", "B", "C"]) for _ in range(2)]
        positions = [list(f.data[-1].x) for f in figures]
        self.check("graph_layout_repeatable", 4, positions[0] == positions[1],
                   "same input yields same positions", positions)
        bm25, vector = BM25Index(), VectorIndex()
        bm25.load_index(str(data / "processed/indices/bm25_index.pkl"))
        vector.load_index(str(data / "processed/indices/vector_index.pkl"))
        ret = HybridRetriever(bm25, vector, log_dir=str(self.output / "retrieval_logs"))
        self.observations["vector_backend"] = vector.backend
        self.check("semantic_embedding_model", 5, vector.backend != "tfidf_char",
                   "local semantic embedding per design", vector.backend)
        start = time.perf_counter()
        results = ret.search("宁德时代的主要产品有哪些", top_k=5)
        self.observations["retrieval"] = dict(seconds=time.perf_counter()-start,
            ids=[r["chunk_id"] for r in results], details=[r["score_details"] for r in results])
        self.check("local_chinese_retrieval", 5, bool(results), "nonempty", len(results))
        alias_results = ret.search("CATL", top_k=5)
        self.check("company_alias_retrieval", 5, bool(alias_results),
                   "CATL resolves to 宁德时代", len(alias_results))
        filtered_results = ret.search("营业收入", company_ids=["CATL"], top_k=5)
        chunk_companies = chunks.set_index("chunk_id").company_ids.to_dict()
        invalid = [r["chunk_id"] for r in filtered_results if "CATL" not in str(chunk_companies[r["chunk_id"]])]
        self.check("company_filter", 5, bool(filtered_results) and not invalid,
                   "nonempty CATL results only", dict(count=len(filtered_results), invalid=invalid))
        dated_results = ret.search("营业收入", as_of_date="2023-12-31", top_k=10)
        future = [r["chunk_id"] for r in dated_results if r["source"].get("publish_date", "") > "2023-12-31"]
        self.check("publication_cutoff_filter", 5, not future,
                   "publish_date <= research cutoff", future)
        scores = [r["score_details"] for r in results]
        self.check("retrieval_component_scores_preserved", 5,
                   any(s.get("bm25_score", 0) > 0 for s in scores) and any(s.get("vector_score", 0) > 0 for s in scores),
                   "actual BM25 and vector contributions", scores)
        calculator = MetricCalculator(data_dir=str(data))
        metrics = calculator.load_metrics()
        self.check("six_metrics_for_five_companies", 6,
                   all(metrics[metrics.company_id == c].metric_name.nunique() >= 6 for c in company_ids),
                   "6 metrics each", metrics.groupby("company_id").metric_name.nunique().to_dict())
        fixture_metrics = pd.DataFrame(dict(company_id=["CATL"]*3, metric_name=["营业收入"]*3,
            period=["2023-03-31", "2023-12-31", "2024-03-31"], value=[100., 200., 110.],
            period_type=["单季"]*3, unit=["亿元"]*3, currency=["CNY"]*3))
        yoy = calculator.calculate_yoy_growth(fixture_metrics, "营业收入", "CATL")
        self.check("yoy_compares_same_period_last_year", 6, yoy == 10., 10., yoy)
        gap = fixture_metrics.iloc[[0, 1]].copy()
        qoq = calculator.calculate_qoq_growth(gap, "营业收入", "CATL")
        self.check("qoq_requires_adjacent_comparable_quarters", 6, qoq is None, None, qoq)
        score_input = pd.DataFrame(dict(company_id=["A", "B"], metric_name=["资产负债率"]*2,
            period=["2023-12-31"]*2, value=[30., 80.]))
        scorer = CompetitiveScore()
        low_debt = scorer.calculate_competitive_score(score_input, "A", "2023-12-31", ["B"])
        high_debt = scorer.calculate_competitive_score(score_input, "B", "2023-12-31", ["A"])
        self.check("stability_score_direction", 6, low_debt["total_score"] > high_debt["total_score"],
                   "lower debt ratio receives higher stability score",
                   dict(low_debt_score=low_debt["total_score"], high_debt_score=high_debt["total_score"]))
        checker = FactChecker(chunks_df=chunks, metrics_df=metrics)
        qa = ResearchQA(ret, queries, calculator, checker)
        qa_results = []
        for question in ["宁德时代的主要产品有哪些？", "比亚迪和宁德时代的毛利率对比",
                         "宁德时代的主要客户是谁？", "动力电池行业面临哪些风险？"]:
            answer = qa.answer_question(question, use_llm=False)
            qa_results.append(asdict(answer))
        self.observations["qa"] = qa_results
        self.check("qa_four_types", 7, {a["question_type"] for a in qa_results} == {"fact", "comparison", "relation", "risk"},
                   "four types", [a["question_type"] for a in qa_results])
        risk_type = qa._identify_question_type("动力电池行业有哪些风险？")
        self.check("risk_question_routing", 7, risk_type == "risk", "risk", risk_type)
        comparison = qa_results[1]
        self.check("qa_financial_comparison_uses_metrics", 7, bool(comparison["data_sources"]),
                   "structured metrics and their sources", comparison["data_sources"])
        nonexisting = dict(chunk_id="audit_nonexistent", text="动力电池资料。")
        issues = checker._check_citations("动力电池资料。[1]", [nonexisting])
        self.check("nonexistent_citation_rejected", 7, bool(issues),
                   "citation validator rejects ID absent from chunks",
                   dict(issues=issues, exists_in_chunk_table=checker.verify_citation_exists(nonexisting["chunk_id"])))
        wrong_text = "2023年宁德时代营业收入999999亿元。"
        wrong_ds = dict(company_id="CATL", metric_name="营业收入", value=999999, period="2023-12-31")
        checks, issues = checker.check_answer(wrong_text, [dict(chunk_id="audit_bad", text=wrong_text)], [wrong_ds])
        self.check("answer_numbers_verified_against_metric_table", 7, bool(issues),
                   "reject 999999 against canonical table",
                   dict(statuses=[c.status for c in checks], issues=issues,
                        standalone_metric_check=checker.verify_metric_value("CATL", "营业收入", 999999, "2023-12-31")))
        llm_source = inspect.getsource(qa._generate_answer_with_llm)
        self.check("cloud_qa_implementation", 7, "当前返回模板回答" not in llm_source,
                   "LLM client with errors and explicit offline fallback", "method directly returns template" if "当前返回模板回答" in llm_source else "inspect implementation")
        generator = ReportGenerator(queries, calculator, ret, checker)
        report = generator.generate_report("动力电池", company_ids, "2023-12-31", use_llm=False)
        self.observations["report"] = asdict(report)
        financial_section = report.sections[3]
        self.check("financial_report_numbers_checked", 8, bool(financial_section.fact_checks),
                   "financial section has metric checks", dict(checks=len(financial_section.fact_checks),
                   displayed_pass_rate=report.fact_check_pass_rate))
        future_report = sorted({e.chunk_id for s in report.sections for e in s.evidences
                               if str(chunks.set_index("chunk_id").loc[e.chunk_id, "publish_date"]) > report.as_of_date})
        self.check("report_respects_publication_cutoff", 8, not future_report,
                   "all evidence available by cutoff", future_report)
        self.check("report_financial_sources_preserved", 8, bool(financial_section.evidences),
                   "company metrics retain sources in exported report", len(financial_section.evidences))
        exporter = ReportExporter(output_dir=str(self.output / "generated_reports"))
        exports = [exporter.export_markdown(report, "audit_report.md"),
                   exporter.export_html(report, "audit_report.html"),
                   exporter.export_summary_card(report, "audit_summary.md")]
        self.check("offline_report_export", 8, all(Path(p).is_file() for p in exports),
                   "MD, HTML, summary files", [str(Path(p).relative_to(ROOT)) for p in exports])
        source = (ROOT / "app/industry_dashboard.py").read_text(encoding="utf-8")
        occurrences = []
        for folder in ["knowledge", "retrieval", "industry_finance", "industry_reporting"]:
            occurrences.extend(str(p.relative_to(ROOT)) for p in (ROOT / folder).glob("*.py")
                               if "run_id" in p.read_text(encoding="utf-8"))
        self.check("run_id_bound_to_artifacts", 9, bool(occurrences),
                   "run metadata and artifact binding beyond UI label", occurrences)
        annotated_files = [str(p.relative_to(ROOT)) for p in (data / "annotations").rglob("*") if p.is_file()]
        self.check("annotated_evaluation_set", 10, bool(annotated_files),
                   "20-30 questions with relevant evidence IDs and extraction labels", annotated_files)
        cloud_cache_implementations = [str(p.relative_to(ROOT)) for p in (ROOT / "industry_reporting").glob("*.py")
                                       if "llm_cache" in p.read_text(encoding="utf-8")]
        self.check("industry_llm_cache", 10, bool(cloud_cache_implementations),
                   "cache keyed by run, query, model, prompt and evidence", cloud_cache_implementations)
        self.check("event_timeline", 9, (ROOT / "industry_visualization/event_timeline.py").is_file(),
                   "event timeline module/page", (ROOT / "industry_visualization/event_timeline.py").is_file())
        self.check("graph_click_evidence_drilldown", 9,
                   "on_select=" in source or "plotly_events" in source,
                   "graph selection handler", "no handler found" if "on_select=" not in source else "handler found")
        self.observations["limitations"] = ["No real cloud API called; no network credentials accessed.",
            "UI checks use Streamlit AppTest, not a browser screenshot or full visual QA.",
            "No live external financial verification; supplied data has no raw source files."]

    def run_ui(self):
        from streamlit.testing.v1 import AppTest

        results = []
        app = AppTest.from_file(str(ROOT / "app/industry_dashboard.py"), default_timeout=30)
        # AppTest exercises widget reruns while all Python socket connections fail.
        with patch("socket.socket.connect", side_effect=OSError("audit: network disabled")):
            app.run()
            pages = list(app.sidebar.radio[0].options)
            for page in pages:
                app.sidebar.radio[0].set_value(page).run()
                errors = [e.value for e in app.error]
                exceptions = [e.message for e in app.exception]
                item = dict(page=page, errors=errors, exceptions=exceptions,
                            plotly_charts=len(app.get("plotly_chart")))
                results.append(item)
                self.check(f"ui_page_{page}", 9, not errors and not exceptions,
                           "no Streamlit runtime errors with network disabled", item)
            app.sidebar.radio[0].set_value("证据问答").run()
            app.text_input[0].set_value("宁德时代的主要产品有哪些？")
            app.button[0].click().run()
            labels = [exp.label for exp in app.expander]
            self.check("qa_evidence_card_source_visible", 9,
                       bool(labels) and all("未知" not in label for label in labels),
                       "actual document source on each card", labels)
            self.observations["qa_card_metrics"] = [dict(label=m.label, value=m.value) for m in app.metric]
            app.sidebar.radio[0].set_value("报告生成").run()
            app.button[0].click().run()
            buttons_after_generation = [b.label for b in app.button]
            self.check("report_ui_generates", 9, not app.error and not app.exception,
                       "report generation succeeds", dict(errors=[e.value for e in app.error], buttons=buttons_after_generation))
            export_button = next((b for b in app.button if b.label == "导出Markdown"), None)
            if export_button:
                export_button.click().run()
            successes = [e.value for e in app.success]
            self.check("report_export_survives_widget_rerun", 9,
                       any("已导出" in s for s in successes),
                       "click export produces downloadable/persisted report",
                       dict(successes=successes, buttons=[b.label for b in app.button]))
        self.observations["ui_pages"] = results
        legacy = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        legacy_errors = [e.message for e in legacy.exception]
        self.check("legacy_homepage_startup", 0, not legacy_errors,
                   "old app starts", legacy_errors)

    def run_rebuild(self):
        scripts = ["build_industry_dataset.py", "build_document_chunks.py",
                   "extract_industry_relations.py", "build_knowledge_graph.py",
                   "build_industry_retrieval_index.py", "build_financial_analysis.py",
                   "build_research_qa.py", "build_report_system.py"]
        results = []
        with tempfile.TemporaryDirectory() as folder:
            for index, script in enumerate(scripts):
                proc = subprocess.run([sys.executable, str(ROOT / "scripts" / script)], cwd=folder,
                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45)
                (self.output / f"rebuild_{index+1}_{script}.log").write_text(
                    proc.stdout + "\n" + proc.stderr, encoding="utf-8")
                has_traceback = "Traceback (most recent call last)" in proc.stderr
                results.append(dict(script=script, exit_code=proc.returncode,
                                    has_traceback=has_traceback, error_tail=proc.stderr[-1500:]))
                self.check(f"clean_rebuild_{script}", [1, 2, 3, 4, 5, 6, 7, 8][index],
                           proc.returncode == 0 and not has_traceback,
                           "exit 0 with no swallowed exception in clean working directory",
                           dict(exit_code=proc.returncode, has_traceback=has_traceback))
            rebuilt = Path(folder) / "data/industry/processed/document_chunks.parquet"
            rebuilt_count = len(pd.read_parquet(rebuilt)) if rebuilt.exists() else None
            self.check("rebuild_matches_supplied_chunk_count", 10, rebuilt_count == 38, 38, rebuilt_count)
        self.observations["clean_rebuild"] = results

    def run_legacy(self):
        """Keep legacy smoke-test writes and possible API calls out of the workspace."""
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            source_folders = ["analysis", "app", "backtest", "factors", "industry_finance",
                "industry_reporting", "industry_visualization", "ingestion", "knowledge", "ml",
                "nlp", "retrieval", "risk_model", "scripts", "tests", "utils", "visualization"]
            for name in source_folders:
                shutil.copytree(ROOT / name, base / name,
                    ignore=shutil.ignore_patterns("__pycache__", "*.log", "*.png"))
            for name in ["app.py", "config.py", "config_llm.py", "config_dashboard.json"]:
                shutil.copy2(ROOT / name, base / name)
            for name in ["text", "cache", "factors", "processed"]:
                shutil.copytree(ROOT / "data" / name, base / "data" / name)
            (base / "docs").mkdir()
            (base / "sitecustomize.py").write_text(
                "import socket\ndef audit_deny_connect(*args, **kwargs):\n"
                "    raise OSError('audit: network disabled')\n"
                "socket.socket.connect = audit_deny_connect\n", encoding="utf-8")
            env = dict(os.environ, QWEN_API_KEY="", PYTHONIOENCODING="utf-8", PYTHONPATH=str(base))
            commands = [
                ("legacy_pytest_collection", ["-m", "pytest", "-q"]),
                ("legacy_pit_unit_tests", ["-m", "pytest", "tests/test_pit_data.py", "-q"]),
                ("legacy_integration", ["tests/integration_test.py"]),
            ]
            results = []
            for name, args in commands:
                proc = subprocess.run([sys.executable, "-X", "utf8", *args], cwd=base,
                    env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45)
                logfile = self.output / f"{name}.log"
                logfile.write_text(proc.stdout + "\n" + proc.stderr, encoding="utf-8")
                actual = dict(exit_code=proc.returncode, log=logfile.name)
                self.check(name, 0, proc.returncode == 0, "exit 0", actual)
                results.append(dict(name=name, **actual))
            self.observations["legacy_tests"] = results

    def save(self):
        counts = Counter(c["status"] for c in self.checks)
        versions = {}
        for package in ["pandas", "numpy", "networkx", "streamlit", "plotly", "pyarrow", "scikit-learn", "pytest"]:
            try:
                versions[package] = importlib.metadata.version(package)
            except importlib.metadata.PackageNotFoundError:
                versions[package] = "NOT_INSTALLED"
        payload = dict(timestamp=datetime.now(timezone(timedelta(hours=8))).isoformat(),
            python=sys.version, packages=versions, summary=dict(counts),
            checks=self.checks, observations=self.observations)
        destination = self.output / "results.json"
        destination.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(f"\nResults: {destination}\nSummary: {dict(counts)}")
        return 1 if counts["FAIL"] else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ui", action="store_true")
    parser.add_argument("--rebuild", action="store_true")
    parser.add_argument("--legacy", action="store_true")
    parser.add_argument("--output", default="docs/audit_20261022")
    args = parser.parse_args()
    audit = Audit(ROOT / args.output)
    try:
        audit.run_core()
        if args.ui:
            audit.run_ui()
        if args.rebuild:
            audit.run_rebuild()
        if args.legacy:
            audit.run_legacy()
    except Exception as exc:
        import traceback
        audit.observations["audit_exception"] = traceback.format_exc()
        audit.check("audit_execution_complete", 10, False, "all selected checks execute", repr(exc))
    return audit.save()


if __name__ == "__main__":
    raise SystemExit(main())
