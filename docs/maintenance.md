# 维护、升级与回退

## 一个仓库，一份权威实现

Workweave 维护 Codex、Antigravity 和 Claude Code 的 Skill 自进化。各宿主的源码、工具和测试分别归入 `codex/`、`antigravity/` 与 `claude/`。`codex-workweave` marketplace 从仓库根目录注册 `codex/codex-skill-evolution/`。根目录的旧源码、工具与测试入口是兼容链接。

Antigravity 使用 `antigravity/tools/install_antigravity_plugin.py` 打包适配层，并从 Codex 插件源码复制核心和项目别名参考。Claude Code 的市场安装使用仓库里的自包含包，维护共享核心时须同步生成文件。三个宿主各自安装并维护各自的账本。 [Claude Code 更新与迁移](../claude/claude-skill-evolution/README.md)

源码、Codex 安装缓存和用户运行数据是三层不同内容。修改源码并验证后再更新安装；不手改缓存，不把私人聊天、队列、备份或验收报告加入源码包。项目 Git 目录不依赖其他仓库或 worktree。

`baseline-sha256.json` 保留最初抽离字节。`adapted-sha256.json` 单列核对有记录的 Skill 正文、变更记录及原生验收入口调整；核心实现、原行为测试和参考资料仍对原基线检查。

## 按宿主整理后的 Codex 重装

已注册本仓库的 Codex 可以直接执行 `codex plugin add codex-skill-evolution@codex-workweave --json`。此次目录整理保留 Codex 0.3.0 包的完整内容，原生重装沿用已有 Hook 信任、版本缓存路径和日用复盘账本。用 `plugin/installed` 确认来源已指向新目录，再以 `hooks/list` 和 `skills/list` 核对实际加载。

## 从 0.1.0 组合版升级

旧插件身份为 `codex-skill-evolution@codex-productivity`，新身份为 `codex-skill-evolution@codex-workweave`。先保存旧候选、机器配置和兼容链接快照，并确认没有执行中的任务正在使用待移除缓存。迁移过程中不要启动新的业务会话。

1. 如使用连续性能力，先把 `codex-productivity` marketplace 的本地来源改为独立 Codex Continuity 仓库，并核对该清单只提供连续性插件。只使用自进化的用户可在移除旧插件后删除这个旧 marketplace；仍使用连续性的用户应保留它。

   ```bash
   codex plugin marketplace remove codex-productivity --json
   codex plugin marketplace add /absolute/path/to/codex-continuity --json
   ```

   这里移除的是 marketplace 来源注册，已安装插件和用户运行数据会保留；不要把它替换为卸载连续性插件的命令。
2. 注册本仓库并安装新插件：

   ```bash
   codex plugin marketplace add /absolute/path/to/codex-workweave --json
   codex plugin add codex-skill-evolution@codex-workweave --json
   ```

3. 在宿主原生 Hook 设置中审阅新插件。安装来源和路径变化后，不复制或手写旧信任记录。
4. 若先前使用旧全局入口，检查 `~/.codex/hooks/codex_skill_lifecycle.py` 和 `~/.codex/skills/codex-skill-lifecycle/references`。只将确认属于旧安装的符号链接原子改指向新安装的 `hooks/entry.py` 和 `skills/codex-skill-lifecycle/references`；遇到真实文件或其他目标时停止覆盖并对账。更新个人指令中仍使用旧安装缓存的活动引用。
5. 移除旧自进化插件：

   ```bash
   codex plugin remove codex-skill-evolution@codex-productivity --json
   ```

6. 刷新宿主并核对 `plugin/installed`、`hooks/list`、`skills/list`：新自进化插件只有五个启用且已审阅的 Hook；旧身份不再加载；连续性仍从自己的仓库加载。比较源码与缓存文件哈希，并在专用聊天完成一次真实复盘及账本读回。

整个过程保留原 `~/.codex/skill-lifecycle/`，不清空队列、备份和旧会话证据；`CODEX_SKILL_LIFECYCLE_ROOT`、`CODEX_RECOVERY_SESSIONS_ROOT`、`CODEX_SKILL_ALLOWED_ROOTS` 的语义不变。读取原会话证据不需要安装连续性插件。

## 后续更新与测试隔离

1. 在本仓库修改，核对调用方、文档、清单、相关测试和失败路径。插件版本写入清单及变更记录；包内 Skill 的版本独立遵守生命周期规则。
2. 先测试开发候选，再在隔离 `CODEX_HOME` 注册本仓库，验证安装、更新、移除及真实入口。隔离复盘还要设置 `CODEX_SKILL_LIFECYCLE_ROOT` 和 `CODEX_RECOVERY_SESSIONS_ROOT`，防止测试读取或修改日用队列。
3. 主线程验收并提交后更新日用副本。先在隔离环境验证 `plugin add` 和返回的安装路径，再执行同一命令。已验证的 Codex 版本在安装新版本时会清理旧缓存，升级前保存旧候选和兼容链接快照。
4. 如果安装版本路径变化，同步接续自己维护的兼容链接和个人指令中的活动缓存路径。以原生加载和文件哈希读回确认生效。

用户和项目 Skill 保持原作用域；插件自带 Skill 只修改本仓库后重新安装。两个项目各自测试、提交和发版，禁止从另一仓库复制连续性实现。

## 回退与卸载

回退到上一版本时先在原生插件管理中移除新安装，恢复已保存的旧候选和对应 marketplace，再原生安装、审阅并接回兼容链接。若退回 0.1.0 组合版，须先核对其旧自进化身份，避免两份同时启用。

卸载使用 `codex plugin remove codex-skill-evolution@codex-workweave --json`。先清理或恢复确认属于该安装的兼容链接及活动指令，保留用户数据。卸载插件不等于恢复更早的全局 Hook。

只有从旧全局脚本首次迁移时，才使用 `codex/tools/migrate_skill_evolution.py` 的 hash/apply/rollback；该工具不代替组合版的 marketplace 迁移，也不应对已迁移的日用目录重复 apply。详见 [Codex 插件说明](../codex/codex-skill-evolution/README.md)。

## 发布

公开包使用已提交候选的 Git 归档，排除 `.git`、用户数据和私人验收材料。核对清单只注册自进化、包内无 `plugins/codex-continuity` 及其测试/工具，再推送并读回远程 HEAD 与发布包清单。历史提交中的旧组合版作为历史保留，不强推改写。
