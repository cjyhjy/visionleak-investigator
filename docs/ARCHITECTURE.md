# 当前实现架构

当前版本：Investigator 0.2.0 / Core 0.9.0 摘要锁定的本地未发布快照。安装与适配边界见 [CORE_090_MIGRATION](CORE_090_MIGRATION.md)，历史模型研究按原 Core 版本归属。

应用使用固定的 VisionLeak Core 0.9.0 本地候选快照，依赖在 `.deps/visionleak-core`，原 Core 工作树不参与写操作。指纹、匹配、Core 报告身份和图像复验由既有 Core 实现；Investigator 新增任务目标、上下文、总预算、证据约束、修订和评测组织。

```mermaid
flowchart TD
  CLI[CLI / 本地输入] --> TASK[TaskSpec 与宿主 registry]
  TASK --> HOST[规则流程 / 受控 Planner 宿主]
  HOST --> GUARD[固定动作门禁与总预算]
  GUARD --> CORE[真实 Core CLI 子进程]
  GUARD --> META[登记上下文与实体检查]
  CORE --> EVIDENCE[不可覆盖工具记录与证据]
  META --> EVIDENCE
  EVIDENCE --> VALIDATOR[确定性 ClaimValidator]
  VALIDATOR --> REPORT[JSON / 静态 HTML / 只读建议]
  REPORT --> REV[用户确认与人审修订]
  REV --> VALIDATOR
```

领域契约在 `domain.py` 和 `contracts/`；Core 子进程封装在 `core.py`；生产规则及共用审计操作在 `workflow.py`。`budget.py` 管理工具预留/结算，`model_budget.py` 管理独立的模型请求预算。未知失败保守计费，不能据空 usage 写零费用。

`planner_host.py`、`controller.py`、`planning.py` 提供单 Planner 循环、脱敏观察和固定工具门禁。`openjiuwen_runtime.py` 使用已验证的 SDK 工作流 API。Planner 来源区分本地脚本回调和 `deepseek.py` 的授权远程响应。后者使用 `cny_budget.py` 保留历史显式 CNY 上限模式，并用 `usage_budget.py` 提供用户选定的不估算费用模式。两条真实模型验收及自然原图受控变换的冻结 D 对照均已执行；同一配置摘要绑定模型/提示词/任务，API 异常停止共享会话。

`metadata.py` 将登记文本视作数据，只在宿主确认目标/字段后检查声明实体的跨 split 重叠。`reporting.py` 根据固定规则验证结论；`presentation.py` 只渲染这些记录，使用转义、路径白名单和本地资源，无页面脚本或远程内容。

`interaction.py` 保存不可覆盖 revision 和累计账本，分别记录当前解释代码与原图像证据代码。`recovery.py` 对已停止的中断运行保守结案，隔离未接纳证据及建议；它不提供 Core 断点扫描。`integrity.py` 绑定已保存的 manifest、报告、账本、证据和恢复收据，并按需调用真实 Core 身份检查。

评测分为独立的宿主与评分边界：`evaluation_data.py` 管来源分组/冻结，`evaluation_runner.py` 按预登记顺序启动 A/B/C 工作进程，`evaluation_scoring.py` 在独立进程读取 evaluator 真值。规则/Planner 工具不接收真值。此隔离针对应用数据流，不限制拥有同一操作系统权限的管理员阅读文件。

部署范围为本地 CLI 和静态文件，没有账户系统、云端数据上传或通用工具插件。Linux CI 额外禁用业务执行网络；macOS 运行不宣称 OS 网络沙箱。进程组超时和 Core 输入限额是实际控制，进程树 RSS 是测量而非硬内存配额。

设计原文保存在 `docs/planning/`；实现选择和偏差在 `docs/adr/`。研究对照的 D 与策略优化 E 仍未执行。

`plan_check.py` 提供生成器与独立 CLI 共用的清单检查；绑定已验证的审计/输入，保留已知冲突与覆盖边界。它不执行文件修改或图像重审，也不改变原审计账本。

`proposal_export.py` 只从有效证据重新生成建议，CSV 文本采用可还原编码。`interaction_evaluation.py` 单独组织 C/D 交互任务与固定回答通道，`interaction_scoring.py` 在独立进程读取交互真值；初始/续答工作进程不接收完整回答契约或风险标签。

`planner_scope.py` supplies `coverage-v2` with aggregate scope/resource guidance. Its conservative bounds are derived from the pinned Core's orientation/local node counts and MIH work accounting; no truth, image or free text is exposed. `planner_host.py` repeats admission before dispatch and records missing scope. The workflow marks incomplete confirmed-content scope PARTIAL. The model still selects the actual action; the host never silently replaces it with a scan. The legacy `aggregate-v1` behavior is retained for historical compatibility and paired controls.

## Strong coverage baseline and interaction boundary

The `coverage-rules` workflow uses shared `planner_scope.scope_status` directly and records deterministic decisions; the authorized-model workflow receives the same projection and dispatches only the model-selected action after a host recheck. Sharing admission isolates the need for a model from the benefit of explicit coverage heuristics. `C_plus` has no provider calls.

The interaction evaluator accepts frozen real initial D planning. Answer payloads still enter the existing deterministic revision chain, with cumulative budgets and verified parent bindings, without new planning or rescanning. This boundary is explicit in manifests and summaries; scripted answers never represent humans.


## Goal prerequisites and bounded attempts

Coverage-v3 adds a host-derived requirements projection (goal, entity-field confirmation, registered group interpretation) separate from content-profile admission. Its finalization handler rejects success with unresolved requirements, and rejects any stop while a required action is available. Model questions remain actual model decisions; the host does not substitute one or automatically retry a rejection.

Bounded admission retains complete/verified base, source identity, per-audit caps and ledger/finalization headroom. Pessimistic work bounds are diagnostics. The Core caps determine actual work, complete flags determine covered scope, and an incomplete supplement prevents subsequent profile rescans. C_plus and the real Agent share this policy when explicitly configured as v3. See ADR-019.


## 本轮架构更新

Core 0.8.0 阶段预算、可选 ORB 与指纹缓存见 ADR 020；显式多轮调查和 loopback 工作台见 ADR 021。继续调查复用同一个 executor，不建立第二套检测或预算逻辑。每一轮保留原修订、来源摘要和累计账本。远程继续需任务与会话范围的明确授权。

当前Core适配边界见[ADR022](adr/022-core-090-local-conservative-contract.md)；0.8阶段预算/继续调查实验是历史来源，0.9不自动开放新缓存与检索预算。
