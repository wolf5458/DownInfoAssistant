"""
羽绒行业知识库更新器

功能：
1. 从专业网站/文档提取知识
2. AI 辅助整理和结构化
3. 存入 SQLite 数据库

知识来源：
- 国家标准（GB/T 14272 等）
- 行业协会
- 认证机构（RDS 等）
"""

import os
import re
import json
from datetime import datetime
from typing import List, Dict, Optional

# 添加父目录到路径
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import insert_knowledge, get_knowledge

# ═══════════════════════════════════════════════════════════════
# 基础知识库（手动维护的核心知识）
# ═══════════════════════════════════════════════════════════════

CORE_KNOWLEDGE = [
    {
        "title": "GB/T 14272-2021 羽绒服装标准解读",
        "content": """GB/T 14272-2021《羽绒服装》是国家强制性标准，于2021年发布实施。

主要变化：
1. 将"含绒量"修改为"绒子含量"，要求绒子含量不低于50%
2. 增加了羽绒种类标注要求
3. 提高了检测方法的精确度
4. 增加了耐久性标签要求

该标准适用于以羽绒为填充物的服装产品。""",
        "category": "行业标准",
        "tags": ["国标", "服装", "14272", "绒子含量"],
        "source": "国家标准委",
    },
    {
        "title": "羽绒与羽毛的区别及分类",
        "content": """羽绒是长在鹅、鸭的腹部，成芦花朵状的绒毛。
羽毛是长在鹅、鸭全身的毛片。

羽绒主要由绒核和绒丝组成，具有极佳的保暖性能。

按品种分类：
- 白鹅绒（WG）
- 灰鹅绒（GG）
- 白鸭绒（WD）
- 灰鸭绒（GD）

按含绒量分级：95%、90%、85%、80%、70%、60%、50%""",
        "category": "技术资料",
        "tags": ["基础知识", "分类", "品种"],
        "source": "行业百科",
    },
    {
        "title": "绒子含量与含绒量的区别",
        "content": """含绒量：羽绒中绒子和绒丝所占的百分比（旧标准）
绒子含量：羽绒中绒子所占的百分比（新标准 GB/T 14272-2021）

绒子含量数值通常比含绒量低5-10个百分点。
例如：含绒量90%的羽绒，绒子含量约为80-85%。

检测方法：GB/T 10288-2016《羽绒羽毛检验方法》""",
        "category": "检测方法",
        "tags": ["检测", "含绒量", "绒子含量"],
        "source": "检测机构",
    },
    {
        "title": "RDS 负责任羽绒标准认证",
        "content": """RDS（Responsible Down Standard）由 Textile Exchange 制定，确保羽绒来自未受不必要伤害的动物。

认证要求：
1. 禁止活体拔毛
2. 禁止强制喂食
3. 提供动物福利追溯链
4. 第三方审核认证

2026版新增：碳足迹追踪要求

适用范围：出口欧美市场的羽绒制品""",
        "category": "政策法规",
        "tags": ["RDS", "认证", "动物福利", "出口"],
        "source": "Textile Exchange",
    },
    {
        "title": "羽绒加工工艺流程",
        "content": """羽绒加工主要流程：

1. 原料收集：从屠宰场收集原毛
2. 水洗：使用专用洗涤剂清洗，去除油脂和杂质
3. 消毒：高温蒸汽消毒，确保卫生安全
4. 分拣：通过风选机将绒和毛分开
5. 分级：按含绒量分为不同等级
6. 打包：压缩包装储存

关键控制点：温度控制、卫生标准、含绒量检测""",
        "category": "加工工艺",
        "tags": ["加工", "水洗", "分拣", "工艺"],
        "source": "行业技术",
    },
    {
        "title": "EN 12934 欧洲羽绒标准",
        "content": """EN 12934 是欧洲羽绒羽毛标准，规定了成分要求和标签要求。

与国标的主要区别：
1. 检测方法不同
2. 对清洁度要求更高
3. 对耗氧量有限值要求
4. 标签要求更详细

清水绒：EN 标准下的 100% 含绒量产品

出口欧洲的羽绒制品需符合此标准。""",
        "category": "行业标准",
        "tags": ["欧标", "EN12934", "出口", "清水绒"],
        "source": "欧洲标准委员会",
    },
    {
        "title": "羽绒价格影响因素",
        "content": """影响羽绒价格的主要因素：

1. 供需关系
   - 养殖端出栏量
   - 服装厂采购需求
   - 出口订单量

2. 品质等级
   - 含绒量（越高越贵）
   - 品种（鹅绒 > 鸭绒）
   - 颜色（白绒 > 灰绒）

3. 标准差异
   - 服装标 vs 国标
   - 欧标/美标溢价

4. 季节因素
   - 秋冬旺季价格上涨
   - 春夏淡季价格回落""",
        "category": "市场知识",
        "tags": ["价格", "市场", "供需"],
        "source": "行业分析",
    },
    {
        "title": "羽绒保暖原理",
        "content": """羽绒保暖的物理原理：

1. 蓬松度
   - 羽绒形成大量微小气室
   - 静止空气是最佳隔热介质
   - 蓬松度越高，保暖性越好

2. 回弹性
   - 压缩后能快速恢复
   - 保持保暖层厚度

3. 吸湿排湿
   - 吸收人体湿气
   - 保持干爽舒适

常见蓬松度指标：
- 服装标：600-800 FP
- 高端产品：800-1000 FP""",
        "category": "技术资料",
        "tags": ["保暖", "蓬松度", "原理"],
        "source": "材料科学",
    },
]


