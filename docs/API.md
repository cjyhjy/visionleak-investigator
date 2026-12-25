# CLI 与本地文件接口

当前版本为 Investigator 0.2.0 / Core 0.9.0 本地快照；接口为 Python 3.12 CLI `vli`，入口是 `src/visionleak_investigator/cli.py`。本地工作台具有受约束的 loopback POST 接口，没有通用 shell 工具；显式授权时 CLI 支持 DeepSeek 官方模型。下列命令对应当前实现；设计快照中的其他拟议命令不代表已实现。

## 命令

| 命令 | 必需参数 | 行为和退出码 |
|---|---|---|
| `doctor` | 无；可选 `--core-path`、`--out` | 检查锁定产物、Node、capabilities；0 通过，1 拒绝 |
| `demo` | `--out` | 生成新的受控合成图、任务和 registry；不调用模型 |
| `run` | `--task --registry --out` | 默认 `--mode rules`；可选 `--profiles base,all`；0 完成、2 部分、3 等待用户、1 拒绝/失败 |
| `report` | `--run` | 验证已保存报告，再输出 `--format html/json` 的路径；不重新渲染或重跑审计 |
| `resume` | `--run --answers` | 导入用户目标/字段确认，生成 revision；不恢复 Core 扫描 |
| `review-import` | `--run --review` | 导入绑定当前图像对的人审记录，生成 revision；不升级 Core 证据种类 |
| `recover` | `--run` | 原工作进程停止后保守结案；有完整报告则校验并返回；恢复通常退出 2 |
| `plan-check` | `--run --manifest`；可选 `--out` | 只读检查用户清单；0 无剩余已知冲突、2 仍有已知冲突、1 输入/完整性/路径拒绝 |
| `proposal-export` | `--run --out`；可选 `--format json/csv` | 重新从有效证据生成只读建议；0 导出成功、1 拒绝；不代表已修复冲突 |
| `evaluate` | `--out`；可选 `--tasks` | 原有 `synthetic-engineering` 工程集；A/B/C 实际运行，D 受阻 |
| `eval-validate` | `--catalog --root` | 来源、内容、分区和真值隔离检查；可选 `--out` |
| `eval-freeze` | `--catalog --root --protocol --out` | 不可覆盖的输入/实现/依赖/策略/模型声明冻结 |
| `eval-check` | `--catalog --root --protocol --frozen --partition` | 验证冻结；可选 `--out`；不是实验结果 |
| `eval-run` | 上行参数及 `--out` | 执行冻结 A/B/C 和独立评分；可选 `--replay-of`；0 调度结束、2 含执行/评分失败、1 拒绝 |
| `eval-interaction` | 与 `eval-run` 相同 | 独立 C/D 交互协议；C 真实运行、固定脚本回答，D 受阻；退出码同上 |

`--mode agent --provider-config <consent.json>` 使用 DeepSeek；可加 `--sdk` 经 openJiuwen 调度实际模型动作。仅有 key 不会自动开启模型。配置、原生人民币预算及隐私边界见 [DEEPSEEK.md](DEEPSEEK.md)。`eval-run` 的 0 可以包含 PARTIAL 和 blocked D，不能解释为完整科研评测通过。详细指标与文件布局见 [EVALUATION.md](EVALUATION.md)。

运行输出必须是新目录，不能与图片目录互相包含。源目录、登记文档和输出路径的 symlink 被拒绝。公开历史记录中的绝对路径只描述当时运行；跨机器复现应生成新的任务和 registry，不修改旧回执冒充新运行。

## TaskSpec 与 registry

TaskSpec 的权威 schema 是 `contracts/task.schema.json`。目标包括 `content_audit`、`new_entity_generalization`、`same_entity_new_view` 和 `unspecified`。模型不能修改确认、预算或隐私字段。目录中的 image_split 与评测 catalog 的 benchmark_partition 是两个维度。

Registry 是宿主文件，包含：

