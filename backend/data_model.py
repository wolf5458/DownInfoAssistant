"""
羽绒数据模型 - 统一 SKU 分类与数据规范化
Unified Data Model for Down/Feather Industry

核心原则: 数据一致性、准确性、严谨性
"""

from dataclasses import dataclass, field
from typing import Optional, Dict, List, Literal
from datetime import datetime
import json
import os

# ═══════════════════════════════════════════════════════════════
# 枚举定义
# ═══════════════════════════════════════════════════════════════

# 品类编码
FeatherType = Literal["WD", "GD", "WG", "GG"]

# 品类名称映射
FEATHER_TYPE_NAMES = {
    "WD": "白鸭绒",
    "GD": "灰鸭绒",
    "WG": "白鹅绒",
    "GG": "灰鹅绒",
}

# 品类别名映射 (原始名称 -> 统一编码)
FEATHER_TYPE_ALIASES = {
    # 白鸭绒
    "白鸭绒": "WD", "白鸭": "WD", "白鸭毛": "WD",
    # 灰鸭绒
    "灰鸭绒": "GD", "灰鸭": "GD", "灰鸭毛": "GD",
    # 白鹅绒
    "白鹅绒": "WG", "白鹅": "WG", "白鹅毛": "WG",
    # 灰鹅绒
    "灰鹅绒": "GG", "灰鹅": "GG", "灰鹅毛": "GG",
}

# 规格编码 (含绒量)
Specification = Literal[95, 90, 85, 80, 70, 60, 50]

# 标准编码
Standard = Literal["GB", "FB", "QB", "EN", "US", "JP"]

# 标准名称映射
STANDARD_NAMES = {
    "GB": "国标",
    "FB": "服装标",
    "QB": "寝具标",
    "EN": "欧标",
    "US": "美标",
    "JP": "日标",
}

# 标准别名映射
STANDARD_ALIASES = {
    "国标": "GB", "GB": "GB", "GB/T": "GB",
    "服装标": "FB", "服标": "FB", "14272": "FB",
    "寝具标": "QB", "寝标": "QB", "22855": "QB", "22853": "QB",
    "欧标": "EN", "EN": "EN",
    "美标": "US", "IDFL": "US", "RDS": "US",
    "日标": "JP", "JIS": "JP",
}

# ═══════════════════════════════════════════════════════════════
# 数据源映射
# ═══════════════════════════════════════════════════════════════

# 羽绒金网 (cn-down.com) 映射
# featherNameId: 1=白鹅绒, 2=灰鹅绒, 3=白鸭绒, 4=灰鸭绒
CN_DOWN_FEATHER_MAP = {
    1: "WG",  # 白鹅绒
    2: "GG",  # 灰鹅绒
    3: "WD",  # 白鸭绒
    4: "GD",  # 灰鸭绒
}

CN_DOWN_SPEC_MAP = {
    2: 95,  # specificationId -> 含绒量
    3: 90,
    4: 85,
    5: 80,
    6: 70,
    7: 60,
    8: 50,
}

# 中国羽绒信息网 (cfd.com.cn) 映射
CFD_STD_TYPE_MAP = {
    "1": "GB",   # 国标
    "2": "FB",   # 服装标
    "3": "QB",   # 寝具标
    "4": "EN",   # 欧标
    "5": "US",   # 美标
    "6": "JP",   # 日标
}

# 唐贸羽绒城 (downmall.com) 映射
DOWNMALL_BIRD_TYPE_MAP = {
    "1": "WG",  # 白鹅绒
    "2": "GG",  # 灰鹅绒
    "3": "GD",  # 灰鸭绒
    "4": "WD",  # 白鸭绒
}

DOWNMALL_SPEC_MAP = {
    1: 70,  # ggrpriceList1
    2: 80,  # ggrpriceList2
    3: 90,  # ggrpriceList3
}

# ═══════════════════════════════════════════════════════════════
# 数据模型
# ═══════════════════════════════════════════════════════════════

