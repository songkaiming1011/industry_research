"""Write the phase report only after all recorded real checks have actually finished."""
from datetime import datetime
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
from industry_core.run_context import read_json, code_manifest, file_hash
from industry_core.run_view import RunView
from industry_core.date_policy import SHANGHAI


def main():
    finished = read_json(OUT / 'closeout03_result.json')
    if not finished['passed']:
        raise RuntimeError('Cannot write a passed real-data conclusion from a failed task')
    regression = read_json(OUT / 'exit_verification_final/results.json')
    frozen = read_json(OUT / 'source_manifest_frozen.json')
    helpers = read_json(OUT / 'retry02_helpers_manifest.json')
    if any(file_hash(OUT / r['path']) != r['sha256'] for r in helpers['files']):
        raise RuntimeError('Runtime evidence helpers changed since retry launch')
    remaining_helpers = read_json(OUT / 'closeout03_helpers_manifest.json')
    if any(file_hash(OUT / r['path']) != r['sha256'] for r in remaining_helpers['files']):
        raise RuntimeError('Remaining-work helpers changed since launch')
    if not regression['passed'] or code_manifest(ROOT) != frozen:
        raise RuntimeError('Frozen tested source changed')
    view = RunView(ROOT / 'data/industry', finished['main_run'])
    delivery = read_json(OUT / 'retry02_delivery_checks.json')
    policies = read_json(OUT / 'retry02_policy_checks.json')
    ui = read_json(OUT / 'retry02_ui_outputs/results.json')
    comparison = read_json(OUT / 'closeout03_comparison.json')
    performance = read_json(OUT / 'closeout03_performance_samples.json')
    credentials = read_json(OUT / 'closeout03_credential_scan.json')
    if not all(x['passed'] for x in (delivery, policies, ui, comparison, credentials)):
        raise RuntimeError('Some delivery checks failed')
    model = read_json(OUT / 'network/model_origin_verification.json')
    acceptance = view.payload('evaluation/acceptance.json')
    packet = view.payload('evaluation/question_answers.json')
    judgements = view.payload('evaluation/question_answer_judgements.json')
    report = view.payload('reports/report.json')
    minimal = read_json(OUT / 'retry02_audit_minimal_gaps.json')
    full = read_json(OUT / 'retry02_audit_full_gaps.json')
    summary = regression['offline_test_summary']
    chunks = len(view.payload('processed/chunks.json'))
    checks = lambda r: len(r['checks'])
    count = lambda x: len(view.payload('processed/' + x + '.json'))
    graph = view.payload('graphs/graph.json')
    common = acceptance['gates'].get('common_comparable_metrics', {})
    commands = []
    for path in sorted(OUT.glob('*.json')):
        data = read_json(path)
        if isinstance(data, dict) and isinstance(data.get('command'), list) and 'exit_code' in data:
            commands.append({'record': path.name, **data})
    with (OUT / 'command_inventory.json').open('x', encoding='utf-8') as stream:
        json.dump(commands, stream, ensure_ascii=False, indent=1)
    changed = '\n'.join('- `' + n + '`' for n in delivery['changed_source'] + delivery['added_source'])
    command_table = '\n'.join(f"| [{r['record']}]({r['record']}) | {r['exit_code']} | {r.get('elapsed_seconds', '见记录')} |" for r in commands)
    warm = performance['warm_statistics']
    performance_lines = '\n'.join(f"- {key}：n={v['n']}，p95={v['p95_seconds']:.4f} 秒，参考预算 {v['budget_seconds']} 秒。" for key, v in warm.items())
    cold = '/'.join(f"{r['initialization_seconds']:.3f}" for r in performance['cold'])
    text = f'''# 核心闭环补充实施与验收报告

记录时间：{datetime.now(SHANGHAI).isoformat()}。依据原详细方案、原实施方案、修复 V2 §5–9/§12，以及《R1–R10未完成事项与后续执行方案》的 G04/G08/G09/G10/G13/G16。用户明确优先核心闭环，LLM增强和附加界面暂缓；本轮获准官方核查、合法公开原文下载和固定模型原站元数据核对。截止日仍未确认，只作 verification。

## 1. 结论与边界

代码与夹具、真实 verification 离线链路分别通过；minimal/full、在线实测、人工业务验收和整体最终验收仍未完成。

- 最终源码 `{frozen['code_version']}`。隔离禁网回归 {summary['tests']} 项通过，失败/错误/skip 均0；{regression['online']['count']}项online未执行，旧系统与首页检查通过。
- `{finished['main_run']}` 与空输出重建 `{finished['clean_run']}` 均十阶段成功、退出0、verification/completed。重建使用既有按锁文件安装的 `.venv-industry-r10`，本轮重新核对所有锁版本与 pip check，未声称又新建或重装环境。
- 真实产物 {checks(delivery)}项、政策行为 {checks(policies)}项、禁网AppTest {checks(ui)}项、两根输出重建一致性 {checks(comparison)}项通过；尾阶段前置{read_json(OUT / 'retry02_prefix_preservation.json')['files']}文件哈希保持一致。
- 真实来源 {delivery['sources']}、片段 {chunks}、图节点 {len(graph['nodes'])}、候选关系 {delivery['relations']}、事件 {delivery['events']}。财务事实/核实值/人工批准关系仍 {delivery['metrics']}/{delivery['verified_metrics']}/{delivery['human_approved_relations']}；不以新增政策中的目标数值填公司财务。
- 独立验收20问实际逐题作答，真实人工裁决 {judgements['judged_questions']}，资料不足误答率 `{judgements['no_answer_false_answer_rate']}`（N/A）；未标注检索/抽取/财务质量保持未评估。
- minimal/full只读审计分别退出1，缺口 {len(minimal['gaps'])}/{len(full['gaps'])} 项；没有升级旧 verification 的 profile。

## 2. 主要修复与文件

1. 验收问题集原先只用于检索打分，回答裁决主要对应固定12问。本轮新增真实逐题离线实验，绑定完整问题/标签版本、范围、源/执行代码、语料与产物、逐题和整体回答哈希；尾阶段重放并消费完全匹配的真人裁决。
2. 来源类型过滤原先主要约束文本。本轮同时约束结构化关系的全部支持、指标来源和计算器输入；扩大检索的风险分支仍受相同限制。公司和截止日只能收紧，缺证据返回不足。
3. 同公司跨期间比较不再错误要求第二家公司。同比/环比问答通过统一计算器、公式与所有输入生成 Claim，再由唯一校验入口重算；未知 transform、错误公式/比较措辞拒绝。零负基数、异号及不相邻季度保留失败或不可比原因。真实财务仍0，这部分有值行为仅夹具通过。
4. HTML使用冻结的唯一正文选择器，缺失/多匹配/非法选择器拒绝，无全站回退；处理标题后span正文和外层布局表格。新parser版本 `real-local-v2.2-html-scope`，旧配置仍为v2.1。
5. 未有真人检查时，“无未解决关键错误”不再空集合通过；值为null、门禁失败。validate阶段自身核对冻结源码，防止变更代码后发布旧结果。

变更/新增运行代码、配置与测试：

{changed}

新资料清单/词典为 `battery_sources_core_v2.json` / `battery_entities_core_v2.json`，既有25份清单和旧字典没有覆盖。登记器在新注册表版本中追加8项；旧条目逐项保持一致。原始源码清单/修改前副本见本目录 `baseline_source_manifest.json`、`before/`。

## 3. 官方资料与模型核验

8项政策正文实际归档、解析并进入真实全链路。另1项GB38031-2025仅官方元数据，正文未取得，不计正文来源；截止日应为计划/尚未生效，未使用当前页面状态或2026英文版。合计33份独立来源，距full50还差17；协会、上游/供应商结构仍未齐。
政策词典的精确别名和规则仍可能漏召回；新增来源不等于每份都抽取到事件/影响关系，更不等于影响已确认。真实关系和事件只记录实际规则输出，召回质量待独立人工标注，不用目标数量倒推或补造。
本轮实际仍为110条候选边、56个事件，新增政策没有产生新的AFFECTS候选或事件；政策影响图谱/事件这部分仅代码和夹具通过，真实增量未产出，不能记为政策业务闭环完成。事件规则要求日期、触发词和主体同句等条件，词典还可能漏掉正文短标题；后续应以独立标注样本评估和改进，不通过自动补边/改已审凑数。
独立行业政策正文检索验证的是无公司过滤、指定policy来源类型的后端路径；现工作台问答仍按所选公司过滤，不把无公司归属的背景资料自动算成某公司事实。本轮AppTest不是新增政策问答入口或政策影响语义质量的验收，附加界面按用户意见暂缓。

完整来源、公开日/成文日差异、正文范围、请求失败及许可限制见 [官方核查与补采记录](network/官方核查与补采记录.md)、[登记与哈希](network/policy_registration.json)。工信部403不绕过；商务部法规库明确禁止自动采集，发现后停止该站后续抓取；能源局DOC仅归档，不冒称已解析。能源指导意见转载页面日期矛盾采用较晚元数据日期；税务2026页面排除，采用财政部2023公开版本。

固定模型revision `{model['revision']}` 的11文件与原站对象哈希/大小一致，证据见 [原站对照](network/model_origin_verification.json)。LFS权重用SHA256，10个普通文件用Git blob SHA1，并保存本地SHA256；未下载权重、未修改模型/历史镜像清单。该结论只覆盖检查的固定版本及11文件。

## 4. 命令、退出码与实际证据

所有封装命令的完整参数、耗时与退出码见 [命令清单](command_inventory.json)，日志同名 `.log`。以下包含开发失败记录，不相加或隐去：

| 原始命令记录 | 退出码 | 秒 |
|---|---:|---:|
{command_table}

`article_scope03`退出4为命令引用了不存在的测试文件；后续正确路径30项通过。政策登记前三次退出1的具体原因见联网记录，第4次成功。早期同比样例失败来自测试把目录 canonical CNY/单位换算写错，修正夹具后95项通过；保留失败日志，未削弱正式数值断言。最终581项全量结果覆盖最终代码，不能用早期525项替代。

旧25来源固定语料的20问最终代码重放也退出0；`same_corpus_question_fix.json` 记录 acc_006 从错误的“两家公司”条件恢复为财务资料不足，没有编造数值。新replay入口的2040截止日注入按预期退出2、结果目录未创建，旧快照完整性核对通过（`future_cutoff_rejection_checks.json`）；该非零是必要拒绝成功，不是待消除的构建失败。

首次两份001运行在index中途以1073807364外部终止，日志及building目录保留。S4U任务登记被系统拒绝（0x80070005），保留失败记录，未索取密码或改用管理员权限。重建任务 `IndustryV2_CoreClosure_20261028_Retry02_ConsoleFree` 已发布主快照；其辅助驱动随后因政策结果与命令记录文件同名发生KeyError，`retry02_result.json`保留passed=false。政策54项检查本身退出0，不伪改该驱动失败记录。

后续Closeout02已改用独立.command.json并完成20问（程序退出0），但无控制台包装器输出处理使其退出120，驱动严格停止，closeout02_result.json也保留失败。最终任务 `IndustryV2_CoreClosure_Closeout03_ConsoleFree` 显式将包装器stdout/stderr绑定.driver.log，在同一原生环境验证程序/包装器均退出0，再核对前次20问的全部文件哈希、运行和执行版本；随后另建全新closeout03_clean_data完成干净重建及其余检查。没有忽略或改写包装器非零结果。

这些任务均为用户批准的当前用户Limited、Interactive、pythonw无控制台、一次性、3小时上限任务；直接子进程无控制台/独立进程组，仍要求保持系统登录，不声称抵抗所有外部终止。只执行本地构建/检查，不做联网下载。里程碑见retry02/closeout02/closeout03_milestones.jsonl，最终汇总以新的 `closeout03_result.json` 为准；不覆写旧结果。主快照全目录摘要在补充检查前后相同，见 `closeout03_main_preservation.json`。用户指定演示仍为 `demo_run_002`。

## 5. 退出条件逐项核对

| 条件 | 状态 / 证据范围 |
|---|---|
| 逐题公司/来源/截止对文本与结构化输入均生效 | 夹具通过；真实20问重放，来源受限政策检索与原文定位通过；相关性正确率未标注 |
| 回答裁决绑定真实问题与回答，而非固定问答冒用 | 夹具有效记录/错哈希拒绝通过；真实包20问生成，裁决0、误答率N/A |
| 同比/环比、同公司跨年、缺失/异常基数 | 合成夹具有值通过；真实财务0，不声明真实比较已验收 |
| HTML正文隔离与原文定位 | 夹具通过；8项真实政策及HTML首尾片段定位回查通过 |
| 原站模型固定版本核验 | 真实11文件通过；不修改模型、不把其他版本算入 |
| 新代码完整离线构建/尾阶段/发布 | 真实两个全新verification运行通过，前置产物未修改 |
| 页面七页、下钻、持久下载、清理状态 | 真实禁网AppTest通过；不算真实浏览器人工检查 |
| 旧系统/凭据/历史审计/门禁/锁文件 | 隔离回归及交付校验通过；受限扫描 {credentials['files_scanned']}文件无发现，不作通用安全认证 |
| minimal/full、人工输入、全模式/最终交付 | 未完成；实际缺口列表见只读审计JSON；在线、人工浏览器、两人报告评价与15分钟演示未执行 |

## 6. 性能与范围

冷启动n={len(performance['cold'])}，定义为新Python进程，未清除操作系统磁盘缓存；初始化秒数 {cold}。热态每项n=20：

{performance_lines}

实测语料{delivery['sources']}文档/{chunks}片段/0财务事实，与V2参考约50文档/300–800片段不同；不删真实片段凑规模，也不宣称真实有值财务业务或正式资料规模性能已验收。冷启动没有冻结数值门槛，不编造“达标”。

## 7. 未完成项与下一步

1. 截止日/研究范围仍待用户确认。当前全部新结果只作verification，不影响用户指定的旧演示快照。
2. 需要真实人员核对登记五公司财务、逐条批准关系（minimal≥10、full≥30）；真实数值0，不能关闭六项共同指标及数字检查门禁。
3. 开发/独立验收/抽取标签、回答裁决、两名报告评价、真实浏览器检查及15分钟演示仍待实际人员。工具/模板/机器passed不代替真人语义评价。操作见 [问题作答与人工裁决指南](问题作答与人工裁决操作指南.md)。
   回答误答率等未在冻结配置中的新增数值阈值仍待确认和版本化；本轮没有擅改阈值，也没有将其描述成已由现有full门禁强制。
4. full来源仍差17且结构不足；GB标准技术正文仍缺。进一步联网补采应另列范围并取得同意，不能把本次9项授权扩展为无限采集。
5. 真实云端调用未执行，凭据不在对话收集；单独同意后由账户持有者配置环境并运行已有online测试。LLM增强与附加界面按用户意见暂缓，不记作已实现。
6. 实际输入齐备后另建minimal/full运行，完成report→真人评审→冻结accept；失败保持非零。当前没有正式profile通过，因此不宣称R1–R10整体开发与最终业务验收完成。
'''
    with (OUT / '核心闭环补充实施与验收报告.md').open('x', encoding='utf-8') as stream:
        stream.write(text)
    closeout = {'scope': 'core_closure_verification_only', 'source': frozen['code_version'],
                'code_and_offline_checks_passed': True, 'overall_final_acceptance_completed': False,
                'main_run': finished['main_run'], 'clean_run': finished['clean_run'], 'demo_run_unchanged': 'demo_run_002',
                'offline_tests': summary, 'online': regression['online'], 'sources': delivery['sources'], 'chunks': chunks,
                'policy_bodies_added': 8, 'standard_body_obtained': False, 'model_official_files_matched': len(model['files']),
                'metrics': delivery['metrics'], 'verified_metrics': delivery['verified_metrics'],
                'human_approved_relations': delivery['human_approved_relations'], 'human_judged_answers': judgements['judged_questions'],
                'no_answer_false_answer_rate': judgements['no_answer_false_answer_rate'], 'cutoff_confirmed': False,
                'minimal_gaps': minimal['gaps'], 'full_gaps': full['gaps'],
                'optional_features': 'LLM_enhancement_and_additional_UI_deferred_by_user',
                'pending': ['cutoff_and_scope_confirmation', 'real_financial_registration_and_human_verification',
                            'human_relation_approval', 'independent_gold_and_extraction_labels', 'human_answer_judgements',
                            'two_independent_report_reviews', 'human_browser_and_15_minute_demo',
                            '17_more_independent_sources_and_structure', 'standard_technical_body', 'policy_relation_event_recall_evaluation',
                            'separately_authorized_cloud_test', 'new_quality_threshold_version_decision', 'minimal_full_builds'],
                'report': '核心闭环补充实施与验收报告.md'}
    with (OUT / 'closeout.json').open('x', encoding='utf-8') as stream:
        json.dump(closeout, stream, ensure_ascii=False, indent=1)
    notes = f'''\n\n## 核心闭环后续进度（{datetime.now(SHANGHAI).date().isoformat()}）

见 [补充实施与验收报告](core_closure_20261028/核心闭环补充实施与验收报告.md)、[问题作答与人工裁决指南](core_closure_20261028/问题作答与人工裁决操作指南.md)。本轮用户允许9项政策/标准官方核查及合法公开原文下载、固定模型11文件原站元数据比对；优先核心闭环，LLM增强/附加界面暂缓。

| 关联阶段 | 本轮实际进展与边界 |
|---|---|
| R2 / R3 | 新清单8项政策正文接入，合计33独立来源、{chunks}片段；标准仅元数据不算正文。候选边仍110、事件56，新政策未产生新的AFFECTS/事件；政策影响业务闭环不宣称完成 |
| R5 / R7 | 同公司跨期、同比/环比问答及统一Claim重算夹具通过；真实财务仍0。按每题公司/来源/截止执行独立20问，裁决绑定逐题回答哈希；未标注质量仍未评估 |
| R6 | 固定模型11文件与原站对象哈希/大小一致；未替换模型。来源类型过滤同时约束文本、关系支持和财务输入；检索质量待真实标签 |
| R9 / R10 | {summary['tests']}项禁网隔离回归通过、4项online未执行；{finished['main_run']} / {finished['clean_run']} 十阶段verification completed，{checks(delivery)}项产物、{checks(policies)}项政策行为、{checks(ui)}项禁网AppTest、{checks(comparison)}项重建一致性通过。真实浏览器不算已验 |

minimal/full只读审计分别退出1、{len(minimal['gaps'])}/{len(full['gaps'])}项缺口。截止日未确认、真实财务/批准关系/人工标签和评价仍缺，full至少还差17来源；新增质量数值阈值待确认/版本化。用户指定演示demo_run_002保留。本轮不是正式profile或整体最终验收通过。
'''
    backups = read_json(OUT / 'before/document_checkpoint_closeout02.json')
    if any(file_hash(ROOT / r['path']) != r['sha256'] for r in backups):
        raise RuntimeError('Progress documents changed since backup; review before appending')
    with (ROOT / 'docs/implementation_v2/README.md').open('a', encoding='utf-8') as stream:
        stream.write(notes)
    followup = f'''\n\n## 9. 核心闭环补充执行更新（{datetime.now(SHANGHAI).date().isoformat()}）

历史编制判断与第8节原样保留；本轮最新结果见 [补充实施与验收报告](implementation_v2/core_closure_20261028/核心闭环补充实施与验收报告.md)。用户已准9项官方核查/合法公开原文下载及固定模型元数据对照，并选择优先核心闭环、LLM增强与附加界面暂缓。

G04取得8项政策正文，33独立来源、{chunks}片段；GB标准仅元数据，不计正文，full仍差17来源且结构不齐。新政策没有新增AFFECTS/事件，规则及词典召回待标注，不宣称政策影响业务闭环完成。G08/G09/G10新增真正逐题、按公司/来源/截止范围的离线作答与精确哈希裁决消费；未标注或无裁决时N/A。G13固定模型11文件原站对象哈希/大小比对通过，未下载/替换权重。同比/环比及同公司跨期问答的有值行为仅夹具通过。

最终{summary['tests']}项隔离离线回归通过，4项online未执行；{finished['main_run']}与空输出{finished['clean_run']}均十阶段verification completed，{checks(delivery)}/{checks(policies)}/{checks(ui)}/{checks(comparison)}项产物/政策行为/AppTest/重建一致性通过。minimal/full审计非零、{len(minimal['gaps'])}/{len(full['gaps'])}项缺口；截止日仍未确认，真实财务/关系批准/标签/评价/浏览器和15分钟演示未补。正式规模性能和minimal/full新运行依赖这些输入；未冻结的新质量数值阈值仍须确认。本轮不改旧演示demo_run_002，不关闭整体最终验收。详见 [裁决操作指南](implementation_v2/core_closure_20261028/问题作答与人工裁决操作指南.md)。
'''
    with (ROOT / 'docs/方向一_R1-R10未完成事项与后续执行方案_20261028.md').open('a', encoding='utf-8') as stream:
        stream.write(followup)
    print('Final report written after actual checks')


if __name__ == '__main__': main()