# ═══════════════════════════════════════════════════════════════
# AI 辅助提取（可选）
# ═══════════════════════════════════════════════════════════════

AI_CONFIG = {
    "MODEL": "deepseek/deepseek-chat",
    "API_KEY": os.environ.get("AI_API_KEY", ""),
}


def ai_extract_knowledge(text: str, source: str = "") -> Optional[Dict]:
    """使用 AI 从文本中提取结构化知识"""
    if not AI_CONFIG["API_KEY"]:
        return None

    try:
        from litellm import completion

        prompt = f"""请从以下文本中提取羽绒行业知识，返回 JSON 格式：
{{"title": "标题", "content": "内容摘要", "category": "行业标准/技术资料/检测方法/政策法规/加工工艺/市场知识", "tags": ["标签1", "标签2"]}}

文本来源：{source}
文本内容：
{text[:2000]}

只返回 JSON，不要其他内容。"""

        response = completion(
            model=AI_CONFIG["MODEL"],
            messages=[{"role": "user", "content": prompt}],
            api_key=AI_CONFIG["API_KEY"],
            temperature=0.5,
            max_tokens=1000,
        )

        content = response.choices[0].message.content.strip()
        if "```" in content:
            content = re.search(r'```(?:json)?\s*([\s\S]+?)\s*```', content)
            if content:
                content = content.group(1)

        result = json.loads(content)
        return result

    except Exception as e:
        print(f"AI 提取失败: {e}")
        return None


# ═══════════════════════════════════════════════════════════════
# 数据库操作
# ═══════════════════════════════════════════════════════════════

def init_core_knowledge():
    """初始化核心知识库"""
    print("初始化核心知识库...")
    today = datetime.now().strftime("%Y-%m-%d")

    for item in CORE_KNOWLEDGE:
        record = {
            "title": item["title"],
            "content": item["content"],
            "category": item["category"],
            "tags": json.dumps(item["tags"], ensure_ascii=False),
            "source": item["source"],
            "updated_at": today,
        }
        insert_knowledge(record)

    print(f"已导入 {len(CORE_KNOWLEDGE)} 条核心知识")


def add_knowledge(title: str, content: str, category: str = "技术资料",
                  tags: List[str] = None, source: str = ""):
    """添加单条知识"""
    record = {
        "title": title,
        "content": content,
        "category": category,
        "tags": json.dumps(tags or [], ensure_ascii=False),
        "source": source,
        "updated_at": datetime.now().strftime("%Y-%m-%d"),
    }
    return insert_knowledge(record)


# ═══════════════════════════════════════════════════════════════
# 导出为 JSON
# ═══════════════════════════════════════════════════════════════

def export_to_json(output_path: str = None):
    """导出知识库为 JSON"""
    if output_path is None:
        output_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data", "knowledge.json"
        )

    knowledge = get_knowledge(limit=100)

    output = {
        "updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(knowledge),
        "items": knowledge
    }

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"导出 {len(knowledge)} 条知识到 {output_path}")
    return output_path


# ═══════════════════════════════════════════════════════════════
# 命令行入口
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="羽绒行业知识库管理")
    parser.add_argument("command", choices=["init", "export"], help="命令")

    args = parser.parse_args()

    if args.command == "init":
        init_core_knowledge()
    elif args.command == "export":
        export_to_json()
