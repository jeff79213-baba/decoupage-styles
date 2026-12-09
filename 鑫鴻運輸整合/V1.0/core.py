# -*- coding: utf-8 -*-
"""
鑫鴻運輸排單系統 V1.0 核心邏輯（無 UI，可獨立測試）
功能：匯入兩種 Excel 格式 → 清洗（電話補0、方數估算、地址拆解）→ 自動分區 → 依方數編排車輛
"""
import re
from datetime import datetime, timedelta

# ---------------------------------------------------------------- 電話處理
def normalize_phone(raw) -> str:
    """單支電話正規化：去非數字、+886→0、9碼補0。回傳純數字字串。"""
    if raw is None:
        return ""
    s = re.sub(r"\D", "", str(raw))
    if not s:
        return ""
    if s.startswith("886") and len(s) >= 11:
        s = "0" + s[3:]
    if len(s) == 9 and not s.startswith("0"):
        s = "0" + s
    return s

def extract_phones(raw) -> list:
    """一格可能有多支電話（換行/逗號/#分隔），全部正規化後回傳清單。"""
    if raw is None:
        return []
    text = str(raw)
    parts = re.split(r"[\n,，#;；]+", text)
    phones = []
    for p in parts:
        n = normalize_phone(p)
        # 手機 10 碼或市話 >=9；過短的雜訊捨棄
        if len(n) >= 9 and n not in phones:
            phones.append(n)
    return phones

def format_phone(p: str) -> str:
    if len(p) == 10 and p.startswith("0"):
        return f"{p[:4]}-{p[4:7]}-{p[7:]}"
    return p

# ---------------------------------------------------------------- 日期處理
EXCEL_EPOCH = datetime(1899, 12, 30)

def excel_date(v):
    """Excel 序號 (int/float) 或 datetime → datetime；無法解析回 None。"""
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v
    if isinstance(v, (int, float)):
        return EXCEL_EPOCH + timedelta(days=float(v))
    return None

def fmt_date(dt):
    return dt.strftime("%Y-%m-%d") if isinstance(dt, datetime) else ""

# ---------------------------------------------------------------- 方數估算
_DIM3 = re.compile(
    r"(\d+(?:\.\d+)?)\s*[*×xX]\s*(\d+(?:\.\d+)?)\s*[*×xX]\s*(\d+(?:\.\d+)?)\s*(?:cm|CM|公分|厘米)?"
)

def estimate_volume_cm(text: str):
    """從訂單信息文字抓三維 cm 尺寸估算 m³。抓到回傳 (值, 原始尺寸字串)；抓不到回 (None, '')。"""
    if not text:
        return None, ""
    for m in _DIM3.finditer(str(text)):
        try:
            l, w, h = (float(m.group(i)) for i in (1, 2, 3))
        except ValueError:
            continue
        if l > 0 and w > 0 and h > 0:
            return round(l * w * h / 1_000_000, 3), m.group(0)
    return None, ""

# ---------------------------------------------------------------- 地址拆解與分區
CITIES = [
    "臺中市", "台中市", "臺南市", "台南市", "高雄市", "台北市", "臺北市", "新北市",
    "桃園市", "新竹市", "嘉義市", "基隆市", "彰化縣", "南投縣", "雲林縣", "嘉義縣",
    "屏東縣", "苗栗縣", "新竹縣", "花蓮縣", "臺東縣", "台東縣", "宜蘭縣", "澎湖縣", "金門縣",
]
_CITY_RE = re.compile(r"^(\d{3,6}?\s*)?(" + "|".join(CITIES) + r")")
_DIST_RE = re.compile(r"^([\u4e00-\u9fa5]{1,4}?(?:區|鄉|鎮|市))")

def parse_region(address: str):
    """回傳 (縣市, 鄉鎮區, 縣市+區)。用於分區判斷。"""
    if not address:
        return "", "", ""
    text = str(address).strip()
    m = _CITY_RE.match(text)
    city = ""
    rest = text
    if m:
        city = m.group(2)
        rest = text[m.end():]
    dm = _DIST_RE.match(rest)
    dist = dm.group(1) if dm else ""
    # 正規化異體字
    city_n = city.replace("臺", "台")
    return city_n, dist, (city_n + dist)

