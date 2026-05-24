# DownInfoAssistant

羽绒行业全能信息助手 — 行情价格、采购建议、行业新闻、专业知识

## 项目概述

**愿景**: 为羽绒行业提供一站式信息服务平台，整合多源数据，提供智能分析和采购建议。

**核心功能**:
- 多源数据整合（羽绒金网、中国羽绒信息网、唐贸羽绒城）
- 统一数据模型（SKU 标准化）
- 价格趋势分析
- 采购建议
- 行业新闻聚合
- 专业知识库

## 技术栈

**后端**: Python 3.9+
- 数据采集器: `cn_down_fetcher.py`, `cfd_fetcher.py`, `downmall_fetcher.py`
- 统一采集: `backend/unified_fetcher.py`
- API: FastAPI (`backend/api/server.py`)
- 数据存储: JSON 文件

**前端**: React 18 + TypeScript + Vite
- UI: Tailwind CSS
- 图表: ECharts
- 状态管理: Zustand

## 数据模型

详见 [DATA_MODEL.md](DATA_MODEL.md)

**SKU 格式**: `{标准}-{品类}-{规格}`
- 标准: FB(服装标), GB(国标), EN(欧标), US(美标), JP(日标)
- 品类: WD(白鸭绒), GD(灰鸭绒), WG(白鹅绒), GG(灰鹅绒)
- 规格: 50~100%

示例: `FB-WD-90` = 服装标-白鸭绒-90%

## 设计规范

详见 [DESIGN.md](DESIGN.md)

**配色**:
- Primary: `#1B4D3E`
- Surface: `#FAFAF8`
- Up: `#2D6A4F`
- Down: `#B5383B`

## 开发工作流

### 数据采集

```bash
# 采集当日数据
python3 backend/unified_fetcher.py fetch --date 2026-05-23

# 初始化历史数据
python3 backend/unified_fetcher.py init
```

### 前端开发

```bash
cd frontend
npm run dev     # 开发服务器
npm run build   # 构建
```

## 文件结构

```
DownInfoAssistant/
├── backend/              # 后端代码
│   ├── api/              # API 服务
│   ├── data/             # 数据文件
│   ├── data_model.py     # 数据模型
│   └── unified_fetcher.py # 统一采集器
├── frontend/             # 前端代码
│   ├── src/
│   │   ├── components/   # 组件
│   │   ├── pages/        # 页面
│   │   └── services/     # API
│   └── public/data/      # 静态数据
├── *_fetcher.py          # 各数据源采集器
├── DESIGN.md             # 设计文档
├── DATA_MODEL.md         # 数据模型文档
└── README.md             # 项目说明
```

## 贡献指南

详见 [CONTRIBUTING.md](CONTRIBUTING.md)

## 许可证

MIT License
