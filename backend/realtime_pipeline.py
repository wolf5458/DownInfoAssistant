"""
生产实时信息聚合流水线。

借鉴 Horizon 的运行方式：配置化信源 -> 最近时间窗抓取 -> 去重 ->
评分过滤 -> AI 增强 -> 来源健康维护。默认聚焦最近 48 小时。
"""

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ai_service import is_configured
from database import get_connection, init_db
from information_collector import age_days_for_hours, collect_fresh_information, dedupe_existing_news, rescore_existing_news
from newscrawler_adapter import enqueue_wechat_source_discovery_tasks, process_wechat_queue
from source_discovery import maintain_source_health, seed_curated_sources, sync_source_metrics_from_news


def _fresh_status(hours: int) -> Dict:
    cutoff = (datetime.now() - timedelta(days=age_days_for_hours(hours))).strftime("%Y-%m-%d")
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT COUNT(*) AS total,
                   ROUND(AVG(quality_score), 1) AS avg_quality,
                   ROUND(AVG(relevance_score), 1) AS avg_relevance,
                   COUNT(DISTINCT source) AS source_count
            FROM news
            WHERE date(published_at) >= date(?)
              AND COALESCE(quality_score, 0) >= ?
              AND COALESCE(relevance_score, 0) >= ?
        """, (
            cutoff,
            float(os.getenv("NEWS_FRESH_MIN_QUALITY", "55")),
            float(os.getenv("NEWS_FRESH_MIN_RELEVANCE", "45")),
        ))
        summary = dict(cursor.fetchone())
        cursor.execute("""
            SELECT source, COUNT(*) AS count, ROUND(AVG(quality_score), 1) AS avg_quality
            FROM news
            WHERE date(published_at) >= date(?)
            GROUP BY source
            ORDER BY count DESC, avg_quality DESC
            LIMIT 10
        """, (cutoff,))
        summary["sources"] = [dict(row) for row in cursor.fetchall()]
        return summary


def check_pipeline_health(
    hours: int = 48,
    min_items: int = None,
    min_sources: int = None,
    require_wechat: bool = None,
) -> Dict:
    min_items = min_items if min_items is not None else int(os.getenv("NEWS_HEALTH_MIN_ITEMS", "8"))
    min_sources = min_sources if min_sources is not None else int(os.getenv("NEWS_HEALTH_MIN_SOURCES", "4"))
    require_wechat = (
        require_wechat
        if require_wechat is not None
        else os.getenv("NEWS_HEALTH_REQUIRE_WECHAT", "1") not in ["0", "false", "False"]
    )

    status = _fresh_status(hours)
    sources: List[Dict] = status.get("sources") or []
    with get_connection() as conn:
        cursor = conn.cursor()
        cutoff = (datetime.now() - timedelta(days=age_days_for_hours(hours))).strftime("%Y-%m-%d")
        cursor.execute("""
            SELECT COUNT(*) AS total
            FROM news
            WHERE date(published_at) >= date(?)
              AND COALESCE(quality_score, 0) >= ?
              AND COALESCE(relevance_score, 0) >= ?
              AND (
                  source LIKE '微信公众号-%'
                  OR source_url LIKE 'https://mp.weixin.qq.com/%'
                  OR source_url LIKE 'http://mp.weixin.qq.com/%'
                  OR source_url LIKE 'https://weixin.sogou.com/%'
              )
        """, (
            cutoff,
            float(os.getenv("NEWS_FRESH_MIN_QUALITY", "55")),
            float(os.getenv("NEWS_FRESH_MIN_RELEVANCE", "45")),
        ))
        wechat_count = cursor.fetchone()["total"]
    issues = []
    if (status.get("total") or 0) < min_items:
        issues.append(f"fresh_items_below_threshold:{status.get('total') or 0}<{min_items}")
    if (status.get("source_count") or 0) < min_sources:
        issues.append(f"fresh_sources_below_threshold:{status.get('source_count') or 0}<{min_sources}")
    if require_wechat and wechat_count <= 0:
        issues.append("wechat_fresh_items_missing")

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT MAX(created_at) AS latest_created FROM news")
        row = cursor.fetchone()
        latest_created = row["latest_created"] if row else None

    return {
        "status": "healthy" if not issues else "degraded",
        "ok": not issues,
        "issues": issues,
        "hours": hours,
        "thresholds": {
            "minItems": min_items,
            "minSources": min_sources,
            "requireWechat": require_wechat,
        },
        "wechatFreshCount": wechat_count,
        "latestCreatedAt": latest_created,
        "freshStatus": status,
    }


def run_realtime_pipeline(hours: int = 48, use_ai: bool = None) -> Dict:
    init_db()
    started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    run_record: Dict = {"started_at": started_at, "hours": hours, "status": "running"}

    try:
        seed_added = seed_curated_sources()
        run_record["seed_added"] = seed_added
        ai_enabled = is_configured() if use_ai is None else use_ai
        run_record["ai_enabled"] = ai_enabled

        collected = collect_fresh_information(
            hours=hours,
            use_ai=ai_enabled,
            limit=int(os.getenv("NEWS_FRESH_LIMIT", "80")),
            min_relevance=float(os.getenv("NEWS_FRESH_MIN_RELEVANCE", "55")),
            min_quality=float(os.getenv("NEWS_FRESH_MIN_QUALITY", "60")),
        )
        run_record["inserted"] = len(collected)

        wechat_task_result = enqueue_wechat_source_discovery_tasks(limit=int(os.getenv("NEWS_WECHAT_SOURCE_TASK_LIMIT", "30")))
        run_record["wechat_task_result"] = wechat_task_result

        wechat_result = process_wechat_queue(
            limit=int(os.getenv("NEWS_WECHAT_QUEUE_LIMIT", "20")),
            include_discovery_tasks=True,
        )
        run_record["wechat_result"] = wechat_result

        deduped = dedupe_existing_news()
        run_record["deduped"] = deduped

        rescored = rescore_existing_news(hours=hours)
        run_record["rescored"] = rescored

        synced = sync_source_metrics_from_news()
        run_record["source_metrics_updated"] = synced

        maintenance = maintain_source_health(
            stale_days=int(os.getenv("NEWS_SOURCE_STALE_DAYS", "14")),
            failure_threshold=int(os.getenv("NEWS_SOURCE_FAILURE_THRESHOLD", "5")),
            min_quality=float(os.getenv("NEWS_SOURCE_MIN_QUALITY", "45")),
        )
        run_record["maintenance"] = maintenance

        health = check_pipeline_health(hours=hours)
        run_record["health"] = health
        run_record["fresh_status"] = _fresh_status(hours)
        run_record["status"] = "success" if health.get("ok") else "degraded"
        run_record["finished_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        result = {
            "status": run_record["status"],
            "hours": hours,
            "seedAdded": seed_added,
            "aiEnabled": ai_enabled,
            "inserted": len(collected),
            "wechatTask": wechat_task_result,
            "wechat": wechat_result,
            "deduped": deduped,
            "rescored": rescored,
            "sourceMetricsUpdated": synced,
            "maintenance": maintenance,
            "freshStatus": run_record["fresh_status"],
            "health": health,
            "ranAt": run_record["finished_at"],
        }

    except Exception as e:
        run_record["status"] = "failed"
        run_record["error"] = str(e)
        run_record["finished_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        result = {
            "status": "error",
            "error": str(e),
            "hours": hours,
            "ranAt": run_record["finished_at"],
        }

    # 持久化运行记录。不要静默吞掉错误，否则后台会让人误以为没有运行过。
    try:
        from database import insert_pipeline_run
        result["runRecordId"] = insert_pipeline_run(run_record)
    except Exception as exc:
        result["runRecordError"] = str(exc)

    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="运行实时羽绒行业信息聚合流水线")
    parser.add_argument("--hours", type=int, default=48, help="实时内容时间窗，默认 48 小时")
    parser.add_argument("--no-ai", action="store_true", help="禁用 AI 增强")
    parser.add_argument("--health-check-only", action="store_true", help="只检查当前 48 小时内容健康状态")
    args = parser.parse_args()

    result = check_pipeline_health(hours=args.hours) if args.health_check_only else run_realtime_pipeline(hours=args.hours, use_ai=not args.no_ai)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.health_check_only and not result.get("ok"):
        sys.exit(2)
