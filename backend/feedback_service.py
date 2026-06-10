"""
人工反馈服务模块

提供人工反馈的保存、查询功能，支持按类型、状态筛选。
用于后台管理员对信息源质量、内容质量进行人工标注。
"""

from typing import List, Dict, Optional
from database import get_connection


def save_feedback(
    feedback_type: str,
    target_type: str,
    target_id: int,
    reason: Optional[str] = None,
) -> int:
    """保存人工反馈到 human_feedback 表。

    Args:
        feedback_type: 反馈类型，如 'positive' / 'negative'
        target_type: 目标类型，如 'source' / 'article' / 'knowledge'
        target_id: 目标记录ID
        reason: 可选的理由说明

    Returns:
        新插入记录的ID
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO human_feedback (feedback_type, target_type, target_id, reason, status)
            VALUES (?, ?, ?, ?, 'pending')
            """,
            (feedback_type, target_type, target_id, reason),
        )
        conn.commit()
        return cursor.lastrowid


def get_pending_feedback(limit: int = 100) -> List[Dict]:
    """获取待处理的反馈记录。

    Args:
        limit: 最大返回条数

    Returns:
        待处理反馈列表
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM human_feedback
            WHERE status = 'pending'
            ORDER BY created_at ASC
            LIMIT ?
            """,
            (limit,),
        )
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


def get_feedback_by_type(
    feedback_type: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 50,
) -> List[Dict]:
    """按条件查询反馈记录。

    Args:
        feedback_type: 反馈类型筛选，为None则不过滤
        status: 状态筛选，为None则不过滤
        limit: 最大返回条数

    Returns:
        符合条件的反馈列表
    """
    clauses: List[str] = []
    params: List = []

    if feedback_type:
        clauses.append("feedback_type = ?")
        params.append(feedback_type)
    if status:
        clauses.append("status = ?")
        params.append(status)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            f"""
            SELECT * FROM human_feedback
            {where}
            ORDER BY created_at DESC
            LIMIT ?
            """,
            params + [limit],
        )
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


def mark_feedback_processed(feedback_ids: List[int]) -> int:
    """批量标记反馈为已处理。

    Args:
        feedback_ids: 要标记的反馈ID列表

    Returns:
        实际更新的行数
    """
    if not feedback_ids:
        return 0

    placeholders = ",".join("?" for _ in feedback_ids)
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            f"""
            UPDATE human_feedback
            SET status = 'processed',
                processed_at = datetime('now','localtime')
            WHERE id IN ({placeholders}) AND status = 'pending'
            """,
            feedback_ids,
        )
        conn.commit()
        return cursor.rowcount


def get_pending_feedback_count() -> int:
    """获取待处理反馈数量"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM human_feedback WHERE status='pending'")
        return cursor.fetchone()[0]


def count_feedback_by_target(
    target_type: str, target_id: int
) -> Dict[str, int]:
    """统计某个目标的正面/负面反馈数量。

    Args:
        target_type: 目标类型
        target_id: 目标ID

    Returns:
        {'positive': n, 'negative': m} 字典
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT feedback_type, COUNT(*) as cnt
            FROM human_feedback
            WHERE target_type = ? AND target_id = ?
            GROUP BY feedback_type
            """,
            (target_type, target_id),
        )
        rows = cursor.fetchall()
        result: Dict[str, int] = {"positive": 0, "negative": 0}
        for row in rows:
            ft = row["feedback_type"]
            if ft in result:
                result[ft] = row["cnt"]
        return result
