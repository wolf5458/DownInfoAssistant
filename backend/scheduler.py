"""数据采集调度器 — 自动定时采集（默认 8:00 和 16:00）+ 手动触发接口"""

import json
import logging
import os
import sqlite3
from datetime import datetime, time as dtime
from pathlib import Path

logger = logging.getLogger(__name__)

# ═══════════════════════════════════════════════════════════════
# 采集时间配置（默认 08:00 和 16:00，每日两次）
# ═══════════════════════════════════════════════════════════════
SCHEDULE_CONFIG_FILE = Path(__file__).parent / "data" / "schedule_config.json"

DEFAULT_SCHEDULE = {
    "enabled": True,
    "times": ["08:00", "16:00"],
    "description": "每日固定时间自动采集（早晚各一次）",
    "last_run": None,
    "next_run": None,
}


def load_schedule_config() -> dict:
    """加载采集调度配置"""
    if SCHEDULE_CONFIG_FILE.exists():
        try:
            with open(SCHEDULE_CONFIG_FILE, 'r') as f:
                cfg = json.load(f)
            # Merge with defaults for any missing keys
            merged = {**DEFAULT_SCHEDULE, **cfg}
            return merged
        except Exception as e:
            logger.error(f"加载调度配置失败: {e}")
    return {**DEFAULT_SCHEDULE}


def save_schedule_config(cfg: dict) -> None:
    """保存采集调度配置"""
    SCHEDULE_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(SCHEDULE_CONFIG_FILE, 'w') as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


# ═══════════════════════════════════════════════════════════════
# APScheduler 集成
# ═══════════════════════════════════════════════════════════════
_scheduler = None
_project_root = None


def init_scheduler(project_root: str = None):
    """初始化调度器（从 server.py 调用）"""
    global _scheduler, _project_root
    _project_root = project_root

    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from apscheduler.triggers.cron import CronTrigger

        _scheduler = BackgroundScheduler()
        cfg = load_schedule_config()

        if cfg.get("enabled", True):
            for t in cfg.get("times", ["08:00", "16:00"]):
                hour, minute = t.split(":")
                _scheduler.add_job(
                    _run_collection_job,
                    trigger=CronTrigger(hour=int(hour), minute=int(minute)),
                    id=f"collect_{hour}{minute}",
                    name=f"自动采集 {t}",
                    replace_existing=True,
                )
                logger.info(f" 调度任务已注册: 每日 {t} 自动采集")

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


def _run_collection_job():
    """执行自动采集任务"""
    import subprocess
    backend_dir = Path(__file__).parent
    cmd = ["python3", str(backend_dir / "unified_fetcher.py"), "fetch"]
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, cwd=str(backend_dir.parent)
        )
        cfg = load_schedule_config()
        cfg["last_run"] = datetime.now().isoformat()
        save_schedule_config(cfg)
        if result.returncode == 0:
            logger.info(f"自动采集完成 [{cfg['last_run']}]")
        else:
            logger.error(f"自动采集失败: {result.stderr[:200]}")
    except Exception as e:
        logger.error(f"自动采集异常: {e}")


def get_scheduler_status() -> dict:
    """获取调度器状态（供 API 调用）"""
    cfg = load_schedule_config()
    jobs = []
    if _scheduler:
        for job in _scheduler.get_jobs():
            jobs.append({
                "id": job.id,
                "name": job.name,
                "next_run": job.next_run_time.isoformat() if job.next_run_time else None,
            })
    return {
        "config": cfg,
        "jobs": jobs,
        "running": _scheduler is not None and _scheduler.running if _scheduler else False,
    }
