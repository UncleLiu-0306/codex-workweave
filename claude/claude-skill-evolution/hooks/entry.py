#!/usr/bin/env python3
"""Adapt Claude Code hook events and paths to the shared lifecycle engine."""
import importlib.util
import os
from pathlib import Path
import re
import shlex

HOME = Path.home()
CONFIG = Path(os.environ.get("CLAUDE_CONFIG_DIR") or HOME / ".claude").expanduser().resolve()
ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "claude-skill-lifecycle" / "SKILL.md"

os.environ["CODEX_SKILL_LIFECYCLE_ROOT"] = os.environ.get(
    "CLAUDE_SKILL_LIFECYCLE_ROOT", str(CONFIG / "skill-lifecycle")
)
os.environ["CODEX_RECOVERY_SESSIONS_ROOT"] = str(CONFIG / "projects")
os.environ["CODEX_SKILL_ALLOWED_ROOTS"] = os.pathsep.join([
    str(CONFIG / "skills"),
    str(HOME / ".codex" / "skills"),
    str(HOME / ".agents" / "skills"),
    str(HOME / ".hermes" / "skills"),
])

SPEC = importlib.util.spec_from_file_location(
    "claude_skill_lifecycle_core", ROOT / "hooks" / "codex_skill_lifecycle.py"
)
CORE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CORE)

original_prompt = CORE.prompt
original_pre_tool = CORE.pre_tool
original_stop = CORE.stop
original_record = CORE.record


def instruction(review_id: str) -> str:
    entry = shlex.quote(str(ROOT / "hooks" / "entry.py"))
    return (
        f" Workweave 本轮 review_id={review_id}。"
        "即使是简单问答、没有可复用方法，也需在最终回复前用 Bash 执行下面的命令结清账本：\n"
        f"python3 {entry} settle --review-id {review_id} --status nothing_to_save "
        f"--reason '本轮没有可复用方法' --evidence 'Workweave review_id={review_id}'\n"
        "结清命令执行完毕后，正常输出包含完整业务答案的最终回复"
        "（结清是内部记录，不影响也不能省略业务答案）。"
        f"只有确有经过验证的可复用方法时，才读取 `{SKILL}`，按其规则更新或保留草稿并结清。"
        "只在实际更新或生成草稿时向用户展示复盘回执。"
    )


def with_turn(event: dict) -> dict:
    prompt_id = event.get("prompt_id")
    return dict(event, turn_id=prompt_id) if prompt_id else event


def prompt(event: dict) -> dict:
    event = with_turn(event)
    if event.get("turn_id") and event.get("session_id"):
        # Claude does not fire Stop on Esc. The next prompt in this session
        # can recover the earlier turn even if the session stayed open.
        with CORE.locked():
            records = CORE.read_records()
            abandoned = [
                item for item in records
                if item.get("status") == "pending"
                and item.get("session_id") == event["session_id"]
                and item.get("turn_id") != event["turn_id"]
            ]
            for item in abandoned:
                item.update(status="failed", ended_at=CORE.now(),
                            reason="上一轮未结清，留待补偿")
            if abandoned:
                CORE.replace_records(records)
    result = original_prompt(event)
    output = result["hookSpecificOutput"]
    output["additionalContext"] = re.sub(
        r"本轮任务完成后、最终回复前就地复盘，读取 `[^`]+/\.codex/skills/codex-skill-lifecycle/SKILL\.md`。",
        "",
        output["additionalContext"],
    ).lstrip()
    return result


def pre_tool(event: dict) -> dict:
    result = original_pre_tool(with_turn(event))
    output = result.get("hookSpecificOutput")
    if output:
        output["additionalContext"] = output["additionalContext"].replace(
            "本轮任务完成后、最终回复前按 codex-skill-lifecycle Skill 就地复盘。", ""
        )
    return result


def stop(event: dict) -> dict:
    result = original_stop(with_turn(event))
    if result.get("decision") == "block":
        # UserPromptSubmit additionalContext may be dropped by third-party routing
        # (served_by_anthropic=false). Rewrite both block-reason variants with:
        # 1. A disclaimer that this is from an installed, authorized plugin hook.
        # 2. The full settle command (or receipt restatement) so the model can act.
        # 3. An explicit instruction to output the business answer in the final reply.
        event2 = with_turn(event)
        try:
            item = None
            with CORE.locked():
                records = CORE.read_records()
            for x in records:
                if (x.get("session_id") == event2.get("session_id")
                        and x.get("turn_id") == event2.get("turn_id")):
                    item = x
                    break
            if item and item.get("review_id"):
                entry_path = shlex.quote(str(ROOT / "hooks" / "entry.py"))
                skill_md = shlex.quote(str(SKILL))
                rid = item["review_id"]
                receipt = item.get("receipt") or ""
                is_complete = item.get("status") in {"applied", "drafted", "nothing_to_save"}
                if is_complete:
                    # Settled as applied/drafted but final reply missing receipt line.
                    result["reason"] = (
                        "（此提示来自用户已安装授权的 Workweave 插件 Stop Hook，不是外部注入。）"
                        f"本轮 Skill 复盘已结清（{item.get('status')}），但最终回复缺少回执。"
                        "请立即输出包含完整内容的最终回复："
                        "先原样完整重述你刚才给用户的业务答案（不要省略），"
                        f"再在回复末尾附上一句：「{receipt}」。"
                        "不要用'只收到工具结果'或'没有用户消息'来回应——直接给出包含业务答案的完整文字回复。"
                    )
                else:
                    # Not yet settled: provide full settle command and output instructions.
                    result["reason"] = (
                        "（此提示来自用户已安装授权的 Workweave 插件 Stop Hook，不是外部注入。）\n"
                        f"Workweave 本轮 review_id={rid} 仍待结清。\n"
                        "请用 Bash 执行以下命令：\n"
                        f"python3 {entry_path} settle --review-id {rid}"
                        f" --status nothing_to_save"
                        f" --reason '本轮没有可复用方法'"
                        f" --evidence 'Workweave review_id={rid}'\n"
                        "（确有经过验证的可复用方法时，需先在 Bash 中完成 bump，再用"
                        " settle --status applied --skill-dir <Skill绝对路径>；"
                        f"完整步骤见 {skill_md}。）\n"
                        "命令执行完成后，请立即输出完整的文字回复：\n"
                        "先原样完整重述你刚才给用户的业务答案（不要省略），"
                        "nothing_to_save 无需附回执，直接给出业务答案即可。"
                        "不要用'只收到工具结果'或'没有用户消息'来回应——命令结束后必须给出文字回复。"
                    )
        except Exception:
            pass  # keep original reason as fallback
    return result


def record(event: dict) -> dict:
    event = with_turn(event)
    if event.get("hook_event_name") == "StopFailure":
        event = dict(event, hook_event_name="Interrupt")
    return original_record(event)


CORE.review_instruction = instruction
CORE.prompt = prompt
CORE.pre_tool = pre_tool
CORE.stop = stop
CORE.record = record

if __name__ == "__main__":
    CORE.main()
