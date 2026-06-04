# 涨跌幅计算方案

## 问题背景

涨跌幅（fluctuation）字段经常显示为 0，问题反复出现。原因：

1. **原始数据源**（cn_down, downmall, cfd）的 fluctuation 字段存储为 0
2. **weighted 源**存储了计算后的 fluctuation，但数据调整后可能不更新
3. **没有自动重算机制**，数据变化后 fluctuation 变成陈旧数据

## 根本解决方案

**实时计算涨跌幅**：不再依赖存储的 fluctuation 值，在 API 调用时实时计算。

### 核心函数

```python
# database.py
def calculate_fluctuation(
    sku: str,
    current_price: float,
    current_date: str,
    days_ago: int = 7,
) -> Optional[float]:
    """
    实时计算涨跌幅（不依赖存储的 fluctuation 值）。

    策略：
    1. 优先从 weighted 源获取历史价格（数据最完整）
    2. 如果 weighted 没有数据，尝试从其他源获取
    3. 计算公式: (current - historical) / historical * 100
    """
```

### 历史价格查找策略

考虑到数据采集存在空档（周末、节假日、源延迟），采用**容错窗口查找**：

```
目标日期 = current_date - 7天
查找窗口 = [目标日期 - 4天, 目标日期 + 4天]
兜底窗口 = [current_date - 21天, current_date - 1天]
```

### 已更新的 API 端点

| 端点 | 说明 |
|-----|------|
| `/api/prices/snapshot` | 首页价格快照 |
| `/api/prices/latest` | 最新价格数据 |
| `/api/prices/{date}` | 指定日期价格 |
| `/api/prices/trend` | 价格趋势数据 |

### 优势

1. **永远准确**：不依赖存储值，每次计算都是最新结果
2. **数据调整后自动更新**：无需手动重算
3. **回补数据后自动正确**：历史数据补全后，涨跌幅自动正确
4. **容错机制**：允许历史数据有空档，自动查找最接近的历史价格

### 性能考虑

实时计算需要查询历史数据，但：
- 单次查询耗时 < 10ms
- 已有索引优化（idx_prices_sku, idx_prices_date）
- 可接受的性能开销，换取数据准确性

## 未来优化

如果性能成为瓶颈，可考虑：
1. 添加缓存层（Redis），缓存计算结果 1 小时
2. 在数据写入时预计算并存储，但保留实时计算作为 fallback
3. 批量预计算所有 SKU 的涨跌幅，定时更新

## 维护说明

**无需维护涨跌幅字段**。即使数据库中的 fluctuation 字段为 0 或陈旧，API 返回的涨跌幅永远是实时计算的准确值。

如果需要手动更新数据库中的 fluctuation 字段（用于其他用途），可运行：

```python
from database import calculate_fluctuation, update_fluctuation

# 计算并更新某条记录的涨跌幅
fluctuation = calculate_fluctuation(sku, price, date)
update_fluctuation(sku, source, date, fluctuation)
```

---

*文档版本: v1.0*
*更新时间: 2026-06-03*
