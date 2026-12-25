# VisionLeak Investigator

**同一个工件出现在训练集和测试集，是否违反实验目标？** 项目将图像内容证据、实体字段与人工确认分开保存，支持在不改动原图的情况下比较两种实验目标。

## openJiuwen 评委快速体验 · 2026-12

请完整下载或克隆本库，在可写目录下运行。推荐 macOS arm64，准备 Node.js 26.7.0、npm 和 uv。首次安装通过 uv 获取 Python 3.12.14 与锁定依赖，npm 安装 sharp，需要网络或已填充的缓存。支持 POSIX shell。Windows 请使用 WSL2，跨平台复现需另验。无需 API Key。

```sh
git clone https://github.com/cjyhjy/visionleak-investigator.git
cd visionleak-investigator
sh run-demo.sh
```

1. 输入 `audit`。独立的 openJiuwen LocalFunction 经 Workflow 启动 Core 0.9.0，检查 6 张合成法兰图。目标未知时保留 WAITING_USER。
2. 确认样例 entity_id 代表工件编号，输入 `1`。新工件泛化要求实体互斥。A17 和 B42 存在跨集合重叠。
3. 输入 `2`。同工件新视角允许实体重叠，但 B42 仍是同一文件的副本，需要复核。输入 `q` 退出。
4. 用浏览器打开终端打印的各版 report.html。修订保留初审，以证据身份校验支持复查。报告与 runs 目录可能含本地路径和图像，勿公开上传。

可传入自有样例。图像目录须有 train、test 等子目录，CSV 示例见 examples/parts.csv。只在已知 entity_id 表示实体且语义正确时确认。没有元数据时仅做内容审计并保留缺口。

```sh
sh run-demo.sh --images /absolute/path/to/splits --csv /absolute/path/to/samples.csv
.venv/bin/python -m pytest -q tests/acceptance/test_judge_plugin.py
```

**运行边界**　默认演示由确定性策略规划，SDK 和图像扫描真实执行，不发送远程模型请求。独立模型通道及授权条件见 [DeepSeek](docs/DEEPSEEK.md)。[工具和独立技能](ecosystem/README.md) 可分别复用。研发与交付使用了 AI 辅助，详见 [记录](docs/AI_USAGE.md)。

**依赖来源**　仓库 vendor/core090 随附 36 个分片，安装时自动还原原始 MIT 快照并核对归档摘要。无需寻找私人目录或另行下载 Core。未发布为上游正式版本。若安装中断，请保留失败日志，在新目录重新解压或克隆。无法写入 SDK 日志时换到有写权限的目录。

## 可选真实模型入口

默认演示不读取凭据。需要单独验证 DeepSeek 时，先完成本地安装，执行 `.venv/bin/python scripts/model_demo.py` 检查样例任务。仅当操作者同意承担 API 费用时，按 [私有配置说明](docs/DEEPSEEK.md) 在项目根目录创建权限为 0600 的 .env.local，使用自己的凭据，再显式执行下列命令。

```sh
.venv/bin/python scripts/model_demo.py --allow-paid-12
```

限定内置合成样例，使用官方 deepseek-flash 接口。最多 12 次请求、每次输出上限 2048 token，按实际用量付费，不保证固定金额。模型只接收脱敏结构化观察，回答由本地操作者确认。收到问题时可选 1 或 2，按提示输入 yes 确认字段。会话留在 runs/parts-model，已存在时拒绝重复调用。远程失败会停止，不会把本地结果标为模型成功。此次仅验证了接口契约和离线流程，未完成 0.9 远程调用。

## 原有技术说明（2026-11-09）

下文是前一阶段的手动部署、接口与研究记录。手工安装时，可在 uv sync 后运行 `.venv/bin/python scripts/assemble_core.py .cache/core.zip` 得到下文所需压缩包。部分实验路径指向本地保留的研究记录，不随演示版分发。


面向图像机器学习实验的本地数据划分审计应用。它将图像内容证据、实验目标、实体元数据、人工复核和总预算组织成可追溯流程，输出审计报告与只读修正建议，不移动或删除原图。

## 当前版本与验证状态

截至 2026-11-09，**Investigator 0.2.0 已适配 VisionLeak Core 0.9.0**。Core 来自摘要锁定的本地未发布快照，精确来源以 `core.lock.json` 为准；记录的上游 HEAD 不代表快照的全部源码字节。适配范围见 [0.9 迁移说明](docs/CORE_090_MIGRATION.md)。

