# Core 0.9.0 本地适配

当前依赖为用户指定本地工作区冻结的0.9.0候选，不声明GitHub/Mooncakes已发布。`core.lock.json`的`status=local-unpublished-snapshot`、精确source_digest/归档/编译产物摘要共同标识来源；commit只是原工作区HEAD，`commit_is_exact_source=false`。上游工作树只读，旧0.8安装保存在`.deps/visionleak-core-080-before-090`。

## 安装

从本地交付获取`visionleak-0.9.0-local-snapshot.zip`，核对core.lock.json的source_archive_sha256后，在源码新副本中执行：

```sh
uv sync --frozen
.venv/bin/python scripts/bootstrap_core.py --archive /绝对路径/visionleak-0.9.0-local-snapshot.zip --migrate-runtime --receipt reports/core090-runtime.json
.venv/bin/vli doctor --out reports/core090-doctor.json
.venv/bin/python -m pytest -q -rs
```

无需凭据，不调用模型。下载器对本地候选明确拒绝猜测公开URL；不能使用0.8发布ZIP填充0.9依赖。源码种子及平台安装严格核对运行文件；运行时迁移不允许改Core源码/Node版本。可选ORB继续在独立`.venv-orb`按requirements-orb.txt安装。

## 本次适配范围

- CLI引导层改为cli.mjs→audit-cli.mjs；固定运行文件、编译产物、能力与报告schema/身份验证保持生效。
- 新ORB profile包含OpenCV超出800点时的确定性截断策略及新的worker/profile摘要。新报告必须匹配新profile；旧报告仍属于当时Core。
- 继续开放base/transform/local/all以及显式启用的穷举ORB。任务累计额度和独立ORB账本不变，适配器仍最多512张ORB输入；不自动利用上游增大的硬上限扩大用户任务。
- 普通指纹缓存移入`.cache/core-090`，不与0.8运行缓存混用。
- 新ORB缓存、扫描前缀恢复、近似检索和索引预算暂不由Investigator开放。0.9缓存使phase逻辑工作包含复用、timing执行工作只统计新增；当前账本按原逻辑工作扣账，不能未经新协议就混为节省成本。即使use_cache=true，ORB调用也不传--cache或--include-orb-retrieval；带检索profile的外部报告拒绝按当前合同接纳。
- 上游的新复核批处理/迁移界面不替换Investigator已有修订/复核账本，不绕过当前证据等级或授权门禁。

## 历史证据

I02/I03真实模型评测与I05第一次干净交付均固定Core0.8.0。保留原报告、原源码、锁快照和包摘要，不改标为0.9效果证据，不用当前Core重解释旧identity。其离线字节/账本验证器在reports/i05-local-closeout-20261109/validation/；新0.9回归和新生成smoke单列于reports/core-090-adaptation/。

本次无新模型调用，不更改既有私有授权或74/512原累计账本，不开展新的留出研究。业务/真人、远端CI、许可证、公开发布均不由此适配完成。已验证0.8本地源码基线提交为9f37fb66；旧工作、失败记录和未纳入提交的原始数据保留。
