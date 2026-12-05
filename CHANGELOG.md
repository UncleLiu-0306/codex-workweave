## 0.4.4 (2026-12-05)

- Claude Code 插件 0.1.4：Stop hook 自动结清未结清轮次（参照 ECC v2 模式），彻底消除 Stop reason 被误判为 prompt injection 的根因；`applied/drafted` 缺回执时改用短状态描述。

## 0.4.3 (2026-12-05)

- Claude Code 插件 0.1.3：修复 Stop 拦截后业务答案丢失（要求模型在结清后原样重述答案），补全 applied 流程说明（需先 bump），并缓解第三方路由下 Stop 被误判为 injection 的问题。

# 变更记录

## 0.4.2 (2026-12-05)

- Claude Code 插件 0.1.2：修复 Stop 拦截在第三方路由下（`served_by_anthropic=false`）无法触发结清的问题；Stop reason 现在自带完整 settle 命令。

## 0.4.1 (2026-12-05)

- Claude Code 插件 0.1.1 使用 `workweave-skill-evolution` 安装 ID 和自包含包，脚本改由宿主原生安装及启用。
- 适配 Claude Code 的 `prompt_id`、`StopFailure` 和会话结束事件，补齐每轮复盘及中断补偿。

## 0.4.0 (2026-12-05)

- 新增 Claude Code 插件 `claude/claude-skill-evolution/`：复用 Codex 自进化核心，状态账本隔离到 `~/.claude/skill-lifecycle/`，Hook 改用 `${CLAUDE_PLUGIN_ROOT}`。
- 新增根目录 `.claude-plugin/marketplace.json`，支持 `claude plugin marketplace add` + `claude plugin install` 安装；`claude/tools/install_claude_plugin.py` 提供含 smoke 测试的本地原子安装。
- 新增 `claude/tests/` 测试套件（24 项），覆盖结构、env 隔离、路径替换和完整 Hook 流。

## 0.3.1

- 新增 Antigravity 插件 `antigravity/agy-skill-evolution/`（`PreInvocation` / `Stop` Hook、`agy-skill-lifecycle` Skill 与独立 `$PLUGIN_DATA` 复盘账本）、原子安装脚本和测试。
- 按宿主将插件、工具和测试放入 `codex/` 与 `antigravity/`。两套插件复用同一核心，Codex 0.3.0 可从新目录原地重装。

## 0.3.0

- 已验证、可复用的普通改动可自动启用。新建 Skill 须先回放、再验证加载，改变访问、写入或授权边界的改动保留人工确认。

## 0.2.0

- Workweave 收窄为 Skill 自进化独立项目，删除连续性实现、计划工具、测试与迁移入口。
- 仓库具有独立 Git 历史和对象库，安装来源改为 `codex-workweave`。
- 补齐独立安装、从旧版迁移、更新、回退和维护说明，既有自进化核心及运行数据保持兼容。

## 0.1.0

- 原组合项目版本，包含连续性与 Skill 自进化两个可分别安装的插件。
