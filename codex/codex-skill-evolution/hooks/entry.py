#!/usr/bin/env python3
"""安装路径适配；旧核心原字节保留，状态与版本逻辑不改。"""
import importlib.util
from pathlib import Path
import re
import shlex


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("skill_lifecycle_core", ROOT / "hooks/codex_skill_lifecycle.py")
CORE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CORE)
original_instruction = CORE.review_instruction
original_prompt = CORE.prompt


def instruction(review_id):
    return re.sub(r"python3 [^\n]*?/\.codex/hooks/codex_skill_lifecycle\.py",
                  lambda _: "python3 " + shlex.quote(str(ROOT / "hooks/entry.py")),
                  original_instruction(review_id))


def prompt(event):
    result = original_prompt(event)
    output = result["hookSpecificOutput"]
    output["additionalContext"] = re.sub(
        r"`[^`]+/\.codex/skills/codex-skill-lifecycle/SKILL\.md`",
        lambda _: "`" + str(ROOT / "skills/codex-skill-lifecycle/SKILL.md") + "`",
        output["additionalContext"])
    output["additionalContext"] = output["additionalContext"].replace(
        "/Users/liuruotong", "~")
    return result


CORE.review_instruction = instruction
CORE.prompt = prompt

if __name__ == "__main__":
    CORE.main()
