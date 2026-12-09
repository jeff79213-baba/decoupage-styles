# -*- coding: utf-8 -*-
"""
鑫鴻運輸 v0 最簡版（桌面視窗）
用法：
  雙擊 啟動v0.bat            → 開啟視窗版
  python app.py --cli 檔1 檔2 → 命令列版（匯入→分區→編排，印結果並存 編排結果.xlsx）
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core

HERE = os.path.dirname(os.path.abspath(__file__))
PARENT = os.path.dirname(HERE)

# ---------------------------------------------------------------- CLI
def run_cli(paths, targets=None):
    orders = []
    for p in paths:
        got = core.import_any(p)
        print(f"[匯入] {os.path.basename(p)}：{len(got)} 筆")
        orders += got
    vehicles = [dict(v) for v in core.DEFAULT_VEHICLES]
    if targets:
        for v, t in zip(vehicles, targets):
            if t:
                v["target"] = t
    result = core.pack_vehicles(orders, vehicles)
    print()
    print(f"總筆數 {len(orders)}｜主集中區 {sum(o['zone']=='主集中區' for o in orders)}筆｜"
          f"順路湊單區 {sum(o['zone']=='順路湊單區' for o in orders)}筆｜"
          f"待人工分區 {sum(o['zone']=='待人工分區' for o in orders)}筆｜"
          f"超範圍 {sum(o['zone']=='超範圍(需專車)' for o in orders)}筆｜"
          f"待補方數 {len(result['no_volume'])}筆")
    print()
    for v in result["vehicles"]:
        cap = v["cap"]; total = v["total"]
        bar = "█" * int(total / cap * 20) if cap else ""
        print(f"🚛 {v['name']}（目標 {v['target']} / 上限 {cap} 方）：{total} 方 ({total/cap*100:.0f}%) {bar}，{len(v['orders'])} 筆")
        for o in v["orders"]:
            print(f"    - [{o['zone']}] {o['name'] or '(缺姓名)'} {o['volume']}方 {o['region_key']} {o['item'][:24]}")
    if result["unassigned"]:
        print(f"\n⚠️ 未編排（車輛目標已滿）{len(result['unassigned'])} 筆：")
        for o in result["unassigned"]:
            print(f"    - [{o['zone']}] {o['name']} {o['volume']}方 {o['region_key']}")
    if result["out_of_range"]:
        print(f"\n🛣️ 超範圍需專車 {len(result['out_of_range'])} 筆：")
        for o in result["out_of_range"]:
            print(f"    - {o['name']} {o['volume']}方 {o['region_key']}（車程約{o['minutes']}分鐘）")
    if result["no_volume"]:
        print(f"\n⚠️ 待補方數（九州檔尚未提供，無法編排）{len(result['no_volume'])} 筆：")
        for o in result["no_volume"]:
            print(f"    - {o['name'] or '(缺姓名)'} [{o['zone']}] {o['region_key']} 品名:{o['item']} 資訊:{o['info'][:30]}")
    out = os.path.join(HERE, "編排結果.xlsx")
    export_excel(orders, result, out)
    print(f"\n已匯出：{out}")
    return orders, result

def export_excel(orders, result, out_path):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "全部訂單(含分區)"
    headers = ["來源", "客戶/姓名", "電話", "縣市區", "分區", "車程(分)", "方數", "方數來源", "件數", "品名", "旗標"]
    ws.append(headers)
    for o in orders:
        ws.append([o["source"], o["name"], ",".join(core.format_phone(p) for p in o["phones"]),
                   o["region_key"], o["zone"], o["minutes"] or "",
                   o["volume"] if o["volume"] is not None else "待補",
                   o["volume_source"], o["packages"] or "", o["item"][:60],
                   " ".join(o["flags"])])
    for v in result["vehicles"]:
        ws2 = wb.create_sheet(v["name"])
        ws2.append([f"{v['name']}  共 {v['total']} / 目標 {v['target']} 方"])
        ws2.append(headers)
        for o in v["orders"]:
            ws2.append([o["source"], o["name"], ",".join(core.format_phone(p) for p in o["phones"]),
                        o["region_key"], o["zone"], o["minutes"] or "", o["volume"],
                        o["volume_source"], o["packages"] or "", o["item"][:60], " ".join(o["flags"])])
    no = sum(len(result[k]) for k in ("unassigned", "no_volume", "out_of_range"))
    if no:
        ws3 = wb.create_sheet("未編排清單")
        ws3.append(headers)
        for o in result["unassigned"] + result["no_volume"] + result["out_of_range"]:
            ws3.append([o["source"], o["name"], ",".join(core.format_phone(p) for p in o["phones"]),
                        o["region_key"], o["zone"], o["minutes"] or "",
                        o["volume"] if o["volume"] is not None else "待補",
                        o["volume_source"], o["packages"] or "", o["item"][:60], " ".join(o["flags"])])
    wb.save(out_path)

# ---------------------------------------------------------------- GUI
def run_gui():
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox

    root = tk.Tk()
    root.title("鑫鴻運輸｜排單 v0 最簡版（匯入→分區→依方數編排）")
    root.geometry("1280x780")

    state = {"orders": []}

    top = tk.Frame(root)
    top.pack(fill="x", padx=8, pady=6)
    tk.Button(top, text="匯入九州檔", command=lambda: load_file(True)).pack(side="left", padx=2)
    tk.Button(top, text="匯入出貨1119自提檔", command=lambda: load_file(False)).pack(side="left", padx=2)
    tk.Button(top, text="重新編排（依方數）", command=repack).pack(side="left", padx=2)
    tk.Button(top, text="匯出編排結果 Excel", command=do_export).pack(side="left", padx=2)

    # 車輛目標設定
    tgt_frame = tk.Frame(root)
    tgt_frame.pack(fill="x", padx=8, pady=2)
    tk.Label(tgt_frame, text="當日目標方數（上限不可超過）：").pack(side="left")
    tgt_vars = {}
    for v in core.DEFAULT_VEHICLES:
        tk.Label(tgt_frame, text=f"{v['name']} 上限{v['cap']}：").pack(side="left")
        var = tk.StringVar(value=str(v["target"]))
        tk.Entry(tgt_frame, textvariable=var, width=5).pack(side="left", padx=(0, 10))
        tgt_vars[v["name"]] = var
    tk.Label(tgt_frame, text="（例：大車A 今天只想跑 8 方就填 8）").pack(side="left")

    status = tk.Label(root, text="請先匯入 Excel（或啟動時自動載入範例檔）", anchor="w")
    status.pack(fill="x", padx=8, pady=2)

    paned = tk.PanedWindow(root, orient="horizontal")
    paned.pack(fill="both", expand=True, padx=8, pady=4)

    left = tk.Frame(paned)
    paned.add(left, stretch="always")
    tk.Label(left, text="全部訂單（自動分區）").pack(anchor="w")
    cols = ("姓名", "電話", "縣市區", "分區", "方數", "品名")
    tree = ttk.Treeview(left, columns=cols, show="headings")
    widths = {"姓名": 110, "電話": 130, "縣市區": 130, "分區": 110, "方數": 60, "品名": 260}
    for c in cols:
        tree.heading(c, text=c)
        tree.column(c, width=widths[c], anchor="w")
    tree.pack(fill="both", expand=True)

    right = tk.Frame(paned, width=380)
    paned.add(right, stretch="never")
    tk.Label(right, text="🚛 車輛編排結果").pack(anchor="w")
    result_text = tk.Text(right, width=52, wrap="word")
    result_text.pack(fill="both", expand=True)

    last_result = {}

    def refresh_table():
        for i in tree.get_children():
            tree.delete(i)
        for o in state["orders"]:
            vol = f"{o['volume']}" if o["volume"] is not None else "待補"
            tree.insert("", "end", values=(o["name"] or "(缺姓名)",
                                            core.format_phone(o["phones"][0]) if o["phones"] else "",
                                            o["region_key"], o["zone"], vol, o["item"][:40]))
        n = len(state["orders"])
        z = {k: sum(o["zone"] == k for o in state["orders"]) for k in ("主集中區", "順路湊單區", "待人工分區", "超範圍(需專車)")}
        status.config(text=f"共 {n} 筆｜主區 {z['主集中區']}｜湊單區 {z['順路湊單區']}｜待人工 {z['待人工分區']}｜超範圍 {z['超範圍(需專車)']}")

    def current_vehicles():
        vs = []
        for v in core.DEFAULT_VEHICLES:
            try:
                t = float(tgt_vars[v["name"]].get())
            except Exception:
                t = v["target"]
            vs.append({"name": v["name"], "cap": v["cap"], "target": min(t, v["cap"])})
        return vs

    def repack():
        if not state["orders"]:
            messagebox.showinfo("提示", "尚未匯入任何訂單")
            return
        res = core.pack_vehicles(state["orders"], current_vehicles())
        last_result["r"] = res
        lines = []
        for v in res["vehicles"]:
            lines.append(f"🚛 {v['name']}：{v['total']} / 目標 {v['target']} 方（{len(v['orders'])} 筆）")
            for o in v["orders"]:
                lines.append(f"  - {o['name']} {o['volume']}方 [{o['zone']}] {o['region_key']}")
            lines.append("")
        lines.append(f"未編排：{len(res['unassigned'])} 筆")
        for o in res["unassigned"]:
            lines.append(f"  - {o['name']} {o['volume']}方 {o['region_key']}")
        lines.append(f"超範圍需專車：{len(res['out_of_range'])} 筆")
        lines.append(f"待補方數：{len(res['no_volume'])} 筆（九州檔）")
        result_text.delete("1.0", "end")
        result_text.insert("1.0", "\n".join(lines))

    def do_export():
        if not state["orders"]:
            messagebox.showinfo("提示", "尚未匯入任何訂單")
            return
        if "r" not in last_result:
            repack()
        path = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile="編排結果.xlsx",
                                            filetypes=[("Excel", "*.xlsx")])
        if path:
            export_excel(state["orders"], last_result["r"], path)
            messagebox.showinfo("完成", f"已匯出：\n{path}")

    def load_file(is_jiuzhou):
        path = filedialog.askopenfilename(filetypes=[("Excel", "*.xlsx *.xls")])
        if not path:
            return
        try:
            got = core.import_jiuzhou(path) if is_jiuzhou else core.import_chuhuo1119(path)
        except Exception as e:
            messagebox.showerror("匯入失敗", str(e))
            return
        state["orders"] += got
        refresh_table()
        repack()

    # 啟動自動載入資料夾內兩份範例檔（若存在）
    for cand, fn in [("12-4九州发货明细.xlsx", core.import_jiuzhou), ("出貨1119自提.xlsx", core.import_chuhuo1119)]:
        p = os.path.join(PARENT, cand)
        if os.path.exists(p):
            try:
                state["orders"] += fn(p)
            except Exception:
                pass
    if state["orders"]:
        refresh_table()
        repack()

    root.mainloop()

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        files = sys.argv[2:] or [os.path.join(PARENT, "12-4九州发货明细.xlsx"),
                                  os.path.join(PARENT, "出貨1119自提.xlsx")]
        run_cli(files)
    else:
        run_gui()
