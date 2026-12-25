# DeepSeek 真实 Agent 接入

> 当前入口（2026-11-09）：Investigator 0.2.0 / Core 0.9.0 本地适配已完成，无新增远程模型验收。下文早期两条合成案例、v2/v3 与 I02/I03 的配置和计量数字均归属各自历史阶段，不授权新调用。当前安装见 [README](../README.md)，证据索引见 [AI_USAGE](AI_USAGE.md)。

通过 CLI 的 `--mode agent --provider-config <explicit-consent.json>` 启用，默认仍为 rules。仅支持官方 `https://api.deepseek.com/chat/completions` 和 `deepseek-flash`。`--sdk` 使用已锁定 openJiuwen 0.1.19.post2 调度模型选择的工具动作；需先安装 `uv sync --frozen --extra agent`。HTTP 客户端使用 Python 标准库，无新增依赖。

密钥放在项目内 `.env.local`，Git 已忽略，权限必须为 0600；字段为 `DEEPSEEK_API_KEY`、`DEEPSEEK_BASE_URL=https://api.deepseek.com`、`DEEPSEEK_MODEL=deepseek-flash`。不要把文件内容、密钥或完整认证头写到日志或聊天。`--env-file` 可显式选择项目内另一个私有文件，不从其他项目、浏览器、钥匙串或全局配置寻找凭据。

授权契约由宿主持有，包含 provider/model/endpoint、aggregates_only、consent_ref、任务与 registry 摘要、共享账本位置和显式计量策略。TaskSpec 中 privacy 与计量策略必须一致。当前实验采用下述 provider_balance_only，不做费用估算；旧 CNY 模式保留历史兼容。仅有 key 不允许调用。授权不是数字签名，也不抵御恶意本地管理员改代码、删账本或伪造配置。

最初两条合成验收的历史授权为总计 10 CNY、100 次请求（后续用户已取消费用估算）；每条轨迹最多 16 次请求、每次最多输出 2048 tokens。全局与逐任务两级预留先持久化再联网；失败、结构纠错和重复尝试都计入原预算。当前关闭思考模式，JSON 输出按 action schema 验证，不启用远程搜索或抓取。模型输出不直接形成最终事实。

历史 CNY 模式的费用记录 `model_cost_cny` 和 `charged_cost_cny` 是按官方高峰未缓存价格计算的保守上界，并非服务商实扣账单。冻结价为输入 2 元/百万 tokens、输出 8 元/百万 tokens。预留采用整个 1Mi-token 上下文上界加输出上限，不用字符数冒充 token 计数。若返回 usage，按实际 token 结算；usage 缺失或无效，保守扣全额预留。价格变化需要重新确认并冻结方案；其他应用的账号消耗不在此账本控制范围。

模型仅能看到证据类型/逻辑编号、已执行 profile、覆盖与验证状态、计数、目标枚举/确认状态、预算、文档/字段别名和已执行动作类型。原图、缩略图、文件路径、实体值、原始说明、请求自由文本和评测真值不发送。`approved_text` 暂不支持；因此这版模型无法理解登记说明中的自然语言线索。

## 历史两条合成验收

以下准备/执行命令描述早期合成验收路径，不是当前 0.9 安装步骤；旧配置绑定原始案例和源码，不能直接作为新任务授权。准备本身不发请求：

```sh
.venv/bin/python scripts/deepseek_acceptance.py prepare --out runs/deepseek-live-v1
```

准备器保存合成图来源、调用前的源码摘要、验收条件与每个任务摘要，创建忽略的 `configs/deepseek-acceptance.private.json`。不覆盖已有授权或目录。两条任务分别通过真实 CLI 调用：

```sh
.venv/bin/vli run --task runs/deepseek-live-v1/clarification/fixture/task.json --registry runs/deepseek-live-v1/clarification/fixture/registry.json --mode agent --provider-config configs/deepseek-acceptance.private.json --sdk --out runs/deepseek-live-v1/clarification/run
.venv/bin/vli run --task runs/deepseek-live-v1/additional_or_stop/fixture/task.json --registry runs/deepseek-live-v1/additional_or_stop/fixture/registry.json --mode agent --provider-config configs/deepseek-acceptance.private.json --sdk --out runs/deepseek-live-v1/additional_or_stop/run
.venv/bin/python scripts/deepseek_acceptance.py verify --out runs/deepseek-live-v1
```

主动澄清的成功状态是 WAITING_USER（退出码 3），不是伪造一个用户回答来得到 COMPLETED。另一条允许真实追加 Core 检查，或依据现有覆盖合理结案；guardrail_stop 不算验收通过。原始模型返回、用量、请求/动作轨迹、真实 Core 报告、源图不变性与身份复核全部保留。二者都是合成工程验收，没有真人研究、独立自然数据或 C/D 收益结论。

