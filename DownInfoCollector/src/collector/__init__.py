"""
采集器核心模块
"""

from .base import BaseAdapter
from .deduplicator import Deduplicator
from .relevance_filter import RelevanceFilter
from .scheduler import CollectorScheduler

__all__ = [
    "BaseAdapter",
    "Deduplicator",
    "RelevanceFilter",
    "CollectorScheduler",
]
