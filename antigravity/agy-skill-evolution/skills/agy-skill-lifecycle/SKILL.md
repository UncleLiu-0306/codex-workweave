---
name: agy-skill-lifecycle
description: 管理 Antigravity Skill 的生成、复盘、命名、版本、验证和回滚。用于完成可复用流程后自动沉淀规则，或发现已有 Skill 需要更新时。
metadata:
  version: 1.0.0
  language: zh-CN
  scope: antigravity
---

# Antigravity Skill 生命周期

这个 Skill 规定如何在 Antigravity 中把已经验证过的做事方法沉淀成可复用 Skill。Skill 记录“以后应该怎么做”，Memory（如 OpenViking）记录用户背景、运行状态和一次性事实。

插件内命令的 `PLUGIN` 指本 Skill 所在插件根（本文件上两级）；优先使用已注入的绝对路径执行 `hooks/agy_entry.py`。Antigravity 的复盘队列独立保存在 `$PLUGIN_DATA/skill-lifecycle/` 下，与 Codex 账本互不干扰。

## 何时复盘

每轮任务完成后、最终回复前，在当前对话检查是否出现以下信号；不等待用户返回或下一轮对话：

- 同类流程已经成功完成，步骤可以在另一轮工作中重复。
- 出现了新的通用技巧、判断条件、排错路径或工具用法。
- 用户纠正了做法、顺序、格式、范围或安全边界。
- 已加载的 Skill 缺步骤、写错条件或已经过时。

没有新方法、只有一次性结果或问题没有真正解决时，执行 `nothing_to_save`，不要创建 Skill。

只有产生实际 Skill 变更或生成草稿时，最终回复才附一句简短的“复盘：已更新……”或“复盘：已生成草稿……”。`nothing_to_save` 只写入账本，不在最终回复展示固定句；失败或中断只保留补偿记录，除非用户需要知道阻塞原因。

## 复盘与业务接续

复盘结清只证明本轮复盘已处理，不代表 Task、分支或版本完成，也不授予结束业务的权限。补做复盘后先回到当前业务状态：已授权连续推进的 owner 若仍有本域可执行后继或待收取结果，继续原任务；只有范围已完成、真实阻塞或用户要求停止时才按原流程结束。不得因补做复盘重派在途任务、扩大授权或绕过真实门禁。

确可结束时，最终回复保留本轮业务结果、未完成项及下一步；实际 Skill 变更回执只是附加说明，不得用“本轮 Skill 复盘已完成”覆盖业务结论。`nothing_to_save` 仍只结清账本，不输出固定复盘句。Stop 提示只提醒补做与接续，不把“复盘后结束”写成指令；最多拦截补做一次，第二次仍未补做则标记失败留待补偿并放行。

## 沉淀顺序

1. 先更新本轮已经使用且确实覆盖该主题的 Skill。
2. 没有合适的已加载 Skill，再更新已有的类级 Skill。
3. 只是较深的决策表、接口细节、模板或可重复脚本时，放入已有 Skill 的 `references/`、`templates/` 或 `scripts/`，并在 `SKILL.md` 加一行入口说明。
4. 确实没有归属时，才新建类级 Skill。新 Skill 必须描述一类工作，不能只描述一个日期、任务号、PR、错误或单次项目结果。

## 自动写入边界

- 已验证、可复用且权限边界不变的改动可以自动更新。已有 Skill 无合适归属时，在隔离候选完成一次回放验证，自动写入正确的可用目录并核对实际加载，无需逐项确认。
- 只有改动会改变未来可访问的数据或资源、允许的写入范围，或哪些操作需要授权时，才保留草稿并等待用户确认。在既有授权范围内补充检查、恢复或验证方法，按普通更新处理。Skill 生效本身不授予执行相关操作的权限。
- 未解决的失败只能记录为待排查事实，不能写成“推荐流程”。如果重试成功，沉淀重试条件和成功路径，不沉淀原始失败。
- 不把完整聊天原文、Key、cookie、OTP、邮箱内容、临时 ID 或真实用户数据复制进 Skill。

## 存放范围和权威源

- 项目专属 Skill 的权威目录是项目仓库的 `.agents/skills/<skill-name>/`。Antigravity、Codex 和 Hermes 都能从这里加载。
- 跨运行时通用的用户级 Skill 使用 `~/.agents/skills/<skill-name>/`；只服务 Antigravity 的全局 Skill 使用 `~/.gemini/config/skills/<skill-name>/`（或由对应插件目录维护）。
- 同名 Skill 不合并。多个运行时都能读取 `.agents/skills` 时只保留这一份；必须放在其他目录时，指定一个权威源，副本由同步工具生成并校验，不允许两份正文独立修改。
- 迁移已有全局 Skill 前，先查调用方、项目根和同名冲突；不能因为目录相似就批量移动。

## 命名

Skill 目录和 frontmatter 的 `name` 使用小写英文 kebab-case：

```text
<范围>-<用途>-<能力>
```

