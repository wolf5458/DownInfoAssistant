"""
价格预警推送服务
支持邮件、企业微信、钉钉等多渠道推送

借鉴 TrendRadar 的推送设计，支持：
- 邮件推送 (SMTP)
- 企业微信 Webhook
- 钉钉 Webhook
- Telegram Bot
"""

import os
import smtplib
import json
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from dotenv import load_dotenv
import httpx

# 加载环境变量
load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env"))

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from database import get_connection

# ═══════════════════════════════════════════════════════════════
# 配置
# ═══════════════════════════════════════════════════════════════

# 预警阈值
ALERT_THRESHOLD = float(os.getenv("PRICE_ALERT_THRESHOLD", "3.0"))

# 邮件配置
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
ALERT_EMAIL_TO = os.getenv("ALERT_EMAIL_TO", "")

# 企业微信
WECHAT_WEBHOOK_URL = os.getenv("WECHAT_WEBHOOK_URL", "")

# 钉钉
DINGTALK_WEBHOOK_URL = os.getenv("DINGTALK_WEBHOOK_URL", "")

# Telegram
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# 品类名称映射
FEATHER_TYPE_NAMES = {
    "WD": "白鸭绒",
    "GD": "灰鸭绒",
    "WG": "白鹅绒",
    "GG": "灰鹅绒",
}


# ═══════════════════════════════════════════════════════════════
# 邮件推送
# ═══════════════════════════════════════════════════════════════

def send_email(subject: str, content: str, html_content: Optional[str] = None) -> bool:
    """发送邮件"""
    if not SMTP_HOST or not SMTP_USER or not ALERT_EMAIL_TO:
        print("[推送] 邮件配置不完整，跳过")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = SMTP_USER
        msg["To"] = ALERT_EMAIL_TO

        # 纯文本版本
        msg.attach(MIMEText(content, "plain", "utf-8"))

        # HTML 版本
        if html_content:
            msg.attach(MIMEText(html_content, "html", "utf-8"))

        # 发送
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as server:
            server.login(SMTP_USER, SMTP_PASS)
            server.sendmail(SMTP_USER, ALERT_EMAIL_TO, msg.as_string())

        print(f"[推送] 邮件发送成功: {subject}")
        return True

    except Exception as e:
        print(f"[推送] 邮件发送失败: {e}")
        return False


# ═══════════════════════════════════════════════════════════════
# 企业微信推送
# ═══════════════════════════════════════════════════════════════

def send_wechat(content: str) -> bool:
    """发送企业微信消息"""
    if not WECHAT_WEBHOOK_URL:
        return False

    try:
        payload = {
            "msgtype": "markdown",
            "markdown": {
                "content": content
            }
        }

        with httpx.Client() as client:
            response = client.post(WECHAT_WEBHOOK_URL, json=payload, timeout=10)
            result = response.json()

            if result.get("errcode") == 0:
                print("[推送] 企业微信发送成功")
                return True
            else:
                print(f"[推送] 企业微信发送失败: {result}")
                return False

    except Exception as e:
        print(f"[推送] 企业微信发送失败: {e}")
        return False


# ═══════════════════════════════════════════════════════════════
# 钉钉推送
# ═══════════════════════════════════════════════════════════════

def send_dingtalk(content: str) -> bool:
    """发送钉钉消息"""
    if not DINGTALK_WEBHOOK_URL:
        return False

    try:
        payload = {
            "msgtype": "markdown",
            "markdown": {
                "title": "羽绒价格预警",
                "text": content
            }
        }

        with httpx.Client() as client:
            response = client.post(DINGTALK_WEBHOOK_URL, json=payload, timeout=10)
            result = response.json()

            if result.get("errcode") == 0:
                print("[推送] 钉钉发送成功")
                return True
            else:
                print(f"[推送] 钉钉发送失败: {result}")
                return False

    except Exception as e:
        print(f"[推送] 钉钉发送失败: {e}")
        return False


# ═══════════════════════════════════════════════════════════════
# Telegram 推送
# ═══════════════════════════════════════════════════════════════

def send_telegram(content: str) -> bool:
    """发送 Telegram 消息"""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return False

    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        payload = {
            "chat_id": TELEGRAM_CHAT_ID,
            "text": content,
            "parse_mode": "Markdown"
        }

        with httpx.Client() as client:
            response = client.post(url, json=payload, timeout=10)
            result = response.json()

            if result.get("ok"):
                print("[推送] Telegram 发送成功")
                return True
            else:
                print(f"[推送] Telegram 发送失败: {result}")
                return False

    except Exception as e:
        print(f"[推送] Telegram 发送失败: {e}")
        return False


