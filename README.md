# Codex Workweave

**把这次验证过的做法，变成下次 Agent 能直接执行的 Skill。**

假设你修好了一个升级故障，发现必须检查正在运行的程序版本，才能确认升级真的生效。Workweave 会在任务结束前提醒当前 Agent，把这条经过验证的检查写进相关 Skill。下次做同类升级，Agent 可以直接按同样的步骤验收。

Workweave 是 Codex、Antigravity 和 Claude Code 的 Skill 自进化插件，适合持续用 Agent 开发和维护项目的人。它把复盘接进日常任务，让一次排查的结果能在下一次任务里派上用场。 [首次安装](#首次安装)

## 一次经验怎样变成 Skill

1. **当轮复盘。** 宿主 Hook 在当前任务中登记复盘。Agent 根据实测证据判断哪些步骤可复用。只有一次性结果时，记录 `nothing_to_save` 即可。轮次中断或漏做时，后续可以找到原轮次及证据再处理。
2. **更新合适的 Skill。** 优先补到已有 Skill，按用户级、项目级或插件源码的归属维护。验证通过且权限边界一致的改动可以自动应用。涉及访问、写入或授权条件的改动以草稿提交人工确认。
3. **记录版本和验证依据。** 写入后的 Skill 有变更记录，可用备份回退。复盘账本保存在本地，Codex、Antigravity 和 Claude Code 各自记录自己的轮次。

## 与同类项目的区别

| 项目 | 侧重点 |
| --- | --- |
| **Workweave** | 安装在现有任务流程上，按轮次复盘，把有验证证据的方法直接补进 Skill，并给更新保留版本和回退入口。 |
| **Compound Engineering** | 提供从构思、规划、构建到审查的工程流程，再用 `/ce-compound` 把解决经验写成后续能检索的项目知识。 [项目文档](https://github.com/EveryInc/compound-engineering-plugin/blob/2346bcd68bb2958fc6404e894ecf1f98ceb44e45/README.md) |
| **ECC Continuous Learning v2** | 用 Hook 观察会话，把重复行为提炼成带置信度的 *instincts*，再演化成 Skill、命令或 Agent。 [项目文档](https://github.com/affaan-m/everything-claude-code/blob/4adeee6732a12d1540f49a4d50a38ce8c97f9a53/skills/continuous-learning-v2/SKILL.md) |

## 首次安装

先准备 **Git** 和 **Python 3.9+**，并安装要使用的客户端及其命令行工具（`codex`、`agy` 或 `claude`）。以下命令使用 HTTPS 拉取仓库，GitHub 账号需要有仓库读取权限。若 Git 提示认证失败，先配置终端的 GitHub 凭据。 [GitHub 凭据配置](https://docs.github.com/en/get-started/git-basics/caching-your-github-credentials-in-git)

### Codex 0.3.0

使用支持插件 Hook 的 Codex。第一条命令会直接从 GitHub 拉取插件市场，第二条安装插件。

```bash
codex plugin marketplace add UncleLiu-0306/codex-workweave --ref main --json
codex plugin add codex-skill-evolution@codex-workweave --json
```

首次安装后，在 Codex 的 `/hooks` 或桌面 **Settings → Hooks** 中审阅并信任 Workweave 的 5 个 Hook。按客户端提示刷新后，开一个新对话，在 Skill 列表里确认有 `codex-skill-lifecycle`。

已有安装需要切换来源、重装或回退时，使用对应流程。 [维护与升级说明](docs/maintenance.md)

### Antigravity 0.1.0

先将仓库拉到本地，再运行其中的安装脚本。

```bash
git clone https://github.com/UncleLiu-0306/codex-workweave.git
cd codex-workweave
python3 antigravity/tools/install_antigravity_plugin.py
agy plugin list --json
```

脚本会组装并测试插件，再安装到 `~/.gemini/config/plugins/agy-skill-evolution/`。确认列表中的 `agy-skill-evolution` 显示 `enabled: true`，且 Skill 包含 `agy-skill-lifecycle`。然后打开新对话使用。 [Antigravity 插件说明](antigravity/agy-skill-evolution/README.md)

### Claude Code 0.1.4

使用支持 `prompt_id` 和 `StopFailure` 的 Claude Code（已验证 2.1.337）。通过 GitHub 注册市场并安装。

```bash
claude plugin marketplace add UncleLiu-0306/codex-workweave
claude plugin install workweave-skill-evolution@codex-workweave
```

也可以克隆仓库，用脚本检查包内容并由 Claude Code 从当前目录安装。

```bash
git clone https://github.com/UncleLiu-0306/codex-workweave.git
cd codex-workweave
python3 claude/tools/install_claude_plugin.py
```

用 `claude plugin list --json` 确认 `workweave-skill-evolution@codex-workweave` 版本为 `0.1.4` 且 `enabled: true`，再开一个新对话。复盘账本默认保存在 `~/.claude/skill-lifecycle/`。旧版 `claude-skill-evolution` 需要按迁移步骤安装新 ID。 [Claude Code 更新与迁移](claude/claude-skill-evolution/README.md)

### 第一次使用

用新对话完成一个小任务。Workweave 会登记当轮复盘，由 Agent 判断是否有验证过的方法值得复用。更新了 Skill 或留下待审阅草稿时，会在回复中说明。

## 项目边界

- `codex/` 存放 Codex 插件、迁移工具与测试，根目录的 marketplace 指向其中的插件目录。
- `antigravity/` 存放 Antigravity 插件、打包安装脚本与测试。打包时从 Codex 插件源码复制共享核心。
- `claude/` 存放 Claude Code 插件、安装脚本与测试，随插件提交从 Codex 源码生成的共享核心副本；根目录 `.claude-plugin/marketplace.json` 是 Claude Code 插件市场入口。

长任务压缩恢复、连续性计划工具和对应测试由 **Codex Continuity** 独立维护。

## 开发与验证

本地开发时可在仓库根目录执行 `codex plugin marketplace add "$PWD" --json` 注册源码，再按上面的插件安装命令测试。修改源码并验收后，通过 Codex 原生命令更新安装副本。

```bash
python3 -B -m unittest discover -s codex/codex-skill-evolution/skills/codex-skill-lifecycle/tests -p 'test_*.py' -v
python3 -B -m unittest discover -s codex/tests -v
python3 -B -m unittest discover -s antigravity/tests -v
python3 -B -m unittest discover -s claude/tests -v
```

- [Codex 插件说明](codex/codex-skill-evolution/README.md)
- [维护、升级、卸载与回退](docs/maintenance.md)
- [原样抽离的历史范围](docs/skill-evolution-plan.md)
- [版本变更](CHANGELOG.md)

聊天、凭据、运行队列、计划状态和私人验收材料不进公开包。各宿主的安装和 Hook 行为在对应客户端验收。用本地模型响应回放可验证 Hook 和账本行为，真实模型复盘效果需另取证。

## 许可证

仓库尚未提供 LICENSE，开源许可证待确定。
