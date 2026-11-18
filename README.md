# Codex Workweave

Codex Workweave 是一组面向本地 Codex 工作流的开源插件，解决长任务最容易丢失的三件事：上下文能否接上、计划能否追踪、流程改进能否留下可复用的方法。

它把这些能力拆成两个可以独立安装的插件：

| 插件 | 解决的问题 | 适合谁 |
| --- | --- | --- |
| `codex-continuity` | 在压缩、恢复、子 Agent 和循环任务之间保存可恢复状态；用稳定需求编号做开发前计划、实现核对和结果核对 | 长程开发、跨轮任务、需要可恢复交付的团队 |
| `codex-skill-evolution` | 在任务结束时记录 Skill 复盘，处理遗漏和中断，校验作用域与版本，并支持原子更新和回滚 | 希望把成熟工作方法沉淀为 Skill 的个人与团队 |

## 项目价值

- **连续工作**：压缩或会话恢复后，继续读取同一份计划和任务状态，减少重复操作和上下文丢失。
- **可核对交付**：把“代码写完”与“入口、调用方、配置、失败路径和真实验收都覆盖”区分开，避免只验证局部实现。
- **安全演进**：Skill 变更有版本、备份、哈希和失败恢复；安装、升级、卸载和回退都有明确边界。
- **本地优先**：状态保存在用户自己的 Codex 数据目录；插件源码、安装缓存和运行数据分开，便于审阅、测试和回滚。
- **可组合**：两个插件共享同一套 Codex Hook 机制，可以单独启用，也可以一起使用。
- **低依赖**：核心实现使用 Python 标准库和宿主已有能力，不把个人聊天、凭据或运行日志打包进源码。

## 安装

需要 Python 3.9 或更高版本。先把仓库加入本地 marketplace，再按需安装插件：

```bash
codex plugin marketplace add /absolute/path/to/codex-workweave --json
codex plugin add codex-continuity@codex-productivity --json
codex plugin add codex-skill-evolution@codex-productivity --json
```

安装后，请在 Codex 的 `/hooks` 或桌面设置中审阅 Hook，并按宿主提示刷新或启动新会话。安装动作不会复制信任配置，也不会迁移已有状态。

## 使用与维护

日常使用不需要手动调用 Hook。开始长程开发时，`codex-continuity` 会提示建立本地计划；压缩、恢复、子 Agent 和工具调用由 Hook 自动记录必要状态。`codex-skill-evolution` 会在任务结束前提示复盘；没有可复用的新方法时，只记录 `nothing_to_save`，不会生成无意义的 Skill。

源码仓库是唯一维护源，安装缓存由 Codex 管理。修改后按“测试 → 必要的真实宿主验收 → 本地提交 → 重新安装”顺序更新；不要直接编辑缓存目录。插件的迁移工具只处理准确匹配的旧入口，会保留第三方 Hook 和用户数据，并在发现漂移时停止覆盖。

两个插件的详细说明：

- [Skill 生命周期插件](plugins/codex-skill-evolution/README.md)
- 连续性插件的 Hook、计划脚本和测试位于 `plugins/codex-continuity/`

## 开发与验证

在仓库根目录运行：

```bash
python3 -B -m unittest discover -s plugins/codex-continuity/hooks -p 'test_*.py' -v
python3 -B -m unittest discover -s plugins/codex-skill-evolution/skills/codex-skill-lifecycle/tests -p 'test_*.py' -v
python3 -B -m unittest discover -s tests -v
```

开发前计划脚本位于 `plugins/codex-continuity/scripts/plan.py`。计划数据默认放在用户的 Codex 数据目录，也可以用 `CODEX_PLAN_ROOT` 指定到私有位置；不会写入公开仓库。运行数据和验收材料同样应留在仓库外。

## 运行边界

- 插件依赖 Codex 对本地 Hook、插件 marketplace 和相关事件的支持；其他 Agent 宿主需要自行适配。
- `codex-continuity` 的旧 heartbeat 适配器只在明确配置 `CODEX_CLI_PATH` 或能从 `PATH` 找到 `codex` 时启用。
- 模拟响应和单元测试只能证明对应边界；涉及真实压缩、恢复、宿主加载或模型行为时，仍需在隔离环境完成真实验收。
- 仓库不包含用户聊天、凭据、会话日志、运行队列或本机验收材料。发布前请由维护者补充许可证、作者和仓库地址。