def clean_address(address: str) -> str:
    """清除常見髒資料：縣市+區重複（台南市東區台南市東區…）、多餘空白、開頭郵遞區號。"""
    if not address:
        return ""
    text = re.sub(r"\s+", "", str(address).strip())
    text = text.replace("臺", "台")
    # 剝除開頭郵遞區號（如 404台中市… / 411台中市…）
    text = re.sub(r"^\d{3,6}(?=台|高|新|嘉|屏|苗|彰)", "", text)
    # 反覆移除開頭重複的「縣市+區」（台南市東區台南市東區… → 台南市東區…）
    for _ in range(3):
        city, dist, full = parse_region(text)
        if full and text.startswith(full) and text[len(full):].startswith(full):
            text = text[len(full):]
        else:
            break
    return text

# 后里中心點車程對照表（分鐘，V1.0 初始值，之後可由排單人員調整）
# key = 正規化後的「縣市+鄉鎮區」
TRAVEL_MINUTES = {
    "台中市后里區": 5, "台中市豐原區": 15, "台中市神岡區": 12, "台中市潭子區": 20,
    "台中市大雅區": 25, "台中市大肚區": 35, "台中市沙鹿區": 35, "台中市烏日區": 40,
    "台中市中區": 30, "台中市西區": 35, "台中市東區": 35, "台中市南區": 38,
    "台中市北區": 33, "台中市北屯區": 33, "台中市西屯區": 40, "台中市南屯區": 45,
    "台中市大里區": 45, "台中市太平區": 40, "台中市霧峰區": 50, "台中市龍井區": 45,
    "台中市梧棲區": 45, "台中市清水區": 35, "台中市大甲區": 35, "台中市外埔區": 20,
    "台中市東勢區": 35, "台中市新社區": 35, "台中市石岡區": 22,
    "彰化縣彰化市": 45, "彰化縣和美鎮": 35, "彰化縣花壇鄉": 40, "彰化縣秀水鄉": 40,
    "彰化縣鹿港鎮": 55, "彰化縣員林市": 60,
    "苗栗縣頭份市": 55, "苗栗縣竹南鎮": 60, "苗栗縣苗栗市": 50, "苗栗縣造橋鄉": 45,
    "南投縣草屯鎮": 40, "南投縣南投市": 50, "南投縣埔里鎮": 65,
    "雲林縣西螺鎮": 55, "雲林縣斗六市": 70, "雲林縣虎尾鎮": 70,
    "嘉義市東區": 80, "嘉義市西區": 80, "嘉義縣民雄鄉": 75, "嘉義縣布袋鎮": 90,
    "嘉義縣六腳鄉": 90, "高雄市前鎮": 125,
    "台中市和平區": 60,
    # 超範圍預設值（>60 一律歸超範圍）
    "台南市東區": 100, "台南市安南區": 105, "台南市永康區": 100, "台南市仁德區": 100,
    "台南市新化區": 105, "台南市中西區": 100, "台南市北區": 100, "台南市南區": 105,
    "高雄市大社區": 115, "高雄市前鎮區": 125, "高雄市楠梓區": 115, "高雄市三民區": 120,
    "高雄市岡山區": 105, "高雄市鳳山區": 130,
    "新竹縣竹東鎮": 95, "新竹縣竹北市": 90, "新竹市東區": 90,
    "台北市文山區": 150, "新北市樹林區": 110, "桃園市觀音區": 100, "桃園市林口區": 95,
    "屏東縣萬巒鄉": 150, "屏東縣九如鄉": 140, "屏東縣屏東市": 135,
}

def classify_zone(region_key: str):
    """回傳 (分區名稱, 車程分鐘或 None)。"""
    mins = TRAVEL_MINUTES.get(region_key)
    if mins is None:
        return "待人工分區", None
    if mins <= 40:
        return "主集中區", mins
    if mins <= 60:
        return "順路湊單區", mins
    return "超範圍(需專車)", mins

# ---------------------------------------------------------------- 訂單資料結構
def new_order(**kw):
    base = {
        "source": "", "vendor": "", "customer": "", "name": "", "phones": [],
        "address": "", "address_raw": "", "remark": "", "item": "", "info": "",
        "packages": None, "volume": None, "volume_source": "", "order_no": "",
        "wechat": "", "box_no": "", "order_date": None, "ship_date": None,
        "stairs": "", "flag1": "", "flag2": "", "keep_col": "",
        "city": "", "district": "", "region_key": "",
        "zone": "", "minutes": None, "flags": [],
    }
    base.update(kw)
    return base

