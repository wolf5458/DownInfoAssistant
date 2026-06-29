"""
中国羽绒信息网采集器 (cfd.com.cn)
数据类型：服标/寝标/国标/欧标/美标/日标 × 品类 × 规格
接口类型：AJAX GET，返回 HTML 片段（表格行）
更新频率：约每周一次

接口：GET /index.php?s=/Web/Data/getTable/&std_type={type_id}
  type_id: 1=国标, 2=服标, 3=寝标, 4=欧标, 5=美标, 6=日标
表格结构：品类用 rowspan=4 合并，div.cell 包裹单元格内容
"""

import sys, re, time, urllib.request
from datetime import datetime

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

SOURCE_NAME  = "cfd"
SOURCE_LABEL = "中国羽绒信息网"
BASE_URL = "https://www.cfd.com.cn/index.php?s=/Web/Market/platform.html"
SOURCE_URL = "https://www.cfd.com.cn/index.php?s=/Web/Market/platform.html"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": "https://www.cfd.com.cn/index.php?s=/Web/Market/platform.html",
}

# 标准 type_id → unified_key 短名
STD_TYPE_MAP = {
    "1": "国标",
    "2": "服装标",
    "3": "寝具标",
    "4": "欧标",
    "5": "美标",
    "6": "日标",
}

# 品类规范化
TYPE_NORM = {
    "白鸭绒": "白鸭绒",
    "灰鸭绒": "灰鸭绒",
    "白鹅绒": "白鹅绒",
    "灰鹅绒": "灰鹅绒",
    "白鸭":   "白鸭绒",
    "灰鸭":   "灰鸭绒",
    "白鹅":   "白鹅绒",
    "灰鹅":   "灰鹅绒",
}

BASE_URL = "https://www.cfd.com.cn"


def _fetch_table(std_type_id, retries=3):
    """
    调用 getTable 接口获取指定标准的 HTML 表格片段
    返回 HTML 字符串或空字符串
    """
    url = f"{BASE_URL}/index.php?s=/Web/Data/getTable/&std_type={std_type_id}"
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read()
                try:
                    return raw.decode('utf-8')
                except UnicodeDecodeError:
                    return raw.decode('gbk', errors='replace')
        except Exception as e:
            print(f"  [cfd] std_type={std_type_id} 第{attempt+1}次失败: {e}")
            if attempt < retries - 1:
                time.sleep(2)
    return ""


def _parse_table_html(html_fragment, std_name):
    """
    解析 getTable 返回的 HTML 片段
    
    结构特点：
    - 每行 <tr>，单元格内容包裹在 <div class="cell"> 中
    - 品类列（第1列）在第一个数据行用 rowspan=4，后续3行没有品类列
    - 列顺序：品类 | 规格 | 上期价 | 最新价 | 价差 | 同比 | 详情
    
    返回：{unified_key: {unitPrice, prevPrice, ...}, ...}
    """
    result = {}
    
    # 提取所有 tr（跳过表头行）
    tr_pattern = re.compile(r'<tr[^>]*>(.*?)</tr>', re.DOTALL | re.IGNORECASE)
    cell_pattern = re.compile(
        r'<t[dh][^>]*>.*?<div[^>]*class="cell"[^>]*>(.*?)</div>.*?</t[dh]>',
        re.DOTALL | re.IGNORECASE
    )
    tag_strip = re.compile(r'<[^>]+>')
    
    rows = tr_pattern.findall(html_fragment)
    
    current_type = ""
    
    for row_html in rows:
        cells_raw = cell_pattern.findall(row_html)
        cells = [tag_strip.sub('', c).strip() for c in cells_raw]
        cells = [re.sub(r'\s+', '', c) for c in cells]
        cells = [c for c in cells if c and c != '查看']  # 去掉"查看"按钮列
        
        if not cells:
            continue
        
        # 跳过表头
        if cells[0] in ('品类', '规格', '详情'):
            continue
        
        # 判断是否是含品类的行（第一列是品类名）
        if cells[0] in TYPE_NORM:
            current_type = TYPE_NORM[cells[0]]
            # 含品类行结构：[品类, 规格, 上期价, 最新价, 价差, 同比]
            data_cells = cells[1:]
        else:
            # 无品类行结构：[规格, 上期价, 最新价, 价差, 同比]
            data_cells = cells
        
        if not current_type or len(data_cells) < 3:
            continue
        
        # 提取规格
        spec_match = re.match(r'^(\d+)%?$', data_cells[0]) if data_cells else None
        if not spec_match:
            continue
        spec = int(spec_match.group(1))
        if spec < 50 or spec > 100:
            continue
        
        # 提取价格列（列顺序：规格 | 上期价 | 最新价 | 价差 | 同比）
        def safe_float(s, allow_neg=False):
            if not s:
                return None
            s = s.replace('%', '').replace('，', '').strip()
            try:
                return float(s)
            except ValueError:
                # 处理负号
                neg_match = re.search(r'-?\d+\.?\d*', s)
                if neg_match:
                    return float(neg_match.group())
                return None
        
        prev_price   = safe_float(data_cells[1]) if len(data_cells) > 1 else None
        latest_price = safe_float(data_cells[2]) if len(data_cells) > 2 else None
        change       = safe_float(data_cells[3], allow_neg=True) if len(data_cells) > 3 else None
        yoy          = safe_float(data_cells[4]) if len(data_cells) > 4 else None
        
        # 实际列顺序可能是 规格 | 最新价 | 上期价 | 价差 | 同比
        # 最新价通常大于上期价（或相近），下面做个合理性校验
        if latest_price and prev_price and latest_price < 10:
            # 可能列序搞反了，交换
            latest_price, prev_price = prev_price, latest_price
        
        if not latest_price or latest_price < 50:
            continue
        
        uk = f"{std_name}-{current_type}-{spec}%"
        result[uk] = {
            "unitPrice":        latest_price,
            "prevPrice":        prev_price,
            "priceChange":      change,
            "comparedLastYear": yoy,
            "source":           SOURCE_NAME,
            "standard":         std_name,
            "featherType":      current_type,
            "specification":    spec,
        }
    
    return result


