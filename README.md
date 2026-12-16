# Koko Kwai Coach 项目交接

Koko 是为巴西 Kwai 短视频创作者和内容运营团队搭建的脚本生产、分发与回传平台。运营在 **内容中台** 发现候选视频，拆出可拍的分镜脚本，翻译成巴西葡语并发布。创作者在 **Koko Creator** 按拍摄偏好找脚本，收藏或安排拍摄，提交自己拍的视频。运营审核回传，已批准的有效回传按 Creator 的规则计入奖励。

**交接基准为 2026 年 12 月 16 日核对到的 GitHub main。** 上线版本、账号、数据和第三方访问权限由各服务单独管理。

| 给谁 | 从哪里开始 |
| --- | --- |
| 接手的 Codex | [AGENTS.md](AGENTS.md) 和 [可直接粘贴的接手提示词](START-HERE.md) |
| 产品与运营 | [产品、页面和数据流](docs/product.md) |
| 工程维护 | [本地启动、排障与发布](docs/runbook.md) |
| 继续旧任务 | [项目时间线、已知问题与本地工作](docs/history-and-status.md) |
| 继续批量制片 | [脚本导入工作流](docs/import-pipeline.md) |
| 内容选题与抓取 | [关键词实验及方法](research/README.md) 和 [TikTok 作者采集手册](docs/apify-tiktok-creator-monitor.md) |
| 查看本地实验代码 | [额外脚本](extras/content-center/) 和 [未提交补丁](patches/) |

## 源码入口

| 服务 | 已核对的公开 GitHub 版本 | 应用 |
| --- | --- | --- |
| 内容中台 | [hokeem/koko-kwai-coach@2bee5c0](https://github.com/hokeem/koko-kwai-coach/tree/2bee5c0efebd4cdb9ccafcf93c7aaab9f729d86b) | [内容中台](https://koko-kwai-coach.onrender.com/) |
| 创作者中心 | [hokeem/koko-creator@0a565a3](https://github.com/hokeem/koko-creator/tree/0a565a3271a2221a9854cfba1660afdc52cb931c) | [Koko Creator](https://kokocomedy.com/) |
| TikTok 下载修复分支 | [codex/tiktok-download-repair@f94d46d](https://github.com/hokeem/koko-kwai-coach/tree/f94d46dd54c4538d4a0fef64d5e673dfec1c386c) | 下载备用通道和浏览器模拟依赖的独立实现 |

源代码和 Git 提交历史可从上述项目仓库克隆。交接包公开了项目上下文、可公开的研究结论和本地实验代码。账号资料、回传明细、生产盘、原始聊天、环境变量值、内部表格与第三方素材原文件由项目方持有。
