# TikTok 作者最新视频采集（Apify）

## 目标

每天抓取指定 TikTok 作者的最近 N 条公开视频，转换为与供应商无关的统一结构，再交给转写、画面分析、内容分类和日报模块。

## 推荐 Actor

- `clockworks/tiktok-profile-scraper`
- 输入按作者主页采集并以 `latest` 排序。
- 不在采集阶段下载视频或评论，减少成本和失败点。

## 调用

```bash
export APIFY_TOKEN="your-token"
python3 video-analysis-v3-web/scripts/fetch_tiktok_creator_latest.py \
  example_creator \
  --limit 3 \
  --output outputs/tiktok-latest.json
```

接口适配器发送的核心 Actor 输入：

```json
{
  "profiles": ["example_creator"],
  "profileScrapeSections": ["videos"],
  "profileSorting": "latest",
  "resultsPerPage": 3,
  "excludePinnedPosts": true,
  "shouldDownloadVideos": false
}
```

## 通用输出字段

```text
platform
creator_username
post_id
title
published_at
duration_seconds
post_url
metrics.views / likes / comments / shares
```

下游只依赖这些字段。以后替换 Actor 或改用其他数据提供商时，只改 `normalize_item()`，分析和日报模块不变。

## 每日生产流程

1. Apify Schedule 每天运行一次作者任务。
2. 按 `platform + post_id` 去重。
3. 只下载首次出现的视频；元数据重复项直接跳过。
4. 视频执行 ASR、视觉分段和内容概述。
5. 增加内容类型判定：`scripted_comedy`、`family_emotion`、`vlog`、`prank`、`other`。
6. 日报默认只保留 `scripted_comedy`，但仍记录被过滤视频及原因。
7. 失败任务保留上次成功游标，并在下一天回看最近 5 条补漏。

## 本地测试

无需 Apify Token，可以用 Actor Dataset 的历史 JSON 验证标准化逻辑：

```bash
python3 video-analysis-v3-web/scripts/fetch_tiktok_creator_latest.py \
  --raw-json path/to/your-apify-fixture.json \
  --limit 3
```

## 注意事项

- 排除置顶视频后仍要按 `published_at` 再排序，不能相信页面位置。
- Actor 可能返回带 `errorCode` 的错误行，适配器会跳过。
- 播放、点赞和评论是采集时快照，不能当作最终值。
- 视频标题可能为空或只有 emoji，必须保留视频分析兜底。
- 只采集公开内容，并根据业务所在地和使用方式评估平台条款及个人信息合规要求。
