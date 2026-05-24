"""
行业报告生成模块
生成每日/每周精美的 HTML 行业报告

借鉴 TrendRadar 的报告设计：
- 暗色/亮色模式支持
- 信息卡片布局
- 响应式设计
- 可邮件推送
"""

import os
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from pathlib import Path
from dotenv import load_dotenv

# 加载环境变量
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from database import get_connection
from advice_service import get_latest_price_data, FEATHER_TYPE_NAMES

# ═══════════════════════════════════════════════════════════════
# 配置
# ═══════════════════════════════════════════════════════════════

# 报告输出目录
REPORT_DIR = Path(__file__).parent / "data" / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)


# ═══════════════════════════════════════════════════════════════
# 数据获取
# ═══════════════════════════════════════════════════════════════

def get_price_rankings() -> Dict:
    """获取价格涨跌排行"""
    with get_connection() as conn:
        cursor = conn.cursor()

        # 获取最新日期
        cursor.execute("SELECT MAX(date) as max_date FROM prices")
        row = cursor.fetchone()
        if not row or not row['max_date']:
            return {"up": [], "down": []}

        latest_date = row['max_date']

        # 涨幅排行
        cursor.execute("""
            SELECT sku, feather_type, specification, unit_price, fluctuation
            FROM prices
            WHERE date = ? AND source = 'weighted' AND fluctuation > 0
            ORDER BY fluctuation DESC
            LIMIT 5
        """, (latest_date,))
        up_list = []
        for row in cursor.fetchall():
            ft_name = FEATHER_TYPE_NAMES.get(row['feather_type'], row['feather_type'])
            up_list.append({
                "sku": row['sku'],
                "name": f"{ft_name}{row['specification']}%",
                "price": row['unit_price'],
                "change": row['fluctuation'],
            })

        # 跌幅排行
        cursor.execute("""
            SELECT sku, feather_type, specification, unit_price, fluctuation
            FROM prices
            WHERE date = ? AND source = 'weighted' AND fluctuation < 0
            ORDER BY fluctuation ASC
            LIMIT 5
        """, (latest_date,))
        down_list = []
        for row in cursor.fetchall():
            ft_name = FEATHER_TYPE_NAMES.get(row['feather_type'], row['feather_type'])
            down_list.append({
                "sku": row['sku'],
                "name": f"{ft_name}{row['specification']}%",
                "price": row['unit_price'],
                "change": row['fluctuation'],
            })

        return {"up": up_list, "down": down_list, "date": latest_date}


def get_news_highlights(limit: int = 5) -> List[Dict]:
    """获取新闻精选"""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT id, title, excerpt, source, published_at, category
            FROM news
            ORDER BY published_at DESC
            LIMIT ?
        """, (limit,))
        return [dict(row) for row in cursor.fetchall()]


def get_market_summary() -> str:
    """获取市场摘要（可接入 AI）"""
    rankings = get_price_rankings()
    up_count = len(rankings.get('up', []))
    down_count = len(rankings.get('down', []))

    if up_count > down_count:
        trend = "整体偏强"
    elif down_count > up_count:
        trend = "整体偏弱"
    else:
        trend = "震荡运行"

    summary = f"""今日羽绒市场{trend}。
