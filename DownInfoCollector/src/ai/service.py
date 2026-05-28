"""
AI 服务模块 - 核心亮点

使用京东云 Kimi-K2.5 API，提供强大的AI能力：
- 智能相关性评分
- 自动摘要生成
- 内容分类
- 关键词提取
- 批量文章分析

这是系统的核心亮点，不是辅助功能！
"""

import httpx
import json
import re
import time
from typing import List, Dict, Any, Optional
from dataclasses import dataclass


@dataclass
class AIConfig:
    api_key: str
    base_url: str
    model: str
    max_tokens: int = 1000
    timeout: int = 60


class AIService:
    """AI服务 - 京东云 Kimi-K2.5

    核心亮点功能，提供强大的内容分析能力。
    """

    DEFAULT_CONFIG = AIConfig(
        api_key="pk-d4344bb5-ea68-4a6e-a8b0-e3bd605c84ff",
        base_url="https://modelservice.jdcloud.com/coding/openai/v1",
        model="Kimi-K2.5",
        max_tokens=2000,  # 推理模型需要足够的token用于思维链+输出
    )

    def __init__(self, config: Optional[AIConfig] = None):
        self.config = config or self.DEFAULT_CONFIG
        self._call_count = 0
        self._error_count = 0

    def call(self, prompt: str, max_tokens: int = None) -> Optional[str]:
        """单次API调用

        Kimi-K2.5 是推理模型，需要足够的 max_tokens 用于思维链。
        """
        url = f"{self.config.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }

        try:
            response = httpx.post(
                url,
                headers=headers,
                json={
                    "model": self.config.model,
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": max_tokens or self.config.max_tokens,
                },
                timeout=self.config.timeout,
            )

            if response.status_code == 200:
                self._call_count += 1
                data = response.json()
                message = data["choices"][0]["message"]
                # 返回 content（推理模型的最终输出）
                return message.get("content")
            else:
                self._error_count += 1
                print(f"[AI] HTTP {response.status_code}")
                return None

        except Exception as e:
            self._error_count += 1
            print(f"[AI] 错误: {e}")
            return None

    def analyze_article(self, title: str, content: str = "") -> Dict[str, Any]:
        """
        深度分析单篇文章

        Returns:
            {"summary", "score", "category", "keywords", "insight"}
        """
        content_preview = content[:500] if content else ""

        prompt = f"""作为羽绒行业专家，深度分析这条新闻：

标题：{title}
{f'内容：{content_preview}' if content_preview else ''}

请返回JSON格式：
{{
  "summary": "一句话摘要(30字内)",
  "score": 0.9,
  "category": "market/technology/product/brand/policy/other",
  "keywords": ["关键词1", "关键词2", "关键词3"],
  "insight": "行业洞察(50字内，为什么重要)"
}}

只返回JSON，不要其他内容。"""

        result = self.call(prompt)  # 使用默认 max_tokens=2000

        if result:
            try:
                clean = result.strip()

                # 处理markdown代码块
                if "```" in clean:
                    match = re.search(r'```(?:json)?\s*([\s\S]+?)\s*```', clean)
                    if match:
                        clean = match.group(1).strip()

                # 直接尝试解析
                try:
                    return json.loads(clean)
                except:
                    pass

                # 找JSON对象
                start = clean.find("{")
                end = clean.rfind("}") + 1
                if start >= 0 and end > start:
                    return json.loads(clean[start:end])

            except json.JSONDecodeError as e:
                print(f"[AI] JSON解析失败: {e}")

        return {"summary": None, "score": None, "category": None, "keywords": [], "insight": None}

    def analyze_hot_topic(self, title: str, content: str = "") -> Dict[str, Any]:
        """
        分析热点话题 - analyze_article的别名

        为了兼容ai_processor.py的调用接口。

        Returns:
            {"summary", "relevance_score", "category", "keywords"}
        """
        result = self.analyze_article(title, content)
        # 转换字段名以兼容调用方
        return {
            "summary": result.get("summary"),
            "relevance_score": result.get("score"),
            "category": result.get("category"),
            "keywords": result.get("keywords"),
        }

    def batch_analyze(self, articles: List[Dict]) -> List[Dict[str, Any]]:
        """
        批量分析多篇文章 - 一次调用处理全部

        Args:
            articles: [{"title": "...", "content": "..."}, ...]

        Returns:
            [{"summary", "score", "category", "keywords"}, ...]
        """
        # 构建批量prompt
        lines = ["作为羽绒行业专家，分析以下新闻的相关性，返回JSON数组：\n"]
        for i, article in enumerate(articles, 1):
            title = article.get("title", "")[:50]
            lines.append(f"{i}. {title}")

        lines.append("""
返回格式：
[{"id":1,"summary":"摘要","score":0.9,"category":"market","keywords":["羽绒","价格"]},...]

只返回JSON数组，不要其他内容。""")

        prompt = "\n".join(lines)

        # Kimi-K2.5有思维链，需要足够的max_tokens
        result = self.call(prompt, max_tokens=2000)

        if result:
            try:
                clean = result.strip()

                # 处理markdown代码块
                if "```" in clean:
                    match = re.search(r'```(?:json)?\s*([\s\S]+?)\s*```', clean)
                    if match:
                        clean = match.group(1).strip()

                # 找JSON数组
                start = clean.find("[")
                end = clean.rfind("]") + 1
                if start >= 0 and end > start:
                    parsed = json.loads(clean[start:end])
                    # 按id排序
                    parsed.sort(key=lambda x: x.get("id", 0))
                    return parsed

            except json.JSONDecodeError as e:
                print(f"[AI] JSON解析失败: {e}")

        # 返回空结果
        return [{"id": i+1, "summary": None, "score": None, "category": None, "keywords": []}
                for i in range(len(articles))]

    def generate_summary(self, title: str, content: str) -> Optional[str]:
        """生成专业摘要"""
        prompt = f"""为这篇羽绒行业新闻写一个专业摘要（50字内）：

标题：{title}
内容：{content[:500]}

摘要："""
        return self.call(prompt, max_tokens=100)

    def enrich_content(self, title: str, content: str) -> Optional[str]:
        """丰富内容 - 添加行业背景知识"""
        if len(content) > 500:
            return None

        prompt = f"""作为羽绒行业专家，为这条简短新闻添加行业背景，使其更丰富专业：

标题：{title}
原始内容：{content}

要求：保留核心信息，添加行业背景知识，300-500字。"""

        return self.call(prompt, max_tokens=600)

    def get_stats(self) -> Dict:
        return {
            "calls": self._call_count,
            "errors": self._error_count,
            "success_rate": (self._call_count / (self._call_count + self._error_count) * 100
                            if (self._call_count + self._error_count) > 0 else 0)
        }


