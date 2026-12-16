# 本地改动参考

| 文件 | 适用基线 |
| --- | --- |
| [内容中台补丁](content-center-wip.patch) | `koko-kwai-coach` 的 `f94d46dd54c4538d4a0fef64d5e673dfec1c386c` |
| [Creator 精简分析补丁](creator/compact-analytics-wip.patch) | `koko-creator` 的 `04857ee61b17986483da271232e6e794f30823c1` |
| [Creator 测试](creator/test_creator_analytics_summary.py) | 将内容放进上述 Creator checkout 的 `tests/`，与该补丁一起验证 |

在临时分支上，先用 `git apply --check /path/to/file.patch` 检查补丁。内容中台与 Creator 当前 main 已演进相关文件，移植时按现有主线重新评估。补丁属于工作中的实现，状态记录见 [项目时间线](../docs/history-and-status.md)。