涨幅榜前三位：{', '.join([f"{item['name']}(+{item['change']:.1f}%)" for item in rankings.get('up', [])[:3]]) or '无'}。
跌幅榜前三位：{', '.join([f"{item['name']}({item['change']:.1f}%)" for item in rankings.get('down', [])[:3]]) or '无'}。
建议关注白鸭绒90%和白鹅绒90%的价格走势，合理规划采购节奏。"""

    return summary


# ═══════════════════════════════════════════════════════════════
# HTML 报告生成
# ═══════════════════════════════════════════════════════════════

def generate_daily_report() -> str:
    """生成每日报告，返回文件路径"""
    today = datetime.now().strftime("%Y-%m-%d")

    # 获取数据
    rankings = get_price_rankings()
    news = get_news_highlights(5)
    summary = get_market_summary()
    price_data = get_latest_price_data()

    # 生成 HTML
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>羽绒行业日报 - {today}</title>
    <style>
        :root {{
            --bg: #FAFAF8;
            --surface: #FFFFFF;
            --text: #1A1A1A;
            --text-muted: #6B7280;
            --primary: #1B4D3E;
            --up: #2D6A4F;
            --down: #B5383B;
            --border: #E5E7EB;
        }}
        @media (prefers-color-scheme: dark) {{
            :root {{
                --bg: #0F172A;
                --surface: #1E293B;
                --text: #F1F5F9;
                --text-muted: #94A3B8;
                --border: #334155;
            }}
        }}
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: var(--bg);
            color: var(--text);
            line-height: 1.6;
        }}
        .container {{ max-width: 800px; margin: 0 auto; padding: 20px; }}
        .header {{
            text-align: center;
            padding: 30px 0;
            border-bottom: 1px solid var(--border);
            margin-bottom: 30px;
        }}
        .header h1 {{ font-size: 28px; margin-bottom: 8px; }}
        .header .date {{ color: var(--text-muted); font-size: 14px; }}
        .card {{
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: 12px;
            padding: 20px;
            margin-bottom: 20px;
        }}
        .card h2 {{
            font-size: 18px;
            margin-bottom: 16px;
            padding-bottom: 12px;
            border-bottom: 1px solid var(--border);
        }}
        .summary {{ font-size: 15px; line-height: 1.8; }}
        .rankings {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
        @media (max-width: 600px) {{ .rankings {{ grid-template-columns: 1fr; }} }}
        .rank-list h3 {{ font-size: 14px; margin-bottom: 12px; }}
        .rank-item {{
            display: flex;
            justify-content: space-between;
            padding: 8px 0;
            border-bottom: 1px dashed var(--border);
        }}
        .rank-item:last-child {{ border-bottom: none; }}
        .rank-item .name {{ font-weight: 500; }}
        .rank-item .change.up {{ color: var(--up); }}
        .rank-item .change.down {{ color: var(--down); }}
        .news-item {{
            padding: 12px 0;
            border-bottom: 1px solid var(--border);
        }}
        .news-item:last-child {{ border-bottom: none; }}
        .news-item h4 {{ font-size: 15px; margin-bottom: 4px; }}
        .news-item .meta {{ font-size: 12px; color: var(--text-muted); }}
        .footer {{
            text-align: center;
            padding: 30px 0;
            color: var(--text-muted);
            font-size: 12px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🪶 羽绒行业日报</h1>
            <div class="date">{today}</div>
        </div>

        <div class="card">
            <h2>📊 市场摘要</h2>
            <p class="summary">{summary}</p>
        </div>

        <div class="card">
            <h2>📈 价格涨跌排行</h2>
            <div class="rankings">
                <div class="rank-list">
                    <h3>涨幅榜</h3>
                    {"".join([f'<div class="rank-item"><span class="name">{item["name"]}</span><span class="change up">+{item["change"]:.1f}%</span></div>' for item in rankings.get('up', [])]) or '<div style="color: var(--text-muted); font-size: 13px;">暂无上涨品种</div>'}
                </div>
                <div class="rank-list">
                    <h3>跌幅榜</h3>
                    {"".join([f'<div class="rank-item"><span class="name">{item["name"]}</span><span class="change down">{item["change"]:.1f}%</span></div>' for item in rankings.get('down', [])]) or '<div style="color: var(--text-muted); font-size: 13px;">暂无下跌品种</div>'}
                </div>
            </div>
        </div>

        <div class="card">
            <h2>📰 新闻精选</h2>
            {"".join([f'<div class="news-item"><h4>{item["title"]}</h4><div class="meta">{item["source"]} · {item["published_at"]}</div></div>' for item in news]) or '<div style="color: var(--text-muted); font-size: 13px;">暂无新闻</div>'}
        </div>

        <div class="footer">
            羽绒行情助手 · 数据来源：羽绒金网、中国羽绒信息网、唐贸羽绒城<br>
            本报告仅供参考，不构成投资建议
        </div>
    </div>
</body>
</html>"""

    # 保存文件
    file_path = REPORT_DIR / f"daily_{today}.html"
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"[报告] 已生成: {file_path}")
    return str(file_path)


def list_reports(limit: int = 10) -> List[Dict]:
    """列出历史报告"""
    reports = []
    for file in sorted(REPORT_DIR.glob("daily_*.html"), reverse=True)[:limit]:
        date_str = file.stem.replace("daily_", "")
        reports.append({
            "date": date_str,
            "filename": file.name,
            "path": str(file),
        })
    return reports


def get_report_content(date: str) -> Optional[str]:
    """获取报告内容"""
    file_path = REPORT_DIR / f"daily_{date}.html"
    if not file_path.exists():
        return None
    with open(file_path, "r", encoding="utf-8") as f:
        return f.read()


# ═══════════════════════════════════════════════════════════════
# 测试
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="行业报告生成")
    parser.add_argument("--generate", action="store_true", help="生成今日报告")
    parser.add_argument("--list", action="store_true", help="列出历史报告")

    args = parser.parse_args()

    if args.generate:
        generate_daily_report()
    elif args.list:
        reports = list_reports()
        print(f"历史报告 ({len(reports)} 个):")
        for r in reports:
            print(f"  - {r['date']}: {r['path']}")
    else:
        parser.print_help()
