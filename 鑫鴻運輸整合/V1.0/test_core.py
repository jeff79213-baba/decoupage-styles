# -*- coding: utf-8 -*-
"""V1.0 核心邏輯自動測試：python test_core.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core

fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  {extra}" if extra and not cond else ""))
    if not cond:
        fails.append(name)

# 電話補0
check("電話9碼補0", core.normalize_phone("912345678") == "0912345678")
check("電話+886轉換", core.normalize_phone("+886912345678") == "0912345678")
check("電話原10碼不動", core.normalize_phone("0983800293") == "0983800293")
check("多支電話拆分", core.extract_phones("988032407\n0958989716") == ["0988032407", "0958989716"])

# cm 方數估算
v, dim = core.estimate_volume_cm("210*85*70cm【三人位】")
check("cm三維估算1.25方", v == 1.25, str(v))
v2, _ = core.estimate_volume_cm("150*190cm單床")
check("cm二維回待補", v2 is None)

# 地址清洗與分區
c = core.clean_address("臺南市東區台南市東區莊敬路117號7樓")
check("縣市重複清洗", c.startswith("台南市東區莊敬路"), c)
check("南區可解析", core.parse_region("台中市南區仁義街86號")[2] == "台中市南區")
check("后里主區", core.classify_zone("台中市后里區") == ("主集中區", 5))
check("南屯湊單區", core.classify_zone("台中市南屯區")[0] == "順路湊單區")
check("台南超範圍", core.classify_zone("台南市東區")[0] == "超範圍(需專車)")

# 車輛編排：目標/上限、待人工不塞車、超範圍不塞車
def mk(name, vol, zone):
    return core.finish_order(core.new_order(name=name, volume=vol, address="台中市后里區中和街1號" if zone == "主集中區" else "台南市東區永福路1號"))

# 直接用 pool 規則驗證（構造 zone）
orders = []
o1 = core.new_order(name="主區大件", volume=14.0); o1["zone"] = "主集中區"; orders.append(o1)
o2 = core.new_order(name="主區小件", volume=2.0); o2["zone"] = "主集中區"; orders.append(o2)
o3 = core.new_order(name="台南件", volume=3.0); o3["zone"] = "超範圍(需專車)"; orders.append(o3)
o4 = core.new_order(name="待人工件", volume=1.0); o4["zone"] = "待人工分區"; orders.append(o4)
o5 = core.new_order(name="無方數件", volume=None); o5["zone"] = "主集中區"; orders.append(o5)
r = core.pack_vehicles(orders, [{"name": "A", "cap": 15.0, "target": 15.0}])
check("A車只裝主區件", [o["name"] for o in r["vehicles"][0]["orders"]] == ["主區大件"], str([o["name"] for o in r["vehicles"][0]["orders"]]))
check("小件塞不下未編排", any(o["name"] == "主區小件" for o in r["unassigned"]))
check("台南件列超範圍", any(o["name"] == "台南件" for o in r["out_of_range"]))
check("待人工列未編排", any(o["name"] == "待人工件" for o in r["unassigned"]))
check("無方數列待補", any(o["name"] == "無方數件" for o in r["no_volume"]))
check("不超目標", r["vehicles"][0]["total"] <= 15.0)

print()
print("結果：" + ("全部通過 ✅" if not fails else f"失敗 {len(fails)} 項：{fails}"))
sys.exit(1 if fails else 0)