class AIProcessor:
    """
    AI处理器 - 系统核心亮点

    将AI深度集成到采集流程中。
    """

    def __init__(self):
        self.ai = AIService()

    def process_article(self, article) -> None:
        """深度处理单篇文章"""
        result = self.ai.analyze_article(
            article.title or "",
            article.content[:500] if article.content else ""
        )

        if result.get("summary"):
            article.summary = result["summary"]
        if result.get("score") is not None:
            article.relevance_score = result["score"]
        if result.get("category"):
            article.categories = [result["category"]]
        if result.get("keywords"):
            article.keywords = result["keywords"]

    def process_batch(self, articles: List, show_progress: bool = True) -> List:
        """
        批量处理文章 - AI核心功能

        Args:
            articles: 文章列表

        Returns:
            处理后的文章列表
        """
        if not articles:
            return articles

        if show_progress:
            print(f"[AI] 批量分析 {len(articles)} 篇文章...")

        # 准备批量数据
        batch_data = [
            {"title": a.title, "content": a.content[:200] if a.content else ""}
            for a in articles
        ]

        # 批量AI分析
        results = self.ai.batch_analyze(batch_data)

        # 更新文章属性
        for article, result in zip(articles, results):
            if result.get("summary"):
                article.summary = result["summary"]
            if result.get("score") is not None:
                article.relevance_score = result["score"]
            if result.get("category"):
                article.categories = [result["category"]]
            if result.get("keywords"):
                article.keywords = result["keywords"]

        if show_progress:
            stats = self.ai.get_stats()
            print(f"[AI] 完成！调用{stats['calls']}次，成功率{stats['success_rate']:.0f}%")

        return articles


# 便捷函数 - 获取AI服务实例
def get_ai_service() -> AIService:
    """获取AI服务实例"""
    return AIService()
