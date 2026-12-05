#!/usr/bin/env python3
"""Verify the portable Claude Code bundle and install it through Claude Code."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CODEX_PLUGIN = REPO / "codex" / "codex-skill-evolution"
PACKAGE = REPO / "claude" / "claude-skill-evolution"
CORE = Path("hooks/codex_skill_lifecycle.py")
ALIASES = Path("skills/claude-skill-lifecycle/references/project-aliases.md")
MANIFEST = PACKAGE / ".claude-plugin/plugin.json"


def bundle_files() -> dict[Path, bytes]:
    core = (CODEX_PLUGIN / CORE).read_text(encoding="utf-8")
    # The frozen core's legacy Codex templates contain machine-local paths.
    core = re.sub(r"(?<=`)/[^`\n]+(?=/\.codex/skills/codex-skill-lifecycle/SKILL\.md`)", "~", core)
    core = re.sub(r"(?<=python3 )/[^\n]+(?=/\.codex/hooks/codex_skill_lifecycle\.py settle)", "~", core)
    aliases = CODEX_PLUGIN / "skills/codex-skill-lifecycle/references/project-aliases.md"
    return {CORE: core.encode("utf-8"), ALIASES: aliases.read_bytes()}


def check_bundle(sync: bool = False) -> None:
    for path, content in bundle_files().items():
        target = PACKAGE / path
        if sync:
            if target.is_symlink():
                target.unlink()
            target.write_bytes(content)
        elif target.is_symlink() or not target.is_file() or target.read_bytes() != content:
            raise SystemExit(f"{path}: bundle out of date; run {Path(__file__).name} --sync-bundle")


def smoke_test() -> None:
    with tempfile.TemporaryDirectory(prefix="workweave-claude-smoke-") as name:
        config = Path(name)
        env = dict(os.environ, CLAUDE_CONFIG_DIR=name, CLAUDE_SKILL_LIFECYCLE_ROOT=str(config / "state"),
                   PYTHONDONTWRITEBYTECODE="1")

        def call(action, *args, event=None):
            result = subprocess.run(
                [sys.executable, str(PACKAGE / "hooks/entry.py"), action, *args],
                input=json.dumps(event) if event else "",
                capture_output=True, text=True, check=True, env=env,
            )
            return json.loads(result.stdout)

        event = {"session_id": "smoke-session", "prompt_id": "smoke-prompt", "cwd": name}
        context = call("prompt", event=event)["hookSpecificOutput"]["additionalContext"]
        (review,) = call("status")["pending"]
        review_id = review["review_id"]
        if "claude-skill-lifecycle" not in context or review_id not in context:
            raise RuntimeError("smoke: missing review context")
        if call("stop", event=event).get("decision") != "block":
            raise RuntimeError("smoke: missing Stop block before settlement")
        call("settle", "--review-id", review_id, "--status", "nothing_to_save",
             "--reason", "installer smoke test", "--evidence", "isolated prompt")
        if call("stop", event=event) != {"continue": True} or call("status")["pending"]:
            raise RuntimeError("smoke: settled turn did not pass Stop")


def claude(*args: str) -> str:
    result = subprocess.run(["claude", "plugin", *args], capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(result.stderr.strip() or result.stdout.strip() or "Claude Code plugin command failed")
    return result.stdout


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--dry-run", action="store_true", help="Verify bundle and run smoke without installing")
    action.add_argument("--sync-bundle", action="store_true", help="Regenerate shared assets before committing")
    parser.add_argument("--skip-smoke", action="store_true", help="Skip the local Python smoke test")
    args = parser.parse_args()
    check_bundle(sync=args.sync_bundle)
    if args.sync_bundle:
        return
    if not args.skip_smoke:
        smoke_test()

    manifest = json.loads(MANIFEST.read_text())
    plugin_id = f"{manifest['name']}@codex-workweave"
    result = {
        "source": str(PACKAGE),
        "core_sha256": hashlib.sha256((PACKAGE / CORE).read_bytes()).hexdigest(),
        "plugin_id": plugin_id,
        "version": manifest["version"],
        "smoke_passed": not args.skip_smoke,
        "dry_run": args.dry_run,
    }
    if not args.dry_run:
        if not shutil.which("claude"):
            raise SystemExit("Claude Code CLI (claude) is required")
        # Use the same native install flow as the remote marketplace.
        claude("marketplace", "add", str(REPO), "--json")
        claude("install", plugin_id, "--scope", "user", "--json")
        plugins = json.loads(claude("list", "--json"))
        installed = next((p for p in plugins if p["id"] == plugin_id and p["scope"] == "user"), None)
        if not installed or not installed.get("enabled") or installed["version"] != manifest["version"]:
            raise SystemExit(f"Claude Code did not load enabled {plugin_id} {manifest['version']}")
        install_path = Path(installed["installPath"])
        for path in (CORE, Path("hooks/entry.py"), Path("skills/claude-skill-lifecycle/SKILL.md")):
            if not (install_path / path).is_file() or (install_path / path).read_bytes() != (PACKAGE / path).read_bytes():
                raise SystemExit(f"Claude Code install is out of date: {install_path / path}")
        result["installed_to"] = str(install_path)
        result["enabled"] = True
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
