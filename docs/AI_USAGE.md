# AI 辅助、运行模式与证据来源

更新：2026-11-09。当前为 Investigator 0.2.0 / Core 0.9.0 本地快照。开发中使用 Codex 辅助实现、测试和文档；开发助手的调用不计为应用模型请求。AI 辅助代码不等于真人独立评审或用户研究。

## 运行模式

| 来源 | 实际含义 | 结论边界 |
|---|---|---|
| rules / coverage-rules 系列、A/B/C/C_plus | 真实 Core 与确定性宿主规则，无模型请求 | 不称模型自主决策 |
| agent / authorized_model | 明确授权下，DeepSeek 根据脱敏结构化观察选动作，openJiuwen 调度 | 真实性由具体 provider 轨迹/usage/协议确定，不自动证明收益 |
| SCRIPTED_TEST_ONLY / SDK smoke | 测试回调或本地 Workflow，工具可真实执行 | 不称真实模型验收 |
| 脚本回答/复核 | fixture 或 broker 输入 | 不称真人研究或工时收益 |
| 历史证据修订/回看 | 校验并复用旧图像证据 | 不称新执行检测或新模型请求 |
| 受控故障 | 对本轮生成运行注入中断/损坏等 | 不推导真实生产事故率 |

普通回答修订不自动调用模型；显式继续调查可在有效授权下再次规划，累计模型与工具预算不重置。工作台仅提供本地规则继续。当前接口见 [API](API.md)，模型契约见 [DEEPSEEK](DEEPSEEK.md)。

## 模型与数据边界

应用使用 DeepSeek 官方 deepseek-flash 与固定 openJiuwen 0.1.19.post2。仅允许项目内明确配置的凭据和绑定任务、模型、隐私及共享账本的授权。仅有 API key 不足以调用模型。

模型只接收获准的脱敏结构化投影；原图、缩略图、私有路径、实体值、原始说明/业务文本和评测真值不发送。因此现有实验不证明原始业务文本理解能力。当前用量模式为 provider_balance_only，不估算金额；历史早期 CNY 上界记录仍属原实验，不是账单。失败时停止，不自动进行接口重试。

## 当前与历史验证

当前 0.9 适配验收没有新增模型请求；主环境与干净副本均 280 passed、0 skipped，另有本地无模型 SDK Workflow 验收。见 [DELIVERY](../reports/core-090-adaptation/DELIVERY.md)。

| 历史阶段 | 模型证据 | 入口 |
|---|---|---|
| 早期合成两条验收 | 3 次真实请求 | reports/deepseek-live-v1/ |
| 自然原图受控变换 v1 | 96 次任务运行、34 次真实请求 | reports/natural-cd-v1/ |
| coverage-v2 配对 | 192 次任务运行、70 次真实请求 | reports/natural-cd-v2/ |
| 强规则/规模/交互 | 193 次任务运行、71 次真实请求 | reports/next-stage-v1/ |
| 目标与受限扫描三轮修复 | 290 次任务运行、116 次真实请求 | reports/goal-bounded-v1/、goal-bounded-v2/、goal-bounded-final/ |
| Core 0.8 多轮 I02 | 3 条轨迹、10 次请求，7 次在答案后 | reports/multiturn-investigation/live-080-v1/ |
| Core 0.8 独立 I03 | 96 条轨迹，24 条 D / 60 次请求 | reports/investigation-value/independent-v1/ |

上述分阶段请求合计 364，与 `STATUS.json` 的累计记录一致；这不是单一实验样本量。I02/I03 沿用的特定共享会话最终为 74/512，不能与项目累计量混为一谈，也不能当作新任务授权。原冻结实现、协议、失败与 PARTIAL 保持不变。历史 I03 的事后离线诊断没有新增模型调用，不改变增量收益未建立的结论。

## 素材、贡献与公开范围

合成素材由程序生成。历史自然原图实验登记 Open Images/CVDF 等来源的作者、许可与变换；标签主要来自受控谱系，不是自然业务泄漏标注。逐项来源以各实验 ATTRIBUTION、catalog 和许可记录为准；Core 历史材料仅作开发/回归，不冒称新独立测试。

Core 图像算法、第三方 SDK 与依赖不计为 Investigator 新算法。源码与工程资料曾获公开仓库发布授权，但当前 0.9 适配尚未推送/发布；该授权不等于对新业务数据、私有配置或全部历史提示记录的披露授权。当前项目许可证仍待负责人选择，见 [第三方说明](../THIRD_PARTY_NOTICES.md)。

本次文档整理无模型调用、无源码功能变动、无赛事提交；历史交付 ZIP 的内容和摘要不变，新文档需在后续打包时另行纳入。

## 2026-12 交付补充

使用 Codex 辅助编写演示入口、SDK 工具、独立 CSV 技能、合成工件测试样本、打包校验、自动化回归、视频字幕与答辩材料。样本由 examples/parts.mjs 生成。演示中的操作序列为预先指定的测试输入，结果由运行产生。无远程模型的执行不能用作模型自主决策的证据。
