"""Interactive openJiuwen session. No credential or network required."""
import argparse
import asyncio
import contextlib
import json
import sys
from pathlib import Path
from visionleak_investigator.common import PROJECT, read_json
from visionleak_investigator.audit_plugin import make_tool, summary
from visionleak_investigator.interaction import resume_run
from visionleak_investigator.integrity import verify_run


def say(message: str) -> None:
    print(message, flush=True)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--images", type=Path, default=PROJECT / "examples/parts")
    p.add_argument("--csv", type=Path)
    args = p.parse_args()
    sample = args.images == PROJECT / "examples/parts"
    csv = args.csv or (PROJECT / "examples/parts.csv" if sample else None)
    if not args.images.is_dir() or (csv and not csv.is_file()):
        p.error("找不到图像目录或元数据。请核对路径。")
    output = PROJECT / "runs/judge"
    output.mkdir(exist_ok=True, parents=True)
    say("VisionLeak Investigator   /   openJiuwen + Core 0.9.0")
    say("本地规则规划 · 无模型调用 · 只读检查")
    if sample:
        say("样例：6 张合成法兰图，4 件工件。entity_id 表示工件编号。")
    choice = input("输入 audit 检查跨集合重复和实体重叠，其他输入退出 > ").strip()
    if choice != "audit":
        return
    say("调用 visionleak_audit → Workflow → Core，复验报告身份…")
    with (output / "sdk.log").open("a") as log, contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
        plugin = make_tool({"selected": (args.images, csv)}, output)
        result = asyncio.run(plugin.invoke({"dataset_id": "selected"}))
    if "error" in result:
        raise ValueError(result["error"])
    run = output / result["run_id"]
    say("检查范围：" + " → ".join(result["profiles"]))
    say("审计编号：" + run.name)
    say("初审：" + result["state"] + "   已复验字节重复：" + str(result["claims"].get("byte_identity", 0)))
    say("初审报告：" + str((run / "report.html").relative_to(PROJECT)))
    if not csv or result["state"] != "WAITING_USER":
        return
    say("请确认 entity_id 是工件编号，并选择评测目标。")
    say("1  全新工件泛化     2  已见工件的新视角     q  保留待确认")
    while True:
        key = input("目标 > ").strip()
        if key == 'q':
            break
        if key not in ('1', '2'):
            say("请输入 1、2 或 q。")
            continue
        goal = "new_entity_generalization" if key == '1' else "same_entity_new_view"
        revised = resume_run(run, {"actor": "local operator", "goal": goal, "entity_key": "entity_id"})
        path = Path(revised["revision"]["path"])
        verified = verify_run(path)
        data = summary(verified)
        say(("全新工件" if key == '1' else "同工件新视角") + "   " + data["state"])
        say("目标冲突数：" + str(data["claims"].get("goal_conflict", 0)) +
            "   字节重复数：" + str(data["claims"].get("byte_identity", 0)))
        say(f"累计扫描：{data['audits']}   原图未改动：{data['unchanged']}   本次复用图像证据")
        say("修订报告：" + str((path / "report.html").relative_to(PROJECT)))
        say("请人工复核候选。可切换目标比较结论，或输入 q 结束。")


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("会话结束，已有报告保留。")
    except (OSError, ValueError, RuntimeError) as exc:
        sys.exit(f"会话未完成：{exc}。请检查输入及 runs/judge/sdk.log。")