@dataclass
class SourcePrice:
    """单个数据源的价格信息"""
    unit_price: float              # 单价 (元/公斤)
    date: str = ""                 # 数据日期
    seven_day_fluctuation: float = 0.0  # 7日涨跌幅 (%)
    is_fallback: bool = False      # 是否为缺源时使用的历史回补价
    fallback_reason: str = ""      # 回补原因
    previous_unit_price: Optional[float] = None
    day_change_pct: Optional[float] = None
    is_outlier: bool = False       # 是否因日涨跌过大被排除在综合报价之外

    def to_dict(self) -> dict:
        return {
            "unitPrice": self.unit_price,
            "date": self.date,
            "sevenDayFluctuation": self.seven_day_fluctuation,
            "isFallback": self.is_fallback,
            "fallbackReason": self.fallback_reason,
            "previousUnitPrice": self.previous_unit_price,
            "dayChangePct": self.day_change_pct,
            "isOutlier": self.is_outlier,
        }


@dataclass
class UnifiedPriceEntry:
    """统一价格条目"""
    # 核心标识
    sku: str                           # 统一SKU: "FB-WD-90"
    standard: str                      # 标准: "FB"
    feather_type: str                  # 品类: "WD"
    specification: int                 # 含绒量: 90

    # 价格数据
    price: float = 0.0                 # 价格 (万元/吨)
    unit_price: float = 0.0            # 单价 (元/公斤)

    # 我们的报价（核心价值）
    our_price: float = 0.0             # 我们的报价 (元/公斤)
    algorithm: str = ""                # 算法: "three_source_avg" | "two_source_avg" | "single_source" | "no_data"
    source_count: int = 0              # 数据源数量

    # 各数据源原始价格
    source_prices: Dict[str, SourcePrice] = field(default_factory=dict)

    # 变动数据
    seven_day_fluctuation: float = 0.0 # 7日涨跌幅 (%)
    compared_last_year: float = 0.0    # 同比涨跌幅 (%)

    # 元数据
    date: str = ""                     # 发布日期
    source: str = ""                   # 主数据来源
    source_raw_id: str = ""            # 原始ID

    # 可选字段
    prev_price: Optional[float] = None
    price_change: Optional[float] = None

    def to_dict(self) -> dict:
        return {
            "sku": self.sku,
            "standard": self.standard,
            "featherType": self.feather_type,
            "specification": self.specification,
            "price": self.price,
            "unitPrice": self.unit_price,
            "ourPrice": self.our_price,
            "algorithm": self.algorithm,
            "sourceCount": self.source_count,
            "sourcePrices": {k: v.to_dict() for k, v in self.source_prices.items()},
            "sevenDayFluctuation": self.seven_day_fluctuation,
            "comparedLastYear": self.compared_last_year,
            "date": self.date,
            "source": self.source,
            "sourceRawId": self.source_raw_id,
        }


@dataclass
class ConflictRecord:
    """数据冲突记录"""
    sku: str
    values: List[Dict[str, float]]
    resolution: str = "latest"
    resolved_price: float = 0.0


@dataclass
class QualityMetrics:
    """数据质量指标"""
    completeness: float = 0.0   # 完整性
    consistency: float = 0.0    # 一致性
    timeliness: float = 0.0     # 及时性
    accuracy: float = 0.0       # 准确性
    overall_score: float = 0.0  # 综合评分


@dataclass
class DailyPriceSnapshot:
    """每日价格快照"""
    date: str
    sources: List[str] = field(default_factory=list)
    entries: Dict[str, UnifiedPriceEntry] = field(default_factory=dict)
    conflicts: List[ConflictRecord] = field(default_factory=list)
    quality: QualityMetrics = field(default_factory=QualityMetrics)

    def to_dict(self) -> dict:
        return {
            "date": self.date,
            "sources": self.sources,
            "entries": {k: v.to_dict() for k, v in self.entries.items()},
            "conflicts": [vars(c) for c in self.conflicts],
            "quality": vars(self.quality),
        }

# ═══════════════════════════════════════════════════════════════
# SKU 生成器
# ═══════════════════════════════════════════════════════════════

def generate_sku(standard: Standard, feather_type: FeatherType, spec: int) -> str:
    """生成统一 SKU"""
    return f"{standard}-{feather_type}-{spec}"


def parse_sku(sku: str) -> tuple:
    """解析 SKU"""
    parts = sku.split("-")
    if len(parts) == 3:
        return parts[0], parts[1], int(parts[2].replace("%", ""))
    return None, None, None

# ═══════════════════════════════════════════════════════════════
# 数据转换器
# ═══════════════════════════════════════════════════════════════

