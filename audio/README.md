# 在另一台电脑运行音频描述评测

**5A+ 已归档。** [5A+ 汇总](phase5/PLUS_RESULTS.md) · [相关工作](phase5/LITERATURE.md) · [5B 预检与正式验证](phase5/VALIDATION.md)。已有 v4 的电脑按 5B 文档执行。

**已有 v4 的电脑先看 [离线复核](HANDOFF.md)，无需重跑预实验。** 在本目录执行 `python ../pilot_audit.py --summary` 核对 [进度报告](progress/README.md)。执行 `python ../pilot_audit.py` 可进一步读取实验机上的逐条记录。下文仅供从头复现，示例编号 v1 与已完成的 v4 相互独立。

新实验先做 6 次接口检查，再做 100 对预实验。先看预实验的错误分布、模型身份和实际消耗，再决定是否跑 1,291 对正式实验。两阶段共需 33,384 个有效回答，6 次检查已包含在内。默认不发起付费请求。

[研究假设和实验设计](DESIGN.md) · [给另一台电脑上的 Codex](HANDOFF.md) · [三模型配置模板](models.example.json) · [返回仓库](../README.md)

需要 Python 3.8 或更高版本，只用标准库。已在 Windows、Python 3.8 上验证。无需 GPU、pip 安装、音频文件或模型训练。以下命令在 **audio 目录** 执行。macOS 和 Linux 如只有 `python3`，将命令里的 `python` 换成 `python3`。

## 1. 取得代码和数据

在已登录 GitHub 且有仓库权限的电脑打开终端。首次克隆执行以下命令。

```powershell
git clone https://github.com/zhanm-ai/multi-model-consensus.git
cd multi-model-consensus/audio
python --version
python run.py prepare
python run.py plan
python run.py probe
python -m unittest -v
```

已克隆的电脑在仓库根目录执行 `git pull --ff-only` 后进入 `audio`。没有配置 Git 的电脑也可从 GitHub 的 **Code → Download ZIP** 下载并解压，打开其中的 `audio` 目录，再从 `python --version` 开始。

`prepare` 只下载两份固定版本的公开 JSON，校验 SHA-256。数据和结果默认都放在当前用户主目录下的 `.icme-audio`，绝对路径会打印在终端。要换盘，先在 PowerShell 执行 `$env:ICME_AUDIO_HOME="D:\icme-audio"`，以后每次启动新终端都用同一路径。请使用本地磁盘。

检查 `plan` 的末尾。`probe` 会复算简单词汇基线，应看到 `pairs=1575`、`any_flip=607`、`unanimous_flip=218` 对应的字典字段。单元测试会在本机临时启动一个回环 HTTP 服务，模拟错误与恢复，无需外部模型。

|阶段|音频|候选对|有效请求|合计 60 请求/分钟的理论下限|
|---|---:|---:|---:|---:|
|smoke 接口检查|1|1|6|约 6 秒|
|pilot 预实验，含 smoke|100|100|2,400|40 分钟|
|test 正式实验|483|1,291|30,984|约 8 小时 36 分钟|

每个阶段只运行一次即可，网络延迟、并发和限流会拉长时间。请求上限按调用次数控制，无法直接限制供应商计费金额。

