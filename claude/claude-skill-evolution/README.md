# Claude Code Skill Evolution

安装 ID 为 `workweave-skill-evolution@codex-workweave`。安装步骤见 [仓库 README](../../README.md#claude-code-011)。

插件包含一个 `claude-skill-lifecycle` Skill 和五个 Hook。Claude Code 用 `prompt_id` 标识每轮。复盘账本默认保存在 `~/.claude/skill-lifecycle/`，若设置了 `CLAUDE_CONFIG_DIR` 则使用该目录下的 `skill-lifecycle/`，也可用 `CLAUDE_SKILL_LIFECYCLE_ROOT` 单独指定。

## 从 0.1.0 迁移

原 ID `claude-skill-evolution@codex-workweave` 使用了 Claude Code 保留前缀。若已经安装旧版，结束旧插件会话后，注册或刷新市场、安装新 ID，再卸载旧 ID。

```bash
claude plugin marketplace add UncleLiu-0306/codex-workweave
claude plugin marketplace update codex-workweave
claude plugin install workweave-skill-evolution@codex-workweave
claude plugin uninstall claude-skill-evolution@codex-workweave --keep-data
claude plugin list --json
```

复盘账本由新插件沿用。旧本地脚本还可能复制过一份用户级 `~/.claude/skills/claude-skill-lifecycle/`。如确认那是未修改过的旧副本，可将其移动到 Skill 目录以外的备份位置。已有个人修改时先保留副本。

后续更新使用 `claude plugin marketplace update codex-workweave` 和 `claude plugin update workweave-skill-evolution@codex-workweave`，更新后打开新会话。

## 维护

`hooks/entry.py` 负责 Claude Code 的路径和事件适配。共享引擎和项目别名由 Codex 目录维护。修改共享源后，在仓库根目录运行 `python3 claude/tools/install_claude_plugin.py --sync-bundle` 并提交生成结果。Claude 原生市场将本目录复制到插件缓存，随包交付生成的核心和引用文件。

本地安装器默认注册当前 checkout 为市场来源。当前 checkout 路径须保留，以便后续更新。使用 GitHub 作为更新来源时，按仓库 README 的 GitHub 安装命令注册。`--dry-run` 检查生成文件和 Python Hook 流，不写入 Claude Code 配置。
