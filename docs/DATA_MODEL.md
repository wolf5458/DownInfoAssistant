# 羽绒数据模型规范 (Data Model Specification)

> **核心原则**: 数据一致性、准确性、严谨性是产品价值的基础
> **更新时间**: 2026-05-24

---

## 一、数据来源

| 来源 | 网址 | 数据类型 | 更新频率 |
|------|------|----------|----------|
| 羽绒金网 | cn-down.com | 成品绒（多标准） | 每日 |
| 中国羽绒信息网 | cfd.com.cn | 成品绒（多标准） | 每周 |
| 唐贸羽绒城 | downmall.com | 成品绒 + 原料绒 + 原料毛 | 每日 |

---

## 二、统一 SKU 分类体系

### 2.1 成品绒 (Finished Down)

**定义**: 经过加工处理、符合标准的羽绒产品

#### 品类 (Feather Type)

| 统一编码 | 统一名称 | 别名映射 |
|----------|----------|----------|
| `WD` | 白鸭绒 | 白鸭、白鸭绒 |
| `GD` | 灰鸭绒 | 灰鸭、灰鸭绒 |
| `WG` | 白鹅绒 | 白鹅、白鹅绒 |
| `GG` | 灰鹅绒 | 灰鹅、灰鹅绒 |

#### 规格 (Specification / 含绒量)

| 统一编码 | 含绒量 | 说明 |
|----------|--------|------|
| `100` | 100% | 欧标清水绒 |
| `95` | 95% | 顶级品质 |
| `90` | 90% | 优质品质 |
| `85` | 85% | 良好品质 |
| `80` | 80% | 标准品质 |
| `70` | 70% | 基础品质 |
| `60` | 60% | 经济品质 |
| `50` | 50% | 入门品质 |

#### 标准 (Standard)

| 统一编码 | 标准名称 | 标准号 | 说明 |
|----------|----------|--------|------|
| `FB` | 服装标 | GB/T 14272-2021 | 羽绒服装标准 |
| `GB` | 国标 | GB/T 17685 | 羽绒羽毛标准 |
| `QB` | 寝具标 | QB/T 1193 | 羽绒被标准 |
| `EN` | 欧标 | EN 12934 | 欧洲标准 |
| `US` | 美标 | IDFL/RDS | 美国标准 |
| `JP` | 日标 | JIS L1903 | 日本标准 |
| `RD` | 原料绒 | - | 未加工羽绒原料 |
| `RF` | 原料毛 | - | 未加工羽毛原料 |

#### 成品绒 SKU 编码规则

```
SKU = {标准}-{品类}-{规格}
示例: FB-WD-90 = 服装标-白鸭绒-90%
```

**常用 SKU 列表** (以服装标为例):

| SKU | 名称 | 数据源覆盖 |
|-----|------|-----------|
| FB-WD-90 | 服装标-白鸭绒-90% | 三源数据 |
| FB-WD-80 | 服装标-白鸭绒-80% | 三源数据 |
| FB-WD-70 | 服装标-白鸭绒-70% | 三源数据 |
| FB-GD-90 | 服装标-灰鸭绒-90% | 三源数据 |
| FB-WG-90 | 服装标-白鹅绒-90% | 三源数据 |
| FB-GG-90 | 服装标-灰鹅绒-90% | 三源数据 |

---

### 2.2 原料绒 (Raw Down)

**定义**: 未经深加工的羽绒原料，按产区区分

**SKU 编码规则**:
```
SKU = RD-{产区}-0
示例: RD-台前-0 = 原料绒-台前产区
```

**主要产区**: 台前、贵港、湖南、四川、广东、江苏、广西

---

### 2.3 原料毛 (Raw Feather)

**定义**: 未经水洗加工的羽毛原料

**SKU 编码规则**:
```
SKU = RF-{产区}-0
示例: RF-广州-0 = 原料毛-广州产区
```

---

## 三、统一数据格式

### 3.1 价格条目 (UnifiedPriceEntry)