class CNDownConverter:
    """羽绒金网数据转换器"""

    @staticmethod
    def convert(raw: dict, standard: str = "FB", date: str = "") -> UnifiedPriceEntry:
        """将 cn_down 原始数据转换为统一格式"""
        # 品类转换
        feather_id = raw.get("featherNameId", 0)
        feather_type = CN_DOWN_FEATHER_MAP.get(feather_id, "WD")

        # 规格转换
        spec_id = raw.get("specificationId", 0)
        spec = CN_DOWN_SPEC_MAP.get(spec_id, raw.get("specification", 90))

        # 生成 SKU
        sku = generate_sku(standard, feather_type, spec)

        return UnifiedPriceEntry(
            sku=sku,
            standard=standard,
            feather_type=feather_type,
            specification=spec,
            price=raw.get("price", 0),
            unit_price=raw.get("unitPrice", 0),
            seven_day_fluctuation=raw.get("sevenDayFluctuation", 0),
            compared_last_year=raw.get("comparedLastYear", 0),
            date=date or raw.get("publishDate", ""),
            source="cn_down",
            source_raw_id=raw.get("id", ""),
        )


class CFDConverter:
    """中国羽绒信息网数据转换器"""

    @staticmethod
    def convert(raw: dict, std_type: str, date: str = "") -> UnifiedPriceEntry:
        """将 cfd 原始数据转换为统一格式"""
        # 标准转换
        standard = CFD_STD_TYPE_MAP.get(std_type, "FB")

        # 品类转换
        raw_type = raw.get("featherType", "")
        feather_type = FEATHER_TYPE_ALIASES.get(raw_type, "WD")

        # 规格
        spec = int(raw.get("specification", 90))

        # 生成 SKU
        sku = generate_sku(standard, feather_type, spec)

        return UnifiedPriceEntry(
            sku=sku,
            standard=standard,
            feather_type=feather_type,
            specification=spec,
            price=raw.get("price", 0),
            unit_price=raw.get("unitPrice", 0),
            seven_day_fluctuation=raw.get("sevenDayFluctuation", 0),
            compared_last_year=raw.get("comparedLastYear", 0),
            date=date,
            source="cfd",
            source_raw_id=raw.get("id", ""),
        )


class DownmallConverter:
    """唐贸羽绒城数据转换器"""

    @staticmethod
    def convert(bird_type: str, spec_index: int, price: float,
                date: str, spec_label: str = "") -> UnifiedPriceEntry:
        """将 downmall 原始数据转换为统一格式"""
        # 品类转换
        feather_type = DOWNMALL_BIRD_TYPE_MAP.get(bird_type, "WD")

        # 规格转换
        spec = DOWNMALL_SPEC_MAP.get(spec_index, 90)

        # 唐贸默认为服装标
        standard = "FB"

        # 生成 SKU
        sku = generate_sku(standard, feather_type, spec)

        # 计算单价 (唐贸数据通常是万元/吨)
        unit_price = price * 1000 / 10000 if price > 100 else price

        return UnifiedPriceEntry(
            sku=sku,
            standard=standard,
            feather_type=feather_type,
            specification=spec,
            price=price,
            unit_price=unit_price,
            date=date,
            source="downmall",
        )

# ═══════════════════════════════════════════════════════════════
# 报价算法
# ═══════════════════════════════════════════════════════════════

