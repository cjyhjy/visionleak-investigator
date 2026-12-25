# Core 0.8.0 接入（历史迁移记录）

> 当前已适配 Core 0.9.0；请使用 [0.9 安装说明](CORE_090_MIGRATION.md) 和 [README](../README.md)。下文保留 0.8 阶段的来源、安装及缓存语义，不作为当前安装指令。

本轮依赖：固定 v0.8.0 / a66c773622b86d54b333e534900ef501a600a1c1。来源、下载摘要、旧锁和安装收据在 `reports/core-080-integration/`。原 Core 工作树未修改；旧依赖保留在 `.deps/visionleak-core-060`。

基础 `base/transform/local/all` 不自动启用 ORB。分阶段 exact/perceptual/local 共用 Investigator 累计比较额度，宿主显式划分 Core 的独立上限；报告逐阶段显示完整性。不是断点或增量审计。

可选 ORB：用 Python 3.12 创建 `.venv-orb`，执行 `.venv-orb/bin/python -m pip install -r requirements-orb.txt`。在任务中配置 `core_options.enable_orb: true`，并在 limits 中显式配置 `max_orb_comparisons_total`、`max_orb_pair_checks_total`、`max_orb_pixels_total`，再以 `--profiles base,orb` 运行。没有这些独立额度就不执行。模型不能提供解释器、命令或环境。

`core_options.use_cache: true` 启用项目 `.cache/core-080` 中的指纹缓存；不减免比较、逻辑源像素或精确复验费用。0.8.0 上游还包含 ORB 特征/匹配缓存，但本适配器有意不为 ORB 传递缓存路径：其逻辑工作量与执行上限的关系仍需单独验收。不要把此限制写成上游没有该功能。

旧报告保留原 Core 身份、auditId 和复核绑定。`vli report --run <old>` 可校验保存的产物与输入；原数据已搬迁时用 `--artifact-only` 仅校验保存产物，此模式不声明当前数据仍有效；新 Core 下不重新解释旧 engine 的精确复验，不允许对旧锁执行 resume/continue。需要旧版本重新复验时使用独立旧环境；新调查建立新审计。

干净安装继续使用 README 的 fetch/bootstrap/pin 流程。`upgrade_core_080.py` 是本次从已核验 0.6.0 安装迁移的显式工具，不是运行时自动升级器。历史 0.6.0 评测数字不改标为新版本结果。


I05下载修正：0.8.0发布ZIP约119MiB，原fetch脚本100MiB上限不够；2026-11-09将有限下载上限改为256MiB，HTTPS来源、固定SHA-256、临时文件清理和拒绝覆盖合同不变。该修正只涉及显式安装，不改变Core或审计/策略行为；原实验源码已另行封存。