范围分为：项目 Skill 使用登记表中的固定项目英文别名；跨项目通用 Skill 使用 `agy` 或 `codex`。用途从下面选择最贴近的一项：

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

项目别名见 [project-aliases.md](references/project-aliases.md)。已有 Skill 不因新规则批量重命名；新建和本次修改的自有 Skill 正文、描述、注释与变更记录使用中文，英文名称、路径、命令和代码/API 原名除外。

## 版本和变更记录

每个自有 Skill 在 frontmatter 的 `metadata.version` 使用 SemVer：

- `patch`：错别字、格式或不改变行为的澄清。
- `minor`：新增兼容的规则、步骤或场景。
- `major`：改变既有触发范围、流程、输出或安全边界。

Skill 内容修改完成并通过验证后，执行：

```bash
python3 "$PLUGIN/hooks/agy_entry.py" bump \
  --skill-dir /绝对路径/skill-name \
  --change-type minor \
  --summary "中文说明变更内容" \
  --validation "通过的验证命令和结果" \
  --review-id REVIEW_ID
```

该命令会校验用户级目录（`~/.gemini/config/skills`、`~/.gemini/skills`、`~/.agents/skills`、`~/.codex/skills`、`~/.claude/skills`、`~/.hermes/skills`）或 Git 项目内 `.agents/skills`、`.hermes/skills`，备份旧版、原子更新版本、追加 `CHANGELOG.md` 并回读确认。验证失败时恢复备份，不得宣称版本已更新。

## 队列处理

生命周期 Hook 不执行语义判断、不直接改 Skill，也不在 Hook 中启动第二个模型会话。正常复盘由当前对话在最终回复前完成：

- `PreInvocation` 在每轮首个模型调用前从 `transcriptPath` 提取最新用户轮次 `step_index` 登记记录并注入复盘标识与结清命令；同一轮后续工具循环不再重复注入。
- `Stop` 在对话结束时检查 `terminationReason` 与 `transcriptPath` 最后一条回复：正常结束（`NO_TOOL_CALL`）核对是否已结清（且 `applied`/`drafted` 回复中含 `receipt` 回执），遗漏时返回 `decision: "continue"` 最多拦截补做一次；第二次仍遗漏则记为 `failed` 保留补偿项并放行。
- 遇到用户取消（`USER_CANCELED`）、错误（`ERROR`）或上限终止（`MAX_INVOCATIONS` 等），`Stop` 将当前轮记为 `failed` 补偿项并放行；遇到后台任务未空闲（`fullyIdle: false`）或 `TERMINAL_STEP_TYPE` 交接则保持 `pending` 不打断。后续任意对话在 `PreInvocation` 会收到最多 3 条待补偿记录，须先读取原会话对应轮次的证据再结清，不能拿当前对话结论批量结清旧项。

收到补做提示且缺少本轮编号时，运行 `python3 "$PLUGIN/hooks/agy_entry.py" status`（若环境变量使用了非默认 `$PLUGIN_DATA`，按注入指令附带 `--state-root`），按当前 `session_id` 和 `turn_id` 精确匹配记录；身份未知时先查当前对话 `transcript.jsonl`，不猜测或批量结清。

没有新方法时，用同一脚本的 `settle --review-id REVIEW_ID --status nothing_to_save --reason "具体原因" --evidence "原会话轮次或验证产物"` 结清。

处理时：

1. 先完成当前用户请求，再复盘待处理项，避免后台维护抢占用户任务。
2. 使用 `read_file` 重新读取准备修改的整个 `SKILL.md`；不要依据旧聊天中复制的内容直接覆盖。
3. 用 `edit_file` / `write_file` 做最小修改，保留原有规则和支持文件。
4. 对新增分支、解析、版本或安全判断做一个小型可执行验证。
5. 验证通过后运行 `bump` 命令并结清为 `applied`；无有效学习则结清为 `nothing_to_save`。两者都必须写具体理由和原会话证据引用；只有 `applied`/`drafted` 需要最终回复回执，`applied` 还必须给出 `--skill-dir`，工具核对对应复盘的版本变更记录。发生过版本更新的复盘不能结清为 `nothing_to_save`。
6. 版本变更记录必须包含中文变更说明、来源复盘标识及验证命令/结果，再结清队列：

```bash
python3 "$PLUGIN/hooks/agy_entry.py" settle \
  --review-id REVIEW_ID --status applied --skill-dir /绝对路径/skill-name \
  --reason "已验证的通用方法及变更说明" --evidence "原会话轮次或验证产物路径"
```

状态只能使用 `applied`、`drafted`、`nothing_to_save`、`failed`。`drafted` 的 `--evidence` 必须是现存草稿文件的绝对路径；失败保留具体原因并保留队列记录，后续可继续处理。

## 周期整理

发现多个 Skill 只是同一类工作的窄切片时，优先合并为一个类级 Skill，把少量深度内容放到主题文件。归档前必须确认没有调用方仍引用旧名称，并保留可恢复备份。使用量为零不是删除理由；过时内容要有明确证据。
