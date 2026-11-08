# Git 协作启动说明

本仓库包含当前行业系统及旧多因子系统的源码、测试、方案和必要小型输入。它是增强版继续开发的基线，不是 minimal/full 或增强版正式验收通过声明。历史验收报告中的成绩不是此次建仓重新测得的成绩。

## 阅读顺序

1. [项目进展与架构](方向一_项目进展与功能架构说明_20261103.md)。
2. [增强版完整设计](方向一_AI辅助行业研究系统_推荐增强版完整设计方案_20261102.md)。
3. [T01–T30双人任务](方向一_推荐增强版剩余任务与双人分工执行清单_20261103.md)。
4. [并行开发与合并流程](方向一_增强版双人并行开发与Git协作方案_20261108.md)。
5. 开始标注前读[详细步骤和存放规范](方向一_数据标注详细步骤规则与存放规范_20261105.md)。验收始终以 V2 冻结门禁为准。

## 克隆后的准备

用自己的 Python 3.11 环境安装 `requirements-industry.lock.txt`，不要复制别人的虚拟环境。安装需要网络，依赖锁不应自行变更。

```powershell
py -3.11 -m venv .venv-industry
& .\.venv-industry\Scripts\python.exe -m pip install -r requirements-industry.lock.txt
& .\.venv-industry\Scripts\python.exe -m pip check
```

原文、模型、冻结运行及部分大工作包不进入普通 Git。向项目所有者取得 `协作完整开发包_20261105_v2` 中的 **02_原文模型与验证快照.zip**，在本仓库根目录解压，保留内部 `data/industry/...` 路径。不必把包01的旧源码覆盖到 clone。外置资产版本与哈希见 [清单](协作外置资产清单.json)。不要将两个人的运行目录相互覆盖。

使用 `docs/协作本机验证配置.json`，其中 data_root 相对于此文件解析为本仓库的 `data/industry`。已有 verification 快照只用于查看；正式新构建应使用新 run_id 和实际冻结输入，不能迁移后修改历史快照配置或哈希来强行验收。

```powershell
& .\.venv-industry\Scripts\python.exe -m streamlit run app/industry_dashboard.py
```

侧栏填写本机实际数据目录 `<仓库>\data\industry` 和配置绝对路径 `<仓库>\docs\协作本机验证配置.json`，选择 `battery_offline_verify_001`。它是 verification，财务及人工审核缺口仍存在。旧指定演示 `demo_run_002` 保留在所有者原始环境，不因首次建仓自动替换。

## 修改与提交

从最新 main 开短期任务分支，指定路径提交，推送后由另一人检查 PR。公共接口先沟通；人工数据独立记录后专门汇总。不要直接改 main、强推、整仓覆盖或上传秘密/大资产。

`.gitattributes` 保留既有文件字节，以免换行转换破坏 SHA-256。Git commit 和项目 code_version 分别记录；本次忽略规则变化会产生新的源码身份，历史报告的源码身份仍然有效，不回写旧 run。

源码和外置包都应按课程协作范围使用；本地可读取不代表有权公开再分发。远程平台、仓库可见性及推送需另外落实。
