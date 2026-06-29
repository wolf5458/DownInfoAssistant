"""数据采集调度器 — 按数据源各自更新节奏定时采集

各源更新周期：
  - 羽绒金网 (cn_down): 每日更新（工作日），建议每日 09:00 采集
  - 中国羽绒信息网 (cfd): 约每周更新一次，建议每周一 09:30 采集
  - 唐贸羽绒城 (downmall): 约每周更新一次（含原料绒/原料毛），建议每周一 09:30 采集
"""

import json
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════
# 采集时间配置
# ═══════════════════════════════════════════════════════════════
SCHEDULE_CONFIG_FILE = Path(__file__).parent / "data" / "schedule_config.json"

# 每个数据源的独立调度配置
DEFAULT_SOURCE_SCHEDULES = {
    "cn_down": {
        "enabled": True,
        "cron": "0 9 * * mon-fri",   # 工作日 09:00
        "description": "每日 09:00（工作日）— 羽绒金网日更",
    },
    "cfd": {
        "enabled": True,
        "cron": "30 9 * * mon",      # 每周一 09:30
        "description": "每周一 09:30 — 中国羽绒信息网周更",
    },
    "downmall": {
        "enabled": True,
        "cron": "30 9 * * mon",      # 每周一 09:30
        "description": "每周一 09:30 — 唐贸羽绒城周更（含原料）",
    },
    "golddown": {
        "enabled": True,
        "cron": "0 */2 * * *",       # 每 2 小时
        "description": "每 2 小时 — 行业信息实时流水线",
    },
    "knowledge_golddown": {
        "enabled": True,
        "cron": "0 10 * * mon",      # 每周一 10:00
        "description": "每周一 10:00 — 金绒网知识采集",
    },
    "knowledge_wechat": {
        "enabled": True,
        "cron": "30 10 * * mon",     # 每周一 10:30
        "description": "每周一 10:30 — 微信公众号知识采集",
    },
}

DEFAULT_SCHEDULE = {
    "enabled": True,
    "sources": DEFAULT_SOURCE_SCHEDULES,
    "last_run": None,
}


def _migrate_legacy_weekday_crons(cfg: dict) -> bool:
    """APScheduler uses Monday=0 for numeric weekdays; migrate old UI labels to names."""
    legacy_map = {
        "cn_down": {"0 9 * * 1-5": "0 9 * * mon-fri"},
        "cfd": {"30 9 * * 1": "30 9 * * mon"},
        "downmall": {"30 9 * * 1": "30 9 * * mon"},
        "knowledge_golddown": {"0 10 * * 1": "0 10 * * mon"},
        "knowledge_wechat": {"30 10 * * 1": "30 10 * * mon"},
    }
    changed = False
    for src, replacements in legacy_map.items():
        src_cfg = cfg.get("sources", {}).get(src)
        if not isinstance(src_cfg, dict):
            continue
        cron = src_cfg.get("cron", "")
        if cron in replacements:
            src_cfg["cron"] = replacements[cron]
            changed = True
    golddown_cfg = cfg.get("sources", {}).get("golddown")
    if isinstance(golddown_cfg, dict) and "金绒网资讯快讯" in golddown_cfg.get("description", ""):
        golddown_cfg["description"] = DEFAULT_SOURCE_SCHEDULES["golddown"]["description"]
        changed = True
    return changed


def load_schedule_config() -> dict:
    """加载采集调度配置"""
    if SCHEDULE_CONFIG_FILE.exists():
        try:
            with open(SCHEDULE_CONFIG_FILE, 'r') as f:
                cfg = json.load(f)
            # Merge with defaults
            merged = {**DEFAULT_SCHEDULE, **cfg}
            if "sources" in cfg:
                for src, src_cfg in DEFAULT_SOURCE_SCHEDULES.items():
                    if src not in merged["sources"]:
                        merged["sources"][src] = src_cfg
                    else:
                        merged["sources"][src] = {**src_cfg, **merged["sources"][src]}
            if _migrate_legacy_weekday_crons(merged):
                save_schedule_config(merged)
            return merged
        except Exception as e:
            logger.error(f"加载调度配置失败: {e}")
    return json.loads(json.dumps(DEFAULT_SCHEDULE))  # deep copy


def save_schedule_config(cfg: dict) -> None:
    """保存采集调度配置"""
    SCHEDULE_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(SCHEDULE_CONFIG_FILE, 'w') as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


# ═══════════════════════════════════════════════════════════════
# APScheduler 集成
# ═══════════════════════════════════════════════════════════════
_scheduler = None


