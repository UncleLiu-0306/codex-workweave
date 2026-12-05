---
name: claude-skill-lifecycle
description: 管理 Claude Code Skill 的生成、复盘、命名、版本、验证和回滚。用于完成可复用流程后自动沉淀规则，或发现已有 Skill 需要更新时。
metadata:
  version: 1.0.1
  language: zh-CN
  scope: claude
---

# Claude Code Skill 生命周期

这个 Skill 规定如何把已经验证过的做事方法沉淀成可复用 Skill。Skill 记录"以后应该怎么做"，Memory 记录用户背景、运行状态和一次性事实。

插件内命令的 `PLUGIN` 指本 Skill 所在插件根（本文件上两级）；使用实际绝对路径，不依赖 Hook 环境变量继承。原有用户及项目 Skill 的写入范围、复盘和版本规则不变。

## 何时复盘

每轮任务完成后、最终回复前，在当前线程检查是否出现以下信号；不等待用户返回或下一轮聊天：

- 同类流程已经成功完成，步骤可以在另一轮工作中重复。
- 出现了新的通用技巧、判断条件、排错路径或工具用法。
- 用户纠正了做法、顺序、格式、范围或安全边界。
- 已加载的 Skill 缺步骤、写错条件或已经过时。

没有新方法、只有一次性结果或问题没有真正解决时，执行 `nothing_to_save`，不要创建 Skill。

只有产生实际 Skill 变更或生成草稿时，最终回复才附一句简短的"复盘：已更新……"。`nothing_to_save` 只写入账本，不在最终回复展示固定句；失败或中断只保留补偿记录，除非用户需要知道阻塞原因。

## 复盘与业务接续

复盘结清只证明本轮复盘已处理，不代表 Action、Task、分支或版本完成，也不授予结束业务的权限。补做复盘后先回到当前业务状态：已授权连续推进的 owner 若仍有本域可执行后继或待收取结果，继续原任务；只有范围已完成、真实阻塞或用户要求停止时才按原流程结束。不得因补做复盘重派在途任务、扩大授权或绕过真实门禁。

确可结束时，最终回复保留本轮业务结果、未完成项及下一步；实际 Skill 变更回执只是附加说明，不得用"本轮 Skill 复盘已完成"覆盖业务结论。`nothing_to_save` 仍只结清账本，不输出固定复盘句。Stop 提示只提醒补做与接续，不把"复盘后结束"写成指令；最多补做一次和失败留待补偿的规则保持。

## 沉淀顺序

1. 先更新本轮已经使用且确实覆盖该主题的 Skill。
2. 没有合适的已加载 Skill，再更新已有的类级 Skill。
3. 只是较深的决策表、接口细节、模板或可重复脚本时，放入已有 Skill 的 `references/`、`templates/` 或 `scripts/`，并在 `SKILL.md` 加一行入口说明。
4. 确实没有归属时，才新建类级 Skill。新 Skill 必须描述一类工作，不能只描述一个日期、任务号、PR、错误或单次项目结果。

## 自动写入边界

- 已验证、可复用且权限边界不变的改动可以自动更新。已有 Skill 无合适归属时，在隔离候选完成一次回放验证，自动写入正确的可用目录并核对实际加载，无需逐项确认。
- 只有改动会改变未来可访问的数据或资源、允许的写入范围，或哪些操作需要授权时，才保留草稿并等待用户确认。在既有授权范围内补充检查、恢复或验证方法，按普通更新处理。Skill 生效本身不授予执行相关操作的权限。
- 未解决的失败只能记录为待排查事实，不能写成"推荐流程"。如果重试成功，沉淀重试条件和成功路径，不沉淀原始失败。
- 不把完整聊天原文、Key、cookie、OTP、邮箱内容、临时 ID 或真实用户数据复制进 Skill。

## 存放范围和权威源

