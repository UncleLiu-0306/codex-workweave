from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


CLAUDE = Path(__file__).resolve().parents[1]
REPO = CLAUDE.parent
PACKAGE = CLAUDE / "claude-skill-evolution"
ENTRY = PACKAGE / "hooks" / "entry.py"
HOOKS_JSON = PACKAGE / "hooks" / "hooks.json"
SKILL_MD = PACKAGE / "skills" / "claude-skill-lifecycle" / "SKILL.md"


def _load_entry(config: Path, state_root: Path | None = None):
    overrides = {"CLAUDE_CONFIG_DIR": str(config)}
    if state_root is not None:
        overrides["CLAUDE_SKILL_LIFECYCLE_ROOT"] = str(state_root)
    with patch.dict(os.environ, overrides):
        if state_root is None:
            os.environ.pop("CLAUDE_SKILL_LIFECYCLE_ROOT", None)
        spec = importlib.util.spec_from_file_location("test_entry", ENTRY)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod


def _call_entry(args: list[str], stdin_obj: dict | None = None, config=None) -> dict:
    env = dict(os.environ, CLAUDE_CONFIG_DIR=str(config))
    env.pop("CLAUDE_SKILL_LIFECYCLE_ROOT", None)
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
        for event in ("UserPromptSubmit", "PreToolUse", "Stop", "StopFailure", "SessionEnd"):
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

    def test_portable_core_matches_maintainer_recipe(self):
        core = PACKAGE / "hooks" / "codex_skill_lifecycle.py"
        recipe = importlib.util.spec_from_file_location("installer", CLAUDE / "tools/install_claude_plugin.py")
        installer = importlib.util.module_from_spec(recipe)
        recipe.loader.exec_module(installer)
        installer.check_bundle()
        self.assertFalse(core.is_symlink())
        self.assertNotIn(str(Path.home()) + "/.codex", core.read_text())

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
        manifest = json.loads((PACKAGE / ".claude-plugin/plugin.json").read_text())
        self.assertIn(manifest["name"], names)
        self.assertFalse(manifest["name"].startswith("claude-"))


class EntryEnvIsolationTests(unittest.TestCase):
    """entry.py 设置 Claude Code 专属路径，不影响 Codex 账本。"""

    def test_config_controls_state_transcripts_and_skill_roots(self):
        with tempfile.TemporaryDirectory(prefix="claude-config-") as tmp:
            config = Path(tmp) / "claude-config"
            with patch.dict(os.environ, {"CODEX_SKILL_LIFECYCLE_ROOT": str(Path(tmp) / "codex-ledger")}):
                mod = _load_entry(config)
            self.assertEqual(mod.CORE.STATE_ROOT, config.resolve() / "skill-lifecycle")
            self.assertEqual(mod.CORE.SESSION_ROOT, config.resolve() / "projects")
            self.assertIn(config.resolve() / "skills", mod.CORE.ALLOWED_SKILL_ROOTS)

    def test_claude_state_override(self):
        with tempfile.TemporaryDirectory(prefix="claude-config-") as tmp:
            root = Path(tmp)
            mod = _load_entry(root / "config", root / "custom-state")
            self.assertEqual(mod.CORE.STATE_ROOT.resolve(), root.resolve() / "custom-state")