| 范围 | 已记录结果与边界 |
|---|---|
| 当前 Core 0.9 本地验收 | 主工作区与新解压安装副本均 280 passed、0 skipped；doctor、真实 Core 新审计、报告身份及原图不变性通过 |
| 当前 openJiuwen 集成 | 锁定 0.1.19.post2；新副本本地 Workflow + 真实 Core 验收通过，该次无远程模型调用 |
| 历史 Core 0.8 模型多轮 | 3 条合成工程轨迹、10 次真实请求，其中 7 次在回答后；回答来自脚本，无真人研究 |
| 历史 Core 0.8 独立 I03 | 96 条轨迹、24 条 D 轨迹、60 次真实请求；D 与强规则 C_plus 的增量收益未建立 |
| 外部验证 | 当前版本远端 CI 未运行；业务/真人研究未完成；Investigator 许可证待负责人选择 |

当前交付与实测记录见 [DELIVERY](reports/core-090-adaptation/DELIVERY.md) 和 [VERIFY](reports/core-090-adaptation/VERIFY.md)。历史模型结果不改标为 0.9 模型验收；本次文档整理没有新增模型调用，也没有重新执行上述测试。

## 干净环境安装

需要 `uv`、Python **3.12.14**、Node **26.7.0**。Python 依赖由 `uv.lock` 固定；sharp **0.35.5** / libvips **8.18.7** 的原生运行锁来自 macOS arm64。

当前 Core 快照不通过公开下载器获取。先从本地交付包取得 `visionleak-0.9.0-local-snapshot.zip`，其 SHA-256 必须匹配 `core.lock.json`。在新的源码目录中执行：

```sh
UV_CACHE_DIR="$PWD/.cache/uv" UV_PYTHON_INSTALL_DIR="$PWD/.cache/python" uv sync --frozen
.venv/bin/python scripts/bootstrap_core.py --archive /绝对路径/visionleak-0.9.0-local-snapshot.zip --migrate-runtime --receipt reports/setup-runtime.json
.venv/bin/vli doctor
```

安装依赖需要联网；默认本地审计不联网、不需要模型密钥。bootstrap 验证归档摘要，安装到 `.deps`，按锁安装 sharp 并禁用 npm 安装脚本；已有安装拒绝覆盖。`--migrate-runtime` 保存平台迁移收据，不允许改动 Core 源码、产物或 Node 版本。不能用旧 0.8 归档替代 0.9 快照。

可选 ORB 使用独立环境：

```sh
uv venv .venv-orb --python .venv/bin/python
uv pip install --python .venv-orb/bin/python -r requirements-orb.txt
```

可选 openJiuwen SDK：`uv sync --frozen --extra agent`。启用真实模型还必须提供绑定任务、模型、外发范围和计量策略的显式授权，见 [DeepSeek 接入](docs/DEEPSEEK.md)。安装 SDK 不代表授权调用模型。

## 立即运行：无模型审计

在项目根目录执行，所有输出目录必须全新，且与图片目录互不包含：

```sh
.venv/bin/vli demo --out runs/my-fixture
.venv/bin/vli run --task runs/my-fixture/task.json --registry runs/my-fixture/registry.json --mode rules --out runs/my-audit
.venv/bin/vli report --run runs/my-audit --format html
```

`demo` 生成合成图与本机 registry；跨机器复现请重新生成，不直接使用历史报告里的绝对路径。`rules` 默认先 base，再按明确线索和预算选择补扫；`coverage-rules-v3` 是无模型覆盖规则。图像需按 train/validation/test 或 Core 支持的别名组织；实体 CSV 补充来源，不重定义 split。

报告保存原始工具结果、输入摘要、证据、覆盖缺口、预算账本、问题/复核和建议。`COMPLETED` 仅表示列明检查完成，不代表数据无风险。相似候选需要复核，不自动变为同源或泄漏事实。退出码：0=完成（可包含风险），2=部分完成，3=等待用户，1=输入/配置/执行错误。

## 回答、复核与继续调查

未知目标进入 `WAITING_USER`。由用户提供 `answers.json`，例如：

```json
{"actor":"dataset owner","goal":"new_entity_generalization","entity_key":"entity_id"}
```

`entity_key` 仅在已登记 CSV 时填写；文档和模型不能代替用户确认。

