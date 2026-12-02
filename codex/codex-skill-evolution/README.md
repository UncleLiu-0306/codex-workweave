# Codex Skill Evolution

把原有 Skill 生命周期完整包装为独立插件。保留当轮复盘、按聊天和轮次去重、工具调用兜底登记、结束前一次补做、中断及结束后的遗漏补偿、作用域校验、SemVer、备份、原子更新和失败恢复。核心、原测试、参考资料及原变更记录按原字节保存，见 `baseline-sha256.json`；仅 Skill 中命令和 Hook 的运行路径由外层适配。此次不调整学习质量、算法或权限范围。

## 安装与使用

需要 Python 3.9+，不新增依赖。由仓库根执行：

```bash
codex plugin marketplace add /absolute/path/to/codex-workweave --json
codex plugin add codex-skill-evolution@codex-workweave --json
```

在原生 `/hooks` 或桌面 Settings > Hooks 审阅脚本，并按宿主提示刷新或启动新会话。不要复制、伪造信任记录。安装后有五个 Hook：`UserPromptSubmit`、`PreToolUse`、`Stop`、`Interrupt`、`SessionEnd`。模型使用插件内 `codex-skill-lifecycle` Skill，命令由实际安装根的 `hooks/entry.py` 执行。

状态继续保存在原 `CODEX_HOME/skill-lifecycle`，默认是 `~/.codex/skill-lifecycle`；原 `CODEX_SKILL_LIFECYCLE_ROOT`、`CODEX_RECOVERY_SESSIONS_ROOT`、`CODEX_SKILL_ALLOWED_ROOTS` 含义不变。不搬移、清空或批量结清旧记录。用户级及受支持项目 Skill 的边界不变；插件缓存由宿主管理，不把它加入自动 Skill 写入白名单。

## 从旧入口切换

先在隔离环境完成测试、原生安装及真实模型验收，再执行日用切换。`INSTALLED` 是原生命令返回的安装根；备份保存在仓库外的私有位置：

```bash
python3 tools/migrate_skill_evolution.py hash --installed "$INSTALLED"
python3 tools/migrate_skill_evolution.py apply --installed "$INSTALLED" \
  --expected-hash HASH --backup /absolute/private/backup
```

迁移只移除准确匹配旧生命周期脚本的五个 Hook 注册，保留第三方和连续性插件；旧 CLI 路径转发到新插件，旧 Skill 目录不再含 `SKILL.md`，参考资料路径仍可用。全局规则的 Skill 入口随之更新。切换后用原生 `hooks/list` 和 `skills/list` 核对插件来源、信任状态和唯一加载，并用真实模型验证登记、结清和客户端事件。磁盘文件和模拟响应不等于真实模型遵守。

回退先在原生插件配置禁用或移除本插件，确认不再加载，再运行：

```bash
python3 tools/migrate_skill_evolution.py rollback --backup /absolute/private/backup
```

回退恢复旧注册、脚本、Skill 和全局规则，保留运行数据；若切换后文件已被其他任务改动，工具拒绝覆盖，需要对账。卸载本身不会恢复旧入口。

## 继续维护

唯一维护源是本仓库的 `plugins/codex-skill-evolution/`；不要修改安装缓存，也不要恢复两套手工维护的实现。改源码和相关文档→必要测试及真实验收→主线程本地提交→原生 remove/add 更新→重新审阅变化并核对安装哈希。更新前确认没有任务正使用待移除缓存，保留旧候选和迁移备份以便回退。首次抽离版本为 0.1.0，后续插件版本记录在 `.codex-plugin/plugin.json` 与本目录 `CHANGELOG.md`。内含 Skill 的版本、备份和变更规则仍按原方法执行；维护包内 Skill 时直接改仓库并验收，不放宽原运行时写入范围。

## 验证

```bash
python3 -B -m unittest discover -s plugins/codex-skill-evolution/skills/codex-skill-lifecycle/tests -p 'test_*.py' -v
python3 -B -m unittest discover -s tests -p 'test_skill_evolution.py' -v
```

原 `tests/native_skill_lifecycle_acceptance.py` 保留作宿主验收工具，使用 `CODEX_CLI_PATH` 或 `PATH` 中的 `codex`，并配合本地响应服务运行；它不能用模拟响应替代真实模型行为。验收材料应保存在仓库外。公开发布前另行补充 LICENSE、作者及仓库地址。

从旧组合项目升级到 0.2.0 时，须接续安装来源及旧路径兼容链接，见 [维护与升级说明](../../docs/maintenance.md)。连续性插件不随本包安装。
