#!/usr/bin/env python3
"""将 Claude Code Skill 自进化插件打包并原子安装到 ~/.claude/plugins/cache/codex-workweave/claude-skill-evolution。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

CLAUDE_DIR = Path(__file__).resolve().parents[1]
REPO = CLAUDE_DIR.parent
CODEX_PLUGIN = REPO / "codex" / "codex-skill-evolution"
SOURCE_PLUGIN = CLAUDE_DIR / "claude-skill-evolution"
SOURCE_CORE = CODEX_PLUGIN / "hooks" / "codex_skill_lifecycle.py"
SOURCE_ALIASES = (
    CODEX_PLUGIN
    / "skills"
    / "codex-skill-lifecycle"
    / "references"
    / "project-aliases.md"
)
HOME = Path.home()
DEFAULT_TARGET = HOME / ".claude" / "plugins" / "cache" / "codex-workweave" / "claude-skill-evolution" / "0.1.0"
DEFAULT_SKILL_TARGET = HOME / ".claude" / "skills" / "claude-skill-lifecycle"
CLAUDE_SETTINGS = HOME / ".claude" / "settings.json"
INSTALLED_PLUGINS = HOME / ".claude" / "plugins" / "installed_plugins.json"
PLUGIN_ID = "claude-skill-evolution@codex-workweave"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _ignore_junk(_dir: str, names: list[str]) -> set[str]:
    return {name for name in names if name in {"__pycache__", ".DS_Store"} or name.endswith(".pyc")}


def _chmod_exec(path: Path) -> None:
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def stage_bundle(stage_dir: Path) -> None:
    if not SOURCE_PLUGIN.is_dir():
        raise FileNotFoundError(f"missing source plugin dir: {SOURCE_PLUGIN}")
    if not SOURCE_CORE.is_file():
        raise FileNotFoundError(f"missing core script: {SOURCE_CORE}")
    if not SOURCE_ALIASES.is_file():
        raise FileNotFoundError(f"missing project aliases: {SOURCE_ALIASES}")

    shutil.copytree(SOURCE_PLUGIN, stage_dir, ignore=_ignore_junk, dirs_exist_ok=True)

    # 复制共享核心（原字节保留，不走符号链接）
    core_dest = stage_dir / "hooks" / "codex_skill_lifecycle.py"
    if core_dest.is_symlink():
        core_dest.unlink()
    shutil.copy2(SOURCE_CORE, core_dest)

    # 复制项目别名参考文档
    refs_dir = stage_dir / "skills" / "claude-skill-lifecycle" / "references"
    refs_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SOURCE_ALIASES, refs_dir / "project-aliases.md")

    _chmod_exec(stage_dir / "hooks" / "entry.py")
    _chmod_exec(core_dest)


def run_smoke_test(stage_dir: Path) -> None:
    entry = stage_dir / "hooks" / "entry.py"
    with tempfile.TemporaryDirectory(prefix="claude-skill-smoke-") as tmp:
        tmp_path = Path(tmp)
        state_root = tmp_path / "state"
        env = dict(
            os.environ,
            CODEX_SKILL_LIFECYCLE_ROOT=str(state_root),
            CODEX_RECOVERY_SESSIONS_ROOT=str(tmp_path),
            CODEX_SKILL_ALLOWED_ROOTS=str(tmp_path / "skills"),
            PYTHONDONTWRITEBYTECODE="1",
        )

        def call(args: list[str], stdin_obj: dict | None = None) -> dict:
            proc = subprocess.run(
                [sys.executable, str(entry), *args],
                input=json.dumps(stdin_obj) if stdin_obj is not None else None,
                text=True,
                capture_output=True,
                env=env,
                cwd=str(stage_dir),
            )
            if proc.returncode != 0:
                raise RuntimeError(f"smoke command {args} failed ({proc.returncode}): {proc.stderr}")
            return json.loads(proc.stdout)

        # UserPromptSubmit: 登记本轮复盘
        event = {"session_id": "smoke-claude-session", "turn_id": "smoke-turn-01", "cwd": str(tmp_path)}
        prompt_res = call(["prompt"], event)
        ctx = prompt_res.get("hookSpecificOutput", {}).get("additionalContext", "")
        if not ctx:
            raise RuntimeError("smoke prompt did not inject additionalContext")
        if "claude-skill-lifecycle" not in ctx and "review_id" not in ctx:
            raise RuntimeError(f"smoke prompt missing expected content: {ctx[:200]}")

        # status: 确认有 1 条 pending 记录
        status = call(["status"])
        pending = status.get("pending", [])
        if len(pending) != 1:
            raise RuntimeError(f"smoke expected 1 pending review, got {len(pending)}")
        review_id = pending[0]["review_id"]

        # settle: 结清
        settle_res = call([
            "settle",
            "--review-id", review_id,
            "--status", "nothing_to_save",
            "--reason", "installer smoke test",
            "--evidence", "smoke-claude-session/smoke-turn-01",
        ])
        if not settle_res.get("settled"):
            raise RuntimeError(f"smoke settle failed: {settle_res}")

        # stop: 已结清，应放行
        stop_event = {**event, "stop_hook_active": False, "last_assistant_message": "done"}
        stop_res = call(["stop"], stop_event)
        if stop_res.get("decision") == "block":
            raise RuntimeError(f"smoke stop blocked unexpectedly: {stop_res}")


def install_skill(skill_target: Path, stage_dir: Path, dry_run: bool) -> None:
    skill_src = stage_dir / "skills" / "claude-skill-lifecycle"
    if not skill_src.is_dir():
        raise FileNotFoundError(f"skill not found in staged bundle: {skill_src}")
    if dry_run:
        return
    skill_target = skill_target.expanduser().resolve()
    skill_target.parent.mkdir(parents=True, exist_ok=True)
    backup = skill_target.parent / f".claude-skill-lifecycle-backup-{os.getpid()}"
    try:
        if skill_target.exists():
            skill_target.rename(backup)
        shutil.copytree(skill_src, skill_target)
    except Exception:
        if backup.exists() and not skill_target.exists():
            backup.rename(skill_target)
        raise
    if backup.exists():
        shutil.rmtree(backup)


def update_installed_plugins(install_path: Path, version: str, dry_run: bool) -> None:
    if dry_run:
        return
    INSTALLED_PLUGINS.parent.mkdir(parents=True, exist_ok=True)
    data: dict = {}
    if INSTALLED_PLUGINS.exists():
        try:
            data = json.loads(INSTALLED_PLUGINS.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
    data.setdefault("version", 2)
    plugins: dict = data.setdefault("plugins", {})
    now = datetime.now(timezone.utc).isoformat()
    entry = {
        "scope": "user",
        "installPath": str(install_path),
        "version": version,
        "installedAt": now,
        "lastUpdated": now,
        "gitCommitSha": "",
    }
    existing = plugins.get(PLUGIN_ID, [])
    if isinstance(existing, list):
        existing = [e for e in existing if e.get("installPath") != str(install_path)]
        existing.append(entry)
    else:
        existing = [entry]
    plugins[PLUGIN_ID] = existing
    fd, tmp = tempfile.mkstemp(prefix="installed_plugins.", dir=str(INSTALLED_PLUGINS.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, INSTALLED_PLUGINS)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def update_settings(dry_run: bool) -> None:
    if dry_run:
        return
    if not CLAUDE_SETTINGS.exists():
        return
    try:
        data = json.loads(CLAUDE_SETTINGS.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return
    enabled = data.setdefault("enabledPlugins", {})
    if enabled.get(PLUGIN_ID) is True:
        return  # already enabled
    enabled[PLUGIN_ID] = True
    fd, tmp = tempfile.mkstemp(prefix="settings.", dir=str(CLAUDE_SETTINGS.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, CLAUDE_SETTINGS)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def install_plugin(
    target: Path,
    skill_target: Path,
    dry_run: bool = False,
    skip_smoke: bool = False,
) -> dict:
    target = target.expanduser().resolve()
    version = target.name
    parent = target.parent
    if not dry_run:
        parent.mkdir(parents=True, exist_ok=True)
    stage_base = Path(tempfile.mkdtemp(
        prefix=f".claude-skill-evolution-{'dryrun' if dry_run else 'stage'}-",
        dir=str(parent if not dry_run else Path(tempfile.gettempdir())),
    ))
    stage_dir = stage_base / target.name
    backup_dir = parent / f".claude-skill-evolution-backup-{os.getpid()}"
    smoke_passed = False
    try:
        stage_bundle(stage_dir)
        if not skip_smoke:
            run_smoke_test(stage_dir)
            smoke_passed = True

        if not dry_run:
            install_skill(skill_target, stage_dir, dry_run=False)

            if backup_dir.exists():
                shutil.rmtree(backup_dir)
            moved_existing = False
            try:
                if target.exists() or target.is_symlink():
                    target.rename(backup_dir)
                    moved_existing = True
                stage_dir.rename(target)
            except Exception:
                if moved_existing and backup_dir.exists() and not target.exists():
                    backup_dir.rename(target)
                raise
            if moved_existing and backup_dir.exists():
                shutil.rmtree(backup_dir)

            update_installed_plugins(target, version, dry_run=False)
            update_settings(dry_run=False)
    finally:
        if stage_base.exists():
            shutil.rmtree(stage_base, ignore_errors=True)

    return {
        "installed_to": str(target),
        "skill_installed_to": str(skill_target.expanduser().resolve()),
        "source": str(SOURCE_PLUGIN),
        "core_sha256": _sha256(SOURCE_CORE),
        "plugin_id": PLUGIN_ID,
        "smoke_passed": smoke_passed,
        "dry_run": dry_run,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Install claude-skill-evolution into Claude Code plugins directory.")
    parser.add_argument("--target", default=str(DEFAULT_TARGET), help="Target plugin version directory")
    parser.add_argument("--skill-target", default=str(DEFAULT_SKILL_TARGET), help="Target skill directory")
    parser.add_argument("--dry-run", action="store_true", help="Stage and smoke-test without modifying target")
    parser.add_argument("--skip-smoke", action="store_true", help="Skip smoke test")
    args = parser.parse_args()

    result = install_plugin(
        Path(args.target),
        Path(args.skill_target),
        dry_run=args.dry_run,
        skip_smoke=args.skip_smoke,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