- `datasets`：逻辑数据 ID 到绝对本地目录。图片在 train/validation/test 或已声明别名目录中。
- `documents`：逻辑文档 ID 到 `path`、`sha256`；只支持登记的 UTF-8 Markdown/TXT/CSV，大小不超过 1 MiB。
- `confirmations`：确认 ID 到 actor、kind 和目标/字段值。确认不是文档中的一条指令。

元数据 CSV 必须有 `file_id,relative_path`，可附 `image_split,entity_id,capture_session_id,provenance_ref`。目录决定 split；CSV 只补充声明，不覆盖目录。字段冲突、缺行、缺实体或未确认语义都保留为覆盖问题。

默认规则 `rules-v2` 在 base 后读取登记说明和元数据，再用任务文本及 Markdown/TXT 的前 8,000 字符选择 transform/local/all。有限词表和相邻否定规则不等于完整语义理解；文档不能修改确认、预算、权限或工具。没有正向线索则不追加；base 不完整/未复验或剩余预算不足时记录推迟原因与未执行范围。所有入口最多尝试三次 Core audit，TaskSpec 更低的上限仍有效。A/B 固定基线及 `--profiles` 显式列表不走自动路由。

自动规则运行增加 `rules-policy.json`、`rules-decision.json` 和 `report.rules`，记录策略、线索来源/摘要、剩余预算、问题和实际执行结果，并通过 validation 绑定。目标/人审 revision 保留初始图像审计的选择，不重跑规则或 Core；中断恢复将未接纳记录归档。

`coverage.metadata` 记录实际 `columns`、`missing_optional_columns` 和逐字段 `field_coverage`（包含自定义实体列）。计数覆盖映射校验前的全部 CSV 数据行，区分缺列、短行缺值、空白值和非空值；空表显示 `no_rows`。这些是字段存在性记录，不证明来源或实体身份。实体映射 `state=complete` 可以与未提供采集会话/来源列同时成立，HTML 也分别显示缺列和缺值。缺失的成员 `provenance_ref` 为 null，不补造来源引用；额外 CSV 单元格作为输入问题保留。

## 回答、复核和修订

Answers JSON 只允许非空 `actor` 以及 `goal`、`entity_key` 中至少一项。字段确认要求已经登记相应 CSV。

```json
{"actor":"dataset owner","goal":"new_entity_generalization","entity_key":"entity_id"}
```

Review JSON 必须恰好包含 `reviewer,created_at,dataset_manifest_digest,audit_id,pair_ref,decision,reason`。时间带时区，decision 是 confirmed/rejected/unsure；图像对和摘要取自当前 run 的 reviews/coverage。示例中的身份必须替换为实际用户身份；受控演示中的脚本身份不是真人参与证据。

Revision 保存于 `revisions/<payload-digest>/`，`latest-revision.json` 指向最新解释。相同 payload 返回原有结果，不重新收费或重扫。不同 payload 从最新 revision 沿用累计账本。Core/runtime 或输入变化会拒绝复用。

新 revision 的 `manifest.code_digest` 记录当前处理程序；`image_evidence_origin` 记录最初图像证据的 Investigator 代码摘要、manifest、Core 和运行锁。`parent_manifest_digest`、`parent_report_digest` 绑定父记录。报告中的 `revision` 同时说明处理代码、证据代码、复用条数以及 `core_reexecuted=false`。旧报告保留原来的字段和含义，不追写历史版本。

对同一 Core 见证再次导入复核，最新导入的决定替代当前修订中的旧人审证据和依赖结论；旧报告保留历史意见，这不是评审者共识。`superseded_review_evidence_refs` 列出被替代引用。复核 payload 在每个新 revision 的 `review-inputs/<digest>.json` 中保留并核验，目标修改不会丢失其引用。

`coverage.human_review` 分别统计记录数、不同图片对、已请求/待处理、确认/否定/不确定以及已解决/未解决图片对。多个工具见证尚未全部解决或存在冲突时，不把整对标为已解决。已请求而仍 pending/unsure 的复核让任务保持 WAITING_USER；候选证据等级不变。

## 恢复与完整性

`recover` 不是停止进程的命令，调用前必须确认原工作进程已停止。它使用与修订共用的文件锁，串行结算 pending reservation；并发重复恢复不会重复收费。没有结案预算时拒绝并保留原始材料。

