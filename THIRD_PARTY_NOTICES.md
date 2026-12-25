# 第三方组件、数据来源与 AI 使用说明

更新：2026-11-09。当前应用 Investigator 0.2.0，依赖 Core 0.9.0 本地未发布快照；版本与来源不再沿用早期 0.6 安装说明。

## 代码与依赖

- **VisionLeak Core 0.9.0**：来源 https://github.com/cjyhjy/moonbit-visionleak ，MIT；当前使用内容摘要固定的本地快照。`core.lock.json` 记录归档 SHA-256、source_digest、编译产物摘要及 `commit_is_exact_source=false`，原 HEAD 只作来源记录。Core 的原 LICENSE 保留在独立安装的 `.deps/visionleak-core/LICENSE` 与快照中；不重新许可其源码。指纹、候选检索、报告身份和 verify 属于既有 Core 成果。
- **openJiuwen 0.1.19.post2**：通过 PyPI 安装，官方来源 https://github.com/openJiuwen-ai/agent-core ，版本/摘要见 `uv.lock`。当前支持本地 Workflow，并有历史授权模型动作调度证据；不能描述为始终仅无模型使用。SDK 的许可证以固定发行物自带 LICENSE/metadata 为准，本仓库不复制 SDK 源码。
- **Python 与图像依赖**：Pillow、jsonschema、psutil、pytest 等由 `uv.lock` 固定；sharp 及其传递依赖由 Core 的 package-lock 固定。psutil 7.2.2 安装元数据声明 BSD-3-Clause，历史许可摘要见 `reports/licenses/base-dev-v3.json`。可选 ORB 的 OpenCV/NumPy 版本由 `requirements-orb.txt` 固定，分别遵循其发行物许可。它们均不作为本项目新增算法。
- **Harness²**：仅为设计方法参考，没有复制或运行其执行器，不声称复现研究结论。

依赖锁是版本/完整性记录，不替代许可证。若后续重新分发第三方源码或二进制，应保留对应发行物要求的 LICENSE、NOTICE 与署名；当前安装环境也不是可任意复制的交付内容。

## 数据与模型

- 默认演示使用程序生成合成图和明示脚本回答/复核；无真人参与证据。
- 历史自然原图研究包括从 Open Images/CVDF 获取、登记为 CC BY 2.0 的照片及受控变换，作者、原链接与修改说明见各实验目录的 ATTRIBUTION/catalog。不得用“全部合成、无外部照片”概括整个项目，也不将登记元数据当作对任意再分发用途的批准。
- 历史授权实验实际请求 DeepSeek；模型仅接收获准的结构化摘要，没有向模型发送原图、缩略图、私有路径、原始文本或评测真值。当前 0.9 本地适配未新增远程模型调用。具体模式、用量与证据归属见 [AI_USAGE](docs/AI_USAGE.md)。
- Core 旧素材只用于开发/回归，不能冒称 Investigator 新独立测试。实际打包时仅纳入具备对应使用/分发依据的材料及必要署名，不默认将全部历史研究素材公开。

## 项目权利与发布状态

Investigator 尚未由负责人选择项目许可证；既有第三方许可保持不变。负责人此前授权独立公开仓库的源码/设计/合成素材与工程证据发布，不等于发布软件包、披露私有配置、新数据集或接受赛事条款。当前 0.9 适配是本地版本，尚未推送/发布。

提交创意材料时应区分赛前 Core 既有成果、第三方组件与本项目新增工作；赛事提交时的权利确认及获奖开源/CLA 条款由负责人核对，不由本说明代替接受。
