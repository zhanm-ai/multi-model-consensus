# 现有研究做到了哪一步？音频描述裁判的少数票与参考分配

**检索至 2026-12-30。** [第四阶段结果](../phase4/RESULTS.md) · [第五阶段实验方案](README.md) · [最初的研究设计](../DESIGN.md)

**判断**　题目符合 ICME。仅凭“三个文本裁判中，强者反对就优先复核”目前不足以支撑一篇有竞争力的方法论文。少数票、裁判权重、逐题风险排序、共识错误、分配不同证据和音频描述参考偏差都已有先例。最接近的文献分别覆盖了这些主张。此次检索没有找到同时使用下述音频数据、交叉参考配对、固定多数票及等预算复核对照的完全相同研究。这个结论有检索边界，不能据此宣称首创。

**建议按实证型论文推进。** 让读者能回答一个实际决策问题。三名裁判读过同一段录音的五条人工描述，编辑只能复听一成候选对。知道谁持异议以后，重新分配参考描述还能比交换候选位置或简单词汇检查多找出多少错判？把“投票如何变”和“人能否查到错”分别检验。没有追加收益也应完整报告。

## 优先阅读的五组工作

|直接重合处|原文与已经完成的工作|本项目还需做出的区别|
|---|---|---|
|任务最接近，风险高|[Can We Trust This Evaluation? Instance-Level Reliability of LLM-as-a-Judge（SCUR）](https://arxiv.org/abs/2610.14029) 在五个基准给多数裁决逐题排风险，研究高共识错误与选择性信任。[第 4 节](https://arxiv.org/pdf/2610.14029#page=7) 包括投票熵、预测熵、Dawid–Skene 后验熵、单评委置信度等对照。|不能把“找出多数票错误”和“高一致也会错”写作首创。这里控制同一录音的人工参考分配，只有 A/B 离散票，校准用有标签预实验。无逐票概率时不声称复现或战胜 SCUR。|
|数据、评委及评分对象最接近，风险高|[CLAIR-A](https://arxiv.org/pdf/2409.12962#page=3) 用一个或多个文本模型评估音频描述，融合语义评分并处理平分，在 Clotho-Eval、AudioCaps-Eval 与听音者判断比较。|不能主打“多个文本模型评音频”。这里固定 F 的选择，检查哪里需要人复听。筛选、打分和预算不同，不能横比论文中的准确率。|
|干预动机最接近，风险高|[Diverse Evidence, Better Forecasts（InfoDelphi）](https://arxiv.org/abs/2607.01661) 在预测任务中分配共有与独有证据，研究错误相关、讨论与概率融合。|“让模型看不同证据”本身已有先例。这里的裁判之间不讨论，改为对同一录音的不同人类描述做受控分配，所有裁判独立提交答案。|
|音频参考问题最接近，风险高|[Evaluating the Evaluators: A Systematic Analysis of Reference Bias in Audio Captioning Metrics](https://aclanthology.org/2026.emnlp-main.1942/)（EMNLP 2026）对 Clotho、AudioCaps 进行留一法及受控文本实验，展示指标对参考表达的敏感性。|参考偏差已有研究。要给出相同投票交叉配对后共同错误如何变化、是否真正改对，以及听众一致子集是否复现。|
|分歧驱动人工介入，风险高|[Concord](https://aclanthology.org/2026.gem-main.46/) 聚合多裁判离散标签，优先让人审阅低一致样本。[JuryProbe](https://arxiv.org/abs/2608.20607) 还研究了共同漏判和用可信证据升级核查。|比较只看分歧、具体谁反对及所有人同意但仍错三种情形。原本已有五条参考，新增调用改变其分配。用固定复核配额和同一批 F 错误做配对比较。|

## 其余会影响审稿判断的工作

|主题|原文|对实验的约束|
|---|---|---|
|可靠性加权与校准|[Nitzan 与 Paroush，1982](https://econpapers.repec.org/article/ieriecrev/v_3a23_3ay_3a1982_3ai_3a2_3ap_3a289-97.htm)、[BT-sigma](https://arxiv.org/abs/2602.16610)、[Calibrated WMV](https://arxiv.org/abs/2609.12002)|加权决策和裁判能力差异已有系统研究。区分改变最终答案的聚合与只改变人工队列的排序。|
|多标注者质量与拒判|[CROWDLAB](https://arxiv.org/abs/2210.06812)、[Multi-Expert Conformal Risk Control](https://arxiv.org/abs/2608.26529)、[JEV-as-a-Judge](https://arxiv.org/abs/2609.26550)|共识标签置信度、受控拒判、升级给强模型均有先例。本项目按固定名额做事后审计，没有逐例风险保证。|
|少数意见与强单模型|[Minority Sentinel](https://arxiv.org/abs/2606.29270)、[When Does Overriding the Majority Vote Help?](https://arxiv.org/abs/2611.31165)、[When Majority Vote Hurts](https://arxiv.org/abs/2612.11523)|已有用辩论记录学习何时翻案以及与固定强单模型比较的工作。这里必须保留直接采用 M2 的基线，公开校准标签的用量。|
|错误相关与多样性|[Kuncheva 与 Whitaker，2003](https://doi.org/10.1023/A:1022859003006)、[Correlated Errors in Large Language Models，ICML 2025](https://proceedings.mlr.press/v267/kim25e.html)、[Are Diversity Metrics Measuring Diversity?](https://arxiv.org/abs/2607.20768)、[Agreement Overstates Evidence](https://arxiv.org/abs/2609.22512)|两位分类器同时出错的 double fault 是既有指标。报告共同错误须控制单人能力。不能把同错次数直接当作因果证据。|
|一致、错误与证据|[Agreement Is Not Alignment](https://arxiv.org/abs/2612.36354)、[More Debate, Same Evidence](https://arxiv.org/abs/2608.00243)、[JuryFlow](https://arxiv.org/abs/2609.40103)|多模型一致可能偏离人类，已有按分歧引导人工干预的方案。要区分报警、复听和实际改判。|
|听众偏好和音频条件|[FENSE 评测数据](https://arxiv.org/abs/2110.04684)、[BRACE](https://arxiv.org/abs/2512.10403)、[CAF-Score](https://arxiv.org/abs/2603.19615)|本文预测已有听音者偏好。裁判只读文本，缺乏声学输入，不能声称识别了真实声源、听懂录音或证明幻觉。|

## 两个容易误当创新的数学现象

**三层排序与加权反对票完全重合。** 二选一且无弃权，令三个投票为 ±1，F 为等权多数。反对者至多一人。给 M1、M2、M3 分配权重 1、2、1，累加反对 F 的权重，总数只可能为 0、1、2，恰好就是 `tier`。等价的表达是 `2 − |v1 + 2v2 + v3| / 2`。这里固定 F，不做加权翻案。权重 1、2、1 只是一种等价表达，不代表估计了最优权重。若只用谁反对且对调 A/B 标签后分值不变，全部信息只有一致、M1 反对、M2 反对、M3 反对四种。四格经验错误率是必要对照。

**68.75% 可由另外两个数推出。** 在无平局的二选一中，M2 与 F 分歧时恰好一方正确。设分歧率为 d，分歧中 F 错的条件概率为 q。两者同票时准确率差为零，故 `Acc(M2) − Acc(F) = d × (2q − 1)`。只要 d 大于零，就有

```text
q = 1/2 + (Acc(M2) − Acc(F)) / (2d)
  = 1/2 + (0.885 − 0.855) / (2 × 16/200) = 0.6875
```

这个等式不需要独立假设。M2 又是在这批数据上选出的。因此该数字可以解释筛查价值，但无法独立证明 M2 在新录音上仍可靠。真正需要检验的是冻结身份及排序后能否迁移，同一投票格内能否再利用音频参考找到错误。

## ICME 2027 的取舍

[专题列表](https://2027.ieeeicme.org/authors/special-sessions) 中的 *Evaluation and Benchmarking for Multimodal Systems in Emerging Domains* 涵盖以人为中心的评测、偏好建模和 AI 评测器鲁棒性。[投稿说明](https://2027.ieeeicme.org/authors/initial-author-instructions) 要求常规及专题论文按同样标准评审，双盲，正文、图表和参考文献共不超过 6 页。[官方截止日](https://2027.ieeeicme.org/events/regular-paper-submission-deadline) 为 2027-01-10，包含专题。提交前再核对会务更新及具体时区，匿名材料不要链接这个带作者身份的仓库。

- **当前不建议用三级排序单独投稿。** 10% 时相对只看 M2 反对仅多 2.51 个百分点，尚无独立验证。额外 E 三票对三级的增量仅 0.46 个百分点，区间跨零。
- **值得验证的贡献**是在相同的音频、候选、裁判和每票参考条数下，把参考分配对共同错误、改对或改坏、复核效率的影响连起来。用交叉重配对固定单人错误数，用两个来源检验可迁移性。
- **若正式结果没有提升**，可评估负结果的精度。若区间仍很宽、共同错误极少或效应仅由 M3 的位置偏置造成，就缩小结论、补独立验证，暂缓强方法主张。专题匹配不代表录用把握。

## 检索记录和边界

本次使用中英文公开网页检索、arXiv 论文全文索引，并交叉查阅 ACL Anthology、PMLR、会议官网、原始论文摘要与部分方法表格。检索词按下列组合扩展，追踪题名及同主题工作。链接优先指向原文。未确认出版版本的 arXiv 条目按预印本阅读。

- `LLM judge panel majority error detection selective prediction high consensus`、`dissenting judge minority override human review`、`judge identity reliability weighted voting`、`多数票 少数派 大模型裁判 复核`
- `shared evidence correlated errors multi-agent different reference subsets`、`double fault ensemble diversity capability controlled`、`annotator consensus label quality`
- `audio captioning reference bias judge ensemble human preference`、`Clotho-Eval AudioCaps-Eval CLAIR-A references sensitivity`、`音频描述 参考偏差 人类偏好`

这是研究问题和方法层面的公开文献筛查。数据库收录、版本更新、未公开投稿、付费全文和不同术语均可能造成遗漏，未作逐字相似度检测。
