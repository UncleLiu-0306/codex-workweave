# 变更记录

## 0.1.1 - 2026-12-05

- 将安装 ID 改为 `workweave-skill-evolution`，随包交付可移植的共享核心。
- 使用宿主原生安装和启用，以 `prompt_id` 识别轮次，并处理 API 错误和遗留复盘。

## 0.1.0 - 2026-12-05

- 初始版本：从 codex-skill-evolution 派生，适配 Claude Code 宿主环境。
- 复用 `codex/codex-skill-evolution/hooks/codex_skill_lifecycle.py` 核心逻辑，仅替换路径适配层。
- 状态目录：`~/.claude/skill-lifecycle/`，与 Codex 账本互相隔离。
- Hook 事件：UserPromptSubmit、PreToolUse、Stop、SessionEnd、Interrupt。
