# 葡语脚本批量导入

这组脚本来自历史运营批次，适用于需要补录 Creator 脚本现有资料的场景。复制 [实验脚本](../extras/content-center/) 到中台仓的对应相对路径后，先查看 `--help`，在隔离 checkout 中使用抽样或合成清单。

| 阶段 | 作用 |
| --- | --- |
| 准备 | 根据缺失项 CSV 与获准使用的 Excel 源表匹配，生成 JSON 清单，保留脚本已有的稳定 ID。必要时补材质或标记缺源。 |
| 生成 | 转成葡语脚本 JSON 和 HTML，生成封面或分镜，构建可恢复的 `state.json`。 |
| 导出 | 按条写入 `outputs/storyboard_import_queue/publish_jobs/`。运行前约定数量和重试范围。 |
| 发布 | 使用有权限的 Creator 接口导入已导出 payload，回写任务状态、分享 URL、失败原因和导入时间。 |
| 复验 | 分别检查 Creator 分享页、推荐展示、缩略图和参考播放。按稳定 ID/URL 去重并保留失败项。 |

入口包括 `build_storyboard_import_queue.py`、`prepare_missing_import_cases.py`、`materialize_prepared_entries.py`、`run_storyboard_import_overnight.py`、`kokocomedy_pipeline.py` 和 `publish_exported_jobs.py`。运行器可从 `--xlsx` 或配置文件指定源表，也支持仅 materialize、prepare 或 export。公开版的样本 ID 集为空，旧批次的缺源状态应从授权数据中恢复。

生产目标通过显式 `--base-url`、`KOKO_CREATOR_BASE_URL` 或运行器构建配置指定。公开版默认指向本地 Creator，访问凭据使用环境变量 `KOKO_CREATOR_ADMIN_PASSWORD`。个别运行器需要当前目录中存在对应的脚本清单、表格、队列状态或图像处理依赖。已删除旧脚本里硬编码的密码以及个人电脑绝对路径。

公开版的 `all --dry-run` 仅预览导出，避免历史版本在预览后继续发布旧队列中的 payload。