def init_scheduler(project_root: str = None):
    """初始化调度器（从 server.py 调用）"""
    global _scheduler
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from apscheduler.triggers.cron import CronTrigger

        if _scheduler:
            _scheduler.shutdown(wait=False)
            _scheduler = None

        _scheduler = BackgroundScheduler()
        cfg = load_schedule_config()

        if cfg.get("enabled", True):
            for src, src_cfg in cfg.get("sources", {}).items():
                if not src_cfg.get("enabled", True):
                    continue
                cron_expr = src_cfg.get("cron", "")
                if not cron_expr:
                    continue
                _scheduler.add_job(
                    _run_collection_job,
                    trigger=CronTrigger.from_crontab(cron_expr),
                    id=f"collect_{src}",
                    name=f"采集 {src} ({src_cfg.get('description', '')})",
                    args=[src],
                    replace_existing=True,
                )
                logger.info(f" 调度任务已注册: [{src}] {src_cfg.get('description', cron_expr)}")

        _scheduler.start()
        logger.info(f"采集调度器已启动 (共 {len(_scheduler.get_jobs())} 个任务)")
    except ImportError:
        logger.warning("apscheduler 未安装，自动调度不可用（pip install apscheduler）")
    except Exception as e:
        logger.error(f"调度器启动失败: {e}")


def shutdown_scheduler():
    """关闭调度器"""
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("采集调度器已关闭")


def _run_collection_job(source: str = ""):
    """执行自动采集任务（单个数据源）"""
    backend_dir = Path(__file__).parent

    try:
        # 知识采集任务
        if source == "knowledge_golddown":
            import subprocess
            cmd = [sys.executable, str(backend_dir / "golddown_knowledge_fetcher.py"), "20"]
            result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(backend_dir.parent))
            if result.returncode != 0:
                raise RuntimeError(result.stderr[-500:] or "金绒网知识采集失败")
            logger.info(f"金绒网知识采集: {result.stdout[:200] if result.stdout else 'done'}")
        elif source == "knowledge_wechat":
            import subprocess
            cmd = [sys.executable, str(backend_dir / "wechat_knowledge_fetcher.py"), "10"]
            result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(backend_dir.parent))
            if result.returncode != 0:
                raise RuntimeError(result.stderr[-500:] or "微信知识采集失败")
            logger.info(f"微信知识采集: {result.stdout[:200] if result.stdout else 'done'}")
        elif source == "golddown":
            from realtime_pipeline import run_realtime_pipeline
            result = run_realtime_pipeline(hours=int(os.getenv("NEWS_FRESH_HOURS", "48")))
            logger.info(
                "行业信息实时流水线完成: "
                f"status={result.get('status')} inserted={result.get('inserted')} "
                f"health={result.get('health', {}).get('status')}"
            )
        elif source:
            # 价格数据采集
            import subprocess
            cmd = [sys.executable, str(backend_dir / "unified_fetcher.py"), "fetch", "--sources", source]
            result = subprocess.run(cmd, capture_output=True, text=True, cwd=str(backend_dir.parent))
            if result.returncode != 0:
                logger.error(f"价格采集失败 [{source}]: {result.stderr[:200]}")
                raise RuntimeError(result.stderr[-500:] or f"价格采集失败 [{source}]")
        else:
            # 采集所有信息源
            from information_collector import collect_fresh_information
            result = collect_fresh_information(hours=48, limit=80)
            logger.info(f"信息采集完成: 新增 {len(result)} 条")

        cfg = load_schedule_config()
        cfg["last_run"] = datetime.now().isoformat()
        cfg.setdefault("last_run_by_source", {})[source or "all"] = cfg["last_run"]
        save_schedule_config(cfg)
        logger.info(f"自动采集完成 [{source or 'all'}] [{cfg['last_run']}]")
        return {"status": "success", "source": source or "all", "lastRun": cfg["last_run"]}
    except Exception as e:
        logger.error(f"自动采集异常 [{source or 'all'}]: {e}")
        return {"status": "failed", "source": source or "all", "error": str(e)}


def run_collection_job(source: str = "") -> dict:
    """Public wrapper used by admin-triggered background tasks."""
    return _run_collection_job(source)


def get_scheduler_status() -> dict:
    """获取调度器状态（供 API 调用）"""
    cfg = load_schedule_config()
    jobs = []
    if _scheduler:
        for job in _scheduler.get_jobs():
            jobs.append({
                "id": job.id,
                "name": job.name,
                "source": job.args[0] if job.args else "",
                "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
            })
    return {
        "config": cfg,
        "jobs": jobs,
        "running": _scheduler is not None and _scheduler.running if _scheduler else False,
    }
