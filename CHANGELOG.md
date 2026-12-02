# 变更记录

## 0.3.1 (unreleased)

- 新增 Antigravity 插件适配层 `antigravity/agy-skill-evolution/`（`PreInvocation` / `Stop` Hook、`agy-skill-lifecycle` Skill 与独立 `$PLUGIN_DATA` 复盘账本），复用现有 `codex_skill_lifecycle.py` 核心逻辑，不改动 Codex 插件包。
- 新增 `tools/install_antigravity_plugin.py` 打包与原子安装脚本，以及 `tests/test_antigravity_skill_evolution.py` 单元测试。

## 0.3.0

- 已验证、可复用的普通改动可自动启用。新建 Skill 须先回放、再验证加载，改变访问、写入或授权边界的改动保留人工确认。

## 0.2.0

- Workweave 收窄为 Skill 自进化独立项目，删除连续性实现、计划工具、测试与迁移入口。
- 仓库具有独立 Git 历史和对象库，安装来源改为 `codex-workweave`。
- 补齐独立安装、从旧版迁移、更新、回退和维护说明，既有自进化核心及运行数据保持兼容。

## 0.1.0

- 原组合项目版本，包含连续性与 Skill 自进化两个可分别安装的插件。
