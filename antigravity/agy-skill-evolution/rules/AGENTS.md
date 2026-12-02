# Antigravity Skill 自进化规则

- 每轮任务完成后、最终回复前，使用本插件提供的 `agy-skill-lifecycle` Skill 与 `agy_entry.py` 完成就地复盘。
- Antigravity 使用独立的 `$PLUGIN_DATA` 复盘队列，与 Codex 的 `~/.codex/skill-lifecycle` 账本互相隔离。
- 仅当本轮实际更新 Skill（`applied`）或生成待确认草稿（`drafted`）时，在最终回复末尾简短附一句“复盘：已更新……”或“复盘：已生成草稿……”；若无可沉淀方法，执行 `nothing_to_save` 结清账本，不在最终回复展示复盘句。
- 复盘结清不代表业务任务完成，也不得用复盘完成说明替代或跳过原业务结论、未完成项与下一步；若仍有已授权可执行工作，补做复盘后继续推进原任务。
