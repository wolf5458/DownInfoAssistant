# 腾讯云轻量服务器部署方案

> 默认生产方案：Nginx + systemd + SQLite + 定时任务 + 自动备份。  
> 适合内部小圈子先用，后续公开化再迁移到 PostgreSQL、对象存储和更完整的用户体系。

## 1. 推荐服务器

- 系统：Ubuntu 22.04 LTS
- 配置：2 核 4G 起步，磁盘 60G 起步
- 端口：`80`、`443`、`22`
- 域名：建议尽早绑定，方便 HTTPS 和微信内访问

## 2. 目录规划

```text
/opt/downinfo/
  app/                 # 代码仓库
  venv/                # Python 虚拟环境
  backups/             # SQLite 和 .env 备份
  logs/                # 应用日志
```

生产环境中这些文件不应作为代码资产进入 Git：

- `.env`
- `backend/data/downinfo.db`
- `backend/data/*.json`
- `backend/data/reports/`
- `logs/`
- 采集缓存和临时文件

## 3. 环境变量

生产 `.env` 放在仓库根目录：

```bash
AI_BASE_URL=https://chatapi.stepfun.com/chatapi/v1
AI_MODEL=step-3.5-flash
AI_API_KEY=替换为生产新 Key
ADMIN_PASSWORD=替换为强密码
SITE_ACCESS_KEY=替换为站点访问口令
SITE_ACCESS_HINT=获取访问口令，请联系 Ming 管理员
SITE_ACCESS_TOKEN_TTL_HOURS=168

PRICE_OUTLIER_DAY_CHANGE_THRESHOLD=12
PRICE_MISSING_SOURCE_FALLBACK_DAYS=1
PRICE_EXPECTED_SOURCE_LOOKBACK_DAYS=14

# 可选：逗号分隔或 JSON 数组
NEWS_RSS_FEEDS=
```

上线前建议更换一次已经在对话中出现过的 API Key。

## 4. 后端服务

推荐 systemd 单元：

```ini
[Unit]
Description=DownInfoAssistant Backend
After=network.target

[Service]
Type=simple
WorkingDirectory=/opt/downinfo/app/backend
EnvironmentFile=/opt/downinfo/app/.env
ExecStart=/opt/downinfo/venv/bin/uvicorn api.server:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=5
User=www-data
Group=www-data

[Install]
WantedBy=multi-user.target
```

## 5. 前端构建

```bash
cd /opt/downinfo/app/frontend
npm ci
npm run build
```

Nginx 指向 `frontend/dist`，并将 `/api/` 反代到后端。

```nginx
server {
    listen 80;
    server_name example.com;

    root /opt/downinfo/app/frontend/dist;
    index index.html;

    location /api/ {
        proxy_pass http://127.0.0.1:8000/api/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

## 6. 定时任务

前期建议早晚两次行情采集，信息采集改为 48 小时实时窗口流水线，至少每小时运行一次。

```cron
# 行情采集：早晚
15 8,18 * * * cd /opt/downinfo/app && /opt/downinfo/venv/bin/python backend/unified_fetcher.py fetch >> /opt/downinfo/logs/price_collect.log 2>&1

# 实时信息聚合：48 小时窗口、质量门控、微信队列、信源维护
15 * * * * cd /opt/downinfo/app && /opt/downinfo/venv/bin/python backend/realtime_pipeline.py --hours 48 >> /opt/downinfo/logs/realtime_collect.log 2>&1

# 信息聚合健康门禁：内容不足、多源不足或无公众号内容时返回非 0，便于接入告警
25 * * * * cd /opt/downinfo/app && /opt/downinfo/venv/bin/python backend/realtime_pipeline.py --hours 48 --health-check-only >> /opt/downinfo/logs/realtime_health.log 2>&1

# 每日备份
5 2 * * * /opt/downinfo/app/scripts/backup.sh >> /opt/downinfo/logs/backup.log 2>&1
```

## 7. 备份策略

- 每天备份 SQLite 数据库和 `.env`。
- 本地保留 30 天。
- 后续可同步到腾讯云 COS。

备份内容：

- `backend/data/downinfo.db`
- `.env`
- `backend/data/reports/`

恢复时先停止后端服务，替换数据库后再启动。

## 8. 健康检查

上线后重点检查：

```bash
curl http://127.0.0.1:8000/api/health
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/site-auth/login \
  -H 'Content-Type: application/json' \
  -d '{"accessKey":"替换为站点访问口令"}' | python3 -c 'import json,sys; print(json.load(sys.stdin).get("token",""))')
curl -H "X-Site-Access-Token: $TOKEN" http://127.0.0.1:8000/api/prices/latest
curl -H "X-Site-Access-Token: $TOKEN" 'http://127.0.0.1:8000/api/news?limit=5'
curl -H "X-Site-Access-Token: $TOKEN" 'http://127.0.0.1:8000/api/information/health?hours=48'
```

仓库也提供了脚本化检查：

```bash
SITE_ACCESS_KEY=替换为站点访问口令 BASE_URL=http://127.0.0.1:8000 ./scripts/healthcheck.sh
```

管理后台状态应能看到：

- 行情数据数量
- 最新行情日期
- 新闻数量
- 启用/待审核信息源数量

## 9. 上线前清单

- 更换生产 API Key。
- 设置强后台密码。
- 确认 `.env` 和数据库不再进入正式 Git 流程。
- 跑通行情采集。
- 跑通信息采集。
- 跑通前端生产构建。
- 配置 HTTPS。
- 验证手机、平板、微信内访问。

## 10. 更新发布

默认使用：

```bash
APP_DIR=/opt/downinfo/app VENV_DIR=/opt/downinfo/venv ./scripts/server_update.sh
```

该脚本会拉取代码、安装后端依赖、构建前端、初始化/迁移 SQLite 表结构，并重启后端服务。

## 11. 手动采集

```bash
APP_DIR=/opt/downinfo/app PYTHON_BIN=/opt/downinfo/venv/bin/python ./scripts/collect_all.sh
```

该脚本会依次执行行情采集和信息采集，可用于上线后人工补跑。
