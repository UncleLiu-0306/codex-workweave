# 变更记录

## 0.1.0 - 2026-12-05

- 初始版本：从 codex-skill-evolution 派生，适配 Claude Code 宿主环境。
- 复用 `codex/codex-skill-evolution/hooks/codex_skill_lifecycle.py` 核心逻辑，仅替换路径适配层。
- 状态目录：`~/.claude/skill-lifecycle/`，与 Codex 账本互相隔离。
- Hook 事件：UserPromptSubmit、PreToolUse、Stop、SessionEnd、Interrupt。
