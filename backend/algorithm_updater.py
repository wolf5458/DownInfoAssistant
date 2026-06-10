"""
算法更新服务模块

处理人工反馈，按信息源聚合反馈数据，自动调整信息源质量分，
并写入算法更新日志。支持查询历史更新记录。
"""

from typing import List, Dict, Any, Optional
from database import get_connection
from feedback_service import get_pending_feedback, mark_feedback_processed


def process_pending_feedback() -> Dict[str, Any]:
    """处理所有 pending 状态的反馈记录。

    处理流程：
    1. 获取所有 pending 反馈
    2. 按信息源（target_type='source'）聚合正向/负向反馈数
    3. 计算新质量分：new_quality = current + (positive_count - negative_count) * 5
    4. 更新 news_sources.quality_score
    5. 写入 algorithm_update_log
    6. 标记反馈为 processed

    Returns:
        {'processed': int, 'sources_updated': int, 'logs': int} 处理结果
    """
    pending_feedback = get_pending_feedback(limit=200)
    if not pending_feedback:
        return {"processed": 0, "sources_updated": 0, "logs": 0}

    # 按 target_type + target_id 聚合反馈
    feedback_by_target: Dict[str, Dict[int, Dict[str, int]]] = {}
    feedback_ids_by_target: Dict[str, Dict[int, List[int]]] = {}

    for fb in pending_feedback:
        tt = fb["target_type"]
        tid = fb["target_id"]
        ft = fb["feedback_type"]

        if tt not in feedback_by_target:
            feedback_by_target[tt] = {}
            feedback_ids_by_target[tt] = {}
        if tid not in feedback_by_target[tt]:
            feedback_by_target[tt][tid] = {"positive": 0, "negative": 0}
            feedback_ids_by_target[tt][tid] = []

        if ft in ("positive", "negative"):
            feedback_by_target[tt][tid][ft] += 1
        feedback_ids_by_target[tt][tid].append(fb["id"])

    sources_updated = 0
    logs_written = 0
    all_feedback_ids: List[int] = []

    # 在同一事务中处理所有类型的反馈，确保原子性
    with get_connection() as conn:
        cursor = conn.cursor()

        # 处理信息源类型的反馈
        source_feedbacks = feedback_by_target.get("source", {})
        if source_feedbacks:
            for source_id, counts in source_feedbacks.items():
                positive = counts.get("positive", 0)
                negative = counts.get("negative", 0)

                # 获取当前质量分
                cursor.execute(
                    "SELECT quality_score FROM news_sources WHERE id = ?",
                    (source_id,),
                )
                row = cursor.fetchone()
                if not row:
                    continue

                current_quality = row["quality_score"] or 0
                before_value = str(current_quality)

                # 计算新质量分
                delta = (positive - negative) * 5
                new_quality = max(0, min(100, current_quality + delta))
                after_value = str(new_quality)

                # 更新质量分
                cursor.execute(
                    "UPDATE news_sources SET quality_score = ? WHERE id = ?",
                    (new_quality, source_id),
                )
                sources_updated += 1

                # 写入算法更新日志
                reason_parts = []
                if positive > 0:
                    reason_parts.append(f"正向反馈+{positive}")
                if negative > 0:
                    reason_parts.append(f"负向反馈-{negative}")
                reason = "; ".join(reason_parts) if reason_parts else "人工反馈调整"

                cursor.execute(
                    """
                    INSERT INTO algorithm_update_log
                    (update_type, target, before_value, after_value, reason, feedback_count)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "quality_score",
                        f"source:{source_id}",
                        before_value,
                        after_value,
                        reason,
                        positive + negative,
                    ),
                )
                logs_written += 1

                # 收集要标记的反馈ID
                all_feedback_ids.extend(
                    feedback_ids_by_target.get("source", {}).get(source_id, [])
                )

        # 处理文章/知识类型的反馈（记录日志但不更新）
        for target_type in ("article", "knowledge"):
            target_feedbacks = feedback_by_target.get(target_type, {})
            if not target_feedbacks:
                continue
            for target_id, counts in target_feedbacks.items():
                positive = counts.get("positive", 0)
                negative = counts.get("negative", 0)

                reason_parts = []
                if positive > 0:
                    reason_parts.append(f"正向反馈+{positive}")
                if negative > 0:
                    reason_parts.append(f"负向反馈-{negative}")
                reason = "; ".join(reason_parts) if reason_parts else "人工反馈记录"

                cursor.execute(
                    """
                    INSERT INTO algorithm_update_log
                    (update_type, target, before_value, after_value, reason, feedback_count)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "human_feedback",
                        f"{target_type}:{target_id}",
                        "",
                        "",
                        reason,
                        positive + negative,
                    ),
                )
                logs_written += 1

                all_feedback_ids.extend(
                    feedback_ids_by_target.get(target_type, {}).get(target_id, [])
                )

        # 统一提交：所有操作在同一事务中，全部成功或全部回滚
        conn.commit()

    # 标记已处理的反馈（独立操作，独立事务）
    processed = mark_feedback_processed(all_feedback_ids) if all_feedback_ids else 0

    return {
        "processed": processed,
        "sources_updated": sources_updated,
        "logs": logs_written,
    }


def get_algorithm_logs(limit: int = 20) -> List[Dict]:
    """获取算法更新日志。

    Args:
        limit: 最大返回条数

    Returns:
        算法更新日志列表，按时间倒序
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM algorithm_update_log
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        )
        rows = cursor.fetchall()
        return [dict(row) for row in rows]
