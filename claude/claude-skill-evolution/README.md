# Claude Code Skill Evolution (`claude-skill-evolution`)

为 Claude Code 提供与 Codex Workweave 同源的 **Skill 自进化机制**：每轮自动登记、结束前防漏提醒、可审计 SemVer 升级/备份/回滚，以及中断补偿队列。

## 目录说明

- `hooks/entry.py`：Claude Code Hook 适配入口，复用仓库 `codex/codex-skill-evolution/hooks/codex_skill_lifecycle.py` 核心逻辑。
- `hooks/hooks.json`：Claude Code 原生插件 Hook 配置。
- `skills/claude-skill-lifecycle/SKILL.md`：Claude Code 版 Skill 生命周期操作手册。

## 状态隔离

复盘账本与备份默认保存在 `~/.claude/skill-lifecycle/`，与 Codex 的 `~/.codex/skill-lifecycle/` 互不干扰。

## 安装

在仓库根目录参考根目录 README 的安装说明，使用 Claude Code 对应的安装脚本。
