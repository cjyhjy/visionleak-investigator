"""Local-only openJiuwen tool. Dataset and output locations are host decisions."""
import asyncio
from collections import Counter
from pathlib import Path
from uuid import uuid4
from .common import PROJECT, file_hash, read_json
from .integrity import verify_run
from .openjiuwen_runtime import run_guarded_workflow
from .workflow import run_task, ActionGuard, action


def summary(report: dict) -> dict:
    return dict(state=report["state"], claims=dict(Counter(
        c["claim_type"] for c in report["claims"])), questions=[
        q["question_code"] for q in report["questions"]],
        audits=report["budget"]["spent"]["audit_runs"],
        profiles=list(report["coverage"]["profiles"]),
        unchanged=report["coverage"]["source_unchanged"])


def make_tool(catalog: dict[str, tuple[Path, Path | None]], output: Path,
              max_runs: int = 1):
    """Bind a trusted catalog of (split root, optional CSV) to a bounded tool."""
    from openjiuwen.core.foundation.tool import tool
    from threading import Lock
    lock = Lock()
    entries = dict(catalog)

    def execute(key: str) -> dict:
        nonlocal max_runs
        with lock:
            if key not in entries:
                return {"error": "unknown_dataset"}
            if max_runs < 1:
                return {"error": "session_limit"}
            max_runs -= 1
        root, csv = entries[key]
        run_id = uuid4().hex
        target = output / run_id
        task = read_json(PROJECT / "examples/task.example.json")
        task.update(task_id="audit-" + run_id[:10], context_refs=[],
                    request_text="请检查跨划分图像重复、旋转和裁切候选，实验目标待确认。",
                    metadata_ref="samples" if csv else None, entity_key=None)
        registry = {"datasets": {task["dataset_ref"]: str(root.resolve())},
                    "documents": {}, "confirmations": {}}
        if csv:
            registry["documents"]["samples"] = dict(path=str(csv.resolve()), sha256=file_hash(csv))

        def dispatch(request: dict) -> dict:
            ActionGuard(set(), []).check(request)
            if request != action("base"):
                raise ValueError("Only the registered audit is permitted")
            run_task(task, registry, target, mode="coverage-rules-v3")
            report = verify_run(target, recompute_identity=True)
            return {"run_id": run_id, **summary(report)}
        return run_guarded_workflow(action("base"), dispatch)

    @tool(name="visionleak_audit", description="Audit a registered image split locally. Return counts and clarification codes only. Never infer actual training use.")
    async def audit(dataset_id: str) -> dict:
        """Run a bounded audit by registered dataset identifier."""
        try:
            return await asyncio.to_thread(execute, dataset_id)
        except Exception:
            return {"error": "audit_failed"}
    return audit
