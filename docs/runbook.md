# 工程手册

## 固定版本

在工作目录下分别克隆两个仓库。下面固定到交接时公开 main 的提交，便于复现。开始新功能时先比较最新 main 和该基准，再建工作分支。

```bash
git clone https://github.com/hokeem/koko-kwai-coach.git
git clone https://github.com/hokeem/koko-creator.git
git -C koko-kwai-coach switch --detach 2bee5c0efebd4cdb9ccafcf93c7aaab9f729d86b
git -C koko-creator switch --detach 0a565a3271a2221a9854cfba1660afdc52cb931c
```

项目两个 Web 服务都是 Python HTTP 服务，大量 HTML、JavaScript 和 CSS 内嵌在 Python。Render 蓝图使用 Python 3.11 系列。开发端按各仓版本安装依赖。

内容中台终端

```bash
cd koko-kwai-coach/video-analysis-v3-web
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export VIDEO_ANALYSIS_WEB_DATA_DIR="$(mktemp -d)"
export CREATOR_CENTER_BASE_URL=http://127.0.0.1:10000
export CREATOR_ADMIN_API_BASE_URL=http://127.0.0.1:10000
export CREATOR_CENTER_SYNC_URL=http://127.0.0.1:10000/api/creator/sync-library
export CREATOR_LIBRARY_SOURCE_URL=http://127.0.0.1:8310/api/library
python -m unittest discover -s tests
PORT=8310 python app.py
```

Creator 终端

```bash
cd koko-creator
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export DATA_DIR="$(mktemp -d)"
export CREATOR_LIBRARY_SOURCE_URL=http://127.0.0.1:8310/api/library
export PUBLIC_BASE_URL=http://127.0.0.1:10000
python -m unittest discover -s tests
PORT=10000 python app.py
```

在本地以 `http://127.0.0.1:8310/studio`、`http://127.0.0.1:8310/api/library`、`http://127.0.0.1:10000/healthz` 和 `http://127.0.0.1:10000/creator-portal` 核对页面、API 和日志。需要联调运营管理时，两个终端使用同一份单独生成的本地 `KOKO_CREATOR_ADMIN_PASSWORD`。Creator 的归因签名使用 `KOKO_ATTRIBUTION_SECRET`。真实分析依赖有额度的 Gemini 凭据，在线采集依赖已授权的 Apify 访问。视频下载解析与 ffmpeg 处理应当用具体样本另行验证。

## 找代码时

- Studio 和中台后台以 `video-analysis-v3-web/app.py` 为入口。后台模板是 `creator_admin_html`。改 tab 时同时检查路由表、允许的 tab 集合、移动端、异步加载和错误状态。
- Creator 以 `app.py` 为入口。页面从 `page_html()` 生成，脚本库从 `sync_library()` 和加载、过滤函数进入。身份、提交和审核先追踪对应 `/api/auth/…`、`/api/creator/…`、`/api/admin/…`。
- 改内嵌 JS 后，保留 Python f-string 的花括号转义。除 Python 语法检查外，把渲染后的脚本交给 JS 语法检查，再操作实际页面。
- 单服务测试用各自 `tests/` 下的 unittest。从内容中台跑时注意 `app.py` 所在目录，以免导入另一个服务的同名模块。

## 从症状定位

| 症状 | 首先核对 |
| --- | --- |
| 脚本不出现在创作者推荐 | 发布 → 内容和可见标记 → API 库 → Creator 同步与手工覆盖 → 匹配偏好。直接分享入口另查。 |
| 拆解任务卡住、完成后旧结果 | 排队/运行/取消状态，任务恢复判断，下载能否实际生产文件，第二阶段脚本资产是否写入，预览缓存版本。 |
| TikTok 参考播放失败 | 先区分取源失败、源不可公开访问、下载依赖和播放器缓存问题。记录可访问样本和具体失败阶段。 |
| 审核台或看板载入慢 | 对比 Creator API、内容中台代理和前端加载，区分全量导出与分页列表、首次加载与轮询，检查临时网络错误和磁盘空间。 |
| 502 或磁盘接近满 | 区分服务启动异常、上游连接、缓存积压、视频和分镜占用、原始数据文件。按用途核对可重建缓存和必须保留的数据。 |

## Render 与生产数据

两个独立 Render Web 服务各有持久盘。中台蓝图在源码仓根目录 `render.yaml`，以 `VIDEO_ANALYSIS_WEB_DATA_DIR` 配置目录。Creator 蓝图使用自己的 `render.yaml`、`DATA_DIR` 和 `/healthz`。蓝图记录历史配置，部署前在 Render 核对实际服务、域名、跟踪分支、自动部署、密钥与持久盘。Git 提交和 Render 部署各有独立状态。

跨仓 API 变更时，先保障下游代理可兼容 Creator API 的升级顺序。发布后核对部署提交、健康检查、关键页面、真实只读结果和回滚点。审核、清理、数据迁移以及批量发布需要按各自的生产操作流程处理。回传视频、创作者账户、分析任务和媒体文件需要从授权的数据备份恢复。
