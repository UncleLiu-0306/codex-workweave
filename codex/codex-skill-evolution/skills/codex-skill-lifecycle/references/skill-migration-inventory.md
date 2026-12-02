# Skill 存放迁移清单

- 盘点日期：2026-11-08
- 盘点范围：`~/.codex/skills`、`~/.agents/skills`、`~/.hermes/skills`，以及常用项目目录的项目级 Skill。
- 目的：把项目规则放回项目仓库，把 Codex 与 Hermes 共有的内容收敛到一个权威源。

## 已确认规则

1. 项目专属 Skill 放在项目仓库的 `.agents/skills/`；只有 Hermes 专属项目内容放在 `.hermes/skills/`。
2. Codex 与 Hermes 都能读取项目 `.agents/skills/`，项目被 Hermes 信任后才由 Hermes 加载。
3. 跨项目通用 Skill 的权威源为 `~/.agents/skills/`；Codex 专属 Skill 留在 `~/.codex/skills/`；Hermes 专属 Skill 留在 `~/.hermes/skills/`。
4. 迁移前逐项核对调用方、同名冲突、内容差异和加载验证；不批量删除旧副本。

## 盘点结果

当前常用项目目录下发现的项目级 Skill 数量：`0`。

### `~/.agents/skills` 与 `~/.hermes/skills` 内容完全一致

这些 Skill 可以优先把 `~/.agents/skills` 设为权威源；完成运行态验证后再归档 Hermes 旧副本。

- `ae-agent`
- `ae-analysis-global`
- `ae-capability`
- `ae-community`
- `ae-data-integration`
- `ae-data-integration-helper`
- `ae-dataops`
- `ae-engage`
- `ae-experiment`
- `ae-experiment-design`
- `ae-experiment-insight`
- `ae-generate-tracking-code`
- `ae-generate-tracking-plan`
- `ae-kb`
- `ae-kb-discovery`
- `ae-metadata`
- `ae-system`
- `ae-team`
- `caveman`
- `cli-self-check`
- `find-skills`

### `~/.agents/skills` 与 `~/.hermes/skills` 存在差异

不能直接覆盖；先逐项合并到 `~/.agents/skills`，再验证 Hermes 加载。

- `ae-analysis`
- `dev-loop`
- `reverse-engineer-anything`

### `~/.codex/skills` 与 `~/.agents/skills` 内容完全一致

这些 Skill 可按跨运行时通用候选处理；确认调用方后保留 `~/.agents/skills` 为权威源。

- `collaboration-retrospective`
- `local-service-startup-repair`
- `project-audit`
- `quick-fix`
- `version-acceptance`
- `version-closeout`

### `~/.codex/skills` 与 `~/.agents/skills` 存在差异

先确认是 Codex 专属还是跨运行时通用，再逐项合并；不能直接覆盖。

- `next-task`
- `project-kickoff`
- `task-md-design`

### `~/.codex/skills` 与 `~/.hermes/skills` 内容完全一致

这类重复通常应按调用方归类到 `~/.agents/skills` 或保留为单运行时 Skill。

- 无

### `~/.codex/skills` 与 `~/.hermes/skills` 存在差异

先确认来源和调用方，再逐项合并或保留为运行时专属。

- 无


## 只出现在一个运行时目录的 Skill

- 只在 `~/.codex/skills`：默认按 Codex 专属处理；如果 Hermes 也需要，再迁移到 `~/.agents/skills` 并做 Hermes 加载验证。
- 只在 `~/.hermes/skills`：默认按 Hermes 专属处理；若只是通用方法，再逐项迁移到 `~/.agents/skills`。
- 只在 `~/.agents/skills`：默认按跨运行时通用处理；Hermes 将通过 `skills.external_dirs` 读取。

## 执行顺序

1. 先收敛本规则和加载配置。
2. 对完全一致的副本做一次加载、版本和内容哈希验证。
3. 对有差异的副本逐项合并，保留来源和验证记录。
4. 迁移完成后把旧副本移入可恢复归档，不直接删除。
5. 后续只修改权威源；其他运行时目录只能由同步工具生成副本。

本清单是盘点结果，不是授权批量移动或删除的命令。每次实际迁移仍需保留回滚副本。