class PriceCalculator:
    """
    综合报价计算器

    算法：
    - 三源有 → 三源平均
    - 两源有 → 两源平均
    - 一源有 → 等同该源价格
    - 来源当日缺失但前一日有 → 使用前一日价格短期回补
    - 来源日涨跌超过阈值 → 作为异常值剔除，不纳入综合报价
    """

    # 数据源优先级（用于选择主数据源）
    SOURCE_PRIORITY = ["cn_down", "cfd", "downmall"]

    # 价格差异告警阈值（超过此比例则记录告警）
    PRICE_DIFF_THRESHOLD = 0.05  # 5%

    # 单日异常涨跌阈值。用户定义 10%-15% 以上基本判定异常，默认取中间偏保守值 12%。
    OUTLIER_DAY_CHANGE_THRESHOLD = float(os.getenv("PRICE_OUTLIER_DAY_CHANGE_THRESHOLD", "12"))

    ALGORITHM_VERSION = os.getenv("PRICE_ALGORITHM_VERSION", "weighted_avg_v1")

    @classmethod
    def calculate(cls, source_prices: Dict[str, SourcePrice]) -> dict:
        """
        计算我们的报价

        Args:
            source_prices: 各数据源价格 {"cn_down": SourcePrice, ...}

        Returns:
            {
                "ourPrice": float,
                "algorithm": str,
                "sourceCount": int,
                "warning": Optional[str],
            }
        """
        # 过滤有效价格。异常值保留在源价格详情中，但不参与综合报价。
        valid = {
            src: sp.unit_price
            for src, sp in source_prices.items()
            if sp.unit_price and sp.unit_price > 0 and not sp.is_outlier
        }

        if not valid:
            return {
                "ourPrice": None,
                "algorithm": "no_data",
                "sourceCount": 0,
                "warning": "无可纳入综合报价的有效价格数据",
                "algorithmVersion": cls.ALGORITHM_VERSION,
            }

        count = len(valid)
        prices = list(valid.values())
        avg_price = sum(prices) / count

        # 算法标识
        algorithm_map = {
            1: "single_source",
            2: "two_source_avg",
            3: "three_source_avg",
        }
        algorithm = algorithm_map.get(count, "multi_source_avg")
        if any(source_prices[src].is_fallback for src in valid):
            algorithm = f"{algorithm}_with_fallback"
        if any(sp.is_outlier for sp in source_prices.values()):
            algorithm = f"{algorithm}_outlier_excluded"

        # 检测价格差异告警
        warnings = []
        if count > 1:
            max_diff = max(prices) - min(prices)
            if max_diff / avg_price > cls.PRICE_DIFF_THRESHOLD:
                warnings.append(f"价格差异超过 {cls.PRICE_DIFF_THRESHOLD*100:.0f}%: {', '.join(f'{src}={p:.2f}' for src, p in valid.items())}")

        fallback_sources = [src for src, sp in source_prices.items() if sp.is_fallback]
        if fallback_sources:
            warnings.append(f"缺源回补: {', '.join(fallback_sources)}")

        outlier_sources = [
            f"{src}({sp.day_change_pct:.1f}%)"
            for src, sp in source_prices.items()
            if sp.is_outlier and sp.day_change_pct is not None
        ]
        if outlier_sources:
            warnings.append(f"异常值剔除: {', '.join(outlier_sources)}")

        return {
            "ourPrice": round(avg_price, 2),
            "algorithm": algorithm,
            "sourceCount": count,
            "warning": "；".join(warnings) if warnings else None,
            "algorithmVersion": cls.ALGORITHM_VERSION,
        }

    @classmethod
    def get_primary_source(cls, source_prices: Dict[str, SourcePrice]) -> str:
        """获取主数据源（按优先级）"""
        candidates = {
            src: sp for src, sp in source_prices.items()
            if sp.unit_price > 0 and not sp.is_outlier
        }
        for prefer_fallback in (False, True):
            for src in cls.SOURCE_PRIORITY:
                if src in candidates and candidates[src].is_fallback == prefer_fallback:
                    return src
        return list(candidates.keys())[0] if candidates else (list(source_prices.keys())[0] if source_prices else "")


# ═══════════════════════════════════════════════════════════════
# 数据校验器
# ═══════════════════════════════════════════════════════════════

class DataValidator:
    """数据校验器"""

    # 价格合理性范围 (元/kg)
    PRICE_MIN = 100
    PRICE_MAX = 2000

    # 涨跌幅限制
    FLUCTUATION_MAX = 20  # %

    @classmethod
    def validate_entry(cls, entry: UnifiedPriceEntry) -> List[str]:
        """校验单条数据，返回错误列表"""
        errors = []

        # 价格合理性
        if not cls.PRICE_MIN <= entry.unit_price <= cls.PRICE_MAX:
            errors.append(f"价格异常: {entry.unit_price} 元/kg 超出合理范围")

        # 涨跌幅限制
        if abs(entry.seven_day_fluctuation) > cls.FLUCTUATION_MAX:
            errors.append(f"涨跌幅异常: {entry.seven_day_fluctuation}% 超过 {cls.FLUCTUATION_MAX}%")

        # SKU 完整性
        if not entry.sku or not entry.standard or not entry.feather_type:
            errors.append(f"SKU 不完整: {entry.sku}")

        return errors

    @classmethod
    def validate_snapshot(cls, snapshot: DailyPriceSnapshot) -> QualityMetrics:
        """校验整日数据，计算质量指标"""
        # 主要 SKU 列表 (期望覆盖)
        expected_skus = [
            "FB-WG-95", "FB-WG-90", "FB-WG-80",
            "FB-WD-95", "FB-WD-90", "FB-WD-80", "FB-WD-70",
            "FB-GD-90", "FB-GD-80",
        ]

        # 完整性
        found = sum(1 for sku in expected_skus if sku in snapshot.entries)
        completeness = found / len(expected_skus)

        # 一致性
        consistency = 1 - (len(snapshot.conflicts) / max(len(snapshot.entries), 1))

        # 准确性
        error_count = 0
        for entry in snapshot.entries.values():
            errors = cls.validate_entry(entry)
            error_count += len(errors)
        accuracy = 1 - (error_count / max(len(snapshot.entries) * 3, 1))

        # 及时性 (假设数据是当日的)
        today = datetime.now().strftime("%Y-%m-%d")
        timeliness = 1.0 if snapshot.date == today else 0.8

        # 综合评分
        overall = (completeness * 0.4 + consistency * 0.3 + accuracy * 0.2 + timeliness * 0.1)

        return QualityMetrics(
            completeness=round(completeness, 2),
            consistency=round(consistency, 2),
            timeliness=round(timeliness, 2),
            accuracy=round(accuracy, 2),
            overall_score=round(overall * 100, 1),
        )

