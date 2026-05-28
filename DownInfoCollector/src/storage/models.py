"""
数据模型定义

统一的数据结构，用于所有平台采集的数据。
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator
from enum import Enum
import hashlib
import json


class Platform(str, Enum):
    """支持的平台枚举"""
    WEIBO = "weibo"
    WECHAT = "wechat"
    TOUTIAO = "toutiao"
    XIAOHONGSHU = "xiaohongshu"
    BILIBILI = "bilibili"
    ZHIHU = "zhihu"
    DOUYIN = "douyin"
    KUAISHOU = "kuaishou"
    INDUSTRY_SITE = "industry_site"
    RSS = "rss"
    HOTLIST = "hotlist"


class ContentType(str, Enum):
    """内容类型枚举"""
    ARTICLE = "article"       # 文章
    POST = "post"             # 帖子/微博
    VIDEO = "video"           # 视频
    COMMENT = "comment"       # 评论


class Article(BaseModel):
    """
    统一文章/帖子模型

    所有平台采集的数据都转换为这个统一格式。
    """
    # 身份标识
    id: str = Field(description="全局唯一ID，格式: platform:source_id")
    platform: Platform = Field(description="来源平台")
    source_id: str = Field(description="平台原始ID")
    source_url: str = Field(description="原始链接")

    # 内容
    title: Optional[str] = Field(default=None, description="标题")
    content: str = Field(description="正文内容")
    content_type: ContentType = Field(default=ContentType.ARTICLE, description="内容类型")
    summary: Optional[str] = Field(default=None, description="摘要（AI生成）")

    # 媒体
    images: List[str] = Field(default_factory=list, description="图片URL列表")
    videos: List[str] = Field(default_factory=list, description="视频URL列表")

    # 作者
    author_id: Optional[str] = Field(default=None, description="作者ID")
    author_name: Optional[str] = Field(default=None, description="作者名称")
    author_avatar: Optional[str] = Field(default=None, description="作者头像")

    # 互动数据
    view_count: Optional[int] = Field(default=None, description="阅读数")
    like_count: Optional[int] = Field(default=None, description="点赞数")
    comment_count: Optional[int] = Field(default=None, description="评论数")
    share_count: Optional[int] = Field(default=None, description="分享数")

    # 时间
    published_at: datetime = Field(description="发布时间")
    crawled_at: datetime = Field(default_factory=datetime.now, description="采集时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")

    # 分类与相关性
    relevance_score: float = Field(default=0.0, ge=0, le=1, description="行业相关性分数 (0-1)")
    categories: List[str] = Field(default_factory=list, description="分类标签")
    keywords: List[str] = Field(default_factory=list, description="命中的关键词")

    # 去重
    content_hash: str = Field(description="内容哈希，用于去重")

    # 原始数据（可选，用于调试）
    raw_data: Optional[Dict[str, Any]] = Field(default=None, description="原始响应数据")

    @field_validator('id')
    @classmethod
    def validate_id(cls, v: str, info) -> str:
        """确保ID格式正确"""
        if ':' not in v:
            # 如果没有提供完整ID，自动生成
            platform = info.data.get('platform', 'unknown')
            source_id = info.data.get('source_id', 'unknown')
            return f"{platform}:{source_id}"
        return v

    @field_validator('content_hash')
    @classmethod
    def validate_content_hash(cls, v: str, info) -> str:
        """如果没有提供hash，自动计算"""
        if not v:
            content = info.data.get('content', '')
            title = info.data.get('title', '') or ''
            return cls.compute_hash(title + content)
        return v

    @staticmethod
    def compute_hash(text: str) -> str:
        """计算文本的SHA256哈希"""
        return hashlib.sha256(text.encode('utf-8')).hexdigest()[:32]

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典（用于存储）"""
        return self.model_dump(mode='json')

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Article':
        """从字典创建（用于读取）"""
        return cls.model_validate(data)


class CrawlingTask(BaseModel):
    """
    爬取任务模型

    定义一个爬取任务的配置。
    """
    id: str = Field(description="任务ID")
    platform: Platform = Field(description="目标平台")
    task_type: str = Field(description="任务类型: keyword_search, account_posts, hot_list, url_extract")
    params: Dict[str, Any] = Field(default_factory=dict, description="任务参数")
    schedule: str = Field(default="0 * * * *", description="Cron表达式")
    last_run: Optional[datetime] = Field(default=None, description="上次运行时间")
    next_run: Optional[datetime] = Field(default=None, description="下次运行时间")
    status: str = Field(default="active", description="状态: active, paused, disabled")
    priority: int = Field(default=5, ge=1, le=10, description="优先级 1-10，1最高")

    # 统计
    total_runs: int = Field(default=0, description="总运行次数")
    success_runs: int = Field(default=0, description="成功次数")
    failed_runs: int = Field(default=0, description="失败次数")
    last_items_count: int = Field(default=0, description="上次采集数量")


