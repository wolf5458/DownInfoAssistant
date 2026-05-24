"""
知识库采集器 - 专业知识数据管理
Knowledge Fetcher - Professional Knowledge Data Management

提供羽绒行业标准、技术、政策等专业知识数据

后续可扩展：
- 国家标准文档（GB/T 14272 等）
- 行业协会发布
- 专家供稿
"""

import json
import os
from datetime import datetime
from typing import List, Dict

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def get_mock_knowledge() -> List[Dict]:
    """
    获取模拟知识数据（开发用）

    后续可替换为真实数据：
    - GB/T 14272-2021 羽绒服装
    - GB/T 17685-2016 羽绒羽毛
    - QB/T 1193-2023 羽绒羽毛被
    """
    return [
        {
            "id": "k1",
            "title": "GB/T 14272-2021 羽绒服装标准解读",
            "content": "GB/T 14272-2021《羽绒服装》是国家强制性标准，于2021年发布实施。主要变化包括：1）将\"含绒量\"修改为\"绒子含量\"，要求绒子含量不低于50%；2）增加了羽绒种类标注要求；3）提高了检测方法的精确度；4）增加了耐久性标签要求。该标准适用于以羽绒为填充物的服装产品。",
            "category": "行业标准",
            "tags": ["国标", "服装", "14272"],
            "source": "国家标准委",
            "updatedAt": "2026-05-20",
        },
        {
            "id": "k2",
            "title": "羽绒与羽毛的区别及分类",
            "content": "羽绒是长在鹅、鸭的腹部，成芦花朵状的绒毛。羽毛是长在鹅、鸭全身的毛片。羽绒主要由绒核和绒丝组成，具有极佳的保暖性能。按品种分为：白鹅绒、灰鹅绒、白鸭绒、灰鸭绒。按含绒量分为：95%、90%、85%、80%、70%、60%、50%等级别。",
            "category": "技术资料",
            "tags": ["基础知识", "分类", "品种"],
            "source": "行业百科",
            "updatedAt": "2026-05-18",
        },
        {
            "id": "k3",
            "title": "羽绒检测方法：含绒量与绒子含量的区别",
            "content": "含绒量是指羽绒中绒子和绒丝所占的百分比（旧标准），绒子含量是指羽绒中绒子所占的百分比（新标准）。绒子含量是GB/T 14272-2021的新要求，数值通常比含绒量低5-10个百分点。例如，含绒量90%的羽绒，绒子含量约为80-85%。检测方法采用GB/T 10288-2016《羽绒羽毛检验方法》。",
            "category": "检测方法",
            "tags": ["检测", "含绒量", "绒子含量"],
            "source": "检测机构",
            "updatedAt": "2026-05-15",
        },
        {
            "id": "k4",
            "title": "RDS负责任羽绒标准认证指南",
            "content": "RDS（Responsible Down Standard）是由Textile Exchange制定的负责任羽绒标准，旨在确保羽绒和羽毛来自未受到不必要伤害的动物。认证要求：1）禁止活体拔毛；2）禁止强制喂食；3）提供动物福利追溯链；4）第三方审核认证。2026版新增了碳足迹追踪要求。",
            "category": "政策法规",
            "tags": ["RDS", "认证", "动物福利"],
            "source": "Textile Exchange",
            "updatedAt": "2026-05-12",
        },
        {
            "id": "k5",
            "title": "羽绒加工工艺流程详解",
            "content": "羽绒加工主要流程：1）原料收集：从屠宰场收集原毛；2）水洗：使用专用洗涤剂清洗，去除油脂和杂质；3）消毒：高温蒸汽消毒，确保卫生安全；4）分拣：通过风选机将绒和毛分开；5）分级：按含绒量分为不同等级；6）打包：压缩包装储存。加工过程需注意温度控制和卫生标准。",
            "category": "加工工艺",
            "tags": ["加工", "水洗", "分拣"],
            "source": "行业技术",
            "updatedAt": "2026-05-10",
        },
        {
            "id": "k6",
            "title": "EN 12934 欧洲羽绒标准要点",
            "content": "EN 12934是欧洲羽绒羽毛标准，主要规定了羽绒羽毛的成分要求和标签要求。与国标的主要区别：1）检测方法不同；2）对清洁度要求更高；3）对耗氧量有限值要求；4）标签要求更详细。出口欧洲的羽绒制品需符合此标准。",
            "category": "行业标准",
            "tags": ["欧标", "EN12934", "出口"],
            "source": "欧洲标准委员会",
            "updatedAt": "2026-05-08",
        },
    ]


def fetch_all_knowledge() -> List[Dict]:
    """获取所有知识数据"""
    # 暂时使用模拟数据
    return get_mock_knowledge()


def save_knowledge(knowledge: List[Dict], output_dir: str = None):
    """保存知识数据"""
    if output_dir is None:
        output_dir = DATA_DIR

    os.makedirs(output_dir, exist_ok=True)

    output_path = os.path.join(output_dir, "knowledge.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump({
            "updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "total": len(knowledge),
            "items": knowledge,
        }, f, ensure_ascii=False, indent=2)

    print(f"✓ 已保存 {len(knowledge)} 条知识到 {output_path}")
    return output_path


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="知识库采集器")
    parser.add_argument("command", choices=["fetch", "mock"], help="命令")

    args = parser.parse_args()

    if args.command == "fetch":
        knowledge = fetch_all_knowledge()
        save_knowledge(knowledge)
    elif args.command == "mock":
        knowledge = get_mock_knowledge()
        save_knowledge(knowledge)
