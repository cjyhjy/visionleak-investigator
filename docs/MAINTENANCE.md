# 本地基线与维护边界

当前Investigator0.2.0，固定Core0.9本地未发布快照。历史Core0.8真实模型研究与I05交付属于各自冻结来源，不因安装升级重新标记。

|职责|主要模块|维护约束/对应验证|
|---|---|---|
|CLI与本地交互|cli.py、workbench.py|只调用服务层；来源/修订/loopback门禁见test_workbench.py|
|审计编排|workflow.py|唯一工具执行/累计账本入口；base与验证强制先执行，见test_core_080.py和test_core_090.py|
|Core宿主|core.py、runtime.py、scripts/core_inspect.mjs|固定产物/运行文件；白名单参数；不实现第二个检测器/报告身份算法|
|任务与证据|domain.py、metadata.py、integrity.py|合法确认和输入来源；未知不作事实，报告检查点和父修订绑定|
|跨轮继续|interaction.py、review_state.py、recovery.py|共享预算、输入变化停复用、幂等与中断保守扣账，见test_continuation.py|
|规则/规划|rules.py、planner_scope.py、planner_host.py、planning.py|范围/动作门禁属于宿主；不把模型意见写成确认事实|
|模型与费用|deepseek.py、model_budget.py、usage_budget.py、cny_budget.py|当前项目显式授权；会话累计账本不重置；不读取其他项目凭据|
|报告与建议|presentation.py、reporting.py、plan_check.py|离线可读、明确未完成范围；建议不自动改图/划分|
|安装与打包|bootstrap_core.py、pin_core.py、fetch_core.py、local_delivery.py|安装操作显式；本地快照不猜公共URL；按锁/清单验证并拒绝覆盖|
|历史研究|reports/*冻结目录、I02/I03 worker/scorer|研究工件只读；旧脚本带原源码/配置绑定，不以当前环境重跑当作历史验收|

本次没有为拆模块而搬移生产代码。既有workflow.py集中编排和多个独立模型账本仍是未来维护时需要仔细处理的边界；表格是职责索引，不声称消除了耦合或完成了全仓独立安全审查。

## 本地提交与比较

- `9f37fb66`保存适配前已验收Core0.8的源码、锁、测试、文档和指定验收摘要。
- 后续0.9适配提交与I03事后诊断/交接提交分开，`git log --oneline -3`可定位；使用`git show <提交>:core.lock.json`核查当时依赖。
- 原始运行目录、私有授权、虚拟环境、缓存、Core归档和交付ZIP不纳入源码提交；使用单独归档及SHA-256保留。Git HEAD不代替缺省排除的实验数据。
- 对旧版本复现使用新检出/新目录，不在当前工作树reset/clean。Core0.8与0.9安装副本保留，不能仅替换lock后复用其他版本运行文件。
- 本轮无push、tag、远端CI或发布。先前未纳入本次提交的本地研究/日志保持原位置；不为获得干净Git状态删除它们。

## 验证分层

1. 源码/依赖变化：针对性合同＋适当完整回归；Core变化另需新生成真实审计、doctor和新副本安装。
2. 原实验真实性：查看原provider轨迹/usage/协议/源码快照，或运行I05独立离线校验；不能用当前mock或回放冒充新模型运行。
3. 事后诊断：reports/i03-posthoc-diagnosis-20261109，只读分析封存包；不改变原收益门槛与结论。
4. 公开交付：许可证、推送/CI、发布各自记录，不能用本地通过代替。