```typescript
interface UnifiedPriceEntry {
  // 核心标识
  sku: string;              // 统一SKU: "FB-WD-90"
  standard: string;         // 标准: "FB"
  featherType: string;      // 品类: "WD"
  specification: number;    // 含绒量: 90

  // 价格数据
  price: number;            // 价格 (万元/吨)
  unitPrice: number;        // 单价 (元/公斤)
  ourPrice: number;         // 我们的报价 (多源平均)
  
  // 数据源信息
  algorithm: string;        // 算法: "three_source_avg" | "two_source_avg" | "single_source"
  sourceCount: number;      // 数据源数量
  sourcePrices: Record<string, SourcePrice>;  // 各数据源价格

  // 变动数据
  sevenDayFluctuation: number;  // 7日涨跌幅 (%)
  comparedLastYear: number;     // 同比涨跌幅 (%)

  // 元数据
  date: string;             // 发布日期: "2026-05-24"
  source: string;           // 主数据来源
}

interface SourcePrice {
  unitPrice: number;
  date: string;
  sevenDayFluctuation: number;
}
```

### 3.2 每日价格快照 (DailyPriceSnapshot)

```typescript
interface DailyPriceSnapshot {
  date: string;                           // 日期
  sources: string[];                      // 数据来源列表
  entries: Record<string, UnifiedPriceEntry>;  // SKU -> Entry
  quality: QualityMetrics;                // 数据质量指标
}
```

### 3.3 数据质量指标

```typescript
interface QualityMetrics {
  completeness: number;     // 完整性: 有效SKU数 / 应有SKU数
  consistency: number;      // 一致性: 1 - 冲突数 / 总数
  timeliness: number;       // 及时性: 数据新鲜度
  accuracy: number;         // 准确性: 通过校验的比例
  overall_score: number;    // 综合评分 (0-100)
}
```

---

## 四、数据文件结构

### 4.1 存储位置

```
backend/data/
├── 2026-05-23.json        # 完整数据
├── 2026-05-23_simple.json # 简化数据（前端用）
└── ...

frontend/public/data/
├── 2026-05-23.json
├── 2026-05-23_simple.json
└── ...
```

### 4.2 简化数据格式

```json
{
  "date": "2026-05-23",
  "sources": ["cn_down", "cfd", "downmall"],
  "quality": {
    "completeness": 1.0,
    "consistency": 0.99,
    "overall_score": 97.6
  },
  "entries": {
    "FB-WD-90": {
      "standard": "FB",
      "featherType": "WD",
      "specification": 90,
      "unitPrice": 566.32,
      "ourPrice": 566.32,
      "algorithm": "three_source_avg",
      "sourceCount": 3,
      "sourcePrices": {
        "cn_down": {"unitPrice": 565, "date": "2026-05-23"},
        "cfd": {"unitPrice": 568, "date": "2026-05-23"},
        "downmall": {"unitPrice": 566, "date": "2026-05-22"}
      },
      "sevenDayFluctuation": 3.7
    }
  }
}
```

---

## 五、数据校验规则

| 规则 | 描述 | 处理方式 |
|------|------|----------|
| 价格合理性 | 成品绒: 200-1500 元/kg<br>原料绒: 200-600 元/kg<br>原料毛: 20-100 元/kg | 超出范围则标记异常 |
| 涨跌幅限制 | 单日涨跌幅不超过 20% | 超出则标记异常 |
| SKU 完整性 | 每日应有主要 SKU 数据 | 缺失则补充历史值 |
| 来源一致性 | 同一 SKU 多源差异 < 5% | 差异过大记录冲突 |

---

## 六、数据采集与更新

### 6.1 采集命令

```bash
# 采集当日数据
python3 backend/unified_fetcher.py fetch --date 2026-05-23

# 采集指定数据源
python3 backend/unified_fetcher.py fetch --date 2026-05-23 --sources cn_down,downmall

# 初始化历史数据（最近30天）
python3 backend/unified_fetcher.py init
```

### 6.2 数据更新流程

1. 各采集器获取原始数据
2. 转换为统一格式 (UnifiedPriceEntry)
3. 合并多源数据，计算"我们的报价"
4. 校验数据质量
5. 保存 JSON 文件

---

*本文档是数据层设计的核心规范，所有数据处理代码必须遵循此规范*
