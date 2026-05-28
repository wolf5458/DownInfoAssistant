"""
AI 模块 - 系统核心亮点

提供强大的AI能力：
- 智能相关性评分
- 自动摘要生成
- 内容分类
- 关键词提取
- 批量文章分析
"""

from .service import AIService, AIProcessor, AIConfig, get_ai_service

__all__ = ["AIService", "AIProcessor", "AIConfig", "get_ai_service"]
