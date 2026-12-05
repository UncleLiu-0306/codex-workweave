#!/usr/bin/env python3
"""Claude Code 安装路径适配；旧核心原字节保留，状态与版本逻辑不改。"""
import importlib.util
import os
import re
import shlex
from pathlib import Path

HOME = Path.home()
ROOT = Path(__file__).resolve().parents[1]

# 设置 Claude Code 专属路径，必须在加载核心模块前完成（核心模块级变量依赖这些 env var）
os.environ.setdefault("CODEX_SKILL_LIFECYCLE_ROOT", str(HOME / ".claude" / "skill-lifecycle"))
os.environ.setdefault("CODEX_RECOVERY_SESSIONS_ROOT", str(HOME / ".claude" / "projects"))
os.environ.setdefault(
    "CODEX_SKILL_ALLOWED_ROOTS",
    os.pathsep.join([
        str(HOME / ".claude" / "skills"),
        str(HOME / ".codex" / "skills"),
        str(HOME / ".agents" / "skills"),
        str(HOME / ".hermes" / "skills"),
    ]),
)

SPEC = importlib.util.spec_from_file_location(
    "claude_skill_lifecycle_core",
    ROOT / "hooks" / "codex_skill_lifecycle.py",
)
CORE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CORE)

original_instruction = CORE.review_instruction
original_prompt = CORE.prompt


def instruction(review_id: str) -> str:
    return re.sub(
        r"python3 [^\n]*?/\.codex/hooks/codex_skill_lifecycle\.py",
        lambda _: "python3 " + shlex.quote(str(ROOT / "hooks" / "entry.py")),
        original_instruction(review_id),
    )


def prompt(event: dict) -> dict:
    result = original_prompt(event)
    output = result["hookSpecificOutput"]
    output["additionalContext"] = re.sub(
        r"`[^`]+/(?:\.codex|\.claude)/skills/(?:codex|claude)-skill-lifecycle/SKILL\.md`",
        lambda _: "`" + str(ROOT / "skills" / "claude-skill-lifecycle" / "SKILL.md") + "`",
        output["additionalContext"],
    )
    output["additionalContext"] = output["additionalContext"].replace(
        str(HOME), "~"
    )
    return result


CORE.review_instruction = instruction
CORE.prompt = prompt

if __name__ == "__main__":
    CORE.main()
