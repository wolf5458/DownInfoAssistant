# DownInfoAssistant 🔍

**羽绒行业全能信息助手** — 行情价格、采购建议、行业新闻、专业知识

[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.9+-green.svg)](https://www.python.org/)
[![React](https://img.shields.io/badge/React-18-blue.svg)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5-blue.svg)](https://www.typescriptlang.org/)

---

## 📖 项目简介

DownInfoAssistant 是一个专注于羽绒行业的数据平台，整合多个权威数据源，提供：

- **📊 多源数据整合**: 聚合羽绒金网、中国羽绒信息网、唐贸羽绒城三大数据源
- **💰 统一价格体系**: 标准化 SKU 分类，支持服装标、国标、欧标等多种标准
- **📈 价格趋势分析**: 30日/90日/180天价格走势追踪
- **🛒 采购建议**: 基于 AI 的智能采购建议
- **📰 行业新闻**: 羽绒行业资讯聚合
- **📚 专业知识**: 行业标准、检测方法、加工工艺知识库

---

## 🚀 快速开始

### 环境要求

- **Python**: 3.9+
- **Node.js**: 18+
- **npm/pnpm**: 最新版

### 安装步骤（小团队快速启动）

```bash
# 1. 克隆项目
git clone https://github.com/wolf5458/DownInfoAssistant.git
cd DownInfoAssistant

# 2. 安装后端依赖。推荐使用虚拟环境，避免污染系统 Python
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt

# 3. 安装前端依赖
cd frontend
npm install
cd ..

# 4. 可选：配置环境变量。不开 AI 也可以先跑起来
cp .env.example .env

# 5. 启动后端 API，默认使用仓库内置 SQLite 快照 backend/data/downinfo.db
.venv/bin/python -m uvicorn backend.api.server:app --host 127.0.0.1 --port 8000

# 6. 另开一个终端启动前端
cd frontend
npm run dev -- --host 127.0.0.1 --port 5176
```

访问 http://127.0.0.1:5176 查看效果。

当前仓库已经提交了可直接使用的 SQLite 数据快照，包含价格、行业新闻、专业知识、信息源、微信文章入库结果。换电脑同步后，只要依赖安装完成，启动后端和前端即可看到内容。

常用维护命令：

```bash
# 一键采集价格 + 48 小时实时信息
./scripts/collect_all.sh

# 健康检查：价格、市场概览、48 小时信息聚合门禁
./scripts/healthcheck.sh

# 前端生产构建验证
cd frontend && npm run build
```

说明：
- `.env` 不提交到 Git；小团队部署时从 `.env.example` 复制，并填入真实 `AI_API_KEY`、`ADMIN_PASSWORD` 等。
- 后端默认端口是 `8000`，前端开发端口建议固定 `5176`。
- `backend/data/downinfo.db` 是当前可运行数据库快照；采集任务会持续更新它。

---

## 📁 项目结构

```
DownInfoAssistant/
├── backend/                    # 后端代码
│   ├── api/                    # API 服务
│   │   └── server.py           # FastAPI 服务
│   ├── data/                   # SQLite 数据库与少量历史数据
│   ├── data_model.py           # 数据模型定义
│   ├── unified_fetcher.py      # 统一数据采集器
│   ├── news_fetcher.py         # 新闻采集器
│   ├── knowledge_fetcher.py    # 知识库采集器
│   └── requirements.txt        # Python 依赖
│
├── frontend/                   # 前端代码
│   ├── src/
│   │   ├── components/         # 组件
│   │   │   ├── charts/         # 图表组件
│   │   │   ├── layout/         # 布局组件
│   │   │   ├── news/           # 新闻组件
│   │   │   └── price/          # 价格相关组件
│   │   ├── pages/              # 页面
│   │   │   ├── DashboardPage.tsx   # 首页
│   │   │   ├── TrendPage.tsx       # 价格走势
│   │   │   ├── ComparePage.tsx     # 品类对比
│   │   │   ├── AdvicePage.tsx      # 采购建议
│   │   │   ├── NewsPage.tsx        # 新闻
│   │   │   └── KnowledgePage.tsx   # 知识库
│   │   ├── services/           # API 服务
│   │   ├── stores/             # 状态管理 (Zustand)
│   │   ├── types/              # 类型定义
│   │   └── utils/              # 工具函数
│   ├── public/data/            # 前端静态资源
│   ├── package.json
│   └── vite.config.ts
│
├── cfd_fetcher.py              # 中国羽绒信息网采集器
├── cn_down_fetcher.py          # 羽绒金网采集器
├── downmall_fetcher.py         # 唐贸羽绒城采集器
│
├── docs/DESIGN.md              # 设计文档
├── docs/DATA_MODEL.md          # 数据模型文档
├── CLAUDE.md                   # 项目说明 (Claude AI)
└── README.md                   # 本文件
```

---

## 🔧 数据源说明

| 数据源 | 网址 | 数据类型 | 更新频率 |
|--------|------|----------|----------|
| 羽绒金网 | cn-down.com | 成品绒（多标准） | 每日 |
| 中国羽绒信息网 | cfd.com.cn | 成品绒（多标准） | 每周 |
| 唐贸羽绒城 | downmall.com | 成品绒 + 原料绒 + 原料毛 | 每日 |

### SKU 编码规则

```
SKU = {标准}-{品类}-{规格}

示例:
FB-WD-90 = 服装标-白鸭绒-90%
EN-WD-100 = 欧标-白鸭绒-100% (清水绒)
RD-台前-0 = 原料绒-台前产区
RF-广州-0 = 原料毛-广州产区
```

**品类代码**:
- `WD` = 白鸭绒
- `GD` = 灰鸭绒
- `WG` = 白鹅绒
- `GG` = 灰鹅绒

**标准代码**:
- `FB` = 服装标 (GB/T 14272-2021)
- `GB` = 国标
- `EN` = 欧标
- `US` = 美标
- `JP` = 日标

---

## 🎨 技术栈

### 前端
- **React 18** - UI 框架
- **TypeScript** - 类型安全
- **Vite** - 构建工具
- **Tailwind CSS** - 样式
- **ECharts** - 图表
- **Zustand** - 状态管理
- **React Router v6** - 路由

### 后端
- **Python 3.9+** - 运行时
- **FastAPI** - API 框架
- **SQLite** - 价格、新闻、知识库、信息源与采集队列持久化

---

## 📊 功能模块

### 1. 首页 (Dashboard)
- 价格快照卡片 (鸭绒/鹅绒切换)
- 价格趋势图 (30日/90日)
- 采购建议 (基于选中卡片)
- 筛选器 + 价格明细表

### 2. 价格走势 (Trend)
- 标准选择器 (服装标/国标/欧标等)
- 品类选择器 (白鸭绒/灰鸭绒/白鹅绒/灰鹅绒)
- 规格选择器 (50%~100%)
- 周期选择器 (7天/30天/90天/180天)

### 3. 品类对比 (Compare)
- 最多 4 个品种同时对比
- 支持不同标准、品类、规格

### 4. 采购建议 (Advice)
- AI 采购建议卡片
- 按品类筛选

### 5. 新闻 (News) & 知识库 (Knowledge)
- 分类筛选
- 卡片展示

---

## 🛠️ 开发命令

```bash
# 前端开发
cd frontend
npm run dev          # 启动开发服务器
npm run build        # 构建生产版本
npm run preview      # 预览生产版本

# 后端开发
.venv/bin/python -m uvicorn backend.api.server:app --host 127.0.0.1 --port 8000
.venv/bin/python backend/unified_fetcher.py fetch
.venv/bin/python backend/realtime_pipeline.py --hours 48
./scripts/healthcheck.sh
```

---

## 🤝 贡献指南

我们欢迎所有形式的贡献！

### 如何贡献

1. Fork 本仓库
2. 创建功能分支 (`git checkout -b feature/amazing-feature`)
3. 提交更改 (`git commit -m 'Add some amazing feature'`)
4. 推送到分支 (`git push origin feature/amazing-feature`)
5. 创建 Pull Request

### 代码规范

- **Python**: 遵循 PEP 8
- **TypeScript/React**: 使用 ESLint + Prettier
- **提交信息**: 使用约定式提交 (Conventional Commits)

### 开发流程

1. 先阅读 [DESIGN.md](DESIGN.md) 和 [DATA_MODEL.md](DATA_MODEL.md)
2. 在 Issue 中讨论你要做的改动
3. 创建分支并开发
4. 确保测试通过
5. 提交 PR

---

## 📝 待办事项

- [ ] 添加用户认证系统
- [ ] 支持数据导出 (Excel/CSV)
- [ ] 添加价格预警功能
- [ ] 移动端适配优化
- [ ] 添加更多数据源
- [ ] 支持多语言

---

## 📄 许可证

本项目采用 MIT 许可证 - 详见 [LICENSE](LICENSE) 文件

---

## 🙏 致谢

- 数据来源：羽绒金网、中国羽绒信息网、唐贸羽绒城
- 图标：Lucide React
- 字体：Instrument Serif, Plus Jakarta Sans, DM Sans

---

## 📮 联系方式

如有问题或建议，请创建 [Issue](https://github.com/your-username/DownInfoAssistant/issues) 或发送邮件至 your-email@example.com
