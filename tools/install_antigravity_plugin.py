#!/usr/bin/env python3
"""将 Antigravity Skill 自进化插件打包并原子安装到 ~/.gemini/config/plugins/agy-skill-evolution。"""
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
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SOURCE_PLUGIN = REPO / "antigravity" / "agy-skill-evolution"
SOURCE_CORE = REPO / "plugins" / "codex-skill-evolution" / "hooks" / "codex_skill_lifecycle.py"
SOURCE_ALIASES = (
    REPO
    / "plugins"
    / "codex-skill-evolution"
    / "skills"
    / "codex-skill-lifecycle"
    / "references"
    / "project-aliases.md"
)
DEFAULT_TARGET = Path.home() / ".gemini" / "config" / "plugins" / "agy-skill-evolution"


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
    core_dest = stage_dir / "hooks" / "codex_skill_lifecycle.py"
    shutil.copy2(SOURCE_CORE, core_dest)

    refs_dir = stage_dir / "skills" / "agy-skill-lifecycle" / "references"
    refs_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SOURCE_ALIASES, refs_dir / "project-aliases.md")

    _chmod_exec(stage_dir / "hooks" / "agy_entry.py")
    _chmod_exec(core_dest)


def run_smoke_test(stage_dir: Path) -> None:
    entry = stage_dir / "hooks" / "agy_entry.py"
    with tempfile.TemporaryDirectory(prefix="agy-smoke-") as tmp:
        tmp_path = Path(tmp)
        state_root = tmp_path / "state"
        transcript = tmp_path / "transcript.jsonl"
        transcript.write_text(
            json.dumps({"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "content": "smoke"}) + "\n",
            encoding="utf-8",
        )
        env = dict(
            os.environ,
            AGY_SKILL_LIFECYCLE_ROOT=str(state_root),
            AGY_SESSIONS_ROOT=str(tmp_path),
            PYTHONDONTWRITEBYTECODE="1",
        )
        event = {
            "conversationId": "smoke-conv",
            "transcriptPath": str(transcript),
            "cwd": str(tmp_path),
        }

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

        pre = call(["pre-invocation"], event)
        steps = pre.get("injectSteps", [])
        if not steps:
            raise RuntimeError("smoke pre-invocation did not inject reminder")

        status = call(["status"])
        pending = status.get("pending", [])
        if len(pending) != 1:
            raise RuntimeError(f"smoke expected 1 pending review, got {len(pending)}")

        review_id = pending[0]["review_id"]
        call(
            [
                "settle",
                "--review-id",
                review_id,
                "--status",
                "nothing_to_save",
                "--reason",
                "installer smoke test",
                "--evidence",
                "smoke-conv/step-0",
            ]
        )

        stop_res = call(["stop"], {**event, "terminationReason": "NO_TOOL_CALL", "fullyIdle": True})
        if stop_res != {}:
            raise RuntimeError(f"smoke stop expected empty dict, got {stop_res}")


def install_plugin(target: Path, dry_run: bool = False, skip_smoke: bool = False) -> dict:
    target = target.expanduser().resolve()
    parent = target.parent
    if not dry_run:
        parent.mkdir(parents=True, exist_ok=True)
        stage_base = Path(tempfile.mkdtemp(prefix=f".{target.name}-stage-", dir=str(parent)))
    else:
        stage_base = Path(tempfile.mkdtemp(prefix=f".{target.name}-dryrun-"))

    stage_dir = stage_base / target.name
    backup_dir = parent / f".{target.name}-backup-{os.getpid()}"
    smoke_passed = False
    try:
        stage_bundle(stage_dir)
        if not skip_smoke:
            run_smoke_test(stage_dir)
            smoke_passed = True

        if not dry_run:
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
    finally:
        if stage_base.exists():
            shutil.rmtree(stage_base, ignore_errors=True)

    return {
        "installed_to": str(target),
        "source": str(SOURCE_PLUGIN),
        "core_sha256": _sha256(SOURCE_CORE),
        "smoke_passed": smoke_passed,
        "dry_run": dry_run,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Install agy-skill-evolution into Antigravity plugins directory.")
    parser.add_argument("--target", default=str(DEFAULT_TARGET), help="Target plugin directory")
    parser.add_argument("--dry-run", action="store_true", help="Stage and smoke-test without modifying target")
    parser.add_argument("--skip-smoke", action="store_true", help="Skip smoke test")
    args = parser.parse_args()

    result = install_plugin(Path(args.target), dry_run=args.dry_run, skip_smoke=args.skip_smoke)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