```sh
.venv/bin/vli resume --run runs/my-audit --answers answers.json
.venv/bin/vli resume --run runs/my-audit --continue-investigation --mode coverage-rules-v3 --request-id followup-001
.venv/bin/vli review-import --run runs/my-audit --review review.json
.venv/bin/vli recover --run runs/interrupted-audit
.venv/bin/vli workbench --runs runs --port 8765
```

普通 `resume` 只修订解释；显式 `--continue-investigation` 才继续工具/规划循环，远程模式需有效授权。各轮沿用累计预算，重复请求 ID 幂等。修订不覆盖旧记录；复用证据时注明未重跑 Core。恢复保守结算，不自动重发模型请求或恢复 Core 扫描前缀。

工作台仅监听 `127.0.0.1`，提供本地回答、复核、修订与无模型继续调查，没有远程模型开关。复核格式、建议导出和 plan-check 见 [API](docs/API.md)；报告阅读见 [REPORTS](docs/REPORTS.md)。

## 本地验证与演示

```sh
.venv/bin/python -m pytest -q -rs
.venv/bin/python scripts/ci_acceptance.py --out runs/fresh-audit
.venv/bin/python scripts/report_smoke.py --out runs/new-report-demo
```

基础环境可能跳过 ORB 专项；安装固定 ORB 环境后才能核查完整结果。报告 smoke 使用真实 Core，但回答与复核为明示脚本输入，不是新模型或真人实验。当前安装复现以 [VERIFY](reports/core-090-adaptation/VERIFY.md) 为准，演示流程见 [DEMO](docs/DEMO.md)。命令与日志索引在 `reports/commands.jsonl`。

CI 配置见 `.github/workflows/ci.yml`；配置存在不表示当前候选已通过远端或跨平台验收。本地 0.9 验收平台为 macOS ARM64。

## 能力与限制

- Core 提供字节/像素身份、感知/局部候选、报告身份和复验；Investigator 新增目标澄清、编排、累计预算、证据约束、修订复核与本地工作台。
- 当前支持 base/transform/local/all 及显式启用的穷举 ORB；适配器 ORB 输入上限仍为 512。新 ORB 缓存、扫描前缀恢复、近似检索与其索引预算尚未开放。
- 资源按预留与实际工作结算，未知失败保守扣账；没有 OS 硬内存上限。采样 RSS 可能漏掉短峰值，不作为精确峰值证明。
- 已有自然原图实验的正例主要为受控变换；合成工程验收、历史模型轨迹与业务数据发现分别归属，不宣称普遍检测收益或节省人工工时。
- 只读修正建议不直接改变数据，也不替代重新审计、训练和独立评价。完整性检查不防恶意本地管理员，不是数字签名或原子快照。

## 文档与历史证据索引

| 用途 | 入口 |
|---|---|
| 当前作品说明 | [SUBMISSION_DRAFT](docs/SUBMISSION_DRAFT.md) |
| 当前架构与接口 | [ARCHITECTURE](docs/ARCHITECTURE.md)、[API](docs/API.md) |
| 模式、开发辅助与来源 | [AI_USAGE](docs/AI_USAGE.md)、[第三方说明](THIRD_PARTY_NOTICES.md) |
| 当前维护与交接 | [MAINTENANCE](docs/MAINTENANCE.md)、[项目任务状态书](项目任务状态书.md) |
| 历史 0.8 多轮模型 | [live-080-v1](reports/multiturn-investigation/live-080-v1/README.md) |
| 历史 0.8 I03 留出与事后分析 | [independent-v1](reports/investigation-value/independent-v1/README.md)、[事后诊断](reports/i03-posthoc-diagnosis-20261109/README.md) |
| 早期自然原图受控变换实验 | [v1](reports/natural-cd-v1/README.md)、[v2](reports/natural-cd-v2/README.md)、[v3](reports/natural-cd-v3/README.md) |
| 早期目标/预算修复 | [goal-bounded-final](reports/goal-bounded-final/README.md) |

`docs/planning/` 是历史设计快照，`docs/adr/` 保存决策沿革；其中旧版号、拟议功能与赛事日期不是当前状态。封存报告、协议和交付 ZIP 不因文档更新改写。既有公开仓库为 https://github.com/cjyhjy/visionleak-investigator ，当前 0.9 适配尚未推送或发布；本地交付包也尚未包含本次文档整理。源码与 Core 不自动授予新的许可证，详见第三方说明。
