# Codex Workweave

让任务中验证过的方法，成为以后可以复用的 Skill。

Codex Workweave 为 Codex 和 Antigravity 提供 **Skill 自进化插件**。插件在任务结束前提醒复盘，对遗漏和中断保留补偿线索，并为 Skill 更新提供版本、备份和回滚。Codex 插件版本为 **0.3.0**，Antigravity 插件版本为 **0.1.0**。

## 能带来什么

- **及时复盘**：在当前任务结束前判断是否有可复用方法，没有有效学习就记录 `nothing_to_save`，不制造无意义的 Skill。
- **接回遗漏**：按聊天和轮次去重，保留中断、失败和未处理项的身份及证据线索。
- **维护有依据**：区分用户级、项目级和插件自带 Skill 的维护来源，要求具体变更与验证证据。
- **更新可恢复**：使用 SemVer、备份、哈希、原子替换和变更记录；支持验证失败后回滚。
- **本地优先**：源码、安装副本和私人运行队列分开；核心使用 Python 标准库。

插件提供流程和检查入口，是否值得沉淀仍由当前 Agent 根据证据判断；队列结清不等于任务完成，也不证明学习质量。

## 安装

需要 Python 3.9+ 和支持插件 Hook 的 Codex。从本地源码安装：

```bash
codex plugin marketplace add /absolute/path/to/codex-workweave --json
codex plugin add codex-skill-evolution@codex-workweave --json
```

首次安装后在原生 `/hooks` 或桌面 Settings > Hooks 审阅脚本，并按宿主要求刷新。已有安装可按 [维护说明](docs/maintenance.md#按宿主整理后的-codex-重装) 从新目录重新安装。

**旧版用户**：0.1.0 使用过 `codex-productivity` 安装来源。升级时需要接续安装和兼容路径，先读 [维护与升级说明](docs/maintenance.md)，不要同时启用两个自进化副本。

### Antigravity 插件适配

Antigravity 复用核心复盘与版本逻辑，队列位于独立的 `$PLUGIN_DATA/skill-lifecycle/`。从仓库根目录执行安装命令。

```bash
python3 antigravity/tools/install_antigravity_plugin.py
```

该命令运行冒烟测试，并将自包含插件副本原子安装到 `~/.gemini/config/plugins/agy-skill-evolution/`。详见 [Antigravity 插件说明](antigravity/agy-skill-evolution/README.md)。

## 项目边界

- `codex/` 存放 Codex 插件、迁移工具与测试，根目录的 marketplace 指向其中的插件目录。
- `antigravity/` 存放 Antigravity 插件、打包安装脚本与测试。打包时从 Codex 插件源码复制共享核心。

长任务压缩恢复、连续性计划工具和对应测试由 **Codex Continuity** 独立维护。

## 开发与验证

源码仓库是唯一维护源；修改并验收后，通过 Codex 原生命令更新安装副本，不手改缓存。

```bash
python3 -B -m unittest discover -s codex/codex-skill-evolution/skills/codex-skill-lifecycle/tests -p 'test_*.py' -v
python3 -B -m unittest discover -s codex/tests -v
python3 -B -m unittest discover -s antigravity/tests -v
```

- [Codex 插件说明](codex/codex-skill-evolution/README.md)
- [维护、升级、卸载与回退](docs/maintenance.md)
- [原样抽离的历史范围](docs/skill-evolution-plan.md)
- [版本变更](CHANGELOG.md)

聊天、凭据、运行队列、计划状态和私人验收材料不进公开包。实际宿主加载和模型复盘行为需要通过真实 Codex 验收，模拟响应不替代这些结论。

## 许可证

仓库尚未提供 LICENSE，开源许可证待确定。