def _get_update_date():
    """从主页提取更新日期"""
    try:
        url = SOURCE_URL
        req = urllib.request.Request(url, headers={**HEADERS, "Accept": "text/html"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read()
            try:
                html = raw.decode('utf-8')
            except:
                html = raw.decode('gbk', errors='replace')
        # 找日期形如 2026-03-20（表格列头中的第二个日期）
        dates = re.findall(r'(\d{4}-\d{2}-\d{2})', html)
        if dates:
            # 取最新日期
            return sorted(set(dates))[-1]
    except Exception:
        pass
    return datetime.now().strftime("%Y-%m-%d")


# ─────────────────────────── 主采集入口 ───────────────────────────

def fetch_latest():
    """
    获取中国羽绒信息网最新行情（6个标准×品类×规格）
    
    返回：
    {
      "source": "cfd",
      "update_date": "2026-03-20",
      "status": "success" | "empty" | "error",
      "unified": {
        "服装标-白鹅绒-90%": {"unitPrice": 952.12, ...},
        ...
      }
    }
    """
    print("  → 获取中国羽绒信息网...")
    
    # 先获取更新日期
    update_date = _get_update_date()
    
    result = {
        "source":      SOURCE_NAME,
        "update_date": update_date,
        "status":      "success",
        "unified":     {},
    }
    
    total = 0
    for type_id, std_name in STD_TYPE_MAP.items():
        html_frag = _fetch_table(type_id)
        if not html_frag:
            print(f"    - [cfd] {std_name}: 获取失败")
            continue
        
        parsed = _parse_table_html(html_frag, std_name)
        if parsed:
            # 添加更新日期
            for uk in parsed:
                parsed[uk]["updateDate"] = update_date
            result["unified"].update(parsed)
            total += len(parsed)
            print(f"    ✓ [cfd] {std_name}: {len(parsed)} 条")
        else:
            print(f"    - [cfd] {std_name}: 解析到 0 条（HTML={len(html_frag)}字节）")
        
        time.sleep(0.3)
    
    if total == 0:
        result["status"] = "empty"
    
    print(f"  ✓ [cfd] 共 {total} 条数据, 更新日期: {update_date}")
    return result


def test():
    """测试函数"""
    print("\n=== 中国羽绒信息网 测试 ===\n")
    data = fetch_latest()
    print(f"\n状态: {data['status']}")
    print(f"更新日期: {data.get('update_date', '未知')}")
    print(f"数据条数: {len(data['unified'])}")
    
    if data['unified']:
        print("\n样本数据:")
        for k, v in list(data['unified'].items())[:8]:
            print(f"  {k}: 最新={v.get('unitPrice')} 上期={v.get('prevPrice')} 价差={v.get('priceChange')}")
    else:
        # 调试：打印 getTable 返回的原始 HTML
        print("\n[调试] 服装标原始HTML片段:")
        html_frag = _fetch_table("2")
        print(html_frag[:3000])


if __name__ == "__main__":
    test()


# ─────────────────────────── 兼容接口 ───────────────────────────
def fetch_all_standards():
    """获取所有标准的数据（兼容接口）"""
    return fetch_latest()["unified"]
