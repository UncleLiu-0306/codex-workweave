#!/usr/bin/env python3
"""Antigravity Skill 自进化适配入口；复用 codex_skill_lifecycle 核心账本与版本逻辑。"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home()
DEFAULT_STATE_ROOT = (HOME / ".gemini" / "antigravity" / "plugin_data" / ROOT.name / "skill-lifecycle").resolve()
DEFAULT_ALLOWED_ROOTS = (
    HOME / ".gemini" / "config" / "skills",
    HOME / ".gemini" / "skills",
    HOME / ".agents" / "skills",
    HOME / ".codex" / "skills",
    HOME / ".claude" / "skills",
    HOME / ".hermes" / "skills",
)
INTERRUPT_REASONS = {
    "USER_CANCELED",
    "ERROR",
    "MAX_INVOCATIONS",
    "MAX_FORCED_INVOCATIONS",
    "MAX_TOKEN_BUDGET_EXCEEDED",
    "TERMINAL_CUSTOM_HOOK",
}


def _extract_state_root_arg(argv: list[str]) -> tuple[str | None, list[str]]:
    state_root = None
    cleaned: list[str] = []
    idx = 0
    while idx < len(argv):
        arg = argv[idx]
        if arg == "--state-root":
            if idx + 1 >= len(argv):
                raise SystemExit("--state-root requires a path")
            state_root = argv[idx + 1]
            idx += 2
            continue
        if arg.startswith("--state-root="):
            state_root = arg.split("=", 1)[1]
            idx += 1
            continue
        cleaned.append(arg)
        idx += 1
    return state_root, cleaned


def _resolve_state_root(cli_state_root: str | None) -> Path:
    if cli_state_root:
        return Path(cli_state_root).expanduser().resolve()
    if os.environ.get("AGY_SKILL_LIFECYCLE_ROOT"):
        return Path(os.environ["AGY_SKILL_LIFECYCLE_ROOT"]).expanduser().resolve()
    if os.environ.get("CODEX_SKILL_LIFECYCLE_ROOT"):
        return Path(os.environ["CODEX_SKILL_LIFECYCLE_ROOT"]).expanduser().resolve()
    if os.environ.get("PLUGIN_DATA"):
        return (Path(os.environ["PLUGIN_DATA"]).expanduser() / "skill-lifecycle").resolve()
    return DEFAULT_STATE_ROOT


def _resolve_core_path() -> Path:
    installed_core = ROOT / "hooks" / "codex_skill_lifecycle.py"
    if installed_core.is_file():
        return installed_core
    repo_core = ROOT.parents[1] / "plugins" / "codex-skill-evolution" / "hooks" / "codex_skill_lifecycle.py"
    if repo_core.is_file():
        return repo_core
    raise FileNotFoundError("codex_skill_lifecycle.py not found in plugin or repository")


def _load_core(state_root: Path):
    os.environ["CODEX_SKILL_LIFECYCLE_ROOT"] = str(state_root)
    if os.environ.get("AGY_SESSIONS_ROOT"):
        os.environ.setdefault("CODEX_RECOVERY_SESSIONS_ROOT", os.environ["AGY_SESSIONS_ROOT"])
    else:
        os.environ.setdefault("CODEX_RECOVERY_SESSIONS_ROOT", str(HOME / ".gemini"))
    os.environ.setdefault(
        "CODEX_SKILL_ALLOWED_ROOTS",
        os.pathsep.join(str(p) for p in DEFAULT_ALLOWED_ROOTS),
    )

    core_path = _resolve_core_path()
    spec = importlib.util.spec_from_file_location("agy_skill_lifecycle_core", core_path)
    core = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(core)
    return core


def _patch_core(core, state_root: Path):
    original_instruction = core.review_instruction
    original_prompt = core.prompt
    entry_cmd = "python3 " + shlex.quote(str(ROOT / "hooks" / "agy_entry.py"))
    if state_root.resolve() != DEFAULT_STATE_ROOT:
        entry_cmd += " --state-root " + shlex.quote(str(state_root))
    skill_path = str(ROOT / "skills" / "agy-skill-lifecycle" / "SKILL.md")

    def instruction(review_id: str) -> str:
        return re.sub(
            r"python3 [^\n]*?/\.codex/hooks/codex_skill_lifecycle\.py",
            lambda _: entry_cmd,
            original_instruction(review_id),
        )

    def prompt(event: dict) -> dict:
        result = original_prompt(event)
        output = result.get("hookSpecificOutput", {})
        if isinstance(output.get("additionalContext"), str):
            output["additionalContext"] = re.sub(
                r"`[^`]+/\.codex/skills/codex-skill-lifecycle/SKILL\.md`",
                lambda _: f"`{skill_path}`",
                output["additionalContext"],
            )
        return result

    core.review_instruction = instruction
    core.prompt = prompt
    return core


def _read_full_content(transcript_path: Path, step_index: int | None) -> str | None:
    if step_index is None:
        return None
    full_path = transcript_path.with_name("transcript_full.jsonl")
    if not full_path.is_file():
        return None
    try:
        with full_path.open(encoding="utf-8") as stream:
            for raw_line in stream:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if entry.get("step_index") == step_index and isinstance(entry.get("content"), str):
                    return entry["content"]
    except OSError:
        return None
    return None


def inspect_transcript(transcript_path: str | None) -> tuple[str | None, str | None]:
    if not transcript_path:
        return None, None
    path = Path(str(transcript_path)).expanduser()
    if not path.is_file():
        return None, None

    last_user_step: int | None = None
    last_assistant_entry: dict | None = None
    try:
        with path.open(encoding="utf-8") as stream:
            for raw_line in stream:
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(entry, dict):
                    continue
                entry_type = entry.get("type")
                source = entry.get("source")
                if entry_type == "USER_INPUT" and source in (None, "", "USER_EXPLICIT"):
                    step_idx = entry.get("step_index")
                    if isinstance(step_idx, int):
                        last_user_step = step_idx
                    last_assistant_entry = None
                elif (
                    source == "MODEL"
                    and entry_type == "PLANNER_RESPONSE"
                    and not entry.get("tool_calls")
                    and entry.get("status") in (None, "", "DONE")
                ):
                    step_idx = entry.get("step_index")
                    if last_user_step is None or not isinstance(step_idx, int) or step_idx > last_user_step:
                        last_assistant_entry = entry
    except OSError:
        return None, None

    turn_id = f"step-{last_user_step}" if last_user_step is not None else None
    assistant_text: str | None = None
    if last_assistant_entry is not None:
        truncated = last_assistant_entry.get("truncated_fields") or []
        if "content" in truncated:
            assistant_text = _read_full_content(path, last_assistant_entry.get("step_index"))
        if assistant_text is None and isinstance(last_assistant_entry.get("content"), str):
            assistant_text = last_assistant_entry["content"]
    return turn_id, assistant_text


def _sanitize_session_id(raw: object) -> str | None:
    if raw is None:
        return None
    text = re.sub(r"[^A-Za-z0-9_-]", "-", str(raw).strip())
    return text if text and re.fullmatch(r"[A-Za-z0-9_-]+", text) else None


def map_agy_event(core, event: dict, include_assistant: bool = False) -> dict:
    transcript_path = event.get("transcriptPath") or event.get("transcript_path")
    raw_sid = event.get("conversationId") or event.get("sessionId") or event.get("session_id")
    if not raw_sid and transcript_path:
        match = re.search(r"([0-9a-f]{8}-[0-9a-f-]{20,})", str(transcript_path), re.IGNORECASE)
        if match:
            raw_sid = match.group(1)
    session_id = _sanitize_session_id(raw_sid)

    workspace_paths = event.get("workspacePaths")
    first_ws = None
    if isinstance(workspace_paths, list):
        first_ws = next((p for p in workspace_paths if isinstance(p, str) and p.strip()), None)
    cwd = event.get("cwd") or first_ws or os.getcwd()

    turn_id, assistant_message = inspect_transcript(transcript_path)
    if turn_id is None and event.get("lastUserInput"):
        turn_id = f"input-{core.digest(str(event['lastUserInput']))[:12]}"

    mapped = {
        "session_id": session_id,
        "turn_id": turn_id,
        "cwd": cwd,
        "transcript_path": transcript_path,
        "stop_hook_active": bool(event.get("continuationActive")),
    }
    if include_assistant and assistant_message is not None:
        mapped["last_assistant_message"] = assistant_message
    return mapped


def handle_pre_invocation(core, event: dict) -> dict:
    mapped = map_agy_event(core, event, include_assistant=False)
    if not mapped.get("session_id") or not mapped.get("turn_id"):
        return {"injectSteps": []}
    current = core.record(dict(mapped, hook_event_name="UserPromptSubmit"))
    if not current.get("recorded"):
        return {"injectSteps": []}
    prompt_res = core.prompt(mapped)
    context = prompt_res.get("hookSpecificOutput", {}).get("additionalContext", "")
    if not context:
        return {"injectSteps": []}
    return {"injectSteps": [{"systemMessage": {"systemMessage": context}}]}


def handle_stop(core, event: dict) -> dict:
    if event.get("fullyIdle") is False:
        return {}
    reason = str(event.get("terminationReason") or "")
    if reason == "TERMINAL_STEP_TYPE":
        return {}
    mapped = map_agy_event(core, event, include_assistant=True)
    if not mapped.get("session_id") or not mapped.get("turn_id"):
        return {}
    if reason in INTERRUPT_REASONS:
        core.record(dict(mapped, hook_event_name="Interrupt"))
        return {}
    res = core.stop(mapped)
    if res.get("decision") == "block":
        return {
            "decision": "continue",
            "reason": res.get("reason") or "请补做本轮 Skill 复盘；仍有已授权可执行工作则继续，结束时保留业务结论。",
        }
    return {}


def main(argv: list[str] | None = None) -> None:
    raw_argv = sys.argv[1:] if argv is None else list(argv)
    cli_state_root, cleaned_argv = _extract_state_root_arg(raw_argv)
    state_root = _resolve_state_root(cli_state_root)
    core = _patch_core(_load_core(state_root), state_root)

    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("pre-invocation", "stop", "status", "settle", "bump"))
    parser.add_argument("--review-id")
    parser.add_argument("--status")
    parser.add_argument("--skill-name")
    parser.add_argument("--reason")
    parser.add_argument("--evidence")
    parser.add_argument("--skill-dir")
    parser.add_argument("--change-type", choices=("major", "minor", "patch"))
    parser.add_argument("--summary")
    parser.add_argument("--validation")
    args = parser.parse_args(cleaned_argv)

    if args.action in {"pre-invocation", "stop"}:
        try:
            event = json.load(sys.stdin)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"invalid hook JSON: {exc}")
        try:
            if args.action == "pre-invocation":
                result = handle_pre_invocation(core, event)
            else:
                result = handle_stop(core, event)
        except (OSError, ValueError, KeyError) as exc:
            if args.action == "pre-invocation":
                msg = "Skill 复盘状态异常，未宣称成功；保留原记录等待恢复：" + core.safe_text(exc)
                result = {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}
            else:
                result = {}
    elif args.action == "status":
        with core.locked():
            records = core.read_records()
        result = {
            "pending": [x for x in records if x.get("status") in {"pending", "failed"} or x.get("delivery_failure")],
            "total": len(records),
        }
    elif args.action == "settle":
        if not args.review_id or not args.status:
            raise SystemExit("settle requires --review-id and --status")
        result = core.settle(args.review_id, args.status, args.skill_name, args.reason, args.evidence, args.skill_dir)
    else:
        if not args.skill_dir or not args.change_type or not args.summary or not args.validation:
            raise SystemExit("bump requires --skill-dir, --change-type, --summary and actual --validation")
        result = core.bump(args.skill_dir, args.change_type, args.summary, args.review_id, args.validation)

    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