保守恢复不接纳中断前的图像证据。旧 evidence、proposal、coverage、claims 等移到唯一的 `pre-recovery/<id>/` 目录，原 tools 仍保留；当前 evidence/claims 为空，proposal 明确不可用。后续目标修订不能重新采用这些未接纳记录。需要新的图像检查时启动新 run。

`recovery-receipt.json` 记录原始 manifest/代码、恢复处理代码、归档路径和 SHA-256；checkpoint 与报告绑定该收据。`verify_run` 还检查 manifest、report、ledger、evidence、模型账本（如有）、Core 报告及声明支持关系。它发现意外内容变化，不是数字签名或防本地管理员的安全边界。

## 建议文件与独立清单检查

`proposal.json` 是只读建议，内含 `new_manifest` 和 `plan_check`。当前生成器校验结构、保留 test，并列出已知确定性/实体冲突是否仍在；它不移动、删除或重划分原数据，也不声称替用户重训。

`plan-check` 与生成建议共用检查规则。候选 JSON 使用 `contracts/plan-manifest.schema.json`：仅含 `source_manifest_digest`、完整 `new_manifest` 数组，可选 `schema_version: 1`。可从建议文件提取后编辑：

```sh
.venv/bin/python -c 'import json; from pathlib import Path; p=json.loads(Path("runs/my-audit/proposal.json").read_text()); out=Path("candidate-manifest.json"); out.open("x").write(json.dumps({k:p[k] for k in ("source_manifest_digest","new_manifest")},indent=2))'
.venv/bin/vli plan-check --run runs/my-audit --manifest candidate-manifest.json --out plan-check-result.json
```

每行必须包含 `path,image_split,included`，`included` 必须为 JSON 布尔值。所有原始图像恰好一行，不能增加/漏掉路径、改变 split 或排除 test。编辑时只调整非 test 行的 `included`；完整的 `proposal.json` 含其他字段，不能直接作为候选输入。

检查先核验原报告、证据、登记文档和当前输入；结果绑定原 manifest/report、证据和候选清单摘要，列出旧/新保留关系、受影响 split 与支持证据。候选相似关系、人审同源确认不会变成精确相等约束；实体约束只适用于已确认的新实体泛化目标。费用/时间单独记录为此次本地检查，不改写原审计账本。

0 仅代表已接纳证据中的已知冲突消除。原审计为 PARTIAL、未检查后缀或未知元数据时，这些覆盖缺口仍保留；不重新执行 Core，不产生全量无泄漏结论。输出默认 stdout；`--out` 必须是新文件，不能写入原审计（含修订祖先）或登记数据目录，也不能覆盖登记文档。检查不应用建议；类别/样本平衡、人工批准、重训及独立评测仍需另行完成。

`proposal-export --run runs/my-audit --format csv --out suggestion.csv` 导出逐图的原/新保留关系、split、原因、证据引用及审计摘要。默认格式 JSON，含完整覆盖信息。命令重新核验原图和有效证据，再生成建议；不信任可编辑的旧 `proposal.json`。没有任何已接纳图像审计的运行拒绝导出可行动建议。

CSV 的可变文本单元格统一使用 `text:` 加 JSON 字符串的可还原编码，并通过标准 CSV writer 引用/转义。它是展示格式，不能直接当作数据输入清单；JSON 保留原始值。格式记录为 `text-json-v1`，只作文本解码，不执行公式。CSV 不改变 source/test，也不代表重训或独立评测完成。输出路径采用与 `plan-check` 相同的保护和不可覆盖规则。

## 进程内接口

`workflow.run_task/run_baseline`、`interaction.resume_run/import_review`、`recovery.recover_interrupted` 和 `integrity.verify_run` 是当前宿主入口；它们仍执行相同验证与预算逻辑。`evaluation_worker`、`evaluation_scoring` 仅供宿主评测启动，不是注册给 Planner 的工具。Python 模块接口目前不承诺独立稳定的第三方 SDK 兼容性。
# Revision attempt accounting

