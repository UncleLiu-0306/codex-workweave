from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest


ANTIGRAVITY = Path(__file__).resolve().parents[1]
REPO = ANTIGRAVITY.parent
AGY_PLUGIN = ANTIGRAVITY / "agy-skill-evolution"
INSTALLER_SPEC = importlib.util.spec_from_file_location("agy_installer", ANTIGRAVITY / "tools" / "install_antigravity_plugin.py")
INSTALLER = importlib.util.module_from_spec(INSTALLER_SPEC)
INSTALLER_SPEC.loader.exec_module(INSTALLER)

ALLOWED_PLUGIN_FIELDS = {
    "name",
    "description",
    "logo",
    "suggestedPrompts",
    "displayName",
    "version",
    "author",
    "homepage",
    "repository",
    "disabled",
}


class AntigravityEvolutionTests(unittest.TestCase):
    def _write_transcript(self, path: Path, entries: list[dict], full_entries: list[dict] | None = None) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in entries), encoding="utf-8")
        if full_entries is not None:
            full_path = path.with_name("transcript_full.jsonl")
            full_path.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in full_entries), encoding="utf-8")

    def _call(self, entry: Path, env: dict[str, str], args: list[str], payload: dict | None = None, cwd: Path | None = None) -> dict:
        proc = subprocess.run(
            [sys.executable, str(entry), *args],
            input=json.dumps(payload, ensure_ascii=False) if payload is not None else None,
            text=True,
            capture_output=True,
            env=env,
            cwd=str(cwd or entry.parents[1]),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def _base_env(self, root: Path, **extra: str) -> dict[str, str]:
        env = dict(
            os.environ,
            HOME=str(root / "home"),
            CODEX_HOME=str(root / "codex_home"),
            AGY_SESSIONS_ROOT=str(root / "sessions"),
            PYTHONDONTWRITEBYTECODE="1",
        )
        env.pop("AGY_SKILL_LIFECYCLE_ROOT", None)
        env.pop("CODEX_SKILL_LIFECYCLE_ROOT", None)
        env.pop("PLUGIN_DATA", None)
        env.update(extra)
        return env

    def test_pre_invocation_registers_once_per_turn_and_injects_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_root = root / "agy_state"
            transcript = root / "sessions" / "conv-1" / "transcript.jsonl"
            self._write_transcript(transcript, [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "hello"},
            ])
            env = self._base_env(root, AGY_SKILL_LIFECYCLE_ROOT=str(state_root))
            entry = AGY_PLUGIN / "hooks" / "agy_entry.py"
            event = {"conversationId": "conv-1", "transcriptPath": str(transcript), "workspacePaths": [str(root)]}

            first = self._call(entry, env, ["pre-invocation"], event)
            steps = first["injectSteps"]
            self.assertEqual(len(steps), 1)
            msg = steps[0]["systemMessage"]["systemMessage"]
            self.assertIn(str(AGY_PLUGIN / "skills" / "agy-skill-lifecycle" / "SKILL.md"), msg)
            self.assertIn(shlex.quote(str(entry)), msg)
            self.assertNotIn("/.codex/hooks/codex_skill_lifecycle.py", msg)

            second = self._call(entry, env, ["pre-invocation"], event)
            self.assertEqual(second, {"injectSteps": []})

            # New user turn in same conversation injects again
            self._write_transcript(transcript, [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "hello"},
                {"step_index": 2, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE", "content": "ok"},
                {"step_index": 3, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "next"},
            ])
            third = self._call(entry, env, ["pre-invocation"], event)
            self.assertEqual(len(third["injectSteps"]), 1)
            self.assertEqual(self._call(entry, env, ["status"])["total"], 2)

    def test_stop_blocks_once_then_allows_and_marks_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_root = root / "agy_state"
            transcript = root / "sessions" / "conv-stop" / "transcript.jsonl"
            self._write_transcript(transcript, [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "task"},
                {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE", "content": "done"},
            ])
            env = self._base_env(root, AGY_SKILL_LIFECYCLE_ROOT=str(state_root))
            entry = AGY_PLUGIN / "hooks" / "agy_entry.py"
            event = {"conversationId": "conv-stop", "transcriptPath": str(transcript), "terminationReason": "NO_TOOL_CALL", "fullyIdle": True}

            self._call(entry, env, ["pre-invocation"], event)
            first_stop = self._call(entry, env, ["stop"], event)
            self.assertEqual(first_stop["decision"], "continue")
            self.assertTrue(first_stop["reason"])

            second_stop = self._call(entry, env, ["stop"], {**event, "continuationActive": True})
            self.assertEqual(second_stop, {})
            pending = self._call(entry, env, ["status"])["pending"]
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0]["status"], "failed")

    def test_stop_allows_when_nothing_to_save_settled(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_root = root / "agy_state"
            transcript = root / "sessions" / "conv-nts" / "transcript.jsonl"
            self._write_transcript(transcript, [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "q"},
                {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE", "content": "answer"},
            ])
            env = self._base_env(root, AGY_SKILL_LIFECYCLE_ROOT=str(state_root))
            entry = AGY_PLUGIN / "hooks" / "agy_entry.py"
            event = {"conversationId": "conv-nts", "transcriptPath": str(transcript), "terminationReason": "NO_TOOL_CALL", "fullyIdle": True}

            self._call(entry, env, ["pre-invocation"], event)
            review_id = self._call(entry, env, ["status"])["pending"][0]["review_id"]
            self._call(entry, env, [
                "settle", "--review-id", review_id, "--status", "nothing_to_save",
                "--reason", "纯事实问答无新流程", "--evidence", "conv-nts/step-0",
            ])
            self.assertEqual(self._call(entry, env, ["stop"], event), {})
            queue_lines = (state_root / "review-queue.jsonl").read_text(encoding="utf-8").splitlines()
            record = json.loads(queue_lines[0])
            self.assertEqual(record["status"], "nothing_to_save")
            self.assertTrue(record.get("receipt_verified_at"))

    def test_applied_bump_settle_and_truncated_transcript_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_root = root / "agy_state"
            home = root / "home"
            gemini_skill = home / ".gemini" / "config" / "skills" / "agy-testing-demo"
            gemini_skill.mkdir(parents=True)
            (gemini_skill / "SKILL.md").write_text("---\nname: agy-testing-demo\nmetadata:\n  version: 0.1.0\n---\n\nbody\n", encoding="utf-8")

            repo = root / "proj"
            (repo / ".git").mkdir(parents=True)
            proj_skill = repo / ".agents" / "skills" / "proj-testing-demo"
            proj_skill.mkdir(parents=True)
            (proj_skill / "SKILL.md").write_text("---\nname: proj-testing-demo\nmetadata:\n  version: 1.0.0\n---\n\nbody\n", encoding="utf-8")

            env = self._base_env(
                root,
                AGY_SKILL_LIFECYCLE_ROOT=str(state_root),
                CODEX_SKILL_ALLOWED_ROOTS=str(home / ".gemini" / "config" / "skills"),
            )
            entry = AGY_PLUGIN / "hooks" / "agy_entry.py"

            # Case A: Gemini global skill with truncated_fields content recovered from transcript_full.jsonl
            t1 = root / "sessions" / "conv-a" / "transcript.jsonl"
            self._write_transcript(t1, [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "fix skill"},
            ])
            ev_a = {"conversationId": "conv-a", "transcriptPath": str(t1), "terminationReason": "NO_TOOL_CALL", "fullyIdle": True}
            self._call(entry, env, ["pre-invocation"], ev_a)
            rid_a = self._call(entry, env, ["status"])["pending"][0]["review_id"]
            bump_a = self._call(entry, env, [
                "bump", "--skill-dir", str(gemini_skill), "--change-type", "minor",
                "--summary", "补充验证步骤", "--validation", "unittest ok", "--review-id", rid_a,
            ])
            self.assertEqual(bump_a["version"], "0.2.0")
            settle_a = self._call(entry, env, [
                "settle", "--review-id", rid_a, "--status", "applied", "--skill-dir", str(gemini_skill),
                "--reason", "补充验证步骤", "--evidence", "conv-a/step-0",
            ])
            receipt_a = settle_a["receipt"]

            # Missing receipt blocks once
            self._write_transcript(t1, [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "fix skill"},
                {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE", "content": "all good"},
            ])
            self.assertEqual(self._call(entry, env, ["stop"], ev_a)["decision"], "continue")

            # Truncated transcript recovers full receipt from transcript_full.jsonl
            self._write_transcript(
                t1,
                [
                    {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "fix skill"},
                    {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE", "content": "all good...", "truncated_fields": ["content"]},
                ],
                [
                    {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "fix skill"},
                    {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE", "content": f"已完成。\n{receipt_a}"},
                ],
            )
            self.assertEqual(self._call(entry, env, ["stop"], {**ev_a, "continuationActive": True}), {})

            # Case B: Project .agents/skills/<skill> with normal transcript.jsonl
            t2 = root / "sessions" / "conv-b" / "transcript.jsonl"
            self._write_transcript(t2, [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "fix proj skill"},
            ])
            ev_b = {"conversationId": "conv-b", "transcriptPath": str(t2), "terminationReason": "NO_TOOL_CALL", "fullyIdle": True}
            self._call(entry, env, ["pre-invocation"], ev_b)
            rid_b = self._call(entry, env, ["status"])["pending"][0]["review_id"]
            bump_b = self._call(entry, env, [
                "bump", "--skill-dir", str(proj_skill), "--change-type", "patch",
                "--summary", "修正路径", "--validation", "smoke ok", "--review-id", rid_b,
            ])
            self.assertEqual(bump_b["version"], "1.0.1")
            settle_b = self._call(entry, env, [
                "settle", "--review-id", rid_b, "--status", "applied", "--skill-dir", str(proj_skill),
                "--reason", "修正路径", "--evidence", "conv-b/step-0",
            ])
            self._write_transcript(t2, [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "fix proj skill"},
                {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE", "content": settle_b["receipt"]},
            ])
            self.assertEqual(self._call(entry, env, ["stop"], ev_b), {})

    def test_stop_ignores_non_idle_and_terminal_step_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_root = root / "agy_state"
            transcript = root / "sessions" / "conv-handoff" / "transcript.jsonl"
            self._write_transcript(transcript, [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "plan"},
            ])
            env = self._base_env(root, AGY_SKILL_LIFECYCLE_ROOT=str(state_root))
            entry = AGY_PLUGIN / "hooks" / "agy_entry.py"
            ev = {"conversationId": "conv-handoff", "transcriptPath": str(transcript)}

            self._call(entry, env, ["pre-invocation"], ev)
            self.assertEqual(self._call(entry, env, ["stop"], {**ev, "fullyIdle": False, "terminationReason": "NO_TOOL_CALL"}), {})
            self.assertEqual(self._call(entry, env, ["stop"], {**ev, "fullyIdle": True, "terminationReason": "TERMINAL_STEP_TYPE"}), {})
            pending = self._call(entry, env, ["status"])["pending"]
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0]["status"], "pending")

    def test_interrupt_termination_marks_failed_and_surfaces_next_turn(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state_root = root / "agy_state"
            entry = AGY_PLUGIN / "hooks" / "agy_entry.py"
            env = self._base_env(root, AGY_SKILL_LIFECYCLE_ROOT=str(state_root))

            for idx, reason in enumerate(("USER_CANCELED", "ERROR", "MAX_INVOCATIONS")):
                t = root / "sessions" / f"conv-{idx}" / "transcript.jsonl"
                self._write_transcript(t, [
                    {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": f"task {idx}"},
                ])
                ev = {"conversationId": f"conv-{idx}", "transcriptPath": str(t)}
                self._call(entry, env, ["pre-invocation"], ev)
                self.assertEqual(self._call(entry, env, ["stop"], {**ev, "fullyIdle": True, "terminationReason": reason}), {})

            pending = self._call(entry, env, ["status"])["pending"]
            self.assertEqual(len(pending), 3)
            self.assertTrue(all(item["status"] == "failed" for item in pending))

            t_next = root / "sessions" / "conv-next" / "transcript.jsonl"
            self._write_transcript(t_next, [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "new chat"},
            ])
            res_next = self._call(entry, env, ["pre-invocation"], {"conversationId": "conv-next", "transcriptPath": str(t_next)})
            msg = res_next["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("以下是补偿项", msg)
            self.assertIn("conv-0", msg)

    def test_state_isolation_from_codex_and_state_root_flag_propagation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            codex_queue = root / "codex_home" / "skill-lifecycle" / "review-queue.jsonl"
            codex_queue.parent.mkdir(parents=True)
            codex_queue.write_text('{"review_id":"codex-only","status":"failed"}\n', encoding="utf-8")

            plugin_data = root / "custom-plugin-data"
            transcript = root / "sessions" / "conv-iso" / "transcript.jsonl"
            self._write_transcript(transcript, [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "iso"},
            ])
            env = self._base_env(root, PLUGIN_DATA=str(plugin_data))
            entry = AGY_PLUGIN / "hooks" / "agy_entry.py"

            res = self._call(entry, env, ["pre-invocation"], {"conversationId": "conv-iso", "transcriptPath": str(transcript)})
            msg = res["injectSteps"][0]["systemMessage"]["systemMessage"]
            expected_state = (plugin_data / "skill-lifecycle").resolve()
            self.assertIn(f"--state-root {shlex.quote(str(expected_state))}", msg)
            self.assertNotIn("codex-only", msg)
            self.assertTrue((expected_state / "review-queue.jsonl").is_file())
            self.assertEqual(codex_queue.read_text(encoding="utf-8"), '{"review_id":"codex-only","status":"failed"}\n')

            # Default fallback path omits --state-root
            default_env = self._base_env(root)
            res_default = self._call(entry, default_env, ["pre-invocation"], {"conversationId": "conv-def", "transcriptPath": str(transcript)})
            msg_default = res_default["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertNotIn("--state-root", msg_default)
            default_queue = root / "home" / ".gemini" / "antigravity" / "plugin_data" / "agy-skill-evolution" / "skill-lifecycle" / "review-queue.jsonl"
            self.assertTrue(default_queue.is_file())

    def test_installer_produces_self_contained_valid_plugin_bundle(self):
        plugin_json = json.loads((AGY_PLUGIN / "plugin.json").read_text(encoding="utf-8"))
        self.assertTrue(set(plugin_json).issubset(ALLOWED_PLUGIN_FIELDS))
        self.assertEqual(plugin_json["name"], "agy-skill-evolution")
        self.assertEqual(len(plugin_json["suggestedPrompts"]), 3)

        hooks_json = json.loads((AGY_PLUGIN / "hooks.json").read_text(encoding="utf-8"))
        hook_spec = hooks_json["agy-skill-evolution"]
        self.assertTrue(hook_spec["enabled"])
        self.assertIsInstance(hook_spec["PreInvocation"], list)
        self.assertIsInstance(hook_spec["Stop"], list)
        self.assertEqual(hook_spec["PreInvocation"][0]["command"], "python3 ./hooks/agy_entry.py pre-invocation")
        self.assertEqual(hook_spec["Stop"][0]["command"], "python3 ./hooks/agy_entry.py stop")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "installed" / "agy-skill-evolution"
            summary = INSTALLER.install_plugin(target, dry_run=False, skip_smoke=False)
            self.assertTrue(summary["smoke_passed"])
            self.assertTrue((target / "plugin.json").is_file())
            self.assertTrue((target / "hooks.json").is_file())
            self.assertTrue((target / "rules" / "AGENTS.md").is_file())
            self.assertTrue((target / "hooks" / "agy_entry.py").is_file())
            self.assertTrue((target / "hooks" / "codex_skill_lifecycle.py").is_file())
            self.assertTrue((target / "skills" / "agy-skill-lifecycle" / "SKILL.md").is_file())
            self.assertTrue((target / "skills" / "agy-skill-lifecycle" / "references" / "project-aliases.md").is_file())

            # Verify installed copy runs standalone without referencing repo paths
            transcript = root / "sessions" / "conv-standalone" / "transcript.jsonl"
            self._write_transcript(transcript, [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "standalone"},
            ])
            env = self._base_env(root, AGY_SKILL_LIFECYCLE_ROOT=str(root / "state"))
            pre = self._call(target / "hooks" / "agy_entry.py", env, ["pre-invocation"], {
                "conversationId": "conv-standalone",
                "transcriptPath": str(transcript),
            })
            msg = pre["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn(str(target / "skills" / "agy-skill-lifecycle" / "SKILL.md"), msg)
            self.assertNotIn(str(REPO), msg)


if __name__ == "__main__":
    unittest.main()
