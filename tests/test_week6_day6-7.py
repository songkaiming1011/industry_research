"""
Week 6 Day 6-7: 可视化与报告生成测试
"""
import sys
sys.path.insert(0, '.')

from visualization.report_generator import PortfolioReportGenerator


def main():
    """主函数"""
    print("="*70)
    print("Week 6 Day 6-7: Visualization & Reporting")
    print("="*70)

    # 创建报告生成器
    generator = PortfolioReportGenerator(output_dir='results/week6')

    # 生成HTML报告
    print("\nStep 1: Generate HTML report")
    print("-"*70)
    html_path = generator.generate_html_report()
    print(f"\n✓ HTML report created: {html_path}")

    # 生成Markdown总结
    print("\nStep 2: Generate Markdown summary")
    print("-"*70)
    md_path = generator.generate_summary_markdown()
    print(f"\n✓ Markdown summary created: {md_path}")

    # 总结
    print("\n" + "="*70)
    print("Week 6 Day 6-7 Summary")
    print("="*70)

    print("\nCompleted tasks:")
    print("  [OK] HTML report generation")
    print("      - Interactive visualization")
    print("      - Analysis results integration")
    print("      - Beautiful CSS styling")

    print("\n  [OK] Markdown summary")
    print("      - Complete Week 6 summary")
    print("      - Key findings documentation")
    print("      - Next steps recommendation")

    print("\nGenerated files:")
    print(f"  - {html_path}")
    print(f"  - {md_path}")

    print("\nHow to view:")
    print("  1. Open HTML file in browser:")
    print(f"     - {html_path}")
    print("  2. Read Markdown summary:")
    print(f"     - {md_path}")

    print("\n" + "="*70)
    print("Week 6 Complete! ✅")
    print("="*70)

    print("\nWeek 6 achievements:")
    print("  ✓ Day 1-3: Advanced portfolio optimization")
    print("  ✓ Day 4-5: Parameter optimization & sensitivity analysis")
    print("  ✓ Day 6-7: Visualization & reporting")

    print("\nProject progress:")
    print("  ✓ Week 1: Environment + Data + Preprocessing (100%)")
    print("  ✓ Week 2: Factor calculation + Analysis (100%)")
    print("  ✓ Week 3: Backtest system (100%)")
    print("  ✓ Week 4: Basic strategy (100%)")
    print("  ✓ Week 5: Risk model (100%)")
    print("  ✓ Week 6: Advanced optimization (100%)")
    print("  ⏳ Week 7: Machine learning enhancement (0%)")
    print("  ⏳ Week 8: Integration & presentation (0%)")

    print("\n  Overall progress: 75% (6/8 weeks)")

    print("\nNext steps:")
    print("  Option 1: Continue with Week 7-8")
    print("    - Machine learning enhancement")
    print("    - Final integration")
    print("    - Time needed: 2-3 weeks")

    print("\n  Option 2: Prepare for submission (Recommended)")
    print("    - Document and README")
    print("    - Presentation slides")
    print("    - Practice demo")
    print("    - Time needed: 1 week")


if __name__ == '__main__':
    main()
