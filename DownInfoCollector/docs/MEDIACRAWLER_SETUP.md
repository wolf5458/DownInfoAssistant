# MediaCrawler 设置指南

## 前置要求

- Python 3.9+
- Chrome 浏览器 (版本 >= 144)
- 已登录微博账号的 Chrome 浏览器

## 安装步骤

### 1. 克隆项目

```bash
cd /Users/huang/Documents/MyProject
git clone https://github.com/NanmiCoder/MediaCrawler.git
cd MediaCrawler
```

### 2. 安装依赖

```bash
# 使用 uv (推荐)
pip install uv
uv sync

# 或使用 pip
pip install -r requirements.txt
```

### 3. 配置

编辑 `config/base_config.py`:

```python
# 平台设置
PLATFORM = "wb"  # 微博

# 登录方式
LOGIN_TYPE = "qrcode"  # 或 "cookie"

# CDP 模式 (推荐)
ENABLE_CDP_MODE = True
HEADLESS = False

# 存储设置
SAVE_DATA_OPTION = "jsonl"

# 爬取设置
CRAWLER_TYPE = "search"  # 或 "detail"
KEYWORDS = "羽绒,羽绒服,鹅绒,鸭绒"  # 搜索关键词

# 限流
CRAWLER_MAX_SLEEP_SEC = 2
MAX_CONCURRENCY_NUM = 1
```

### 4. 启动 Chrome CDP 模式

```bash
# macOS
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=9222

# 或使用快捷脚本
python tools/cdp_browser.py
```

### 5. 登录微博

运行一次爬取，会弹出二维码让扫码登录：

```bash
uv run main.py --platform wb --login
```

扫码登录后，登录状态会保存。

### 6. 启动 MCP Server

```bash
# MediaCrawler 的 MCP server
uv run python -m media_crawler.mcp_server

# 默认端口: 8000
```

## 使用方式

### 方式 1: 直接命令行

```bash
# 搜索关键词
uv run main.py --platform wb --crawler search --keywords "羽绒"

# 获取热搜
uv run main.py --platform wb --crawler hot
```

### 方式 2: 调用 MCP Server

从 DownInfoCollector 调用 MediaCrawler 的 MCP server。

## 注意事项

1. **频率控制**: 不要频繁爬取，避免被封
2. **登录状态**: 定期检查登录状态是否过期
3. **代理**: 如需使用代理，配置 `ENABLE_IP_PROXY = True`

## 参考链接

- [MediaCrawler GitHub](https://github.com/NanmiCoder/MediaCrawler)
- [MediaCrawler 文档](https://github.com/NanmiCoder/MediaCrawler/blob/master/README.md)
