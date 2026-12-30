# 给另一台电脑上的 Codex

## 当前任务 · 5B 正式验证

[5A+ 结果](phase5/PLUS_RESULTS.md) · [5B 执行方案](phase5/VALIDATION.md)

> 同步 main，按 audio/phase5/VALIDATION.md 执行 5B。保留 v4，先预检，仅在正式请求总预算已获批准且配置核对通过后启动或续跑。完成后生成三份报告并回传中文脱敏汇总，否则只报预检结果。

## 5A+ 已完成，以下供复现

[5A 实验机报告](phase5/RESULTS.md) · [5A+ 方案和命令](phase5/PLUS.md)

```text
在 zhanm-ai/multi-model-consensus 仓库保留本地修改与 v4 记录，安全快进同步 main。阅读 audio/phase5/RESULTS.md 与 PLUS.md。只执行 PLUS.md 的离线命令，运行单元测试和 python phase5/plus.py，输出新文件到本机运行目录。缺少原始文件时列出缺项，禁止补造数据、调用模型或启动 5B。
先逐顺序核验 D2、D1、D3、U 的错数和总数及 10% 截止边界。再按 PLUS.md 最后一节回传中文脱敏汇总，特别比较仅用 M2、加入 M1、再加入 M3 时的每百对漏错。注明留一排序局限、假设计费单位、未运行正式集。保留原始文件在本地。
```

## 第五阶段 5A 已完成，以下仅供复现

[文献与 ICME 判断](phase5/LITERATURE.md) · [第四阶段实测](phase4/RESULTS.md) · [第五阶段设计与命令](phase5/README.md)

复制本段给保有 v4 数据的实验机。5B 是后续计划，本轮不启动。

```text
请在 zhanm-ai/multi-model-consensus 中仅完成 5A 离线分析。保留已有运行目录和全部真实记录。检查工作区，确保可以安全快进后用 git pull --ff-only 同步 main。ZIP 用户解压到新目录。先读 audio/phase4/RESULTS.md 和 audio/phase5/README.md。
不要调用模型、重跑采集、启动正式 test、调整任何模型或用模拟结果代替真实数据。保持原 ICME_AUDIO_HOME。若缺少固定数据、manifest 或 v4 的 pilot/pairs.jsonl，列明缺项，停止真实结果分析。
在仓库根目录运行 python audio/phase4/phase4_offline.py，核对 29 次展示错误和八种策略。进入 audio 目录，执行 python -m unittest -v，按第五阶段方案第 6 节运行 python phase5/offline.py --phase pilot --out <本机运行目录下新文件>。默认 2,000 次重采样。
只回传中文脱敏汇总。列出四格错误/总数、冻结分数、10% 和 20% 召回及命中、tier 与 F 和 M2_dissent 的差、P+E 相对 P+C/P/P+swap/P+lex/P+sub 的配对差及区间，每 100 对多找到的错误数。给出两个交叉区块、G 与区间、非零音频数、F 全票的报警交叉表、M3 展示位、去掉 M3 的共同错变化。比较两来源、对侧来源校准、人工全票子集的方向。标明哪些结果有预实验内校准偏差。
请在本地存档，记录版本与未知的服务端限制。勿上传原始记录、配置、路径、密钥、端点或数据库。本轮到此结束，不执行 5B。
```

## 第四阶段 · 已完成，以下供复现

在实验机仓库根目录运行以下命令。详见[第四阶段说明与可复制任务](phase4/README.md)。

```powershell
git pull --ff-only
python audio/phase4/phase4_offline.py --bounds
python audio/phase4/phase4_offline.py
```

先核对 F 的 29 次错误展示，再比较三级复核、去除 M3 的敏感性和全票样本的误报。第一条 Python 命令只做汇总推算，第二条需要本地 v4 逐条投票。不要启动正式集或上传原始记录。

## 第三阶段 · 已完成，以下供复现

v4 的 100 对预实验已完成。先在实验机更新项目。以下命令均在仓库根目录执行。使用 ZIP 的电脑解压到新目录，跳过 Git 命令，保留旧运行目录和本地配置。

```powershell
git pull --ff-only
python pilot_audit.py --summary
python pilot_audit.py
```

第一条 Python 命令只检查 [汇总快照](progress/v4_summary.json)。第二条默认读取 `~/.icme-audio/live/v4/pilot/pairs.jsonl`，并在有数据库时以只读方式核查 v4 用量和 v3 同序重复性。若设置过 `ICME_AUDIO_HOME`，继续使用原目录。可以显式传入路径。

