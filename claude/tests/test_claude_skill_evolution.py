from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from typing import Optional


CLAUDE = Path(__file__).resolve().parents[1]
REPO = CLAUDE.parent
PACKAGE = CLAUDE / "claude-skill-evolution"
CORE_PATH = REPO / "codex" / "codex-skill-evolution" / "hooks" / "codex_skill_lifecycle.py"
ENTRY = PACKAGE / "hooks" / "entry.py"
HOOKS_JSON = PACKAGE / "hooks" / "hooks.json"
SKILL_MD = PACKAGE / "skills" / "claude-skill-lifecycle" / "SKILL.md"


ENV_KEYS = (
    "CODEX_SKILL_LIFECYCLE_ROOT",
    "CODEX_RECOVERY_SESSIONS_ROOT",
    "CODEX_SKILL_ALLOWED_ROOTS",
)


def _load_entry(state_root: Optional[Path] = None, skill_root: Optional[Path] = None) -> object:
    """在隔离 env 下加载 entry 模块；state_root 为 None 时验证默认路径。"""
    env_backup = {k: os.environ.get(k) for k in ENV_KEYS}
    if state_root is not None:
        os.environ["CODEX_SKILL_LIFECYCLE_ROOT"] = str(state_root)
        os.environ["CODEX_RECOVERY_SESSIONS_ROOT"] = str(state_root / "projects")
        os.environ["CODEX_SKILL_ALLOWED_ROOTS"] = str(skill_root or (state_root / "skills"))
    else:
        for k in ENV_KEYS:
            os.environ.pop(k, None)
    # 确保每次加载都是全新模块（避免核心模块级 PATH 变量污染）
    for mod_name in list(sys.modules):
        if "skill_lifecycle" in mod_name or "claude_skill" in mod_name:
            del sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location("test_entry", ENTRY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    # 恢复 env
    for k, v in env_backup.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    return mod


def _call_entry(args: list[str], stdin_obj: dict | None = None,
                state_root: str | None = None, skill_root: str | None = None,
                env_extra: dict | None = None) -> dict:
    """子进程调用 entry.py，完全隔离 env。"""
    env = {
        k: v for k, v in os.environ.items()
        if k not in ("CODEX_SKILL_LIFECYCLE_ROOT", "CODEX_RECOVERY_SESSIONS_ROOT", "CODEX_SKILL_ALLOWED_ROOTS")
    }
    if state_root:
        env["CODEX_SKILL_LIFECYCLE_ROOT"] = state_root
        env["CODEX_RECOVERY_SESSIONS_ROOT"] = str(Path(state_root) / "projects")
    if skill_root:
        env["CODEX_SKILL_ALLOWED_ROOTS"] = skill_root
    if env_extra:
        env.update(env_extra)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, str(ENTRY), *args],
        input=json.dumps(stdin_obj) if stdin_obj is not None else None,
        text=True,
        capture_output=True,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"entry.py {args} failed ({proc.returncode}):\n{proc.stderr}")
    return json.loads(proc.stdout)


