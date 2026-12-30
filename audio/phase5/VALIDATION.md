# 5B · Do We Really Need More Judges?

建议副标题 *Budget-Aware Error Detection in LLM-Based Audio Caption Evaluation*。版本 v4-5B-size-v1。依据 [5A+ 预实验](PLUS_RESULTS.md) 新增，正式模型采集尚未启动。保留[原 H1–H3](../DESIGN.md)和[第五阶段四格对照](README.md)，不改模型、分组、提示词或数据划分。

## 正式集前固定的问题

**复核前 10% 时，第三位裁判是否会增加漏错？** 固定 M2 的最终答案。两人策略只要 M1 与 M2 不同就优先复核，三人策略只要三人有分歧就优先复核。主要新增指标为三人减两人的每百对漏错数，正值有利于两人。报告配对 95% 区间，跨零视为方向未确定。20% 为敏感性分析。仅当两个预算的方向与区间均有支持时，才讨论稳定的方向反转。不挑选最有利的预算。

- 正式集 1,291 对、483 段音频。每个顺序分别按预算向下取整，10% 取 129，20% 取 258。边界同分按均匀抽取的期望处理。合并两个顺序的漏错，除以两倍候选对数并乘 100。假设人工复核能修正所有命中，未测真人纠正率。
- 按来源分层、有放回抽整段音频，保留该段全部候选、顺序和策略，每次重算名额，2,000 次分位数区间。输出合并、两个来源及人工四票一致子集。分层结果和 1% 至 50% 曲线均为探索性。
- 三个模型各自作答时比较随机复核、两种辅助裁判和三人分歧，再列 F 多数决，共 13 个策略。`M2_with_M1` 对应 5A+ 的 `M2_M12`。`counts_by_order` 每行依次为候选数、初始错误、报警数、报警命中数。用三人减两人的新增命中和新增报警核对 M3 的增量。检查其他组合及 M3 的 AA/BB。结论限于该面板和报警规则。
- 正式集用固定预实验 P。禁止跨折拼接 P_LOO 或 blend 分数作确认性结论。直接报告服务用量，假设成本与真实费用分开。所有分析复用同一采集，不补投票。

## 在实验机执行

保留原 ICME_AUDIO_HOME、v4 账本和本地模型配置。仓库根目录安全快进后执行以下命令。

```powershell
git rev-parse HEAD
Set-Location audio
python -m unittest -v
python run.py plan
python run.py status pilot --run-id v4
python run.py status test --run-id v4
```

核对 pilot 为 2400/2400，模型版本与路由、缓存、M2 的输出上限及计费，按[决策记录](../DECISION.md)在本地写下代码版本和未确认项。若已有正式记录，先核对版本及历史尝试，禁止覆盖重跑。缺少授权总预算、配置不匹配或用量风险不可控时，只回传预检结果。不要自动换模型或追加额度。

**仅在正式调用已有明确授权后采集。** 需要 30,984 个有效回答，失败和重试占用预算。`$remaining` 为批准的正式尝试总上限扣除已发生的正式尝试。单次进程上限不会跨次自动累计。若有效回答已齐，跳过采集命令。

```powershell
python run.py run test --live --run-id v4 --max-requests $remaining --workers 3 --rpm 60
python run.py status test --run-id v4
```

**仅在 valid=30984/30984 后出报告。** 先运行原报告生成逐对文件，再运行两份离线分析。中断后只检查完成状态，不能凭部分结果改策略。

```powershell
$base = if ($env:ICME_AUDIO_HOME) { $env:ICME_AUDIO_HOME } else { Join-Path $HOME ".icme-audio" }
$stamp = Get-Date -Format yyyyMMdd-HHmmss
python run.py report test --run-id v4 --bootstrap 2000
python phase5/offline.py --phase test --out (Join-Path $base "live/v4/phase5-test-$stamp.json")
python phase5/validate.py --out (Join-Path $base "live/v4/size-test-$stamp.json")
```

回传脱敏中文汇总，列出有效数、失败次数、用量、原 H1–H3、P+E 与 P+C、两人与三人 10% 和 20% 的漏错及配对区间、各辅助组合、来源差异和位置偏置。保留真实数据、配置和原始报告在本机。