# ═══════════════════════════════════════════════════════════════
# 数据合并器
# ═══════════════════════════════════════════════════════════════

class DataMerger:
    """多源数据合并器"""

    MISSING_SOURCE_FALLBACK_DAYS = int(os.getenv("PRICE_MISSING_SOURCE_FALLBACK_DAYS", "14"))
    EXPECTED_SOURCE_LOOKBACK_DAYS = int(os.getenv("PRICE_EXPECTED_SOURCE_LOOKBACK_DAYS", "14"))

    @staticmethod
    def merge(snapshots: List[DailyPriceSnapshot]) -> DailyPriceSnapshot:
        """
        合并多个来源的数据快照

        核心逻辑：
        1. 收集每个 SKU 的所有数据源价格
        2. 使用 PriceCalculator 计算我们的报价
        3. 保留各数据源原始价格供对比
        """
        if not snapshots:
            return DailyPriceSnapshot(date="")

        # 使用最新日期
        merged = DailyPriceSnapshot(
            date=max(s.date for s in snapshots),
            sources=[src for s in snapshots for src in s.sources],
        )

        # 合并所有条目，按 SKU 分组
        all_entries: Dict[str, List[UnifiedPriceEntry]] = {}
        for snapshot in snapshots:
            for sku, entry in snapshot.entries.items():
                if sku not in all_entries:
                    all_entries[sku] = []
                all_entries[sku].append(entry)

        # 如果某个 SKU 今天整日没有出现，但近期一直有，允许使用短期历史价回补，避免首页关键 SKU 突然消失。
        try:
            from database import get_recent_skus_before

            for sku in get_recent_skus_before(merged.date, DataMerger.EXPECTED_SOURCE_LOOKBACK_DAYS):
                all_entries.setdefault(sku, [])
        except Exception as e:
            print(f"  [merge] 读取近期 SKU 失败: {e}")

        # 合并每个 SKU
        for sku, entries in all_entries.items():
            # 构建各数据源价格信息
            source_prices: Dict[str, SourcePrice] = {}
            for e in entries:
                source_price = SourcePrice(
                    unit_price=e.unit_price,
                    date=e.date,
                    seven_day_fluctuation=e.seven_day_fluctuation,
                )
                DataMerger._mark_outlier_if_needed(sku, e.source, source_price, merged.date)
                source_prices[e.source] = source_price

            DataMerger._fill_missing_sources_from_history(sku, source_prices, merged.date)

            # 计算我们的报价
            calc_result = PriceCalculator.calculate(source_prices)

            if not source_prices:
                continue

            # 选择主数据源（用于继承其他属性）
            primary_source = PriceCalculator.get_primary_source(source_prices)
            primary_entry = next((e for e in entries if e.source == primary_source), None)
            primary_price = source_prices.get(primary_source)
            if primary_entry is None:
                standard, feather_type, spec = parse_sku(sku)
                primary_entry = UnifiedPriceEntry(
                    sku=sku,
                    standard=standard or "",
                    feather_type=feather_type or "",
                    specification=spec or 0,
                    unit_price=primary_price.unit_price if primary_price else 0,
                    date=merged.date,
                    source=primary_source,
                )

            # 创建合并后的条目
            merged_entry = UnifiedPriceEntry(
                sku=sku,
                standard=primary_entry.standard,
                feather_type=primary_entry.feather_type,
                specification=primary_entry.specification,
                price=(calc_result["ourPrice"] or primary_entry.unit_price) * 10,
                unit_price=calc_result["ourPrice"] or primary_entry.unit_price,
                # 我们的报价字段
                our_price=calc_result["ourPrice"] or 0.0,
                algorithm=calc_result["algorithm"],
                source_count=calc_result["sourceCount"],
                source_prices=source_prices,
                # 继承涨跌幅（使用主数据源的）
                seven_day_fluctuation=primary_price.seven_day_fluctuation if primary_price else primary_entry.seven_day_fluctuation,
                compared_last_year=primary_entry.compared_last_year,
                # 元数据
                date=merged.date,
                source=primary_source,
                source_raw_id=primary_entry.source_raw_id,
            )

            merged.entries[sku] = merged_entry

            # 记录价格差异告警
            if calc_result.get("warning"):
                prices = [e.unit_price for e in entries]
                if len(source_prices) > 1:
                    merged.conflicts.append(ConflictRecord(
                        sku=sku,
                        values=[
                            {
                                "source": src,
                                "unitPrice": sp.unit_price,
                                "date": sp.date,
                                "isFallback": sp.is_fallback,
                                "isOutlier": sp.is_outlier,
                                "dayChangePct": sp.day_change_pct,
                            }
                            for src, sp in source_prices.items()
                        ],
                        resolution="avg",
                        resolved_price=merged_entry.our_price,
                    ))

        # 计算质量指标
        merged.quality = DataValidator.validate_snapshot(merged)

        return merged

    @staticmethod
    def _mark_outlier_if_needed(sku: str, source: str, source_price: SourcePrice, date: str) -> None:
        """按单日涨跌阈值标记异常源价格。"""
        try:
            from database import get_latest_source_price_before

            previous = get_latest_source_price_before(sku, source, date, max_age_days=1)
        except Exception as e:
            print(f"  [merge] 读取昨日价格失败: {sku}/{source}: {e}")
            return

        if not previous:
            return

        previous_price = previous.get("unit_price")
        if not previous_price or previous_price <= 0:
            return

        day_change_pct = round(((source_price.unit_price - previous_price) / previous_price) * 100, 2)
        source_price.previous_unit_price = previous_price
        source_price.day_change_pct = day_change_pct
        source_price.is_outlier = abs(day_change_pct) >= PriceCalculator.OUTLIER_DAY_CHANGE_THRESHOLD

    @staticmethod
    def _fill_missing_sources_from_history(
        sku: str,
        source_prices: Dict[str, SourcePrice],
        date: str,
    ) -> None:
        """对近期应存在但当日缺失的来源，使用前一日价格参与综合报价。"""
        try:
            from database import get_recent_sources_for_sku, get_latest_source_price_before

            expected_sources = get_recent_sources_for_sku(
                sku,
                date,
                DataMerger.EXPECTED_SOURCE_LOOKBACK_DAYS,
            )
            for source in expected_sources:
                if source in source_prices:
                    continue
                fallback = get_latest_source_price_before(
                    sku,
                    source,
                    date,
                    DataMerger.MISSING_SOURCE_FALLBACK_DAYS,
                )
                if not fallback:
                    continue
                source_prices[source] = SourcePrice(
                    unit_price=fallback["unit_price"],
                    date=fallback["date"],
                    is_fallback=True,
                    fallback_reason=f"{source} 当日缺失，使用 {fallback['date']} 价格回补",
                )
        except Exception as e:
            print(f"  [merge] 缺源回补失败: {sku}: {e}")


# ═══════════════════════════════════════════════════════════════
# 导出
# ═══════════════════════════════════════════════════════════════

__all__ = [
    "SourcePrice",
    "UnifiedPriceEntry",
    "DailyPriceSnapshot",
    "ConflictRecord",
    "QualityMetrics",
    "CNDownConverter",
    "CFDConverter",
    "DownmallConverter",
    "DataValidator",
    "DataMerger",
    "PriceCalculator",
    "generate_sku",
    "parse_sku",
    "FEATHER_TYPE_NAMES",
    "STANDARD_NAMES",
    "FEATHER_TYPE_ALIASES",
    "STANDARD_ALIASES",
]