class StructureTests(unittest.TestCase):
    """仓库结构：文件存在且格式正确。"""

    def test_plugin_directory_exists(self):
        self.assertTrue(PACKAGE.is_dir(), f"plugin dir missing: {PACKAGE}")

    def test_hooks_json_exists_and_valid(self):
        self.assertTrue(HOOKS_JSON.is_file(), f"hooks.json missing: {HOOKS_JSON}")
        data = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
        self.assertIn("hooks", data)
        for event in ("UserPromptSubmit", "PreToolUse", "Stop"):
            self.assertIn(event, data["hooks"], f"missing hook event: {event}")

    def test_hooks_use_plugin_root_var(self):
        data = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
        all_cmds = []
        for hooks in data["hooks"].values():
            for group in hooks:
                for h in group.get("hooks", []):
                    all_cmds.append(h.get("command", ""))
        for cmd in all_cmds:
            self.assertIn("${CLAUDE_PLUGIN_ROOT}", cmd,
                          f"hook command missing CLAUDE_PLUGIN_ROOT: {cmd}")
            self.assertIn("entry.py", cmd)

    def test_entry_py_exists(self):
        self.assertTrue(ENTRY.is_file(), f"entry.py missing: {ENTRY}")

    def test_core_symlink_resolves(self):
        core_link = PACKAGE / "hooks" / "codex_skill_lifecycle.py"
        self.assertTrue(core_link.exists(), "core symlink broken")
        self.assertTrue(core_link.is_symlink() or core_link.is_file(),
                        "core should be symlink or file")
        self.assertEqual(core_link.resolve(), CORE_PATH.resolve(),
                         "core symlink should point to codex plugin core")

    def test_skill_md_exists(self):
        self.assertTrue(SKILL_MD.is_file(), f"SKILL.md missing: {SKILL_MD}")

    def test_skill_md_frontmatter(self):
        content = SKILL_MD.read_text(encoding="utf-8")
        self.assertIn("name: claude-skill-lifecycle", content)
        self.assertIn("scope: claude", content)
        self.assertRegex(content, r"version:\s*\d+\.\d+\.\d+")

    def test_project_aliases_reference_exists(self):
        aliases = PACKAGE / "skills" / "claude-skill-lifecycle" / "references" / "project-aliases.md"
        self.assertTrue(aliases.is_file(), f"project-aliases.md missing: {aliases}")

    def test_claude_host_tools_and_tests(self):
        self.assertTrue((CLAUDE / "tools" / "install_claude_plugin.py").is_file(),
                        "install script missing")
        self.assertTrue((CLAUDE / "tests" / "test_claude_skill_evolution.py").is_file(),
                        "test file missing")

    def test_root_symlinks(self):
        for rel in ("tests/test_claude_skill_evolution.py", "tools/install_claude_plugin.py"):
            link = REPO / rel
            self.assertTrue(link.exists(), f"root symlink missing: {link}")
            self.assertTrue(link.is_symlink(), f"should be symlink: {link}")
            self.assertEqual(link.resolve(), (CLAUDE / rel).resolve())

    def test_claude_plugin_marketplace_json(self):
        mkt = REPO / ".claude-plugin" / "marketplace.json"
        self.assertTrue(mkt.is_file(), f".claude-plugin/marketplace.json missing: {mkt}")
        data = json.loads(mkt.read_text(encoding="utf-8"))
        self.assertEqual(data["name"], "codex-workweave")
        names = [p["name"] for p in data.get("plugins", [])]
        self.assertIn("claude-skill-evolution", names)


class EntryEnvIsolationTests(unittest.TestCase):
    """entry.py 设置 Claude Code 专属路径，不影响 Codex 账本。"""

    def test_state_root_defaults_to_claude(self):
        mod = _load_entry()
        self.assertIn(".claude", str(mod.CORE.STATE_ROOT))
        self.assertNotIn(".codex", str(mod.CORE.STATE_ROOT))

    def test_allowed_roots_includes_claude_skills(self):
        mod = _load_entry()
        roots = str(mod.CORE.ALLOWED_SKILL_ROOTS)
        self.assertIn(".claude", roots)
        self.assertIn(".agents", roots)

    def test_codex_state_root_not_used(self):
        mod = _load_entry()
        state = str(mod.CORE.STATE_ROOT)
        self.assertNotIn("/.codex/skill-lifecycle", state)


class EntryPathPatchTests(unittest.TestCase):
    """entry.py 正确替换 SKILL.md 路径和命令路径。"""

    def test_review_instruction_uses_entry_path(self):
        with tempfile.TemporaryDirectory(prefix="claude-patch-test-") as tmp:
            mod = _load_entry(Path(tmp) / "state")
            instr = mod.instruction("test-review-id-abc123")
            # 不应含旧 Codex 命令路径
            self.assertNotIn("/.codex/hooks/codex_skill_lifecycle.py", instr)
            # 应含 entry.py 路径
            self.assertIn("entry.py", instr)

    def test_prompt_patches_skill_md_path(self):
        with tempfile.TemporaryDirectory(prefix="claude-patch-test-") as tmp:
            mod = _load_entry(Path(tmp) / "state")
            event = {
                "session_id": "test-patch-session",
                "turn_id": "test-patch-turn",
                "cwd": tmp,
            }
            result = mod.prompt(event)
            ctx = result.get("hookSpecificOutput", {}).get("additionalContext", "")
            self.assertIn("claude-skill-lifecycle", ctx,
                          f"prompt context missing claude-skill-lifecycle: {ctx[:300]}")
            # 不应含旧 Codex skill path
            self.assertNotIn("codex-skill-lifecycle/SKILL.md", ctx)


