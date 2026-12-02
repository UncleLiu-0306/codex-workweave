# Antigravity Skill Evolution (`agy-skill-evolution`)

为 Antigravity 提供与 Codex Workweave 同源的 **Skill 自进化机制**：每轮自动登记、结束前防漏提醒、可审计 SemVer 升级/备份/回滚，以及中断补偿队列。

## 目录说明

- `hooks/agy_entry.py`：Antigravity `PreInvocation` / `Stop` Hook 与 CLI 适配入口，复用仓库 `codex/codex-skill-evolution/hooks/codex_skill_lifecycle.py` 核心逻辑。
- `hooks.json`：Antigravity 原生插件 Hook 配置（位于插件根目录）。
- `rules/AGENTS.md`：插件启用时注入的精简复盘纪律。
- `skills/agy-skill-lifecycle/SKILL.md`：Antigravity 版 Skill 生命周期操作手册。

## 状态隔离

复盘队列与备份默认保存在 Antigravity 独立的 `$PLUGIN_DATA/skill-lifecycle/`（即 `~/.gemini/antigravity/plugin_data/agy-skill-evolution/skill-lifecycle/`），与 Codex 的 `~/.codex/skill-lifecycle/` 互不干扰。

## 安装

在仓库根目录执行：

```bash
python3 antigravity/tools/install_antigravity_plugin.py
```

脚本会将自包含插件副本安装到 `~/.gemini/config/plugins/agy-skill-evolution/` 并运行冒烟测试，不修改 `config.json` 或全局 `hooks.json`。安装后下一轮对话自动生效。
