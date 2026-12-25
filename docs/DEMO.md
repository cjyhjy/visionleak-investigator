# 当前本地演示说明

更新：2026-11-09。当前 Investigator 0.2.0 / Core 0.9.0 本地快照已适配。本说明不是已录制视频；以下新运行不调用远程模型。历史模型轨迹另列，不能冒充 0.9 实时模型演示。

## 准备

先按 [README](../README.md) 安装固定本地 Core。所有输出路径必须全新：

```sh
.venv/bin/vli doctor
.venv/bin/python scripts/report_smoke.py --out runs/demo-core090-new
```

该脚本使用真实 Core 生成完整、部分完成、待澄清及修订报告，图片为合成素材，回答和复核是脚本输入。以本次新目录内的 `receipt.json` 和报告为准，不将旧 reports 路径中的页面当作新执行结果。

可选控制器演示：

```sh
.venv/bin/python scripts/controller_smoke.py --out runs/controller-core090-new
```

控制器使用 `SCRIPTED_TEST_ONLY` 回调，不代表真实模型。安装 agent extra 后可显式加 `--sdk` 验证 openJiuwen 本地调度，仍不发模型请求。首次在当前环境执行这些命令是否成功，以实际退出码和收据为准；本次文档整理未重新运行它们。

## 建议三分钟流程

| 时间 | 展示 | 应说明的事实 |
|---|---|---|
| 0:00—0:25 | doctor 与输入 | 当前 Core 0.9 本地快照和固定摘要；图片为受控演示素材 |
| 0:25—1:05 | 完整报告、证据图片对、Core 原始结果 | 检查完成不代表无风险，相似候选不自动等于同源 |
| 1:05—1:40 | 待澄清和目标修订 | 答案为脚本输入；解释修订可复用证据，明确未重扫 |
| 1:40—2:15 | 部分完成报告与账本 | 预算和缺口按本次实际结果讲解，不沿用旧版固定数值 |
| 2:15—2:40 | 复核与修正建议 | 复核 fixture 不是真人实验，建议不自动修改数据 |
| 2:40—3:00 | 当前验收与历史模型证据索引 | 0.9 工程通过；0.8 有真实多轮模型；模型增量收益未建立 |

## 显式继续与工作台

普通 `vli resume --answers` 只修订解释；显式加 `--continue-investigation` 才继续规划/工具。无模型继续可使用 `--mode coverage-rules-v3 --request-id <新ID>`，沿用累计预算，详见 [API](API.md)。

`vli workbench --runs runs --port 8765` 仅监听 127.0.0.1，直接子目录须为已有审计。工作台可回答、复核和发起本地规则继续，没有远程模型开关。报告 smoke 的运行可能位于嵌套目录，需指定实际审计目录的父目录。

## 历史真实模型与评测

- [Core 0.8 多轮模型](../reports/multiturn-investigation/live-080-v1/README.md)：3 条合成工程轨迹、10 次实际请求、7 次回答后请求，脚本答案，真人 0。
- [Core 0.8 I03](../reports/investigation-value/independent-v1/README.md)：96 条轨迹、60 次模型请求；D 与 C_plus 的增量收益未建立。
- [Core 0.9 当前验收](../reports/core-090-adaptation/DELIVERY.md)：本地工程与 SDK Workflow，无新模型请求；安装复现见 [VERIFY](../reports/core-090-adaptation/VERIFY.md)。

展示封存轨迹时标明历史版本与回看方式。重新发模型请求需要匹配当前任务/代码的显式授权，不是安装检查的默认步骤；不重置原会话或覆盖旧报告。
