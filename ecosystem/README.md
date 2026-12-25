# 将图像检查接入其他 openJiuwen 应用

运行 run-demo.sh 完成依赖安装。示例在项目根目录执行。插件是 SDK 的本地函数工具，未声明为 Hub 上架插件。

```python
import asyncio
from pathlib import Path
from visionleak_investigator.audit_plugin import make_tool

tool = make_tool({"lab": (Path("examples/parts"), Path("examples/parts.csv"))},
                 Path("runs/plugin").resolve(), max_runs=1)
print(asyncio.run(tool.invoke({"dataset_id":"lab"})))
```

宿主负责可信目录和输出位置。图像目录按 train、validation、test 划分。CSV 可为 None，此时不能判断实体覆盖。默认每个工具实例接受一次有效任务。工具只接收登记 ID，返回 run_id、state、claims、questions、profiles、audits、unchanged。宿主凭 run_id 在本地读取 report.html。未登记、超额、执行失败分别返回 unknown_dataset、session_limit、audit_failed。完整运行记录含本地路径和缩略图，请勿公开。

对照测试见 tests/acceptance/test_judge_plugin.py。独立 CSV 技能位于 dataset-leakage-investigation，可单独分发，无需 SDK。技能统计按实体，图像插件另查文件内容与候选。两者均不修改原数据。
