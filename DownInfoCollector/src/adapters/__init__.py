"""
平台适配器模块
"""

from .base_adapter import BaseAdapter
from .industry_adapter import IndustryAdapter
from .mediacrawler_adapter import MediaCrawlerAdapter, WeiboAdapter
from .newscrawler_adapter import NewsCrawlerAdapter, WeChatAdapter
from .weibo_keyword_adapter import WeiboKeywordAdapter, DOWN_INDUSTRY_KEYWORDS
from .sogou_wechat_adapter import SogouWeChatAdapter, DOWN_WECHAT_ACCOUNTS, DOWN_WECHAT_KEYWORDS

__all__ = [
    "BaseAdapter",
    "IndustryAdapter",
    "MediaCrawlerAdapter",
    "WeiboAdapter",
    "NewsCrawlerAdapter",
    "WeChatAdapter",
    "WeiboKeywordAdapter",
    "DOWN_INDUSTRY_KEYWORDS",
    "SogouWeChatAdapter",
    "DOWN_WECHAT_ACCOUNTS",
    "DOWN_WECHAT_KEYWORDS",
]