def finish_order(o):
    """補上分區與警示旗標。"""
    city, dist, key = parse_region(o.get("address", ""))
    o["city"], o["district"], o["region_key"] = city, dist, key
    zone, mins = classify_zone(key)
    o["zone"], o["minutes"] = zone, mins
    flags = []
    if o.get("volume") is None:
        flags.append("待補方數")
    if not o.get("name"):
        flags.append("缺姓名")
    if not o.get("phones"):
        flags.append("缺電話")
    if zone == "待人工分區":
        flags.append("區未對應")
    o["flags"] = flags
    return o

# ---------------------------------------------------------------- 格式一：九州发货明细
def _parse_jiuzhou_name_cell(text: str):
    """
    姓名欄混雜格式：
      '王郁湘,0983800293\\n臺南市東區...12樓之6'
      '彭駿詳\\n0965589572\\n新竹縣竹東鎮...'
      '王世儒,\\n411臺中市太平區...'（電話缺）
    回傳 (姓名, [電話], 地址最前段)
    """
    if not text:
        return "", [], ""
    lines = [ln.strip() for ln in str(text).split("\n") if ln.strip() != ""]
    name, phones, addr_lines = "", [], []
    for ln in lines:
        parts = [p.strip() for p in ln.split(",") if p.strip() != ""]
        for p in parts:
            if re.search(r"\d{9,}", p) and not re.search(r"[路街巷號樓棟室]", p):
                phones.extend(extract_phones(p))
            elif _CITY_RE.match(p) or re.search(r"^[0-9]{3,6}", p) and re.search(r"(市|縣)", p):
                addr_lines.append(p)
            elif not name:
                name = p
            else:
                addr_lines.append(p)
    address = "".join(addr_lines)
    # 地址開頭常有郵遞區號 3~6 碼，先剝除再交給 parse_region
    address = re.sub(r"^\d{3,6}(?=[\u4e00-\u9fa5])", "", address)
    return name, phones, address

def import_jiuzhou(path: str) -> list:
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    orders = []
    rows = list(ws.iter_rows(values_only=True))
    if len(rows) < 3:
        return orders
    # 第 2 列為表頭；第 1 列為標題列。資料自第 3 列起。
    for r in rows[2:]:
        if r is None or all(c is None or str(c).strip() == "" for c in r):
            continue
        # 合計列
        first = str(r[0] or "")
        joined = " ".join(str(c or "") for c in r)
        if "合計" in joined and (r[3] is None and r[4] is None):
            continue
        name, phones, address = _parse_jiuzhou_name_cell(r[4] or "")
        info = r[8] or ""
        vol, dim = estimate_volume_cm(info)
        o = new_order(
            source="九州", vendor="", customer=name,
            name=name, phones=phones, address=clean_address(address),
            address_raw=str(r[4] or ""), remark=str(r[10] or ""),
            item=str(r[5] or ""), info=str(info),
            packages=r[7] if isinstance(r[7], (int, float)) else None,
            volume=vol, volume_source=(f"cm估算 {dim}" if vol is not None else ""),
            order_no=str(r[1] or ""), wechat=str(r[0] or ""),
            box_no=str(r[11] or ""), order_date=excel_date(r[2]),
            ship_date=excel_date(r[12]),
        )
        orders.append(finish_order(o))
    return orders