```powershell
python pilot_audit.py "$HOME/.icme-audio/live/v4/pilot/pairs.jsonl" --previous "$HOME/.icme-audio/live/v3/results.sqlite" --draws 2000
```

没有逐条文件时只能核对汇总。缺少 v3 时会跳过跨轮重复性检查。脚本输出中的 AA、BB 分别表示交换候选后仍点选展示位置 A、B。C、E、F 三行显示这些组中 M3 的单独选择。数据表的 37 次翻转不能直接区分固定选位与采样波动。

**可直接发给实验机上的 Codex**

```text
在 zhanm-ai/multi-model-consensus 仓库根目录检查本地修改，保留所有运行记录，用 git pull --ff-only 同步 main。阅读 audio/progress/README.md、RESEARCH.md 和 audio/DESIGN.md。
本轮只做离线分析。不要调用模型，不启动 test，不更换配置，不重复采集 pilot。
依次执行 python pilot_audit.py --summary 和 python pilot_audit.py。检查 v4 的 pairs.jsonl、v4 和 v3 的 results.sqlite 是否可用，缺失时列明受限项，勿用模拟记录替代。
记录 M3 的 AA、BB、同序重复变化及对应覆盖数。逐例检查 C 到 E 的全票错误变化和各模型改票。核对 F_swap、M2_dissent、F+C、F+E 在 10% 和 20% 的复核效果及配对区间。
核查 M2 上报的输出量，分清请求设置和服务返回。只读已授权的本地记录，无法核实的路由或计费信息标为待确认。
把中文诊断结果保存在本机运行目录。给出保留 v4 或另开编号的理由。不要发送密钥、地址、路径、逐条投票或数据库。只返回脱敏汇总，不推送运行产物。
```

## 附录 · 从头复现

以下模板仅用于另行决定开展一次新实验时。不要在已有真实运行的目录复用旧编号。按 [运行手册](README.md) 设置模型，使用经确认的调用上限。

```text
请在 zhanm-ai/multi-model-consensus 当前 main 版本执行 audio 目录的 ICME 音频描述预实验。
先读 audio/README.md、audio/DESIGN.md 和 audio/DECISION.md。保留原有 ASR 资料。
所有 python run.py 命令均从 audio 中运行。先检查 Python 版本和已有运行编号，保留已有结果。
执行 prepare、plan、probe、python -m unittest -v。确认 100 对预实验、1291 对正式样本且按音频隔离。
先用 --mock 完成预实验流程，检查模拟报告，不能把模拟结果报成真实模型结果。
在本机用 models.example.json 建立 models.json。若已有配置，先核对，勿覆盖。需要三个不同的可用文本模型 ID 和完整 Chat Completions URL。
只使用本机已授权的 API 环境变量或我本人在交互终端隐藏输入的密钥。不要查找其他应用的凭据，不要打印、转存或让我把密钥贴进聊天。若没有可用接口，完成离线工作后说明缺哪些非敏感配置。
只有已明确真实请求预算时才开始调用，包含 smoke、失败和重试。以新编号如 --run-id v5 先做 smoke，最多 6 次、并发 1、重试 0。确认每个位置 2 票和三个不同模型身份。路由相同、实际模型不明或计费异常时先停下。
正常情况下再运行 pilot，沿用相同 --run-id，默认总速率每分钟 60 次、并发 3。服务限额更低时相应下调。失败也算次数，累计不要超过预算。未完成时给出还缺多少及原因，勿自动追加额度。
仅在 valid=2400/2400 后生成 pilot 报告。请汇总实际请求数、失败率、token、C 与 E 全票错误率差和准确率差、E 对 F、改对和改坏数量、复核 10% 时 F+C 与 F+E 的召回率。
将预实验报告和六个 CSV 打包到本地并告诉我路径，按 DECISION.md 记录继续或暂停的建议。
本轮到预实验结束。暂不运行 test、不修改正式协议、不向 GitHub 上传本地配置、数据、密钥或输出。
```

正式阶段单独下达。确认预实验决策、实际计费和模型路由后，再使用下面这段。

```text
继续同一仓库 audio 目录中已完成预实验的冻结配置。核对同一代码版本、模型 ID、--run-id、数据路径和本地决策记录。
先查 test 现有记录。正式集目标是 30984 个有效回答。按单独确认的预算扣除已有尝试和失败重试，按剩余额度设置本次 --max-requests。只补缺失并保留数据库，不能改配置混跑。
完成后执行 python run.py report test，按 DESIGN.md 分开报告主比较、准确率损失、复核收益、来源分层、置信区间与局限。若额度用尽尚未完整，返回缺失数和下一条续跑命令。只在本地打包报告与六个 CSV。
```