An answer/review revision reserves its Core identity work before launching it. `pending-revision.json` binds an unfinished attempt to the original run; subsequent `resume`/`review-import` first conservatively recovers that attempt and carries its consumed budget forward. A failed attempt may leave `revision-failure.json` and no published report until recovery. Repeating a recovered payload returns its PARTIAL report without a new Core call. See [ADR-013](adr/013-revision-budget-reservation.md).

New reports include `publication` with the measured finalization interval, accepted HTML hash, snapshot scope and accounting-commit boundary. Full content is rendered/written once under reservation; `report.pending.*` is unaccepted until final publication/checkpoint. A failed publication records `publication-failure.json`; `recover` may quarantine an unaccepted partial publication, but rejects tampering with an already accepted report. See [ADR-014](adr/014-single-pass-finalization.md).

`eval-run --provider-config <private.json>`：仅在配置摘要、模型、endpoint、提示词和任务/registry 都匹配冻结时执行真实 D；无配置时 D 维持 blocked。A/B/C/D 任务使用相同资源限额和输入，评分子进程独立读取真值。已授权的自然对照采用 `model_billing_policy: provider_balance_only`，费用不估算，接口失败停止。参见 [EVALUATION.md](EVALUATION.md)。

## Coverage baseline and live interaction (2026-10-28)

`vli run --mode coverage-rules` selects a deterministic coverage policy: base first, then an admissible all/transform/local profile using the same coverage-v2 bounds as the real Agent. It makes zero model requests. It cannot be combined with explicit profiles. Evaluation condition `C_plus` is enabled by the explicit five-condition protocol `[A,B,C,C_plus,D]`; original four-condition protocols remain valid. Incomplete requested scope remains PARTIAL.

`eval-interaction --provider-config <matching-local-config>` enables real initial D planning when the frozen model and task authorization match. The scripted answer broker then invokes the existing cumulative-budget `resume` host revision; this does not call the model again. C/D scorer provenance and question origin remain separate.


## Goal-aware bounded coverage v3

`vli run --mode coverage-rules-v3` runs deterministic bounded coverage with zero model calls. Existing `coverage-rules` keeps v2. Agent configurations opt in with `planner_policy: coverage-v3`; the frozen model prompt/authorization must match. In an authorized detection experiment C_plus selects that same policy and its manifest is checked.

V3 exposes goal prerequisites independently of content scope. Successful finalization requires goal/field confirmation and entity interpretation; actionable required work cannot be skipped. Supplemental content scans can attempt work under existing Core caps even if a worst-case bound does not fit. Incomplete supplements retain evidence, missing scope and PARTIAL; another profile cannot be used to evade the incomplete scan. No input edits or larger limits are implied.


## 显式继续与本地工作台（2026-11-08）

`vli resume --run RUN --answers answers.json` 保持确定性修订。增加 `--continue-investigation` 后启动新一轮；默认 `--mode coverage-rules-v3`，也可在有效授权下用 `--mode agent --provider-config ...`。无新答案但明确继续时可省略 `--answers`。重复请求 ID 幂等；需要另一轮时用新的 `--request-id`。累计工具、模型及动作预算不重置。

Python `continue_run(run, mode=..., request_id=...)` 复用原证据；`scripted_test_only` 回调仅为工程验收接口。远程授权还要求 `continuation_allowed: true`、原任务授权来源链及原会话预算绑定（仅限合法答案引起的目标/字段确认修订，输入、披露和额度保持原授权范围）。

`vli workbench --runs DIRECTORY --port 8765` 仅监听 127.0.0.1。DIRECTORY 的直接子目录必须是已有审计。工作台提供回答、复核、新修订、预算和本地 C_plus 继续；没有远程模型开关。POST 校验本机 Origin、进程令牌、当前报告摘要及请求 ID。只有登记证据资源可读取，私有登记和凭据文件不在白名单中。

当前Core为固定0.9本地快照；现有白名单profile/预算接口保持不变，不接收ORB近似检索profile，不透传任意CLI选项。安装不使用猜测的发布URL，见CORE_090_MIGRATION.md。