- 项目专属 Skill 的权威目录是项目仓库的 `.agents/skills/<skill-name>/`。Claude Code 和 Hermes 都能从这里加载；Hermes 需要先信任项目根目录。
- 只有 Hermes 专属 Skill 使用项目的 `.hermes/skills/<skill-name>/`。跨项目通用 Skill 使用用户级 `~/.agents/skills/<skill-name>/`；只服务 Claude Code 的 Skill 使用 `~/.claude/skills/<skill-name>/`。
- Hermes 的全局 `skills.external_dirs` 已指向 `~/.agents/skills`，因此跨运行时通用 Skill 不再复制到 `~/.hermes/skills`；配置变更通常在 Hermes 下次启动或重载配置后生效。
- 同名 Skill 不合并。多个运行时都能读取 `.agents/skills` 时只保留这一份；必须放在其他目录时，指定一个权威源，副本由同步工具生成并校验，不允许两份正文独立修改。
- 迁移已有全局 Skill 前，先查调用方、项目根和同名冲突；不能因为目录相似就批量移动。
- ## 命名

Skill 目录和 frontmatter 的 `name` 使用小写英文 kebab-case：

```text
<范围>-<用途>-<能力>
```

范围只有两种：项目 Skill 使用登记表中的固定项目英文别名；跨项目通用 Skill 使用 `claude`。用途从下面选择最贴近的一项：

```text
researching   调研和检索
analyzing     分析和诊断
implementing  实现和改造
debugging     调试和修复
testing       测试和回放
accepting     验收和发布前检查
operating     启动、部署和运行维护
integrating   渠道、接口和系统接入
syncing       同步和迁移
maintaining   持续维护和整理
generating    生成代码、文档或 Skill
```

示例：`free-router-integrating-channel`、`workbuddy-router-analyzing-usage`、`claude-generating-skills`。

项目别名见 [project-aliases.md](references/project-aliases.md)。已有 Skill 不因新规则批量重命名；新建和本次修改的自有 Skill 正文、描述、注释与变更记录使用中文，英文名称、路径、命令和代码/API 原名除外。

## 版本和变更记录

每个自有 Skill 在 frontmatter 的 `metadata.version` 使用 SemVer：

- `patch`：错别字、格式或不改变行为的澄清。
- `minor`：新增兼容的规则、步骤或场景。
- `major`：改变既有触发范围、流程、输出或安全边界。

Skill 内容修改完成并通过验证后，执行：

```bash
python3 "$PLUGIN/hooks/entry.py" bump \
  --skill-dir /绝对路径/skill-name \
  --change-type minor \
  --summary "中文说明变更内容" \
  --validation "通过的验证命令和结果" \
  --review-id REVIEW_ID
```

该命令会校验用户级目录或 Git 项目内 `.agents/skills`、`.hermes/skills`，备份旧版、原子更新版本、追加 `CHANGELOG.md` 并回读确认。验证失败时恢复备份，不得宣称版本已更新。

## 队列处理

生命周期 Hook 不执行语义判断、不直接改 Skill，也不在 Hook 中启动第二个模型会话。正常复盘由当前线程在最终回复前完成：

