import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


SCRIPT = Path(__file__).parents[3] / "hooks" / "codex_skill_lifecycle.py"


class SkillLifecycleTests(unittest.TestCase):
    def run_cli(self, root, args, payload=None, allowed_roots=None, cwd=None):
        env = os.environ.copy()
        env["CODEX_SKILL_LIFECYCLE_ROOT"] = str(root / "state")
        env["CODEX_RECOVERY_SESSIONS_ROOT"] = str(root / "sessions")
        if allowed_roots:
            env["CODEX_SKILL_ALLOWED_ROOTS"] = os.pathsep.join(str(x) for x in allowed_roots)
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            input=json.dumps(payload) if payload is not None else None,
            text=True,
            capture_output=True,
            env=env,
            cwd=str(cwd or root),
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_record_is_idempotent_and_does_not_store_message(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sessions = root / "sessions"
            sessions.mkdir()
            transcript = sessions / "turn.jsonl"
            transcript.write_text('{"type":"session_meta","payload":{"id":"s1"}}\n', encoding="utf-8")
            payload = {
                "session_id": "s1",
                "cwd": str(root),
                "hook_event_name": "SessionEnd",
                "turn_id": "t1",
                "transcript_path": str(transcript),
                "last_assistant_message": "token=TOP-SECRET; 已完成通用流程",
            }
            first = self.run_cli(root, ["record"], payload)
            second = self.run_cli(root, ["record"], payload)
            self.assertTrue(first["recorded"])
            self.assertFalse(second["recorded"])
            queue = (root / "state" / "review-queue.jsonl").read_text(encoding="utf-8")
            self.assertNotIn("TOP-SECRET", queue)
            self.assertNotIn("已完成通用流程", queue)

    def test_prompt_and_settle(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.run_cli(root, ["record"], {"session_id": "s1", "cwd": str(root), "turn_id": "t1", "last_assistant_message": "完成"})
            pending = self.run_cli(root, ["status"])
            review_id = pending["pending"][0]["review_id"]
            injected = self.run_cli(root, ["prompt"], {})
            self.assertIn(review_id, injected["hookSpecificOutput"]["additionalContext"])
            settled = self.run_cli(root, ["settle", "--review-id", review_id, "--status", "nothing_to_save", "--reason", "token=TOP-SECRET 已结清", "--evidence", "s1/t1"])
            self.assertTrue(settled["settled"])
            self.assertEqual([], self.run_cli(root, ["status"])["pending"])
            queue = (root / "state" / "review-queue.jsonl").read_text(encoding="utf-8")
            self.assertNotIn("TOP-SECRET", queue)

    def test_bump_updates_version_backup_and_changelog(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            skill = root / "skill"
            skill.mkdir()
            (skill / "SKILL.md").write_text(
                "---\nname: codex-example\ndescription: 中文说明\nmetadata:\n  version: 1.2.3\n---\n\n# 内容\n",
                encoding="utf-8",
            )
            result = self.run_cli(root, ["bump", "--skill-dir", str(skill), "--change-type", "minor", "--summary", "token=TOP-SECRET 新增通用步骤", "--validation", "隔离断言通过", "--review-id", "r1"], allowed_roots=[root])
            self.assertEqual("1.3.0", result["version"])
            content = (skill / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("version: 1.3.0", content)
            self.assertTrue(Path(result["backup"]).is_file())
            changelog = (skill / "CHANGELOG.md").read_text(encoding="utf-8")
            self.assertIn("1.3.0", changelog)
            self.assertIn("来源会话/复盘", changelog)
            self.assertIn("验证：", changelog)
            self.assertNotIn("TOP-SECRET", changelog)

    def test_record_defaults_to_session_end(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.run_cli(root, ["record"], {"session_id": "s1", "cwd": str(root), "turn_id": "t1", "last_assistant_message": "完成"})
            pending = self.run_cli(root, ["status"])["pending"]
            self.assertEqual("SessionEnd", pending[0]["source_event"])

    def test_bump_accepts_trusted_project_skill_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            project = root / "project"
            (project / ".git").mkdir(parents=True)
            skill = project / ".agents" / "skills" / "project-example"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text(
                "---\nname: project-example\ndescription: 中文说明\nmetadata:\n  version: 1.0.0\n---\n\n# 内容\n",
                encoding="utf-8",
            )
            result = self.run_cli(root, ["bump", "--skill-dir", str(skill), "--change-type", "patch", "--summary", "项目规则澄清", "--validation", "隔离断言通过"])
            self.assertEqual("1.0.1", result["version"])

    def test_bump_major_increments_once(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            skill = root / "skill"
            skill.mkdir()
            (skill / "SKILL.md").write_text(
                "---\nname: codex-example\ndescription: 中文说明\nmetadata:\n  version: 1.2.3\n---\n\n# 内容\n",
                encoding="utf-8",
            )
            result = self.run_cli(root, ["bump", "--skill-dir", str(skill), "--change-type", "major", "--summary", "改变边界", "--validation", "隔离断言通过"], allowed_roots=[root])
            self.assertEqual("2.0.0", result["version"])

    def event(self, root, turn="t1", session="s1", **extra):
        return dict(session_id=session, turn_id=turn, cwd=str(root), **extra)

    def register(self, root, turn="t1", session="s1"):
        self.run_cli(root, ["prompt"], self.event(root, turn, session))
        return next(x["review_id"] for x in self.run_cli(root, ["status"])["pending"]
                    if x["turn_id"] == turn and x["session_id"] == session)

    def settle_empty(self, root, review_id):
        return self.run_cli(root, ["settle", "--review-id", review_id, "--status", "nothing_to_save",
                                  "--reason", "本轮仅做问答，未形成新方法", "--evidence", "s1/t1"])

    def assert_cli_fails(self, root, args):
        env = dict(os.environ, CODEX_SKILL_LIFECYCLE_ROOT=str(root / "state"))
        result = subprocess.run([sys.executable, str(SCRIPT), *args], env=env, text=True, capture_output=True)
        self.assertNotEqual(0, result.returncode, result.stdout)
        return result.stderr

    def test_current_turn_registers_without_old_pending(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            review = self.register(root)
            result = self.run_cli(root, ["prompt"], self.event(root))
            self.assertIn(review, result["hookSpecificOutput"]["additionalContext"])
            self.assertEqual(1, self.run_cli(root, ["status"])["total"])

    def test_normal_finish_passes_without_retry_or_next_prompt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            review = self.register(root)
            receipt = self.settle_empty(root, review)["receipt"]
            result = self.run_cli(root, ["stop"], self.event(root, last_assistant_message="已完成。\n" + receipt))
            self.assertNotIn("decision", result)
            record = json.loads((root / "state/review-queue.jsonl").read_text())
            self.assertIn("receipt_verified_at", record)
            self.assertNotIn("stop_retry_count", record)

    def test_pre_tool_registers_and_injects_once_without_prompt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            event = self.event(root)
            first = self.run_cli(root, ["pre-tool"], event)
            item = self.run_cli(root, ["status"])["pending"][0]
            self.assertEqual("PreToolUse", item["source_event"])
            self.assertIn(item["review_id"], first["hookSpecificOutput"]["additionalContext"])
            self.assertEqual({"continue": True}, self.run_cli(root, ["pre-tool"], event))
            self.register(root, turn="t2")
            self.assertEqual({"continue": True}, self.run_cli(root, ["pre-tool"], self.event(root, turn="t2")))

    def test_review_entrypoints_preserve_business_continuation_contract(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for entrypoint in ("prompt", "pre-tool"):
                with self.subTest(entrypoint=entrypoint):
                    event = self.event(root, turn=entrypoint)
                    result = self.run_cli(root, [entrypoint], event)
                    context = result["hookSpecificOutput"]["additionalContext"]
                    self.assertIn("复盘结清不代表业务完成", context)
                    self.assertIn("本域可执行后继或待收取结果，继续原任务", context)
                    self.assertIn("不能用复盘完成说明替代业务结果", context)
                    self.assertIn("nothing_to_save 只结清账本，不展示复盘句", context)

    def test_nothing_to_save_does_not_require_visible_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            review = self.register(root)
            self.settle_empty(root, review)
            result = self.run_cli(root, ["stop"], self.event(root, last_assistant_message="任务已完成，没有额外说明"))
            self.assertNotIn("decision", result)
            self.assertNotIn("systemMessage", result)
            self.assertEqual([], self.run_cli(root, ["status"])["pending"])

    def test_applied_still_requires_visible_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            review = self.register(root)
            skill = root / "skill"
            skill.mkdir()
            (skill / "SKILL.md").write_text("---\nname: codex-example\ndescription: 中文\nmetadata:\n  version: 1.0.0\n---\n方法\n")
            self.run_cli(root, ["bump", "--skill-dir", str(skill), "--change-type", "minor", "--summary", "新增方法",
                "--review-id", review, "--validation", "断言通过"], allowed_roots=[root])
            self.run_cli(root, ["settle", "--review-id", review, "--status", "applied", "--skill-dir", str(skill),
                "--reason", "新增方法", "--evidence", "s1/t1"], allowed_roots=[root])
            missing = self.run_cli(root, ["stop"], self.event(root, last_assistant_message="任务已完成"))
            self.assertEqual("block", missing["decision"])
            self.assertIn("保留业务结论", missing["reason"])
            self.assertIn("仍有已授权可执行工作则继续", missing["reason"])
            visible = self.run_cli(root, ["stop"], self.event(root,
                last_assistant_message="复盘：已更新 skill 1.1.0，新方法已验证", stop_hook_active=True))
            self.assertNotIn("decision", visible)

    def test_missing_review_blocks_once_then_can_finish(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            review = self.register(root)
            first = self.run_cli(root, ["stop"], self.event(root, last_assistant_message="已完成"))
            self.assertEqual("block", first["decision"])
            self.assertNotIn(review, first["reason"])
            self.assertNotIn("settle", first["reason"])
            self.assertIn("仍有已授权可执行工作则继续", first["reason"])
            self.assertIn("保留业务结论", first["reason"])
            self.assertNotIn("复盘后再结束", first["reason"])
            receipt = self.settle_empty(root, review)["receipt"]
            final = self.run_cli(root, ["stop"], self.event(root, last_assistant_message=receipt, stop_hook_active=True))
            self.assertNotIn("decision", final)
            self.assertEqual([], self.run_cli(root, ["status"])["pending"])

    def test_failed_retry_is_retained_and_does_not_loop(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.register(root)
            for n in range(4):
                result = self.run_cli(root, ["stop"], self.event(root, last_assistant_message="已完成"))
                self.assertEqual(n == 0, result.get("decision") == "block")
                self.assertNotIn("systemMessage", result)
            pending = self.run_cli(root, ["status"])["pending"]
            self.assertEqual(1, len(pending))
            self.assertEqual("failed", pending[0]["status"])
            self.assertEqual(1, pending[0]["stop_retry_count"])
            injected = self.run_cli(root, ["prompt"], self.event(root, session="s2"))
            self.assertIn(pending[0]["review_id"], injected["hookSpecificOutput"]["additionalContext"])

    def test_receipt_text_alone_is_not_a_review(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.register(root)
            result = self.run_cli(root, ["stop"], self.event(root, last_assistant_message="复盘：无需沉淀。"))
            self.assertEqual("block", result["decision"])

    def test_wrong_receipt_only_retries_delivery_preserving_result(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            review = self.register(root)
            receipt = self.settle_empty(root, review)["receipt"]
            result = self.run_cli(root, ["stop"], self.event(root, last_assistant_message="复盘：已更新技能"))
            self.assertNotIn("decision", result)
            self.assertNotIn("systemMessage", result)
            item = self.run_cli(root, ["status"])["pending"]
            self.assertEqual([], item)
            self.run_cli(root, ["stop"], self.event(root, last_assistant_message="错误", stop_hook_active=True))
            item = self.run_cli(root, ["status"])["pending"]
            self.assertEqual([], item)

    def test_session_end_reuses_last_turn_and_next_turn_is_independent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = self.register(root)
            self.settle_empty(root, first)
            second = self.register(root, turn="t2")
            self.assertNotEqual(first, second)
            ended = self.run_cli(root, ["record"], {"session_id": "s1", "cwd": str(root), "hook_event_name": "SessionEnd"})
            self.assertFalse(ended["recorded"])
            self.assertEqual(second, ended["review_id"])
            self.assertEqual(2, self.run_cli(root, ["status"])["total"])
            self.assertEqual("failed", self.run_cli(root, ["status"])["pending"][0]["status"])

    def test_other_active_chat_is_not_injected_as_compensation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = self.register(root)
            other = self.run_cli(root, ["prompt"], self.event(root, session="s2"))
            self.assertNotIn(first, other["hookSpecificOutput"]["additionalContext"])

    def test_settle_requires_evidence_reason_and_existing_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            review = self.register(root)
            for extra in [[], ["--reason", "理由"], ["--evidence", "s1/t1"]]:
                self.assert_cli_fails(root, ["settle", "--review-id", review, "--status", "nothing_to_save", *extra])
            self.assert_cli_fails(root, ["settle", "--review-id", "unknown", "--status", "nothing_to_save",
                                         "--reason", "理由", "--evidence", "证据"])

    def test_applied_requires_linked_bump_and_cannot_be_downgraded(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            review = self.register(root)
            skill = root / "skill"
            skill.mkdir()
            (skill / "SKILL.md").write_text("---\nname: codex-example\ndescription: 中文说明\nmetadata:\n  version: 1.0.0\n---\n方法\n")
            self.assert_cli_fails(root, ["settle", "--review-id", review, "--status", "applied",
                                         "--reason", "新增方法", "--evidence", "s1/t1"])
            self.run_cli(root, ["bump", "--skill-dir", str(skill), "--change-type", "minor", "--summary", "新增方法",
                                "--review-id", review, "--validation", "断言通过"], allowed_roots=[root])
            self.assert_cli_fails(root, ["settle", "--review-id", review, "--status", "nothing_to_save",
                                         "--reason", "无需沉淀", "--evidence", "s1/t1"])
            result = self.run_cli(root, ["settle", "--review-id", review, "--status", "applied", "--skill-dir", str(skill),
                                         "--reason", "新增方法", "--evidence", "s1/t1"], allowed_roots=[root])
            self.assertIn("skill 1.1.0", result["receipt"])
            self.assert_cli_fails(root, ["settle", "--review-id", review, "--status", "nothing_to_save",
                                         "--reason", "错误降级", "--evidence", "s1/t1"])
            self.run_cli(root, ["bump", "--skill-dir", str(skill), "--change-type", "patch", "--summary", "补充方法",
                                "--review-id", review, "--validation", "断言通过"], allowed_roots=[root])
            item = self.run_cli(root, ["status"])["pending"][0]
            self.assertEqual("pending", item["status"])
            self.assertNotIn("receipt", item)

    def test_concurrent_registration_and_retry_are_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with ThreadPoolExecutor(max_workers=6) as pool:
                results = list(pool.map(lambda _: self.run_cli(root, ["prompt"], self.event(root)), range(12)))
            self.assertEqual(1, self.run_cli(root, ["status"])["total"])
            with ThreadPoolExecutor(max_workers=6) as pool:
                results = list(pool.map(lambda _: self.run_cli(root, ["stop"], self.event(root, last_assistant_message="完成")), range(12)))
            self.assertEqual(1, sum(x.get("decision") == "block" for x in results))

    def test_corrupt_queue_is_preserved_and_warns(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "state").mkdir()
            path = root / "state/review-queue.jsonl"
            path.write_text("invalid json\n")
            result = self.run_cli(root, ["stop"], self.event(root))
            self.assertIn("未宣称成功", result["systemMessage"])
            self.assertEqual("invalid json\n", path.read_text())

    def test_stop_without_prompt_registration_and_missing_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            result = self.run_cli(root, ["stop"], self.event(root, last_assistant_message="完成"))
            self.assertEqual("block", result["decision"])
            missing = self.run_cli(root, ["stop"], {"session_id": "s2"})
            self.assertNotIn("decision", missing)
            self.assertIn("缺少轮次身份", missing["systemMessage"])

    def test_interrupt_preserves_pending_but_not_completed_review(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = self.register(root)
            self.run_cli(root, ["record"], self.event(root, hook_event_name="Interrupt"))
            self.assertEqual("failed", self.run_cli(root, ["status"])["pending"][0]["status"])
            receipt = self.settle_empty(root, first)["receipt"]
            self.run_cli(root, ["record"], self.event(root, hook_event_name="Interrupt"))
            self.assertEqual([], self.run_cli(root, ["status"])["pending"])
            result = self.run_cli(root, ["stop"], self.event(root, last_assistant_message=receipt))
            self.assertNotIn("decision", result)

    def test_drafted_needs_an_actual_artifact(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            review = self.register(root)
            args = ["settle", "--review-id", review, "--status", "drafted", "--reason", "待确认的草稿"]
            self.assert_cli_fails(root, [*args, "--evidence", str(root / "missing.md")])
            draft = root / "draft.md"
            draft.write_text("已验证步骤的草稿")
            result = self.run_cli(root, [*args, "--evidence", str(draft)])
            self.assertIn("已生成草稿", result["receipt"])

    def test_bump_rejects_missing_validation_and_rolls_back_settled_empty(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            review = self.register(root)
            self.settle_empty(root, review)
            skill = root / "skill"
            skill.mkdir()
            original = "---\nname: codex-example\ndescription: 中文\nmetadata:\n  version: 1.0.0\n---\n方法\n"
            (skill / "SKILL.md").write_text(original)
            args = ["bump", "--skill-dir", str(skill), "--change-type", "minor", "--summary", "方法", "--review-id", review]
            self.assertIn("actual --validation", self.assert_cli_fails(root, args))
            env = dict(os.environ, CODEX_SKILL_LIFECYCLE_ROOT=str(root / "state"), CODEX_SKILL_ALLOWED_ROOTS=str(root))
            result = subprocess.run([sys.executable, str(SCRIPT), *args, "--validation", "隔离断言通过"],
                                    env=env, text=True, capture_output=True)
            self.assertNotEqual(0, result.returncode)
            self.assertEqual(original, (skill / "SKILL.md").read_text())
            self.assertFalse((skill / "CHANGELOG.md").exists())

    def test_no_secrets_in_receipt_and_placeholder_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            review = self.register(root)
            self.assert_cli_fails(root, ["settle", "--review-id", review, "--status", "nothing_to_save",
                                         "--reason", "具体原因", "--evidence", "s1/t1"])
            result = self.run_cli(root, ["settle", "--review-id", review, "--status", "nothing_to_save",
                "--reason", "token=TOP-SECRET 无新方法", "--evidence", "password=PRIVATE"])
            self.assertNotIn("TOP-SECRET", json.dumps(result))
            self.assertNotIn("PRIVATE", (root / "state/review-queue.jsonl").read_text())

    def test_session_end_recovers_new_unregistered_turn_from_transcript(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = self.register(root)
            self.settle_empty(root, first)
            sessions = root / "sessions"
            sessions.mkdir()
            transcript = sessions / "rollout-s1.jsonl"
            transcript.write_text(json.dumps({"type": "event_msg", "payload": {"type": "task_started", "turn_id": "t2"}}) + "\n")
            result = self.run_cli(root, ["record"], {"session_id": "s1", "cwd": str(root),
                "hook_event_name": "SessionEnd", "transcript_path": str(transcript)})
            self.assertTrue(result["recorded"])
            pending = self.run_cli(root, ["status"])["pending"]
            self.assertEqual("t2", pending[0]["turn_id"])
            self.assertEqual("failed", pending[0]["status"])

    def test_empty_session_does_not_create_review_and_bad_session_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sessions = root / "sessions"
            sessions.mkdir()
            transcript = sessions / "empty.jsonl"
            transcript.write_text('{"type":"session_meta","payload":{"id":"s1"}}\n')
            result = self.run_cli(root, ["record"], {"session_id": "s1", "cwd": str(root),
                "hook_event_name": "SessionEnd", "transcript_path": str(transcript)})
            self.assertFalse(result["recorded"])
            self.assertEqual(0, self.run_cli(root, ["status"])["total"])
            invalid = self.run_cli(root, ["record"], {"session_id": "../../*"})
            self.assertIn("invalid session_id", invalid["systemMessage"])

    def test_applied_checks_the_actual_skill_content_after_bump(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            review = self.register(root)
            skill = root / "skill"
            skill.mkdir()
            path = skill / "SKILL.md"
            path.write_text("---\nname: codex-example\ndescription: 中文\nmetadata:\n  version: 1.0.0\n---\n方法\n")
            self.run_cli(root, ["bump", "--skill-dir", str(skill), "--change-type", "minor", "--summary", "新增方法",
                "--review-id", review, "--validation", "断言通过"], allowed_roots=[root])
            path.write_text(path.read_text() + "未验证修改\n")
            env = dict(os.environ, CODEX_SKILL_LIFECYCLE_ROOT=str(root / "state"), CODEX_SKILL_ALLOWED_ROOTS=str(root))
            result = subprocess.run([sys.executable, str(SCRIPT), "settle", "--review-id", review, "--status", "applied",
                "--skill-dir", str(skill), "--reason", "方法已更新", "--evidence", "s1/t1"], env=env, capture_output=True, text=True)
            self.assertNotEqual(0, result.returncode)
            self.assertIn("changed after bump", result.stderr)


if __name__ == "__main__":
    unittest.main()
