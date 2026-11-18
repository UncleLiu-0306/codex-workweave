# 变更记录

## 1.1.1 - 2026-11-07

- 变更：补强版本写入失败时的整体回滚和敏感值遮蔽。
- 来源会话/复盘：`01a1b84e-3efb-72f1-aa4c-2dcded02a834`。
- 验证：通过生命周期单元测试、`py_compile` 和 Skill 格式校验。

## 1.1.0 - 2026-11-07

- 变更：明确 `SessionEnd` 入队、`UserPromptSubmit` 复盘，并让变更记录包含来源和验证结果。
- 来源会话/复盘：`01a1b84e-3efb-72f1-aa4c-2dcded02a834`。
- 验证：通过生命周期单元测试、`py_compile` 和 Skill 格式校验。

## 1.0.0 - 2026-11-08

- 变更：建立中文 Skill 生命周期规则、命名规范、SemVer 规则、复盘队列和风险边界。
- 来源会话/复盘：`01a1b84e-3efb-72f1-aa4c-2dcded02a834`。
- 验证：通过本地 Hook 队列及版本工具单元测试。

## 1.2.0 - 2026-11-08

- 变更：明确项目级 Skill 的归属、Codex 与 Hermes 的单一权威源、Hermes 全局共享目录和迁移盘点规则；版本工具支持用户级 Hermes Skill
- 来源会话/复盘：`01a1b84e-3efb-72f1-aa4c-2dcded02a834`
- 验证：通过 6 个生命周期单元测试、py_compile、skill-creator quick_validate、Hermes 配置 YAML 校验和 hooks.json JSON 校验

## 1.2.1 - 2026-11-08

- 变更：修正版本工具从项目外执行时的项目 Skill 路径判断
- 来源会话/复盘：`01a1b84e-3efb-72f1-aa4c-2dcded02a834`
- 验证：通过 6 个生命周期单元测试、py_compile 和 skill-creator quick_validate

## 1.2.2 - 2026-11-08

- 变更：校正迁移清单的重复 Skill 分类，区分 Codex、Agents 与 Hermes 的一致项和差异项
- 来源会话/复盘：`01a1b84e-3efb-72f1-aa4c-2dcded02a834`
- 验证：通过迁移清单统计回读、6 个生命周期单元测试、py_compile 和 skill-creator quick_validate

## 2.0.0 - 2026-11-10

- 变更：改为本轮最终回复前复盘，按轮次留证，结束遗漏最多补做一次，补偿中断并校验版本与回执一致性
- 来源会话/复盘：`bccb3ff69ef03290de8614d6`
- 验证：26项行为测试通过；同版客户端引擎6类场景各5轮共30轮通过；配置读回16个本地Hook均trusted；CC Switch定向同步及quick_check通过

## 2.0.1 - 2026-11-10

- 变更：仅在实际更新 Skill 或生成草稿时展示复盘回执；无需沉淀、失败和中断保持静默或留账本
- 来源会话/复盘：`5ffd55cad7e6f1c25eb04d4b`
- 验证：正式位置28项行为测试通过；原生客户端引擎30轮条件显示验收通过；Skill quick_validate和py_compile通过

## 3.0.0 - 2026-11-10

- 变更：补充未登记工具轮次的复盘上下文，结束补做仅显示简短提示；验收必须核对客户端HookPrompt事件
- 来源会话/复盘：`783139c5c1ff8212ea8ebe39`
- 验证：TEST及正式29项回归通过；同版引擎8类24轮通过；fresh 17个Hook均启用且trusted；证据 /Users/liuruotong/.codex/skill-lifecycle/acceptance/20261111-visible-stop-repair.md

## 3.0.1 - 2026-11-12

- 变更：澄清复盘结清与业务终态分离；三入口提示继续已授权后继，最终回复保留业务结论，无新增内容继续静默结清。
- 来源会话/复盘：`02a45355b2682115e03a5f72`
- 验证：隔离回归30/30；安装后focused smoke5/5；旧Hook对新增接续提示回归预期失败。证据：/Users/liuruotong/.codex/skill-lifecycle/TEST/owner-exit-20261112