# ═══════════════════════════════════════════════════════════════
# 价格预警检测
# ═══════════════════════════════════════════════════════════════

def check_price_alerts() -> List[Dict]:
    """检查价格预警"""
    alerts = []

    with get_connection() as conn:
        cursor = conn.cursor()

        # 获取最新日期
        cursor.execute("SELECT MAX(date) as max_date FROM prices")
        row = cursor.fetchone()
        if not row or not row['max_date']:
            return alerts

        latest_date = row['max_date']

        # 获取当天的 weighted 数据，筛选涨跌幅超过阈值的
        cursor.execute("""
            SELECT sku, standard, feather_type, specification,
                   unit_price, fluctuation, source
            FROM prices
            WHERE date = ? AND source = 'weighted' AND ABS(fluctuation) >= ?
            ORDER BY ABS(fluctuation) DESC
        """, (latest_date, ALERT_THRESHOLD))

        for row in cursor.fetchall():
            ft_name = FEATHER_TYPE_NAMES.get(row['feather_type'], row['feather_type'])
            alerts.append({
                "sku": row['sku'],
                "name": f"{ft_name}{row['specification']}%",
                "price": row['unit_price'],
                "fluctuation": row['fluctuation'],
                "date": latest_date,
            })

    return alerts


def format_alert_message(alert: Dict) -> tuple:
    """格式化预警消息，返回 (标题, 纯文本, Markdown)"""
    direction = "上涨" if alert['fluctuation'] > 0 else "下跌"
    emoji = "📈" if alert['fluctuation'] > 0 else "📉"

    title = f"⚠️ 羽绒价格异动预警 - {alert['name']}"

    text = f"""⚠️ 羽绒价格异动预警

品类：{alert['name']} ({alert['sku']})
当前价格：{alert['price']:.0f} 元/kg
7日涨跌：{alert['fluctuation']:+.1f}%
触发阈值：{ALERT_THRESHOLD}%

建议：价格快速{direction}，建议{"观望待回调" if alert['fluctuation'] > 0 else "可考虑适量采购"}

查看详情：https://your-domain.com/trend?sku={alert['sku']}
"""

    markdown = f"""## {emoji} 羽绒价格异动预警

**品类**：{alert['name']} (`{alert['sku']}`)
**当前价格**：{alert['price']:.0f} 元/kg
**7日涨跌**：{alert['fluctuation']:+.1f}%
**触发阈值**：{ALERT_THRESHOLD}%

> 建议：价格快速{direction}，建议{"观望待回调" if alert['fluctuation'] > 0 else "可考虑适量采购"}

[查看详情](https://your-domain.com/trend?sku={alert['sku']})
"""

    return title, text, markdown


def send_alerts() -> int:
    """发送所有预警，返回发送数量"""
    alerts = check_price_alerts()

    if not alerts:
        print("[预警] 无价格异动")
        return 0

    print(f"[预警] 发现 {len(alerts)} 个价格异动")

    sent = 0
    for alert in alerts:
        title, text, markdown = format_alert_message(alert)

        # 发送到各渠道
        if send_email(title, text, f"<pre>{markdown}</pre>"):
            sent += 1

        if send_wechat(markdown):
            sent += 1

        if send_dingtalk(markdown):
            sent += 1

        if send_telegram(markdown):
            sent += 1

    return sent


# ═══════════════════════════════════════════════════════════════
# 测试推送
# ═══════════════════════════════════════════════════════════════

def test_push():
    """测试推送功能"""
    test_alert = {
        "sku": "FB-WD-90",
        "name": "白鸭绒90%",
        "price": 380.0,
        "fluctuation": 5.2,
        "date": datetime.now().strftime("%Y-%m-%d"),
    }

    title, text, markdown = format_alert_message(test_alert)

    print("=" * 50)
    print("测试预警消息:")
    print(text)
    print("=" * 50)

    print("\n发送测试...")
    send_email(title, text)
    send_wechat(markdown)
    send_dingtalk(markdown)
    send_telegram(markdown)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="价格预警推送服务")
    parser.add_argument("--check", action="store_true", help="检查并发送预警")
    parser.add_argument("--test", action="store_true", help="测试推送功能")

    args = parser.parse_args()

    if args.check:
        send_alerts()
    elif args.test:
        test_push()
    else:
        parser.print_help()