# ---------------------------------------------------------------- 格式二：出貨1119自提（無表頭、欄位固定）
# A門市/廠商 B區域 C客戶編號+姓名 D保留數字 E方數 F件數 G地址+備注 H電話(slot)
# I空 J品名 K空 L上樓方式 M是否1 N是否2/備注 O空 P日期 Q=V R空
def import_chuhuo1119(path: str) -> list:
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb.active
    orders = []
    rows = list(ws.iter_rows(values_only=True))
    for idx, r in enumerate(rows):
        if r is None or all(c is None or str(c).strip() == "" for c in r):
            continue
        # 首列是標題（B欄為日期、C欄含'出貨'）→ 跳過
        if idx == 0 and ("出貨" in str(r[2] or "") or isinstance(r[1], datetime)):
            continue
        r = list(r) + [None] * (18 - len(r))
        # 地址欄：第一行是地址，其餘行是備注
        addr_raw = str(r[6] or "")
        addr_lines = [ln.strip() for ln in addr_raw.split("\n") if ln.strip()]
        address = clean_address(addr_lines[0]) if addr_lines else ""
        extra_remark = " ".join(addr_lines[1:]) if len(addr_lines) > 1 else ""
        phones = extract_phones(r[7])
        # 客戶欄：如 TO328蘇文顯 / WM-824賴秀美-西屯店 / 純姓名
        cust_full = str(r[2] or "").strip()
        m = re.match(r"^([A-Za-z]{1,4}-?\d{3,5}|[A-Za-z]{2}\d+)(.+)$", cust_full)
        name = m.group(2) if m else cust_full
        # 地區欄 B 可能是縣市縮寫（臺中/臺南…），地址若解析不到縣市時用它兜底
        if not parse_region(address)[0] and r[1]:
            address = str(r[1]) + address
        vol = r[4] if isinstance(r[4], (int, float)) else None
        o = new_order(
            source="出貨1119", vendor=str(r[0] or ""),
            customer=cust_full, name=name, phones=phones,
            address=address, address_raw=addr_raw,
            remark=extra_remark,
            item=str(r[9] or ""), info="",
            packages=r[5] if isinstance(r[5], (int, float)) else None,
            volume=(round(float(vol), 3) if vol is not None else None),
            volume_source="原表方數" if vol is not None else "",
            order_no="", wechat="",
            box_no="", order_date=None, ship_date=excel_date(r[15]),
            stairs=str(r[11] or ""), flag1=str(r[12] or ""), flag2=str(r[13] or ""),
            keep_col=str(r[3] or "") if r[3] is not None else "",
        )
        orders.append(finish_order(o))
    return orders

def import_any(path: str) -> list:
    """依檔名關鍵字自動判斷格式；判斷不到時依內容猜測。"""
    low = path.lower()
    if "九州" in path or "jiuzhou" in low or "发货" in path:
        return import_jiuzhou(path)
    return import_chuhuo1119(path)

# ---------------------------------------------------------------- 車輛編排
DEFAULT_VEHICLES = [
    {"name": "大車A", "cap": 15.0, "target": 15.0},
    {"name": "大車B", "cap": 15.0, "target": 15.0},
    {"name": "大車C", "cap": 15.0, "target": 15.0},
    {"name": "小車D", "cap": 10.0, "target": 10.0},
]

ZONE_ORDER = {"主集中區": 0, "順路湊單區": 1, "待人工分區": 2, "超範圍(需專車)": 3}

def pack_vehicles(orders, vehicles=None):
    """
    依方數編排：分區優先（主區→湊單→待人工），同區方數大者先；每台車以「當日目標」為上限湊單，
    塞不下的小單繼續找塞得下的（first-fit）。超範圍與待補方數不自動編排，分開列出。
    回傳 dict: vehicles(每台含 orders/total), unassigned, no_volume, out_of_range
    """
    vehicles = vehicles or [dict(v) for v in DEFAULT_VEHICLES]
    for v in vehicles:
        v["orders"] = []
        v["total"] = 0.0
    no_volume = [o for o in orders if o.get("volume") is None]
    out_of_range = [o for o in orders if o.get("volume") is not None and o.get("zone") == "超範圍(需專車)"]
    manual = [o for o in orders if o.get("volume") is not None and o.get("zone") == "待人工分區"]
    # 只有主集中區 / 順路湊單區 自動編排；待人工分區不亂塞車，列入 unassigned 等人工確認
    pool = [o for o in orders if o.get("volume") is not None and o.get("zone") in ("主集中區", "順路湊單區")]
    pool.sort(key=lambda o: (ZONE_ORDER.get(o.get("zone"), 9), -(o.get("volume") or 0)))

    unassigned = []
    for o in pool:
        placed = False
        for v in vehicles:
            limit = min(float(v.get("target") or v["cap"]), float(v["cap"]))
            if v["total"] + o["volume"] <= limit + 1e-9:
                v["orders"].append(o)
                v["total"] = round(v["total"] + o["volume"], 3)
                placed = True
                break
        if not placed:
            unassigned.append(o)
    unassigned = manual + unassigned
    for v in vehicles:
        v["total"] = round(v["total"], 3)
    return {"vehicles": vehicles, "unassigned": unassigned,
            "no_volume": no_volume, "out_of_range": out_of_range}
