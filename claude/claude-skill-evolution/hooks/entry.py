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
        f"只有确有经过验证的可复用方法时，才读取 `{SKILL}`，"
        "按其规则完成 bump 和 settle（--status applied --skill-dir <Skill绝对路径>），"
        "并在最终回复中说明。普通问答无需操作，hook 会自动结清账本。"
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
    if result.get("decision") != "block":
        return result

    # 0.1.4: Rewrite both blocking cases using ECC v2 patterns:
    # - Pending (not settled): auto-settle from the hook directly, no model cooperation.
    # - Applied/drafted with missing receipt: short ECC-style state description, no CLI command.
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

        if not item or not item.get("review_id"):
            return result

        rid = item["review_id"]
        is_complete = item.get("status") in {"applied", "drafted", "nothing_to_save"}

        if not is_complete:
            # Pending turn: settle directly from the hook instead of injecting an
            # imperative command. ECC v2 research showed Stop reason as a command
            # channel is unreliable across routing layers (and was deprecated in ECC v1).
            try:
                CORE.settle(
                    review_id=rid,
                    status="nothing_to_save",
                    skill_name=None,
                    reason="Stop hook 自动结清：本轮无需 Skill 更新",
                    evidence=(
                        f"{event2.get('session_id', 'unknown')}/"
                        f"{event2.get('turn_id', 'unknown')}"
                    ),
                    skill_path=None,
                )
                return {"continue": True}
            except (SystemExit, Exception):
                return result  # settle failed; keep original block as fallback

        # Applied/drafted but receipt missing: short ECC-style state description.
        # No imperative CLI commands; the receipt line is a cosmetic reminder only.
        receipt = item.get("receipt") or ""
        result["reason"] = (
            f"[Workweave] 本轮 Skill 已更新（review_id={rid}，status={item.get('status')}）。"
            f"最终回复请附：「{receipt}」"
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
