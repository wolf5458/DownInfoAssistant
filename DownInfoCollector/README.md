# DownInfoCollector

羽绒行业信息采集器 - 整合多平台数据源，提供统一的数据采集、处理、存储服务。

## 功能特性

- **多平台支持**：微博、微信公众号、今日头条、小红书、B站、知乎、行业网站
- **智能过滤**：基于关键词的相关性评分和自动分类
- **去重机制**：基于内容哈希的高效去重
- **定时调度**：支持定时爬取任务
- **MCP Server**：可直接集成到 AI Agent

## 项目结构

```
DownInfoCollector/
├── src/
│   ├── collector/          # 核心采集逻辑
│   │   ├── base.py         # 适配器基类
│   │   ├── scheduler.py    # 调度器
│   │   ├── deduplicator.py # 去重器
│   │   └── relevance_filter.py  # 相关性过滤
│   ├── adapters/           # 平台适配器
│   │   ├── industry_adapter.py     # 行业网站
│   │   ├── mediacrawler_adapter.py # 微博等社交平台
│   │   └── newscrawler_adapter.py  # 微信公众号等
│   ├── storage/            # 存储层
│   │   ├── models.py       # 数据模型
│   │   └── repository.py   # SQLite 存储
│   └── api/                # API 服务
│       ├── server.py       # FastAPI REST API
│       └── mcp_server.py   # MCP Server
├── config/
│   └── settings.yaml       # 配置文件
├── scripts/
│   └── test_framework.py   # 测试脚本
└── docs/
    └── MEDIACRAWLER_SETUP.md  # MediaCrawler 设置指南
```

## 快速开始

### 1. 安装依赖

```bash
cd DownInfoCollector
pip install pydantic httpx apscheduler fastapi uvicorn
```

### 2. 运行测试

```bash
python3 scripts/test_framework.py
```

### 3. 启动 API 服务

```bash
uvicorn src.api.server:app --reload --port 8000
```

### 4. 启动 MCP Server

```bash
python3 -m src.api.mcp_server
```

## API 接口

### REST API

- `GET /articles` - 查询文章列表
- `GET /articles/{id}` - 获取文章详情
- `GET /search?q=关键词` - 全文搜索
- `GET /stats/overview` - 统计概览
- `POST /crawl/industry` - 手动触发行业网站爬取

### MCP Tools

- `get_recent_news(hours, platforms, min_relevance)` - 获取最近新闻
- `search_industry_info(query, top_k)` - 搜索行业信息
- `get_platform_hot_topics(platform, limit)` - 获取热门话题
- `get_stats()` - 获取统计信息

## 配置

编辑 `config/settings.yaml`：

```yaml
# 数据库
database:
  type: "sqlite"
  path: "data/collector.db"

# 调度
scheduler:
  industry_interval_hours: 2
  weibo_hot_interval_minutes: 30

# 关键词
keywords:
  primary:
    - "羽绒"
    - "鹅绒"
    - "鸭绒"
    # ...
```

## 外部依赖

### MediaCrawler（微博等社交平台）

1. 克隆项目：`git clone https://github.com/NanmiCoder/MediaCrawler.git`
2. 按照 `docs/MEDIACRAWLER_SETUP.md` 设置
3. 启动 MCP Server

### NewsCrawler（微信公众号等）

1. 克隆项目：`git clone https://github.com/NanmiCoder/NewsCrawler.git`
2. 启动 MCP Server

## 与 DownInfoAssistant 集成

在 DownInfoAssistant 中配置使用 DownInfoCollector 的 MCP Server：

```python
# 替换原来的 TrendRadar 调用
from mcp import MCPClient

client = MCPClient("http://localhost:8000")  # DownInfoCollector MCP

# 获取新闻
news = await client.call_tool("get_recent_news", {
    "hours": 24,
    "min_relevance": 0.6
})
```

## 许可证

MIT License
