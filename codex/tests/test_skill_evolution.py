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
from unittest import mock


CODEX = Path(__file__).resolve().parents[1]
REPO = CODEX.parent
PACKAGE = CODEX / "codex-skill-evolution"
CORE_TEXT = (PACKAGE / "hooks/codex_skill_lifecycle.py").read_text()
OLD_SCRIPT = re.search(r"python3 ([^\n]*?/\.codex/hooks/codex_skill_lifecycle\.py)", CORE_TEXT).group(1)
OLD_SKILL = re.search(r"`([^`]+/\.codex/skills/codex-skill-lifecycle/SKILL\.md)`", CORE_TEXT).group(1)
SPEC = importlib.util.spec_from_file_location("evolution_migration", CODEX / "tools/migrate_skill_evolution.py")
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


class EvolutionTests(unittest.TestCase):
    def test_repository_only_distributes_skill_evolution(self):
        marketplace = json.loads((REPO / ".agents/plugins/marketplace.json").read_text())
        self.assertEqual(marketplace["name"], "codex-workweave")
        self.assertEqual([p["name"] for p in marketplace["plugins"]], ["codex-skill-evolution"])
        self.assertEqual(REPO / marketplace["plugins"][0]["source"]["path"], PACKAGE)
        self.assertEqual({p.name for p in CODEX.iterdir() if p.name not in {"tests", "tools"}},
                         {"codex-skill-evolution"})
        legacy = REPO / "plugins/codex-skill-evolution"
        self.assertTrue(legacy.is_symlink())
        self.assertEqual(legacy.resolve(), PACKAGE)
        for host, files in (("codex", ("tools/migrate_skill_evolution.py", "tests/test_skill_evolution.py")),
                            ("antigravity", ("tools/install_antigravity_plugin.py",
                                             "tests/test_antigravity_skill_evolution.py"))):
            for file in files:
                self.assertEqual((REPO / file).resolve(), REPO / host / file)
        for path in ("tools/migrate.py", "tests/test_packaging.py", "tests/test_plan.py",
                     "docs/implementation-plan.md"):
            self.assertFalse((REPO / path).exists(), path)

    def test_frozen_core_tests_and_references(self):
        baseline = json.loads((PACKAGE / "baseline-sha256.json").read_text())
        adapted = json.loads((PACKAGE / "adapted-sha256.json").read_text())
        self.assertEqual(set(adapted), {
            "skills/codex-skill-lifecycle/SKILL.md",
            "skills/codex-skill-lifecycle/CHANGELOG.md",
            "skills/codex-skill-lifecycle/tests/native_skill_lifecycle_acceptance.py"})
        for name, expected in baseline.items():
            self.assertEqual(M.sha(PACKAGE / name), adapted.get(name, expected), name)

    def call(self, package, root, action, payload=None):
        env = dict(os.environ, CODEX_HOME=str(root), CODEX_SKILL_LIFECYCLE_ROOT=str(root / "skill-lifecycle"),
                   CODEX_RECOVERY_SESSIONS_ROOT=str(root / "sessions"), PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run([sys.executable, str(package / "hooks/entry.py"), *action],
                                input=json.dumps(payload) if payload is not None else None,
                                text=True, capture_output=True, env=env, cwd=str(root))
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_relocated_prompt_pretool_and_stop(self):
        with tempfile.TemporaryDirectory(prefix="evolution space ") as tmp:
            root = Path(tmp)
            installed = (root / "installed plugin").resolve()
            shutil.copytree(PACKAGE, installed)
            event = {"session_id": "s1", "turn_id": "t1", "cwd": str(root)}
            result = self.call(installed, root, ["prompt"], event)
            text = result["hookSpecificOutput"]["additionalContext"]
            self.assertIn(str(installed / "skills/codex-skill-lifecycle/SKILL.md"), text)
            self.assertIn(shlex.quote(str(installed / "hooks/entry.py")), text)
            self.assertNotIn("/.codex/hooks/codex_skill_lifecycle.py", text)
            item = self.call(installed, root, ["status"])["pending"][0]
            self.call(installed, root, ["settle", "--review-id", item["review_id"], "--status", "nothing_to_save",
                                        "--reason", "路径迁移验收", "--evidence", "s1/t1"])
            self.assertEqual(self.call(installed, root, ["stop"], event), {"continue": True})
            event["turn_id"] = "t2"
            injected = self.call(installed, root, ["pre-tool"], event)
            self.assertIn(shlex.quote(str(installed / "hooks/entry.py")), injected["hookSpecificOutput"]["additionalContext"])
            self.assertEqual(self.call(installed, root, ["pre-tool"], event), {"continue": True})

    def test_all_registered_hooks_start_from_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hooks = json.loads((PACKAGE / "hooks/hooks.json").read_text())["hooks"]
            self.assertEqual(set(hooks), {"UserPromptSubmit", "PreToolUse", "Stop", "SessionEnd", "Interrupt"})
            for groups in hooks.values():
                for group in groups:
                    for hook in group["hooks"]:
                        args = shlex.split(hook["command"].replace("${PLUGIN_ROOT}", str(PACKAGE)))
                        self.call(PACKAGE, root, args[2:], {})

    def test_migration_keeps_third_party_data_and_old_cli_then_rolls_back(self):
        with tempfile.TemporaryDirectory(prefix="evolution migration ") as tmp:
            root = Path(tmp)
            home = root / "home"
            (home / "hooks").mkdir(parents=True)
            script = home / "hooks/codex_skill_lifecycle.py"
            shutil.copy2(PACKAGE / "hooks/codex_skill_lifecycle.py", script)
            skill = home / "skills/codex-skill-lifecycle"
            shutil.copytree(PACKAGE / "skills/codex-skill-lifecycle", skill)
            agents = home / "AGENTS.md"
            agents.write_text("keep\n~/.codex/skills/codex-skill-lifecycle/SKILL.md\n")
            original_agents = agents.read_bytes()
            other = {"type": "command", "command": "rtk hook codex"}
            original = {"hooks": {"PreToolUse": [{"matcher": ".*", "hooks": [
                {"command": "python3 " + shlex.quote(str(script)) + " pre-tool"}, other]}]}}
            M.write(home / "hooks.json", original)
            data = home / "skill-lifecycle/review-queue.jsonl"
            data.parent.mkdir(); data.write_text('{"review_id":"old","status":"failed"}\n')
            before_data = data.read_bytes()
            backup = root / "backup"
            M.apply(home, PACKAGE, backup, M.package_hash(PACKAGE))
            migrated_agents = agents.read_bytes()
            self.assertIn(str(PACKAGE), agents.read_text())
            self.assertEqual(json.loads((home / "hooks.json").read_text())["hooks"]["PreToolUse"][0]["hooks"], [other])
            self.assertFalse((skill / "SKILL.md").exists())
            self.assertTrue((skill / "references/project-aliases.md").is_file())
            self.assertEqual(script.resolve(), PACKAGE / "hooks/entry.py")
            result = subprocess.run([sys.executable, str(script), "status"],
                                    env=dict(os.environ, CODEX_HOME=str(home)), capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["pending"][0]["review_id"], "old")
            self.assertEqual(data.read_bytes(), before_data)
            agents.write_text("changed by another owner")
            with self.assertRaisesRegex(ValueError, "AGENTS changed"):
                M.rollback(home, backup)
            agents.write_bytes(migrated_agents)
            (skill / "new-user-file").write_text("preserve")
            with self.assertRaisesRegex(ValueError, "new files"):
                M.rollback(home, backup)
            (skill / "new-user-file").unlink()
            M.rollback(home, backup)
            self.assertEqual(agents.read_bytes(), original_agents)
            self.assertEqual(json.loads((home / "hooks.json").read_text()), original)
            self.assertFalse(script.is_symlink())
            self.assertTrue((skill / "SKILL.md").is_file())
            self.assertEqual(data.read_bytes(), before_data)

    def test_wrong_candidate_does_not_touch_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                M.apply(root, PACKAGE, root / "backup", "wrong")
            self.assertFalse((root / "backup").exists())

    def test_filter_preserves_other_hook_group_positions(self):
        home = Path("/example/.codex")
        old = {"hooks": [{"command": "python3 /example/.codex/hooks/codex_skill_lifecycle.py pre-tool"}]}
        other = {"matcher": "Bash", "hooks": [{"command": "rtk hook codex"}]}
        result = M.filtered({"hooks": {"PreToolUse": [old, other]}}, home)
        self.assertEqual(result["hooks"]["PreToolUse"], [{"hooks": []}, other])

    def test_original_suite_also_passes_through_plugin_entry(self):
        spec = importlib.util.spec_from_file_location(
            "relocated_original_suite", PACKAGE / "skills/codex-skill-lifecycle/tests/test_codex_skill_lifecycle.py")
        suite_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(suite_module)
        suite_module.SCRIPT = PACKAGE / "hooks/entry.py"
        result = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromModule(suite_module).run(result)
        self.assertEqual(result.testsRun, 30)
        self.assertTrue(result.wasSuccessful(), str(result.errors + result.failures))

    def test_skill_checks_replay_loading_and_authorization(self):
        text = (PACKAGE / "skills/codex-skill-lifecycle/SKILL.md").read_text()
        policy = text.split("## 自动写入边界\n", 1)[1].split("\n## ", 1)[0]
        self.assertLess(policy.index("完成一次回放验证"), policy.index("自动写入正确的可用目录"))
        self.assertIn("核对实际加载，无需逐项确认", policy)
        self.assertIn("改变未来可访问的数据或资源、允许的写入范围，或哪些操作需要授权", policy)
        self.assertIn("保留草稿并等待用户确认", policy)
        self.assertIn("Skill 生效本身不授予执行相关操作的权限", policy)

    def test_prompt_output_matches_old_core_except_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            event = {"session_id": "diff-session", "turn_id": "diff-turn", "cwd": str(root)}
            env = dict(os.environ, CODEX_HOME=str(root), PYTHONDONTWRITEBYTECODE="1")
            def run(script, state):
                result = subprocess.run([sys.executable, str(script), "prompt"], input=json.dumps(event),
                                        text=True, capture_output=True,
                                        env=dict(env, CODEX_SKILL_LIFECYCLE_ROOT=str(root / state)), check=True)
                return result.stdout
            before = run(PACKAGE / "hooks/codex_skill_lifecycle.py", "old")
            after = run(PACKAGE / "hooks/entry.py", "new")
            # 公开说明适配器把本机路径显示为 ~，两侧只归一化已知路径差异。
            before = before.replace("/Users/liuruotong", "~")
            after = after.replace(shlex.quote(str(PACKAGE / "hooks/entry.py")).replace(
                                  "/Users/liuruotong", "~"),
                                  OLD_SCRIPT.replace("/Users/liuruotong", "~"))
            after = after.replace(str(PACKAGE / "skills/codex-skill-lifecycle/SKILL.md").replace(
                                  "/Users/liuruotong", "~"),
                                  OLD_SKILL.replace("/Users/liuruotong", "~"))
            self.assertEqual(json.loads(after), json.loads(before))

    def test_failed_cutover_restores_original_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            (home / "hooks").mkdir(parents=True)
            script = home / "hooks/codex_skill_lifecycle.py"
            shutil.copy2(PACKAGE / "hooks/codex_skill_lifecycle.py", script)
            shutil.copytree(PACKAGE / "skills/codex-skill-lifecycle", home / "skills/codex-skill-lifecycle")
            M.write(home / "hooks.json", {"hooks": {}})
            before = {str(p.relative_to(home)): p.read_bytes() for p in home.rglob("*") if p.is_file()}
            original_write = M.write
            def fail_registration(path, value):
                if path == home / "hooks.json":
                    raise OSError("injected registration failure")
                original_write(path, value)
            with mock.patch.object(M, "write", side_effect=fail_registration):
                with self.assertRaisesRegex(OSError, "injected"):
                    M.apply(home, PACKAGE, root / "backup", M.package_hash(PACKAGE))
            self.assertEqual(before, {str(p.relative_to(home)): p.read_bytes() for p in home.rglob("*") if p.is_file()})
            self.assertFalse(script.is_symlink())


if __name__ == "__main__":
    unittest.main()
