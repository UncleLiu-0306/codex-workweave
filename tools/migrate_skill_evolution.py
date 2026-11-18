#!/usr/bin/env python3
"""切换自进化旧入口；不安装、不写信任、不触碰复盘运行数据。"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def package_hash(root):
    files = {str(p.relative_to(root)): sha(p) for p in sorted(root.rglob("*"))
             if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"}
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()


def write(path, value):
    temporary = path.with_suffix(path.suffix + ".evolution-tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temporary.chmod(0o600)
    temporary.replace(path)


def filtered(value, home):
    result = copy.deepcopy(value)
    for event, groups in list(result.get("hooks", {}).items()):
        for group in groups:
            kept = []
            for item in group["hooks"]:
                try:
                    parts = shlex.split(item.get("command", ""))
                except ValueError:
                    parts = []
                owned = (len(parts) >= 2 and parts[0] in {"python3", "/usr/bin/python3"}
                         and parts[1] == str(home / "hooks/codex_skill_lifecycle.py"))
                if not owned:
                    kept.append(item)
            group["hooks"] = kept
        result["hooks"][event] = [g for g in groups if g["hooks"]]
        if not result["hooks"][event]:
            del result["hooks"][event]
    return result


def apply(home, installed, backup, expected):
    installed = installed.resolve()
    if package_hash(installed) != expected:
        raise ValueError("installed candidate hash mismatch")
    if json.loads((installed / ".codex-plugin/plugin.json").read_text())["name"] != "codex-skill-evolution":
        raise ValueError("wrong plugin")
    if not (installed / "hooks/entry.py").is_file():
        raise ValueError("candidate missing entry")
    if backup.exists():
        raise ValueError("backup exists; inspect previous transaction")
    script, skill = home / "hooks/codex_skill_lifecycle.py", home / "skills/codex-skill-lifecycle"
    original = json.loads((home / "hooks.json").read_text())
    clean = filtered(original, home)
    agents = home / "AGENTS.md"
    replacement = str(installed / "skills/codex-skill-lifecycle/SKILL.md")
    before_agents = agents.read_text() if agents.exists() else None
    after_agents = before_agents.replace("~/.codex/skills/codex-skill-lifecycle/SKILL.md", replacement) if before_agents else before_agents
    if after_agents is not None:
        source = Path(__file__).resolve().parents[1] / "plugins/codex-skill-evolution"
        after_agents += ("\n<!-- codex-skill-evolution-source -->\n"
                         "Skill 自进化插件的唯一维护源为 `" + str(source)
                         + "`。修改插件实现或包内 Skill 时，先在该仓库修改和验收，再重新安装；不直接修改安装缓存。\n")
    backup.mkdir(parents=True, mode=0o700)
    shutil.copy2(home / "hooks.json", backup / "hooks.json")
    if before_agents is not None:
        shutil.copy2(agents, backup / "AGENTS.md")
    receipt = {"installed": str(installed), "package_hash": expected,
               "script_exists": script.exists(), "script_symlink": str(script.readlink()) if script.is_symlink() else None,
               "skill_exists": skill.exists(), "skill_symlink": str(skill.readlink()) if skill.is_symlink() else None,
               "agents_exists": before_agents is not None, "status": "prepared"}
    if script.exists():
        shutil.copy2(script, backup / "codex_skill_lifecycle.py")
    write(backup / "receipt.json", receipt)
    try:
        if skill.exists() or skill.is_symlink():
            skill.rename(backup / "skill")
        skill.mkdir(parents=True)
        (skill / "references").symlink_to(installed / "skills/codex-skill-lifecycle/references")
        (skill / "README.md").write_text("旧 Skill 已迁入 codex-skill-evolution 插件；此处仅保留参考路径兼容，不重复加载。\n")
        temporary = script.with_suffix(".evolution-link")
        temporary.symlink_to(installed / "hooks/entry.py")
        temporary.replace(script)
        write(home / "hooks.json", clean)
        if after_agents is not None and after_agents != before_agents:
            temporary = agents.with_suffix(".evolution-tmp")
            temporary.write_text(after_agents)
            temporary.chmod(agents.stat().st_mode & 0o777)
            temporary.replace(agents)
        receipt.update(status="applied", after_hooks_hash=sha(home / "hooks.json"),
                       after_agents_hash=sha(agents) if agents.exists() else None)
        write(backup / "receipt.json", receipt)
    except BaseException:
        rollback(home, backup, check_drift=False)
        raise
    return receipt


def rollback(home, backup, check_drift=True):
    receipt = json.loads((backup / "receipt.json").read_text())
    installed = Path(receipt["installed"])
    script, skill = home / "hooks/codex_skill_lifecycle.py", home / "skills/codex-skill-lifecycle"
    agents = home / "AGENTS.md"
    if check_drift:
        if receipt["status"] != "applied" or sha(home / "hooks.json") != receipt["after_hooks_hash"]:
            raise ValueError("registration changed since apply; reconcile instead of overwriting")
        if (sha(agents) if agents.exists() else None) != receipt["after_agents_hash"]:
            raise ValueError("AGENTS changed since apply; reconcile instead of overwriting")
        if not script.is_symlink() or script.readlink() != installed / "hooks/entry.py":
            raise ValueError("compatibility entry changed")
        if not (skill / "references").is_symlink() or (skill / "references").readlink() != installed / "skills/codex-skill-lifecycle/references":
            raise ValueError("skill compatibility changed")
        if set(p.name for p in skill.iterdir()) != {"references", "README.md"}:
            raise ValueError("skill compatibility has new files; preserve and reconcile")
    script.unlink(missing_ok=True)
    if receipt["script_symlink"]:
        script.symlink_to(receipt["script_symlink"])
    elif receipt["script_exists"]:
        shutil.copy2(backup / "codex_skill_lifecycle.py", script)
    if (backup / "skill").exists() or (backup / "skill").is_symlink():
        if skill.exists():
            shutil.rmtree(skill)
        (backup / "skill").rename(skill)
    elif not receipt["skill_exists"] and skill.exists():
        shutil.rmtree(skill)
    shutil.copy2(backup / "hooks.json", home / "hooks.json")
    if receipt["agents_exists"]:
        shutil.copy2(backup / "AGENTS.md", agents)
    receipt["status"] = "rolled_back"
    write(backup / "receipt.json", receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["hash", "apply", "rollback"])
    parser.add_argument("--home", type=Path, default=Path.home() / ".codex")
    parser.add_argument("--installed", type=Path)
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--expected-hash")
    args = parser.parse_args()
    try:
        if args.command == "hash":
            result = {"package_hash": package_hash(args.installed)}
        elif args.command == "apply":
            if not args.installed or not args.backup or not args.expected_hash:
                parser.error("apply needs --installed, --backup and --expected-hash")
            result = apply(args.home.resolve(), args.installed, args.backup, args.expected_hash)
        else:
            result = rollback(args.home.resolve(), args.backup)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
