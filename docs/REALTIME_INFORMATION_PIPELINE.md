# 实时信息聚合机制

目标：围绕羽绒行业，在生产环境中持续获得最近 48 小时内高质量、高相关内容，并让信源库自动沉淀和维护。

## 流水线

1. 信源种子入库：行业网站、动态搜索 RSS、微信公众号源。
2. 48 小时时间窗抓取：`backend/realtime_pipeline.py --hours 48`。
3. 去重：规范化原文 URL 后生成 `content_hash`，避免追踪参数和跳转链接制造重复内容。
4. 质量门控：默认 `NEWS_FRESH_MIN_RELEVANCE=55`、`NEWS_FRESH_MIN_QUALITY=60`。
5. AI 增强：主模型优先，失败后可使用隔离备用模型配置。
6. 知识沉淀：政策标准、检测工艺、行情常识自动进入知识库。
7. 信源维护：记录 `source_quality_logs`，自动暂停长期无新内容、低质量或连续失败的信源。
8. 健康门禁：检查 48 小时内内容数量、来源数量和公众号内容是否达标。

## 运行

```bash
.venv/bin/python backend/realtime_pipeline.py --hours 48
.venv/bin/python backend/realtime_pipeline.py --hours 48 --health-check-only
```

生产 cron 建议每小时运行一次：

```cron
15 * * * * cd /opt/downinfo/app && /opt/downinfo/venv/bin/python backend/realtime_pipeline.py --hours 48 >> /opt/downinfo/logs/realtime_collect.log 2>&1
```

## 环境变量

- `NEWS_FRESH_HOURS=48`
- `NEWS_FRESH_LIMIT=80`
- `NEWS_FRESH_MIN_RELEVANCE=55`
- `NEWS_FRESH_MIN_QUALITY=60`
- `NEWS_AI_ENRICH_LIMIT=12`
- `NEWS_SEARCH_QUERIES=羽绒 行业,羽绒 价格 行情,羽绒羽毛 标准`
- `NEWS_WECHAT_QUERIES=羽绒 2026,羽绒 价格,羽绒羽毛 标准`
- `NEWS_HEALTH_MIN_ITEMS=8`
- `NEWS_HEALTH_MIN_SOURCES=4`
- `NEWS_HEALTH_REQUIRE_WECHAT=1`
- `NEWS_SOURCE_STALE_DAYS=14`
- `NEWS_SOURCE_FAILURE_THRESHOLD=5`
- `NEWS_SOURCE_MIN_QUALITY=45`

备用模型使用独立变量，不与主模型混用：

- `AI_FALLBACK_BASE_URL`
- `AI_FALLBACK_MODEL`
- `AI_FALLBACK_API_KEY`

## 验证指标

- `/api/information/status` 中 `fresh48hTotal` 大于 0。
- `/api/information/health?hours=48` 返回 `ok: true`。
- `/api/news?maxAgeHours=48&minQuality=55&minRelevance=45` 返回内容。
- `source_quality_logs` 持续产生运行记录。
- `news_sources` 中低质量或长期无新内容信源可进入 `paused` 状态。