**网络无法访问 GitHub Raw 时**，在联网电脑下载原始 [clotho_eval.json](https://raw.githubusercontent.com/blmoistawinde/fense/2712460c70eed97d3ea13a795a49a4ccaf1e081c/dataset/clotho_eval.json) 和 [audiocaps_eval.json](https://raw.githubusercontent.com/blmoistawinde/fense/2712460c70eed97d3ea13a795a49a4ccaf1e081c/dataset/audiocaps_eval.json)，或直接复制已校验的 `.icme-audio/data` 目录。保持文件名、字节和换行不变。执行 `python run.py prepare --from-dir "D:\audio-data"`，目录下应直接包含这两个文件。

## 2. 先跑一次离线模拟

```powershell
python run.py run pilot --mock
python run.py report pilot --mock
```

看到 `valid=2400/2400`，再打开终端打印的 `mock/v1/pilot/report.md`。这里只用词汇重合度模拟选 A 或 B。**模拟结果禁止用于论文结论。** 模拟与真实调用各自保存，互不抵扣，也无需删除模拟数据。

## 3. 设置三个可批量调用的文本模型

需要能发送 HTTP 请求的 **Chat Completions 兼容接口**，使用 Bearer 密钥并返回 `choices[0].message.content`。只持有聊天网页、桌面应用或代码助手的使用额度时，需先确认服务商是否另外提供可用的 API、模型 ID 和计费额度。脚本不读取浏览器登录状态。

用三个不同系列的文本模型，优先选有固定版本号、能按要求只返回 A 或 B 的非长推理模型。记录实际模型名、服务商和日期。先核实网关没有把三个别名路由到同一后端，关闭整条回答复用缓存。不要把访问密钥发到聊天里。

**Windows PowerShell** 首次执行以下命令。若已有配置，直接编辑，避免覆盖。

```powershell
Copy-Item models.example.json models.json
notepad models.json
```

macOS / Linux 复制文件可用 `cp models.example.json models.json`，用文本编辑器保存为 UTF-8。保留数组的三个对象，每个对象填四项。

|字段|填法|
|---|---|
|`model`|供应商实际接受的模型 ID。三项必须不同，顺序对应 M1、M2、M3|
|`endpoint`|完整请求 URL，如 `https://api.example.com/v1/chat/completions`。替换示例域名，不能只填到 `/v1`。不支持查询参数和重定向|
|`key_env`|填写变量名，例如 `JUDGE_API_KEY`。密钥值只在终端隐藏输入或通过进程环境注入|
|`params`|默认 `{"temperature":0.3,"max_tokens":32}`。保留一个输出上限。若供应商要求 `max_completion_tokens`，用它替换 `max_tokens`。不支持调温时删除 `temperature`，记录差异|

- **同一网关、同一把密钥**。三个对象使用相同的 `endpoint` 和 `key_env`，仅改变模型 ID。每次启动真实运行，只需输入一次密钥。
- **不同服务商**。分别填写各自的 `endpoint`，将 `key_env` 写成 `JUDGE_KEY_1`、`JUDGE_KEY_2`、`JUDGE_KEY_3`。终端会分别询问。每把密钥只配给它所属的服务地址。
- 交互运行时缺少环境变量会出现 `Enter JUDGE_API_KEY (hidden, memory only)`。粘贴后回车，屏幕不回显。非交互环境需预先在本机安全注入相应环境变量。不要把密钥写进 JSON、命令行参数、截图、日志或 Git。
- 模板只接受指定字段，不能填 `api_key`。只把公开的参考描述和两个候选发给所配置的服务。人工票、文件名与匹配答案保留在本地。

## 4. 真正连接模型，先限制为 6 次

**以下带 `--live` 的命令会使用 API 额度。** 核实配置中的域名和收费方式后再执行。示例运行编号为 `v1`。

```powershell
python run.py run smoke --live --max-requests 6 --workers 1 --rpm 30 --retries 0
python run.py status smoke
```

通过标准为 `valid=6/6`，三个位置各有两个有效答案。检查 `served_models` 和 `missing_usage`。`canonical_choice` 的 1、−1 分别是原数据第一、第二条候选。正反位置得出不同判断允许出现，程序会将这一现象计入统计。若服务未返回模型名，会标为 `unknown`，需结合网关后台核实。发现 3 个别名都对应同一后端时先暂停。

同一模型配置、运行编号和数据目录下，这 6 次会自动复用。改模型、温度、输出上限、服务地址或协议后，请给后续**每条**命令都加 `--run-id v2`，并从 smoke 重新开始。仅轮换同名环境变量中的密钥、调节并发和限速可续用原编号。

## 5. 运行预实验

```powershell
python run.py run pilot --live --max-requests 2394 --workers 3 --rpm 60
python run.py status pilot
python run.py report pilot
```

上述预算假定 smoke 已成功。跳过 smoke 时预实验需要 2,400 个有效请求。计费失败、无效输出和重试都占用本次请求上限。如果剩余 `missing=12`，排查后可以只给 12 次额度。

```powershell
python run.py run pilot --live --max-requests 12 --workers 2 --rpm 30
python run.py report pilot
```

打开 `live/v1/pilot/report.md`，对照 [预实验决策标准](DESIGN.md#pilot-gate)。先看各接口是否有效，再看 C 和 E 的全票错误、改对与改坏、F 的准确率和 10% 复核收益。不要仅因为某次准确率更高就挑选该次配置。

**估算用量**。`usage.csv` 中的 `input` 和 `output` 来自供应商返回的 token 数。每个模型按预实验平均输入、输出乘以正式阶段预计有效次数，M1 为 10,332、M2 和 M3 各 10,326。再分别乘以供应商每百万 token 的输入和输出单价，除以一百万后求和。只有在定价和用量完整时才适用。额外的失败、缓存折扣和隐藏推理费用以服务后台为准。

## 6. 冻结配置后运行正式集

把源代码提交号、`manifest.json`、预实验报告和 [决策记录](DECISION.md) 留在本地。正式集与预实验不共享音频。保持电脑联网、供电并关闭自动休眠。不要让两台电脑同时写同一个运行目录。

```powershell
python run.py run test --live --max-requests 30984 --workers 3 --rpm 60
python run.py status test
python run.py report test
```

也可将单次预算改为 1,000 或 5,000，分批运行。每次只处理尚未成功的请求，每批请求上限都会重新计算。**没有自动追加额度。** `--rpm` 是所有模型合计的发送速率，`--workers` 是最多在途请求数。默认网络超时 `--timeout 90` 秒，单任务最多再试 `--retries 2` 次。有限额时以最紧的供应商约束设置。

## 7. 中断、续跑和排障

|现象|操作|
|---|---|
|按 Ctrl+C、休眠或断网|等进程结束，执行 `python run.py status pilot` 或 `status test`。同一编号再次执行相应的 run 命令，按 `missing` 重新给上限。已落盘成功记录跳过。被中止的在途请求可能已计费，再次发出可能重复计费|
|`fatal_401` / `fatal_403`|检查密钥变量、权限、余额与域名。只更换密钥值可原编号继续|
|`fatal_400` / `fatal_404`|确认完整路径、模型 ID、参数支持及 system 消息兼容性。改配置后用新编号测 6 次|
|`retry_429` / `retry_503`|降低到 `--workers 1 --rpm 10`，检查每日或每分钟限额。永久错误、连续六次失败或累计失败比例过高会提前停止|
|`invalid` / `bad_response`|检查是否长推理耗尽输出上限、返回说明文字、格式不兼容。先测小批次。脚本不会从长解释中猜测投票|
|`network_...`|检查网络、代理、证书和域名。脚本不跟随跳转，仅允许 HTTPS 或本机回环 HTTP|
|`Incomplete data` 或退出码 2|额度耗尽或部分调用未成功。先查 status，补完再生成报告。不会把失败当成错票或丢掉困难样本|
|配置不匹配或找不到进度|检查 `ICME_AUDIO_HOME`、`--run-id`、`--mock` 和代码版本。切勿删除数据库来尝试修复|
|需要换电脑继续|停止进程，复制整个 `.icme-audio` 目录、相同版本代码和无密钥配置，重新注入密钥。先运行 status 核对数量。不要仅复制一个正在写入的 SQLite 文件|

## 8. 找到结果，带回哪几个文件

Windows 默认位置为 `$HOME\.icme-audio\live\v1\pilot` 和 `$HOME\.icme-audio\live\v1\test`，macOS / Linux 在 `~/.icme-audio/live/v1/` 下。若改过目录或编号，以控制台打印路径为准。

|文件|用途|
|---|---|
|`report.md`|先打开，包含中文总表、改对与改坏、复核效果、用量|
|`summary.csv`、`effects.csv`|各组指标、主比较、95% 置信区间和分层结果|
|`transitions.csv`、`review.csv`|共同误判转移、相同复核预算的错误发现率|
|`baseline.csv`、`usage.csv`|词汇与位置基线、分模型输入输出量、缺失用量|
|`pairs.jsonl`|逐对投票和标注，供本地配对分析及论文案例复核|
|上一级的 `results.sqlite`、`manifest.json`|续跑凭据和配置快照。留在本机，配置快照含服务地址|

首次回传分析时，提供 **pilot 的 report.md 和六个 CSV** 就够。可在 PowerShell 运行下列打包命令。自定义目录时修改第一行。先检查供应商身份信息和模型名是否适合分享。

```powershell
$d = Join-Path $HOME ".icme-audio\live\v1\pilot"
Compress-Archive -Path "$d\report.md","$d\*.csv" -DestinationPath "$HOME\icme-pilot.zip"
```

请勿上传密钥、整个主目录、原始数据、模型配置或数据库。需要排查特定样本时，按 `pairs.jsonl` 中的样本 ID 单独提取相应记录。