class HookFlowTests(unittest.TestCase):
    """完整 Hook 流：登记 → 结清 → Stop 放行。"""

    def setUp(self):
        self._tmpdir = tempfile.mkdtemp(prefix="claude-hook-test-")
        self._state = str(Path(self._tmpdir) / "state")
        self._skills = str(Path(self._tmpdir) / "skills")

    def tearDown(self):
        shutil.rmtree(self._tmpdir, ignore_errors=True)

    def _call(self, args, stdin_obj=None):
        return _call_entry(args, stdin_obj,
                           state_root=self._state,
                           skill_root=self._skills)

    def test_prompt_registers_pending(self):
        event = {"session_id": "hook-session-1", "turn_id": "hook-turn-1", "cwd": self._tmpdir}
        result = self._call(["prompt"], event)
        self.assertEqual(result.get("continue"), True)
        ctx = result.get("hookSpecificOutput", {}).get("additionalContext", "")
        self.assertTrue(ctx, "prompt should inject context")
        status = self._call(["status"])
        self.assertEqual(len(status["pending"]), 1)

    def test_pre_tool_registers_if_no_prompt(self):
        event = {"session_id": "hook-session-2", "turn_id": "hook-turn-2", "cwd": self._tmpdir}
        result = self._call(["pre-tool"], event)
        self.assertEqual(result.get("continue"), True)
        status = self._call(["status"])
        self.assertGreaterEqual(len(status["pending"]), 1)

    def test_settle_nothing_to_save(self):
        event = {"session_id": "hook-session-3", "turn_id": "hook-turn-3", "cwd": self._tmpdir}
        self._call(["prompt"], event)
        status = self._call(["status"])
        review_id = status["pending"][0]["review_id"]
        settle = self._call([
            "settle",
            "--review-id", review_id,
            "--status", "nothing_to_save",
            "--reason", "unit test: no reusable method",
            "--evidence", "hook-session-3/hook-turn-3",
        ])
        self.assertTrue(settle.get("settled"))
        self.assertEqual(settle["status"], "nothing_to_save")

    def test_stop_allows_after_settled(self):
        event = {"session_id": "hook-session-4", "turn_id": "hook-turn-4", "cwd": self._tmpdir}
        self._call(["prompt"], event)
        status = self._call(["status"])
        review_id = status["pending"][0]["review_id"]
        self._call([
            "settle", "--review-id", review_id, "--status", "nothing_to_save",
            "--reason", "unit test settled", "--evidence", "hook-session-4/hook-turn-4",
        ])
        stop_event = {**event, "stop_hook_active": False, "last_assistant_message": "task done"}
        stop_res = self._call(["stop"], stop_event)
        self.assertNotEqual(stop_res.get("decision"), "block",
                            f"stop should not block after settle: {stop_res}")

    def test_stop_blocks_once_if_not_settled(self):
        event = {"session_id": "hook-session-5", "turn_id": "hook-turn-5", "cwd": self._tmpdir}
        self._call(["prompt"], event)
        stop_event = {**event, "stop_hook_active": False, "last_assistant_message": "task done"}
        stop1 = self._call(["stop"], stop_event)
        self.assertEqual(stop1.get("decision"), "block",
                         f"first stop should block: {stop1}")
        # 第二次不再 block
        stop_event2 = {**event, "stop_hook_active": True, "last_assistant_message": "task done"}
        stop2 = self._call(["stop"], stop_event2)
        self.assertNotEqual(stop2.get("decision"), "block",
                            f"second stop should not block: {stop2}")

    def test_record_on_session_end(self):
        event = {
            "session_id": "hook-session-6",
            "turn_id": "hook-turn-6",
            "cwd": self._tmpdir,
            "hook_event_name": "SessionEnd",
        }
        result = self._call(["record"], event)
        self.assertEqual(result.get("continue"), True)

    def test_multiple_sessions_isolated(self):
        for i in range(3):
            event = {"session_id": f"multi-session-{i}", "turn_id": f"multi-turn-{i}",
                     "cwd": self._tmpdir}
            self._call(["prompt"], event)
        status = self._call(["status"])
        self.assertEqual(len(status["pending"]), 3)


class InstallSmokeTest(unittest.TestCase):
    """安装脚本 dry-run + smoke 验证。"""

    def test_dry_run(self):
        install_script = CLAUDE / "tools" / "install_claude_plugin.py"
        self.assertTrue(install_script.is_file())
        with tempfile.TemporaryDirectory(prefix="claude-install-dryrun-") as tmp:
            target = Path(tmp) / "plugins" / "claude-skill-evolution" / "0.1.0"
            skill_target = Path(tmp) / "skills" / "claude-skill-lifecycle"
            proc = subprocess.run(
                [sys.executable, str(install_script),
                 "--target", str(target),
                 "--skill-target", str(skill_target),
                 "--dry-run"],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                self.fail(f"install dry-run failed:\n{proc.stderr}")
            result = json.loads(proc.stdout)
            self.assertTrue(result.get("smoke_passed"))
            self.assertTrue(result.get("dry_run"))
            self.assertFalse(target.exists(), "dry-run should not create target")


if __name__ == "__main__":
    unittest.main()