class EntryPathPatchTests(unittest.TestCase):
    """entry.py 正确替换 SKILL.md 路径和命令路径。"""

    def test_review_instruction_uses_entry_path(self):
        with tempfile.TemporaryDirectory(prefix="claude-patch-test-") as tmp:
            mod = _load_entry(Path(tmp) / "state")
            instr = mod.instruction("test-review-id-abc123")
            # 不应含旧 Codex 命令路径
            self.assertNotIn("/.codex/hooks/codex_skill_lifecycle.py", instr)
            # 0.1.4：指令只保留 applied 路径提示，不再要求每轮执行 settle
            self.assertIn("applied", instr)
            self.assertIn("自动结清", instr)
            self.assertNotIn("nothing_to_save", instr)

    def test_prompt_patches_skill_md_path(self):
        with tempfile.TemporaryDirectory(prefix="claude-patch-test-") as tmp:
            mod = _load_entry(Path(tmp) / "state")
            event = {
                "session_id": "test-patch-session",
                "prompt_id": "test-patch-turn",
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
        self._config = Path(self._tmpdir) / "claude-config"

    def tearDown(self):
        shutil.rmtree(self._tmpdir, ignore_errors=True)

    def _call(self, args, stdin_obj=None):
        return _call_entry(args, stdin_obj, config=self._config)

    def test_prompt_registers_pending(self):
        event = {"session_id": "hook-session-1", "prompt_id": "hook-turn-1", "cwd": self._tmpdir}
        result = self._call(["prompt"], event)
        self.assertEqual(result.get("continue"), True)
        ctx = result.get("hookSpecificOutput", {}).get("additionalContext", "")
        self.assertTrue(ctx, "prompt should inject context")
        status = self._call(["status"])
        self.assertEqual(len(status["pending"]), 1)

    def test_pre_tool_registers_if_no_prompt(self):
        event = {"session_id": "hook-session-2", "prompt_id": "hook-turn-2", "cwd": self._tmpdir}
        result = self._call(["pre-tool"], event)
        self.assertEqual(result.get("continue"), True)
        status = self._call(["status"])
        self.assertGreaterEqual(len(status["pending"]), 1)

    def test_settle_nothing_to_save(self):
        event = {"session_id": "hook-session-3", "prompt_id": "hook-turn-3", "cwd": self._tmpdir}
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
        event = {"session_id": "hook-session-4", "prompt_id": "hook-turn-4", "cwd": self._tmpdir}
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

    def test_stop_auto_settles_pending_turn(self):
        """0.1.4：未结清轮次在 Stop 时由 hook 自动结清，全程不 block。"""
        event = {"session_id": "hook-session-5", "prompt_id": "hook-turn-5", "cwd": self._tmpdir}
        self._call(["prompt"], event)
        stop_event = {**event, "stop_hook_active": False, "last_assistant_message": "task done"}
        stop1 = self._call(["stop"], stop_event)
        self.assertNotEqual(stop1.get("decision"), "block",
                            f"stop should auto-settle and pass: {stop1}")
        # 账本里该轮不再 pending（自动结清为 nothing_to_save）
        status = self._call(["status"])
        self.assertFalse(
            any(p["session_id"] == "hook-session-5" and p["status"] == "pending"
                for p in status["pending"]),
            f"turn should be auto-settled, still pending: {status['pending']}")
        # 第二次 Stop 同样放行
        stop_event2 = {**event, "stop_hook_active": True, "last_assistant_message": "task done"}
        stop2 = self._call(["stop"], stop_event2)
        self.assertNotEqual(stop2.get("decision"), "block",
                            f"second stop should not block: {stop2}")

    def test_stop_pending_turn_requires_no_model_cooperation(self):
        """0.1.4：pending 轮次 Stop 自动结清，不再向模型注入任何命令。"""
        event = {"session_id": "hook-session-cmd", "prompt_id": "hook-turn-cmd", "cwd": self._tmpdir}
        self._call(["prompt"], event)
        stop_event = {**event, "stop_hook_active": False, "last_assistant_message": "task done"}
        stop1 = self._call(["stop"], stop_event)
        self.assertNotEqual(stop1.get("decision"), "block",
                            f"pending turn should auto-settle without block: {stop1}")
        # 不存在 reason 注入（不 block 就没有 reason）
        self.assertNotIn("reason", stop1)
        # 账本中该轮已不在 pending
        status = self._call(["status"])
        self.assertFalse(
            any(p["session_id"] == "hook-session-cmd" and p["status"] == "pending"
                for p in status["pending"]),
            f"turn should be settled by hook: {status['pending']}")

    def test_stop_pending_turn_settles_as_nothing_to_save(self):
        """0.1.4：pending 轮次自动结清后账本记录为 nothing_to_save。"""
        event = {"session_id": "hook-session-restate", "prompt_id": "hook-turn-restate",
                 "cwd": self._tmpdir}
        self._call(["prompt"], event)
        stop_event = {**event, "stop_hook_active": False,
                      "last_assistant_message": "task done"}
        self._call(["stop"], stop_event)
        # 重新触发一次 Stop 验证已结清（不再 block）
        stop2 = self._call(["stop"], {**event, "stop_hook_active": True,
                                      "last_assistant_message": "task done"})
        self.assertNotEqual(stop2.get("decision"), "block")
        # 通过 settle 幂等性验证：再对同一 review_id settle nothing_to_save 会因
        # 已结清而状态一致（或被拒绝降级），关键是账本不再有 pending 项
        status = self._call(["status"])
        self.assertFalse(
            any(p["session_id"] == "hook-session-restate" and p["status"] == "pending"
                for p in status["pending"]),
            f"turn should be auto-settled: {status['pending']}")

    def test_stop_receipt_missing_branch(self):
        """applied 结清但最终回复缺回执时，拦截理由要求补回执并保留业务答案。"""
        event = {"session_id": "hook-session-receipt", "prompt_id": "hook-turn-receipt",
                 "cwd": self._tmpdir}
        self._call(["prompt"], event)
        status = self._call(["status"])
        review_id = next(p["review_id"] for p in status["pending"]
                         if p["session_id"] == "hook-session-receipt")
        # 直接把账本记录改为已 applied 但缺回执展示
        state = self._config / "skill-lifecycle"
        q = state / "review-queue.jsonl"
        import json as _json
        lines = q.read_text(encoding="utf-8").strip().split("\n")
        rec = _json.loads(lines[-1])
        rec["status"] = "applied"
        rec["receipt"] = "复盘：已更新 test-skill 1.0.1，测试回执"
        rec["skill_updates"] = [{"path": "/tmp/test-skill", "version": "1.0.1",
                                 "skill_sha256": "x"}]
        rec.pop("stop_retry_count", None)
        lines[-1] = _json.dumps(rec, ensure_ascii=False)
        q.write_text("\n".join(lines) + "\n", encoding="utf-8")
        stop_event = {**event, "stop_hook_active": False,
                      "last_assistant_message": "业务答案63，但没有回执"}
        stop1 = self._call(["stop"], stop_event)
        self.assertEqual(stop1.get("decision"), "block")
        reason = stop1.get("reason", "")
        # 0.1.4：ECC 风格短描述，回执随 reason 给出，无 CLI 命令、无祈使句链
        self.assertIn("[Workweave]", reason)
        self.assertIn(review_id, reason)
        self.assertIn("复盘：已更新 test-skill", reason)
        self.assertNotIn("python3", reason, "reason should not embed CLI commands")
        self.assertNotIn("settle", reason, "reason should not name the settle subcommand")
        self.assertNotIn("原样完整重述", reason, "reason should stay a short state note")

    def test_exit_and_api_failure_preserve_exact_pending_turn(self):
        for hook in ("SessionEnd", "StopFailure"):
            with self.subTest(hook=hook):
                event = {"session_id": hook, "prompt_id": "prompt-1", "cwd": self._tmpdir}
                self._call(["prompt"], event)
                result = self._call(["record"], {**event, "hook_event_name": hook})
                record = next(p for p in self._call(["status"])["pending"] if p["session_id"] == hook)
                self.assertEqual(record["review_id"], result["review_id"])
                self.assertEqual(record["turn_id"], "prompt-1")
                self.assertEqual(record["status"], "failed")

    def test_next_prompt_recovers_only_abandoned_turn_in_same_session(self):
        event = {"session_id": "resumed-session", "prompt_id": "prompt-1", "cwd": self._tmpdir}
        self._call(["prompt"], event)
        self._call(["prompt"], {**event, "session_id": "another-session"})
        second = {**event, "prompt_id": "prompt-2"}
        result = self._call(["prompt"], second)
        self.assertIn("prompt-1", result["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("hookSpecificOutput", self._call(["pre-tool"], second))
        rows = {(p["session_id"], p["turn_id"]): p["status"] for p in self._call(["status"])["pending"]}
        self.assertEqual(rows, {
            ("resumed-session", "prompt-1"): "failed",
            ("resumed-session", "prompt-2"): "pending",
            ("another-session", "prompt-1"): "pending",
        })

    def test_multiple_sessions_isolated(self):
        for i in range(3):
            event = {"session_id": f"multi-session-{i}", "prompt_id": f"multi-turn-{i}",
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
            config = Path(tmp) / ".claude"
            proc = subprocess.run(
                [sys.executable, str(install_script), "--dry-run"],
                capture_output=True, text=True,
                env=dict(os.environ, CLAUDE_CONFIG_DIR=str(config), PYTHONDONTWRITEBYTECODE="1"),
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            result = json.loads(proc.stdout)
            self.assertTrue(result["smoke_passed"])
            self.assertTrue(result["dry_run"])
            self.assertFalse(config.exists(), "dry-run should not create Claude configuration")



if __name__ == "__main__":
    unittest.main()