不带 `--continue-investigation` 的 `vli resume` 和 `review-import` 保留真实模型来源和用量，只进行宿主解释修订。当前 `resume --continue-investigation --mode agent --provider-config ...` 可在匹配授权下启动下一轮模型规划，沿用累计预算，详见 [API](API.md)。`vli recover` 将当前中断任务的逐任务和共享模型预留保守结算，不重发请求或重扫 Core；其他任务的 pending 预留仍保持阻塞。相同输入重新运行也沿用同一授权文件、共享账本和总上限。

实现与计量边界见 [ADR-015](adr/015-deepseek-live-provider.md)。官方依据：[接口](https://api-docs.deepseek.com/api/create-chat-completion/)、[JSON 输出](https://api-docs.deepseek.com/guides/json_mode/)、[人民币价格](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)。


## Owner-selected usage-only sessions

The natural C/D session explicitly uses `billing_policy: provider_balance_only` in both consent and TaskSpec, with monetary limit placeholders set to zero. `UsageModelLedger` records request/token usage and interruptions; it never calculates prices or charges. API failure halts the shared session and is not retried automatically. Historical capped acceptance receipts remain unchanged.

## Coverage policy v2

New optimization sessions explicitly set `planner_policy: "coverage-v2"`. Existing configurations without the field keep `aggregate-v1`, preserving their original prompt. The provider receipt and frozen protocol bind the selected prompt and authorization digest. `configs/natural-cd-v2.private.json` is the local owner-authorized optimized pilot configuration; `configs/natural-cd-v2-control.private.json` selects the old policy for the preregistered paired control.

For a confirmed content audit, the model receives aggregate missing coverage and conservative per-profile admission. Normal capacity favors covering transform/local; resource restrictions remain explicit. The host rejects inadmissible supplementary scans after model latency and marks missing content coverage PARTIAL rather than silently upgrading the model's stop request to a complete audit. No host scan substitutes for a model action. Unconfirmed goals still request clarification. The resource bounds are pessimistic and can defer affordable large scans; they are not runtime estimates, monetary calculations or recall guarantees. See ADR-017.

## Strong baseline and live interaction

`coverage-rules` uses the same explicit coverage heuristic without model calls. The new natural v3 comparison found identical detection counts and scan choices across 16 paired test runs, so the model benefit is not established for that task. The scale study also shows conservative admission can reject feasible all-profile scans.

`eval-interaction --provider-config` enables authorized initial D planning. Scripted broker answers then enter deterministic host revisions; no model call follows an answer in that historical evaluation path. The current explicit continuation API can re-enter model planning with matching authorization; it does not rewrite that frozen study. The live manifest and provider traces determine D provenance. The reused fixture descriptive `interaction-source.json` still contains the original no-provider wording; it is historical fixture metadata, not the authorization or execution status. See the frozen protocol, evaluation manifest and actual receipts.


## Coverage policy v3

Explicit `planner_policy: coverage-v3` selects a separately frozen prompt. It prioritizes goal/field clarification and registered entity interpretation before successful finalization, independent of unavailable content scans. The host rejects premature success. Confirmed content audits may attempt scans under unchanged Core/ledger caps even when worst-case work does not fit; incomplete scope remains unknown and no automatic rescan follows an incomplete supplement. Old prompts and configurations remain supported. New acceptance uses only fresh synthetic cases, with deterministic scripted-answer revisions and aggregate-only requests. See ADR-019 and reports/goal-bounded-v1.


## 2026-11-08：0.8.0真实多轮已验收

当时多轮授权配置为 `configs/multiturn-080-live-v1.private.json`，使用原 `runs/goal-bounded-final/interaction/v3/session-ledger.json`。显式授权绑定迁移保留原4条记录与所有上限，最终累计14/512；原配置及冻结报告未修改。真实调用10次，7次在答案修订后；仅脱敏结构化投影、实际usage计量，不估算金额。详见 `reports/multiturn-investigation/live-080-v1/README.md`。该目录的独立verifier只读核查、不重发请求。

这是合成工程验收，答案由脚本broker提交，真人0；模型的动作来自实际DeepSeek并经实际openJiuwen宿主门禁。没有推送/发布，也没有建立Agent优于强规则的研究结论。


## 历史 I03 会话授权（2026-11-08）

该阶段配置索引推进至 `configs/i03-strategy-independent-v1.private.json`，仍为原 `runs/goal-bounded-final/interaction/v3/session-ledger.json`、原512请求上限和provider_balance_only。I03前14条保留，新增60条，阶段结束为74/512。I02及更早配置/冻结收据保持历史字节；它们的即时closeout verifier绑定当时源码/授权/会话，未来迁移后不要将其当作当前会话校验入口。历史复核应参照各阶段封存快照。当前只读核查入口为 `reports/investigation-value/independent-v1/analyze.py`，不联网、不重发请求。
