"""
wechat-article-exporter API client.

This is an optional, logged-in WeChat article discovery channel. It follows the
public API documented by https://docs.mptext.top and is enabled only when an
auth key is configured.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import os
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urljoin

import requests


_ENV_LOADED = False


def _load_local_env() -> None:
    """Load project env files for CLI/cron runs that do not import api.server."""
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    backend_dir = Path(__file__).resolve().parent
    project_root = backend_dir.parent
    try:
        from dotenv import load_dotenv
        load_dotenv(project_root / ".env")
        load_dotenv(project_root / ".env.local", override=True)
        load_dotenv(backend_dir / ".env.local", override=True)
    except Exception:
        pass
    _ENV_LOADED = True


class WechatExporterUnavailable(RuntimeError):
    """Raised when the exporter API is not configured or not usable."""


@dataclass
class WechatExporterConfig:
    base_url: str
    auth_key: str
    timeout: int = 20


def get_exporter_config() -> Optional[WechatExporterConfig]:
    _load_local_env()
    auth_key = os.getenv("WECHAT_EXPORTER_AUTH_KEY", "").strip()
    if not auth_key:
        return None
    base_url = os.getenv("WECHAT_EXPORTER_BASE_URL", "https://down.mptext.top").strip().rstrip("/")
    timeout = int(os.getenv("WECHAT_EXPORTER_TIMEOUT", "20"))
    return WechatExporterConfig(base_url=base_url, auth_key=auth_key, timeout=timeout)


class WechatArticleExporterClient:
    def __init__(self, config: Optional[WechatExporterConfig] = None):
        config = config or get_exporter_config()
        if not config:
            raise WechatExporterUnavailable("未配置 WECHAT_EXPORTER_AUTH_KEY")
        self.config = config

    def _request(self, path: str, params: Dict) -> Dict:
        url = urljoin(self.config.base_url + "/", path.lstrip("/"))
        response = requests.get(
            url,
            params=params,
            headers={"X-Auth-Key": self.config.auth_key},
            timeout=self.config.timeout,
        )
        response.raise_for_status()
        data = response.json()
        base_resp = data.get("base_resp") or {}
        if base_resp and int(base_resp.get("ret", 0)) != 0:
            raise WechatExporterUnavailable(base_resp.get("err_msg") or "wechat exporter API 调用失败")
        return data

    def auth_status(self) -> Dict:
        url = urljoin(self.config.base_url + "/", "api/public/v1/authkey")
        response = requests.get(
            url,
            headers={"X-Auth-Key": self.config.auth_key},
            timeout=self.config.timeout,
        )
        response.raise_for_status()
        data = response.json()
        return {
            "configured": True,
            "ok": data.get("code") == 0,
            "baseUrl": self.config.base_url,
            "message": data.get("msg") or ("AuthKey 可用" if data.get("code") == 0 else "AuthKey 不可用或已过期"),
        }

    def search_account(self, keyword: str, size: int = 5) -> List[Dict]:
        data = self._request("/api/public/v1/account", {"keyword": keyword, "begin": 0, "size": size})
        return data.get("list") or []

    def find_best_account(self, source_name: str) -> Optional[Dict]:
        normalized = source_name.replace("微信公众号-", "").replace(" ", "").strip().lower()
        accounts = self.search_account(source_name, size=10)
        if not accounts:
            return None

        def score(account: Dict) -> int:
            nickname = str(account.get("nickname") or "").replace(" ", "").lower()
            alias = str(account.get("alias") or "").replace(" ", "").lower()
            if nickname == normalized:
                return 100
            if alias == normalized:
                return 95
            if normalized and (normalized in nickname or normalized in alias):
                return 80
            return 10

        best = max(accounts, key=score)
        return best if score(best) >= 50 else None

    def list_articles(self, fakeid: str, begin: int = 0, size: int = 20, keyword: str = "") -> List[Dict]:
        data = self._request(
            "/api/public/v1/article",
            {"fakeid": fakeid, "begin": begin, "size": min(size, 20), "keyword": keyword},
        )
        return data.get("articles") or []

    def download_text(self, url: str) -> str:
        endpoint = urljoin(self.config.base_url + "/", "api/public/v1/download")
        response = requests.get(
            endpoint,
            params={"url": url, "format": "text"},
            headers={"X-Auth-Key": self.config.auth_key},
            timeout=self.config.timeout,
        )
        response.raise_for_status()
        return response.text.strip()


def exporter_status() -> Dict:
    config = get_exporter_config()
    if not config:
        return {
            "configured": False,
            "ok": False,
            "baseUrl": os.getenv("WECHAT_EXPORTER_BASE_URL", "https://down.mptext.top").strip() or "https://down.mptext.top",
            "message": "未配置 WECHAT_EXPORTER_AUTH_KEY；公众号发现将使用公开搜索兜底。",
        }
    try:
        return WechatArticleExporterClient(config).auth_status()
    except Exception as exc:
        return {
            "configured": True,
            "ok": False,
            "baseUrl": config.base_url,
            "message": f"AuthKey 校验失败：{exc}",
        }


def parse_exporter_article_date(article: Dict) -> str:
    raw = article.get("create_time") or article.get("update_time") or 0
    try:
        return datetime.fromtimestamp(int(raw)).strftime("%Y-%m-%d")
    except Exception:
        return ""