class CrawlingLog(BaseModel):
    """
    爬取日志模型

    记录每次爬取任务的执行情况。
    """
    id: str = Field(description="日志ID")
    task_id: str = Field(description="关联的任务ID")
    started_at: datetime = Field(description="开始时间")
    finished_at: Optional[datetime] = Field(default=None, description="结束时间")
    status: str = Field(description="状态: running, success, failed, partial")

    # 结果统计
    items_found: int = Field(default=0, description="发现条数")
    items_saved: int = Field(default=0, description="保存条数")
    items_duplicated: int = Field(default=0, description="重复条数")
    items_filtered: int = Field(default=0, description="过滤条数")

    # 错误信息
    error_message: Optional[str] = Field(default=None, description="错误信息")
    error_stack: Optional[str] = Field(default=None, description="错误堆栈")

    # 性能
    duration_seconds: Optional[float] = Field(default=None, description="耗时（秒）")

    def finish(
        self,
        status: str,
        items_found: int = 0,
        items_saved: int = 0,
        items_duplicated: int = 0,
        items_filtered: int = 0,
        error_message: Optional[str] = None
    ) -> 'CrawlingLog':
        """完成任务并计算耗时"""
        self.finished_at = datetime.now()
        self.status = status
        self.items_found = items_found
        self.items_saved = items_saved
        self.items_duplicated = items_duplicated
        self.items_filtered = items_filtered
        self.error_message = error_message
        self.duration_seconds = (self.finished_at - self.started_at).total_seconds()
        return self


class SourceConfig(BaseModel):
    """
    数据源配置

    定义一个数据源的配置信息。
    """
    id: str = Field(description="数据源ID")
    platform: Platform = Field(description="平台")
    name: str = Field(description="显示名称")
    enabled: bool = Field(default=True, description="是否启用")

    # 平台特定配置
    config: Dict[str, Any] = Field(default_factory=dict, description="平台特定配置")

    # 监控配置
    keywords: List[str] = Field(default_factory=list, description="监控关键词")
    accounts: List[str] = Field(default_factory=list, description="监控账号")
    urls: List[str] = Field(default_factory=list, description="监控URL")


# 行业关键词库（扩展版）
INDUSTRY_KEYWORDS = {
    "primary": [
        # 核心产品词
        "羽绒", "鹅绒", "鸭绒", "down", "feather",
        "羽绒服", "羽绒被", "down jacket", "duvet", "羽绒枕",
        "羽毛", "水禽", "家禽", "绒子", "蓬松度",
        # 核心品类
        "白鹅绒", "白鸭绒", "灰鹅绒", "灰鸭绒",
        # 核心指标
        "含绒量", "绒子含量", "充绒量", "清洁度", "耗氧量",
        # 标准
        "RDS", "GB/T 14272", "FZ/T", "IDFB",
    ],
    "secondary": [
        # 相关产品
        "保暖", "轻量化", "防寒", "御寒", "冬装",
        "夹克", "外套", "大衣", "棉服", "冲锋衣",
        # 相关行业
        "纺织", "服装", "家纺", "填充", "面料",
        "织造", "印染", "缝纫", "成衣",
        # 材料
        "聚酯纤维", "锦纶", "尼龙", "涤纶", "棉",
        # 工艺
        "绗缝", "防钻绒", "防水", "透气",
    ],
    "market": [
        # 市场相关
        "价格", "行情", "走势", "采购", "供应链",
        "出口", "进口", "产量", "销量", "库存",
        "成本", "利润", "订单", "批发", "零售",
        # 区域
        "萧山", "吴川", "六安", "台前",  # 羽绒产业集群地
    ],
    "brands": [
        # 国内品牌
        "波司登", "鸭鸭", "雪中飞", "千仞岗", "艾莱依",
        "坦博尔", "杰奥", "雁皇", "高梵", "罗莱",
        # 供应链企业
        "柳桥", "华英", "古麒", "三星羽绒", "光隆",
        "东隆", "三弘", "华瑞", "柳新",
        # 国际品牌
        "Canada Goose", "Moncler", "北面", "哥伦比亚",
    ],
    "news": [
        # 行业新闻关键词
        "行业", "协会", "展会", "博览会", "发布会",
        "质检", "抽检", "不合格", "召回", "投诉",
        "新标准", "新规", "政策", "补贴", "关税",
    ],
}

# 过滤词
FILTER_WORDS = [
    "震惊", "必看", "热搜", "网红", "直播带货",
    "八卦", "绯闻", "恋情", "分手", "结婚"
]
