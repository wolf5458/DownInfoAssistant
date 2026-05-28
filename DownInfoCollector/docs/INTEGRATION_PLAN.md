# 信息采集集成方案 - 真正落地版

## 核心问题

之前的问题是：**设计了接口但没有实际调用运行**。现在改为直接调用这些项目的代码。

## 集成架构

```
┌─────────────────────────────────────────────────────────────────────┐
│                    DownInfoCollector                                │
│                    (采集编排层)                                      │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  scripts/collect.py                                                 │
│  └── 统一采集入口，调用各数据源                                       │
│                                                                     │
├─────────────────────────────────────────────────────────────────────┤
│                          数据源（直接调用）                           │
├──────────────┬──────────────┬──────────────┬──────────────────────┤
│ 行业网站      │ MediaCrawler │ NewsCrawler  │ TrendRadar/NewsNow   │
│ (自实现)      │ (直接import) │ (直接import) │ (API调用)             │
├──────────────┼──────────────┼──────────────┼──────────────────────┤
│ • cn-down.com│ • 微博搜索    │ • 微信公众号  │ • 微博热搜            │
│ • cfd.com.cn │ • 知乎搜索    │ • 今日头条    │ • 知乎热榜            │
│ • downmall   │ • 小红书搜索  │ • 网易新闻    │ • 抖音热点            │
│              │ • B站搜索     │ • 搜狐新闻    │ • B站热门             │
│              │ • 抖音搜索    │ • BBC/CNN    │                       │
└──────────────┴──────────────┴──────────────┴──────────────────────┘
```

## 具体集成方式

### 1. MediaCrawler 集成（微博关键词搜索）

**位置**: `../MediaCrawler/` (上级目录)

**调用方式**: 直接 import + 子进程

```python
# 方式1: 直接调用命令行（推荐，环境隔离）
import subprocess

def search_weibo(keyword: str, limit: int = 20):
    result = subprocess.run([
        'uv', 'run', 'main.py',
        '--platform', 'wb',
        '--lt', 'qrcode',
        '--type', 'search'
    ], cwd='../MediaCrawler', capture_output=True, text=True)

    # 读取输出文件
    output_file = f'../MediaCrawler/data/weibo/search_{keyword}.jsonl'
    # 解析并返回
```

**启动要求**:
1. Chrome浏览器开启远程调试: `chrome://inspect/#remote-debugging`
2. 或使用命令: `/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=9222`

### 2. NewsCrawler 集成（微信公众号文章提取）

**位置**: `../NewsCrawler/` (上级目录)

**调用方式**: 直接 import

```python
import sys
sys.path.insert(0, '../NewsCrawler')

from news_crawler.wechat_news import WeChatNewsCrawler

def extract_wechat_article(url: str):
    crawler = WeChatNewsCrawler(url, save_path='./data/')
    result = crawler.run()
    return result  # 返回 NewsItem 对象
```

### 3. TrendRadar/NewsNow 集成（热榜数据）

**位置**: 已有 `NewsNowAdapter`，直接使用

```python
# 已实现，位于 src/adapters/newsnow_adapter.py
# API: https://newsnow.busiyi.world/api/s?id=weibo
```

## 采集任务配置

```yaml
# config/crawl_tasks.yaml

# 每小时执行
hourly:
  - type: industry_price
    source: cn-down.com
    description: 行业价格数据

  - type: industry_news
    source: cfd.com.cn
    description: 行业新闻

# 每2小时执行
every_2h:
  - type: weibo_search
    keywords:
      - 羽绒
      - 羽绒服
      - 白鸭绒
      - 鹅绒
      - 波司登
    limit: 50
    description: 微博关键词搜索

# 每天1次
daily:
  - type: hotlist
    platforms: [weibo, zhihu, douyin]
    description: 热榜数据（发现潜在相关话题）
```

## 数据流

```
                    ┌─────────────────┐
                    │  采集任务调度    │
                    └────────┬────────┘
                             │
         ┌───────────────────┼───────────────────┐
         │                   │                   │
         ▼                   ▼                   ▼
    ┌─────────┐        ┌──────────┐        ┌─────────┐
    │行业网站  │        │MediaCrawler│       │NewsCrawler│
    │价格+新闻│        │微博搜索   │        │微信文章  │
    └────┬────┘        └─────┬────┘        └────┬────┘
         │                   │                   │
         └───────────────────┼───────────────────┘
                             │
                    ┌────────▼────────┐
                    │   AI 分析层      │
                    │   Kimi-K2.5      │
                    │  • 相关性评分    │
                    │  • 摘要生成      │
                    │  • 内容分类      │
                    └────────┬────────┘
                             │
                    ┌────────▼────────┐
                    │   SQLite 存储    │
                    │   + API 服务     │
                    └─────────────────┘
```

## 文件结构

```
DownInfoCollector/
├── scripts/
│   ├── collect.py              # 主采集脚本
│   ├── crawl_weibo.py          # 微博搜索（调用MediaCrawler）
│   ├── crawl_wechat.py         # 微信文章（调用NewsCrawler）
│   └── api_server.py           # API服务
│
├── src/
│   ├── adapters/
│   │   ├── industry_adapter.py     # 行业网站（自实现，已验证）
│   │   └── newsnow_adapter.py      # 热榜（已验证）
│   │
│   ├── integrations/               # 新增：第三方项目集成
│   │   ├── mediacrawler.py         # MediaCrawler集成
│   │   └── newscrawler.py          # NewsCrawler集成
│   │
│   └── ai/
│       └── service.py              # AI服务（已验证）
│
└── config/
    └── crawl_tasks.yaml           # 采集任务配置
```

## 实施步骤

### Step 1: 验证 MediaCrawler 能运行
```bash
cd ../MediaCrawler
uv sync
# 开启Chrome远程调试
uv run main.py --platform wb --lt qrcode --type search
```

### Step 2: 验证 NewsCrawler 能运行
```bash
cd ../NewsCrawler
uv sync
uv run -m news_crawler.wechat_news
```

### Step 3: 创建集成模块
```bash
cd DownInfoCollector
# 创建 src/integrations/
# 实现 mediacrawler.py, newscrawler.py
```

### Step 4: 更新 collect.py
```bash
# 添加微博搜索、微信文章提取任务
```

### Step 5: 测试完整流程
```bash
python3 scripts/collect.py
```

## 预期结果

| 数据源 | 内容类型 | 预计数量/天 |
|--------|----------|-------------|
| 行业网站 | 价格行情 | 1-2条 |
| 行业网站 | 行业新闻 | 5-10条 |
| 微博搜索 | 行业讨论 | 20-50条 |
| 热榜 | 相关热点 | 0-5条 |
| **总计** | | **30-70条/天** |

## 注意事项

1. **MediaCrawler 需要扫码登录** - 第一次运行需要扫码
2. **Chrome 远程调试** - 需要开启 Chrome 的远程调试端口
3. **频率控制** - 避免被封，微博搜索间隔 >= 30分钟
4. **数据去重** - 使用 content_hash 去重
