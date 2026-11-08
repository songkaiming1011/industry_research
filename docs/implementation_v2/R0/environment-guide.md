# R0 独立环境与回归操作

平台：Windows x64、Python 3.11。项目专用环境使用 `.venv-industry`，不启用 system-site-packages。`requirements-industry.txt` 是直接依赖清单；通过环境验证后生成的 `requirements-industry.lock.txt` 才是重放入口。

本次 PyPI 文件下载超时后使用清华 PyPI 镜像完成安装。安装日志、第二空环境的 `lock-install-report.json` 保存了实际包 URL 和归档哈希；没有从全局 site-packages 复制包。若本机访问默认源缓慢，可在安装命令中显式加 `--index-url https://pypi.tuna.tsinghua.edu.cn/simple`，包版本仍以锁文件为准。

```powershell
python -m venv .venv-industry
& .\.venv-industry\Scripts\python.exe -m pip install -r requirements-industry.lock.txt
& .\.venv-industry\Scripts\python.exe -m pip check
& .\.venv-industry\Scripts\python.exe -X utf8 scripts/verify_industry_r0.py --output docs/implementation_v2/R0/my_verification
```

`--output` 应指定一个全新的结果目录；工具拒绝覆盖已有 `results.json`。验证会复制源码和旧数据到临时目录，阻止网络连接、清除子进程环境凭据，再执行全量收集、离线测试、PIT、集成、旧 smoke 和旧首页 AppTest。原审计、原数据和原测试报告不会被覆盖。隔离副本沿用源码中的环境读取配置；仅基线仍有凭据常量时，才将该常量置空后执行。

直接运行离线测试：

```powershell
& .\.venv-industry\Scripts\python.exe -m pytest -m 'not online' -q
```

部分旧测试执行时会写入相对路径的结果文件，日常回归建议使用上述隔离工具。`scripts/test_system.py` 的十项检查是旧系统 smoke，不能替代行业系统的真实性和完整业务验收。

在线测试单独标记 `online`，覆盖 Tushare 连接、外部文本采集和旧语义模型准备。离线命令将明确列出未选中的 online 数量。未运行的 online 不计为通过；缺凭据时显式运行 online 会失败，不自动 skip。语义模型文件是否准备完成仍属于后续 R6 的独立门禁，安装 sentence-transformers 本身不能代替模型验收。

凭据仅由启动进程的 `TUSHARE_TOKEN`、`QWEN_API_KEY` 环境变量提供。`.env.example` 是说明文件，不自动读取 `.env`。程序不显示密钥、密钥前后缀，也不调用会写入用户目录令牌文件的 `ts.set_token()`。旧源码中出现过的凭据未验证有效性；如果仍有效，更换须由账户持有者完成，程序未执行撤销。

R0 仅修复行业脚本的导入副作用；图谱运行时可视化接口不匹配及其他行业业务缺陷按 R1–R10 的归属继续处理，不能因脚本可导入就关闭相关业务检查。