- `UserPromptSubmit` 按聊天 ID 和 Claude Code 的 `prompt_id` 登记本轮记录，并注入本轮复盘标识与结清命令。
- `PreToolUse` 仅在本轮尚未登记时补充登记和模型上下文，覆盖跨聊天消息等未触发 `UserPromptSubmit` 的工具任务；同轮重复工具调用只登记一次。
- `Stop` 的阻止理由会成为客户端可见的 `HookPrompt`，不能用 `suppressOutput` 隐藏。当 `UserPromptSubmit` 上下文注入可能因第三方路由丢失时，Stop 阻止理由会携带完整的结清命令、review_id 和输出说明，以保证模型能独立完成结清；正常直连路由下也可携带完整命令。阻止理由同时注明来源（已安装授权的 Stop Hook），以及结清后必须在最终回复里原样重述业务答案的要求。
- `Stop` 检查本轮是否有完整结果；`applied`/`drafted` 还要检查最终回复中的"复盘："回执，`nothing_to_save` 不要求展示回执。遗漏时最多阻止结束一次，要求当前 Agent 补做。第二次仍遗漏则标记失败、保留补偿项并放行，不能无限循环。
- `StopFailure` 把 API 错误对应的未结清轮次留待补偿。`SessionEnd` 处理离开会话时尚未完成的最后一轮。如果中断后留在同一会话，提交新提示时会收起上一轮未结清记录。后续聊天可接手失败、中断或遗漏项，处理前读取原会话对应轮次的证据。
- 记录保存元数据、结果、理由、证据引用与哈希，不复制完整聊天、用户输入或凭据。旧记录保留，不批量改写历史结论。

收到 Stop 补做提示时，提示中已包含完整的 settle 命令和 review_id，直接执行命令即可结清；执行完成后必须给出包含业务答案的完整文字回复（命令是内部记录，不影响业务答案输出）。若提示中没有 review_id，运行 `python3 "$PLUGIN/hooks/entry.py" status`，按当前 session_id 和 turn_id 精确匹配记录；身份未知时先查当前聊天的日志，不猜测或批量结清。补做完成后仍遵守条件显示规则，不把内部命令复述给用户。

没有新方法时，用同一脚本的 `settle --review-id REVIEW_ID --status nothing_to_save --reason "具体原因" --evidence "原会话轮次或验证产物"` 结清。若只缺变更说明，使用 `settle` 的返回回执或精确读取本轮账本记录中的 `receipt`，不重复更新 Skill。

验收必须分别检查账本结果、模型上下文和客户端 `HookPrompt` 事件；本地响应脚本代替模型执行结清，只能证明触发路径，不能作为真实模型遵守率。

处理时：

1. 先完成当前用户请求，再复盘待处理项，避免后台维护抢占用户任务。
2. 重新读取准备修改的整个 `SKILL.md`；不要依据旧聊天中复制的内容直接覆盖。
3. 用 `apply_patch` 做最小修改，保留原有规则和支持文件。
4. 对新增分支、解析、版本或安全判断做一个小型可执行验证。
5. 验证通过后运行版本命令并结清为 `applied`；无有效学习则结清为 `nothing_to_save`。两者都必须写具体理由和原会话证据引用；只有 `applied`/`drafted` 需要最终回复回执，`applied` 还必须给出实际 Skill 目录，工具核对对应复盘的版本变更记录。发生过版本更新的复盘不能结清为 `nothing_to_save`。
6. 版本变更记录必须包含中文变更说明、来源复盘标识及验证命令/结果，再结清队列：

```bash
python3 "$PLUGIN/hooks/entry.py" settle \
  --review-id REVIEW_ID --status applied --skill-dir /绝对路径/skill-name \
  --reason "已验证的通用方法及变更说明" --evidence "原会话轮次或验证产物路径"
```

状态只能使用 `applied`、`drafted`、`nothing_to_save`、`failed`。`drafted` 的 `--evidence` 必须是现存草稿文件的绝对路径；失败保留具体原因并保留队列记录，后续可继续处理。队列状态和回执只能证明流程执行，不能证明语义判断一定正确。

## 状态目录

复盘账本和补偿队列保存在 `$CLAUDE_SKILL_LIFECYCLE_ROOT`，默认为 Claude Code 配置目录下的 `skill-lifecycle/`。默认配置目录为 `~/.claude/`，使用 `CLAUDE_CONFIG_DIR` 时随其切换。

## 周期整理

发现多个 Skill 只是同一类工作的窄切片时，优先合并为一个类级 Skill，把少量深度内容放到主题文件。归档前必须确认没有调用方仍引用旧名称，并保留可恢复备份。使用量为零不是删除理由；过时内容要有明确证据。
