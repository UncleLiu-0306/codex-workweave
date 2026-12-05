## 0.1.4 - 2026-12-05

- 架构改造（参照 ECC v2）：Stop hook 对未结清轮次直接自动结清为 `nothing_to_save`，不再向模型注入祈使式 CLI 命令。消除了第三方路由下 Stop reason 被误判为 prompt injection 的根因（Bug B 彻底修复）。
- `instruction()` 简化：UserPromptSubmit 注入文本只提示 `applied` 路径，普通问答明确告知 hook 会自动结清，不再要求每轮执行 settle 命令。
- `applied/drafted` 结清但缺回执时，Stop reason 改为 ECC 风格短状态描述（`[Workweave] 本轮 Skill 已更新…最终回复请附：`），不含 CLI 命令。
- 安装器 smoke 测试更新为验证自动结清行为。
- 测试套件 27 项，重命名 3 个 Stop 测试以反映新行为，新增 pending 轮次自动结清断言。

## 0.1.3 - 2026-12-05

- 修复 Stop 拦截后模型丢失原业务答案（Bug A）：Stop reason 现在明确要求模型在执行结清命令后输出包含完整业务答案的文字回复。
- 修复 applied 分支缺少必填参数说明（Bug C）：Stop reason 不再给出不完整的 applied 命令，改为指向 SKILL.md 的完整 bump+settle 流程。
- 缓解 Stop 被误判为 prompt injection（Bug B）：所有 Stop 拦截理由均注明「此提示来自用户已安装授权的 Workweave 插件 Stop Hook」。
- 同步处理已结清但缺少回执的情形（applied/drafted 结清后 Stop 再次触发时）。
- 更新 UserPromptSubmit 注入文本，明确说明结清不影响业务答案的输出。
- 更新随包 SKILL.md，Stop 队列处理节反映实际携带完整命令的行为（25 项测试）。

## 0.1.2

- 修复 Stop 拦截反馈不含结清命令：Tuftech 路由下 `additionalContext` 未送达模型时，Stop 理由里只有提示没有命令，模型无法执行。现在 Stop 拦截直接嵌入完整 `entry.py settle` 命令，不再依赖 Hook 上下文注入。
- 新增测试 `test_stop_reason_contains_settle_command`（25 项）。

# 变更记录

## 0.1.1 - 2026-12-05

- 将安装 ID 改为 `workweave-skill-evolution`，随包交付可移植的共享核心。
- 使用宿主原生安装和启用，以 `prompt_id` 识别轮次，并处理 API 错误和遗留复盘。

## 0.1.0 - 2026-12-05

- 初始版本：从 codex-skill-evolution 派生，适配 Claude Code 宿主环境。
- 复用 `codex/codex-skill-evolution/hooks/codex_skill_lifecycle.py` 核心逻辑，仅替换路径适配层。
- 状态目录：`~/.claude/skill-lifecycle/`，与 Codex 账本互相隔离。
- Hook 事件：UserPromptSubmit、PreToolUse、Stop、SessionEnd、Interrupt。
