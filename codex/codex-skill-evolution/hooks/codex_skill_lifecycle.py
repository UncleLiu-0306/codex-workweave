#!/usr/bin/env python3
"""Codex 本轮 Skill 复盘、遗漏补偿和可审计版本工具。"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

HOME = Path.home()
CODEX_ROOT = Path(os.environ.get("CODEX_HOME", str(HOME / ".codex"))).expanduser()
STATE_ROOT = Path(os.environ.get("CODEX_SKILL_LIFECYCLE_ROOT", str(CODEX_ROOT / "skill-lifecycle")))
QUEUE = STATE_ROOT / "review-queue.jsonl"
LOCK = STATE_ROOT / "review.lock"
SESSION_ROOT = Path(os.environ.get("CODEX_RECOVERY_SESSIONS_ROOT", str(CODEX_ROOT / "sessions"))).resolve()
ALLOWED_SKILL_ROOTS = tuple(Path(p).expanduser().resolve() for p in os.environ.get(
    "CODEX_SKILL_ALLOWED_ROOTS",
    str(HOME / ".codex" / "skills") + os.pathsep + str(HOME / ".claude" / "skills") + os.pathsep + str(HOME / ".agents" / "skills") + os.pathsep + str(HOME / ".hermes" / "skills"),
).split(os.pathsep) if p)
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
VALID_STATUSES = {"pending", "applied", "drafted", "nothing_to_save", "failed"}
SECRET = re.compile(r"(?i)(authorization|cookie|password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key)")
SECRET_VALUE = re.compile(
    r"(?i)\b(authorization|cookie|password|passwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key)\s*[:=]\s*[^\s,;]+"
)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def safe_text(value: object, limit: int = 240) -> str:
    text = str(value or "").replace("\n", " ").strip()
    text = SECRET_VALUE.sub(lambda match: f"{match.group(1)}=[REDACTED]", text)
    return SECRET.sub("[REDACTED]", text)[:limit]


def ensure_root() -> None:
    STATE_ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(STATE_ROOT, 0o700)


@contextmanager
def locked():
    ensure_root()
    with LOCK.open("a+") as stream:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def read_records() -> list[dict]:
    if not QUEUE.exists():
        return []
    records = []
    for line in QUEUE.read_text(encoding="utf-8").splitlines():
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError("复盘队列损坏，保留原文件等待恢复") from exc
        if isinstance(value, dict) and value.get("review_id"):
            records.append(value)
        else:
            raise ValueError("复盘队列包含无身份记录，保留原文件等待恢复")
    return records


def append_record(record: dict) -> bool:
    with locked():
        existing = read_records()
        if any(item.get("review_id") == record["review_id"] for item in existing):
            return False
        with QUEUE.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(QUEUE, 0o600)
        return True


def replace_records(records: list[dict]) -> None:
    ensure_root()
    fd, temp_name = tempfile.mkstemp(prefix="review-queue.", dir=STATE_ROOT)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            for record in records:
                stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp_name, 0o600)
        os.replace(temp_name, QUEUE)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def atomic_write(path: Path, content: str, prefix: str) -> None:
    fd, temp_name = tempfile.mkstemp(prefix=prefix, dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def inside(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def git_root(start: Path) -> Path | None:
    current = start.resolve()
    for _ in range(64):
        if (current / ".git").exists():
            return current
        if current.parent == current:
            return None
        current = current.parent
    return None


def is_project_skill(path: Path) -> bool:
    root = git_root(path)
    if root is None:
        return False
    return any(inside(path, root / subdir) for subdir in (Path(".agents/skills"), Path(".hermes/skills")))


def record(event: dict) -> dict:
    session_id = event.get("session_id") or event.get("thread_id")
    cwd = event.get("cwd") or os.getcwd()
    if not session_id:
        return {"continue": True, "recorded": False, "reason": "missing_session_id"}
    if not isinstance(session_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", session_id):
        raise ValueError("invalid session_id")
    if event.get("turn_id"):
        review_id = digest(canonical([session_id, event["turn_id"]]))[:24]
        with locked():
            records = read_records()
            existing = next((x for x in records if x["review_id"] == review_id), None)
            if existing:
                if event.get("hook_event_name") in {"Interrupt", "SessionEnd"} and existing.get("status") == "pending":
                    existing.update(status="failed", reason="本轮中断或会话结束，复盘留待补偿", ended_at=now())
                    replace_records(records)
                return {"continue": True, "recorded": False, "review_id": review_id}
    transcript = event.get("agent_transcript_path") or event.get("transcript_path")
    transcript_path = None
    transcript_hash = None
    if transcript:
        candidate = Path(str(transcript)).expanduser().resolve()
        if inside(candidate, SESSION_ROOT):
            transcript_path = str(candidate)
            if candidate.is_file():
                transcript_hash = hashlib.sha256(candidate.read_bytes()).hexdigest()
    if not transcript_path:
        for candidate in SESSION_ROOT.glob(f"*/*/*/*{session_id}*.jsonl"):
            try:
                with candidate.open(encoding="utf-8") as stream:
                    metadata = json.loads(stream.readline())
                if metadata.get("type") == "session_meta" and metadata.get("payload", {}).get("id") == session_id:
                    transcript_path = str(candidate.resolve())
                    transcript_hash = hashlib.sha256(candidate.read_bytes()).hexdigest()
                    break
            except (OSError, json.JSONDecodeError, AttributeError):
                continue
    message = event.get("last_assistant_message")
    if not event.get("turn_id") and event.get("hook_event_name") == "SessionEnd":
        # 结束事件不带轮次；先查原始日志，避免把最后一轮误认成更早的已结清轮次。
        last_turn = None
        if transcript_path and Path(transcript_path).is_file():
            with Path(transcript_path).open(encoding="utf-8") as stream:
                for line in stream:
                    if '"task_started"' not in line:
                        continue
                    value = json.loads(line)
                    payload = value.get("payload", {})
                    if value.get("type") == "event_msg" and payload.get("type") == "task_started":
                        last_turn = payload.get("turn_id") or last_turn
        if not last_turn:
            with locked():
                previous = [x for x in read_records() if x.get("session_id") == session_id and x.get("schema_version") == 2]
            last_turn = previous[-1]["turn_id"] if previous else None
        if last_turn:
            return record(dict(event, turn_id=last_turn))
        if not (isinstance(message, str) and message.strip()):
            return {"continue": True, "recorded": False, "reason": "no_reviewable_output"}
    if not transcript_path and not event.get("turn_id") and not (isinstance(message, str) and message.strip()):
        return {"continue": True, "recorded": False, "reason": "no_reviewable_output"}
    source_event = event.get("hook_event_name") or "SessionEnd"
    turn_id = event.get("turn_id") or source_event
    review_id = digest(canonical([session_id, turn_id]))[:24]
    created = {
        "schema_version": 2 if event.get("turn_id") else 1,
        "review_id": review_id,
        "status": "failed" if event.get("hook_event_name") in {"Interrupt", "SessionEnd"} else "pending",
        "created_at": now(),
        "source_event": source_event,
        "session_id": str(session_id),
        "cwd": str(Path(cwd).expanduser().resolve()),
        "turn_id": str(turn_id),
        "transcript_path": transcript_path,
        "transcript_sha256": transcript_hash,
        "assistant_message_sha256": digest(message) if isinstance(message, str) and message else None,
    }
    if event.get("hook_event_name") in {"Interrupt", "SessionEnd"}:
        created["reason"] = "本轮中断或会话结束，复盘留待补偿"
    return {"continue": True, "recorded": append_record(created), "review_id": review_id}


def prompt(event: dict) -> dict:
    current = record(dict(event, hook_event_name="UserPromptSubmit")) if event.get("session_id") and event.get("turn_id") else {}
    with locked():
        records = read_records()
    context = "本轮任务完成后、最终回复前就地复盘，读取 `/Users/liuruotong/.codex/skills/codex-skill-lifecycle/SKILL.md`。"
    if current.get("review_id"):
        context += review_instruction(current["review_id"])
    else:
        context += "当前 Hook 缺少轮次身份，先按当前日志核对身份后结清；仅实际变更才在最终回复说明。"
    # 不接管其他仍在运行的聊天，只补偿失败项和无活动轮次的历史结束项。
    pending = [x for x in records if x.get("review_id") != current.get("review_id") and
               (x.get("status") == "failed" or x.get("delivery_failure") or x.get("status") == "pending" and
                x.get("source_event") == "SessionEnd")][:3]
    if pending:
        context += " 以下是补偿项，须先读取原会话对应轮次，不能用当前任务结论替代：" + json.dumps([
            {k: x.get(k) for k in ("review_id", "session_id", "turn_id", "transcript_path", "reason")}
            for x in pending], ensure_ascii=False)
    return {"continue": True, "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": context}}


def review_instruction(review_id: str) -> str:
    return (
        f" 本轮 review_id={review_id}。有已验证的新方法则更新现有 Skill、运行 bump 并结清 applied；"
        "无新方法则执行以下命令（必须替换理由和证据，不得照抄占位符）："
        f"python3 /Users/liuruotong/.codex/hooks/codex_skill_lifecycle.py settle --review-id {review_id} "
        '--status nothing_to_save --reason "具体原因" --evidence "本轮 session_id/turn_id 或验证产物"。'
        "只有 applied 或 drafted 需要在最终回复说明变更；nothing_to_save 只结清账本，不展示复盘句。"
        "复盘结清不代表业务完成；补做后回读当前任务，已授权连续推进的 owner 若仍有本域可执行后继或待收取结果，继续原任务。"
        "确可结束时保留业务结论、未完成项和下一步，不能用复盘完成说明替代业务结果。"
    )


def pre_tool(event: dict) -> dict:
    if not event.get("session_id") or not event.get("turn_id"):
        return {"continue": True}
    current = record(dict(event, hook_event_name="PreToolUse"))
    if not current["recorded"]:
        return {"continue": True}
    context = "本轮任务完成后、最终回复前按 codex-skill-lifecycle Skill 就地复盘。"
    return {"continue": True, "hookSpecificOutput": {
        "hookEventName": "PreToolUse", "additionalContext": context + review_instruction(current["review_id"]),
    }}


def stop(event: dict) -> dict:
    if not event.get("session_id") or not event.get("turn_id"):
        return {"continue": True, "systemMessage": "Skill 复盘未完成：Stop 缺少轮次身份，无法检查。"}
    review_id = record(dict(event, hook_event_name="Stop"))["review_id"]
    with locked():
        records = read_records()
        item = next(x for x in records if x["review_id"] == review_id)
        receipt = item.get("receipt")
        complete = item.get("status") in {"applied", "drafted", "nothing_to_save"}
        visible = item.get("status") in {"applied", "drafted"}
        if complete and (not visible or receipt and receipt in (event.get("last_assistant_message") or "")):
            item["receipt_verified_at"] = now()
            replace_records(records)
            return {"continue": True}
        if item.get("status") == "failed":
            return {"continue": True}
        if not item.get("stop_retry_count") and not event.get("stop_hook_active"):
            item["stop_retry_count"] = 1
            replace_records(records)
            # 客户端会展示阻止理由；完整操作只放在模型上下文和 Skill 中。
            reason = "请补上 Skill 变更说明并保留业务结论；仍有已授权可执行工作则继续。" if complete else "请补做本轮 Skill 复盘；仍有已授权可执行工作则继续，结束时保留业务结论。"
            return {"decision": "block", "reason": reason}
        item["delivery_failure"] = "结束时仍缺少完整复盘结果或准确回执"
        item["stop_retry_count"] = 1
        if not complete:
            item.update(status="failed", reason=item["delivery_failure"], receipt="复盘：仍待处理，自动补做未完成。")
        replace_records(records)
    return {"continue": True}


def settle(review_id: str, status: str, skill_name: str | None, reason: str | None,
           evidence: str | None = None, skill_path: str | None = None) -> dict:
    if status not in {"applied", "drafted", "nothing_to_save", "failed"}:
        raise SystemExit("invalid settle status")
    if not reason or not reason.strip() or not evidence or not evidence.strip():
        raise SystemExit("settle requires a concrete --reason and source --evidence")
    if reason.strip() == "具体原因" or evidence.strip() == "本轮 session_id/turn_id 或验证产物":
        raise SystemExit("replace the instruction placeholders with actual reason and evidence")
    draft = None
    if status == "drafted":
        draft = Path(evidence).expanduser().resolve()
        if not draft.is_file():
            raise SystemExit("drafted requires --evidence pointing to an existing draft file")
    with locked():
        records = read_records()
        found = False
        for item in records:
            if item.get("review_id") == review_id:
                if status == "nothing_to_save" and item.get("skill_updates"):
                    raise SystemExit("this review updated a Skill; settle as applied")
                if item.get("status") == "applied" and status != "applied":
                    raise SystemExit("cannot downgrade an applied review")
                updates = item.get("skill_updates", [])
                if status == "applied":
                    if not skill_path:
                        raise SystemExit("applied requires --skill-dir")
                    if not updates:
                        raise SystemExit("applied requires a successful bump linked to this review")
                    if str(skill_dir(skill_path)) not in [u["path"] for u in updates]:
                        raise SystemExit("skill path does not match this review")
                    for update in updates:
                        path = skill_dir(update["path"])
                        log = (path / "CHANGELOG.md").read_text() if (path / "CHANGELOG.md").is_file() else ""
                        section = next((part for part in log.split("\n## ") if part.startswith(update["version"] + " - ")), "")
                        if review_id not in section:
                            raise SystemExit("Skill changelog is missing the review evidence")
                        content = (path / "SKILL.md").read_text()
                        current_version = re.search(r"(?m)^[ \t]*version:[ \t]*(\d+\.\d+\.\d+)[ \t]*$", content)
                        if not current_version or tuple(map(int, current_version.group(1).split("."))) < tuple(map(int, update["version"].split("."))):
                            raise SystemExit("Skill version no longer contains this update")
                        if current_version.group(1) == update["version"] and digest(content) != update["skill_sha256"]:
                            raise SystemExit("Skill changed after bump; validate and bump before settling")
                item["status"] = status
                item["settled_at"] = now()
                if skill_name:
                    item["skill_name"] = skill_name
                item["reason"] = safe_text(reason, 500)
                item["evidence"] = safe_text(evidence, 1000)
                if draft:
                    item["draft_sha256"] = hashlib.sha256(draft.read_bytes()).hexdigest()
                if status == "applied":
                    names = "、".join(Path(u["path"]).name + " " + u["version"] for u in updates)
                    item["receipt"] = "复盘：已更新 " + names + "，" + item["reason"]
                else:
                    label = {"nothing_to_save": "无需沉淀", "drafted": "已生成草稿", "failed": "仍待处理"}[status]
                    item["receipt"] = "复盘：" + label + "，" + item["reason"]
                item.pop("delivery_failure", None)
                found = True
                receipt = item["receipt"]
        if found:
            replace_records(records)
    if not found:
        raise SystemExit("review_id not found; no review was settled")
    return {"review_id": review_id, "settled": True, "status": status, "receipt": receipt}


def skill_dir(value: str) -> Path:
    path = Path(value).expanduser().resolve()
    if not any(inside(path, root) for root in ALLOWED_SKILL_ROOTS) and not is_project_skill(path):
        raise SystemExit("skill directory is outside allowed skill roots")
    if path.name.startswith(".") or not (path / "SKILL.md").is_file():
        raise SystemExit("skill directory or SKILL.md is missing")
    return path


def bump(skill_path: str, change_type: str, summary: str, review_id: str | None, validation: str) -> dict:
    path = skill_dir(skill_path) / "SKILL.md"
    original = path.read_text(encoding="utf-8")
    if not original.startswith("---\n"):
        raise SystemExit("SKILL.md frontmatter is missing")
    closing = original.find("\n---\n", 4)
    if closing < 0:
        raise SystemExit("SKILL.md frontmatter is invalid")
    frontmatter, body = original[4:closing], original[closing + 5:]
    match = re.search(r"(?m)^[ \t]*version:[ \t]*([^\s#]+)[ \t]*$", frontmatter)
    old = match.group(1) if match else "0.0.0"
    parsed = SEMVER.match(old)
    if not parsed:
        raise SystemExit("metadata.version is not SemVer")
    major, minor, patch = map(int, parsed.groups())
    if change_type == "major":
        major, minor, patch = major + 1, 0, 0
    elif change_type == "minor":
        minor, patch = minor + 1, 0
    else:
        patch += 1
    new = f"{major}.{minor}.{patch}"
    if match:
        start, end = match.span(1)
        frontmatter = frontmatter[:start] + new + frontmatter[end:]
    else:
        frontmatter = "metadata:\n  version: " + new + "\n" + frontmatter
    updated = "---\n" + frontmatter + "\n---\n" + body
    backup_dir = STATE_ROOT / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    backup = backup_dir / f"{path.parent.name}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}.SKILL.md"
    backup.write_text(original, encoding="utf-8")
    os.chmod(backup, 0o600)
    changelog = path.parent / "CHANGELOG.md"
    log_existed = changelog.exists()
    old_log = changelog.read_text(encoding="utf-8") if log_existed else "# 变更记录\n\n"
    entry = f"## {new} - {datetime.now(timezone.utc).strftime('%Y-%m-%d')}\n\n- 变更：{safe_text(summary, 500)}\n"
    if review_id:
        entry += f"- 来源会话/复盘：`{safe_text(review_id, 80)}`\n"
    entry += f"- 验证：{safe_text(validation, 500)}\n"
    updated_log = old_log.rstrip() + "\n\n" + entry + "\n"
    log_backup = backup.with_name(backup.stem + ".CHANGELOG.md")
    log_backup.write_text(old_log, encoding="utf-8")
    os.chmod(log_backup, 0o600)
    try:
        atomic_write(path, updated, "SKILL.md.")
        atomic_write(changelog, updated_log, "CHANGELOG.md.")
        check = path.read_text(encoding="utf-8")
        if f"version: {new}" not in check:
            raise RuntimeError("version readback failed")
        if review_id:
            with locked():
                records = read_records()
                review = next((x for x in records if x["review_id"] == review_id), None)
                if review:
                    if review.get("status") == "nothing_to_save":
                        raise ValueError("复盘已结清为无需沉淀，不能继续写入 Skill")
                    review.setdefault("skill_updates", []).append({"path": str(path.parent), "version": new,
                        "summary": safe_text(summary, 500), "validation": safe_text(validation, 500),
                        "skill_sha256": digest(check), "updated_at": now()})
                    # 结清之后又更新 Skill，需要重新汇总结果，不能沿用旧回执。
                    review["status"] = "pending"
                    for field in ("receipt", "settled_at", "receipt_verified_at"):
                        review.pop(field, None)
                    replace_records(records)
    except Exception as exc:
        atomic_write(path, original, "SKILL.md.restore.")
        if log_existed:
            atomic_write(changelog, old_log, "CHANGELOG.md.restore.")
        else:
            changelog.unlink(missing_ok=True)
        raise SystemExit(f"bump failed; original restored: {exc}") from exc
    return {"skill": str(path.parent), "old_version": old, "version": new, "backup": str(backup), "changelog_backup": str(log_backup)}


def main() -> None:
    parser = argparse.ArgumentParser()
    handlers = {"record": record, "prompt": prompt, "pre-tool": pre_tool, "stop": stop}
    parser.add_argument("action", choices=(*handlers, "status", "settle", "bump"))
    parser.add_argument("--review-id")
    parser.add_argument("--status")
    parser.add_argument("--skill-name")
    parser.add_argument("--reason")
    parser.add_argument("--evidence")
    parser.add_argument("--skill-dir")
    parser.add_argument("--change-type", choices=("major", "minor", "patch"))
    parser.add_argument("--summary")
    parser.add_argument("--validation")
    args = parser.parse_args()
    if args.action in handlers:
        try:
            event = json.load(sys.stdin)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"invalid hook JSON: {exc}")
        try:
            result = handlers[args.action](event)
        except (OSError, ValueError, KeyError) as exc:
            result = {"continue": True, "systemMessage": "Skill 复盘状态异常，未宣称成功；保留原记录等待恢复：" + safe_text(exc)}
    elif args.action == "status":
        with locked():
            records = read_records()
        result = {"pending": [x for x in records if x.get("status") in {"pending", "failed"} or x.get("delivery_failure")], "total": len(records)}
    elif args.action == "settle":
        if not args.review_id or not args.status:
            raise SystemExit("settle requires --review-id and --status")
        result = settle(args.review_id, args.status, args.skill_name, args.reason, args.evidence, args.skill_dir)
    else:
        if not args.skill_dir or not args.change_type or not args.summary or not args.validation:
            raise SystemExit("bump requires --skill-dir, --change-type, --summary and actual --validation")
        result = bump(args.skill_dir, args.change_type, args.summary, args.review_id, args.validation)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
