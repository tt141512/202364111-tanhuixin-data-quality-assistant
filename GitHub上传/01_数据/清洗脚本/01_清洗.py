# -*- coding: utf-8 -*-
# 作者：谭惠馨（学号 202364111）｜《人工智能工具应用实践》期末大作业 题目A
"""
01_清洗.py — 数据资产盘点（题目A）数据清洗脚本
功能：
  1) 读取 01_数据/原始数据 下的原始 CSV（只读，不修改原始文件）；
  2) 统一日期格式为 YYYY-MM-DD（含 dd/mm/yyyy、YYYY年MM月DD日 等 5 种写法）；
  3) 统一文本首尾空格，生成渠道清洗列与 v2 渠道映射列；
  4) 标记重复行（orders 以 order_id+line_no 为业务键，仅删除完全重复的多余行）；
  5) 输出清洗后数据到 01_数据/清洗后数据/，保留原始标识列与行号便于回溯。
运行：python 01_清洗.py
"""
import re
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
RAW = HERE.parent / "原始数据"
OUT = HERE.parent / "清洗后数据"
OUT.mkdir(parents=True, exist_ok=True)

DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y年%m月%d日")


def parse_date_str(s: str):
    """把 5 种日期写法统一解析为 Timestamp；无法解析返回 NaT。"""
    s = str(s).strip()
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", s):
        # 源表中斜杠日期均为 dd/mm/yyyy（例：26/10/2025、29/06/1965，日>12 可证）
        return pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")
    for fmt in DATE_FORMATS:
        try:
            return pd.to_datetime(s, format=fmt)
        except (ValueError, TypeError):
            continue
    return pd.NaT


def norm_date(series: pd.Series) -> pd.Series:
    return series.map(parse_date_str).dt.strftime("%Y-%m-%d")


def read_csv(name: str) -> pd.DataFrame:
    return pd.read_csv(RAW / name, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def main():
    # ---------- orders（v1 原始口径） ----------
    o = read_csv("orders.csv")
    o.insert(0, "源表行号", range(2, len(o) + 2))  # CSV 物理行号（含表头，首条数据为第 2 行）
    o["order_date_std"] = norm_date(o["order_date"])
    o["created_at_std"] = norm_date(o["created_at"])
    o["channel_trim"] = o["channel"].str.strip()
    o["calc_pay_amount"] = (
        pd.to_numeric(o["quantity"], errors="coerce")
        * pd.to_numeric(o["unit_price"], errors="coerce")
        * (1 - pd.to_numeric(o["discount_rate"], errors="coerce"))
    ).round(2)
    o["pay_diff"] = (pd.to_numeric(o["pay_amount"], errors="coerce") - o["calc_pay_amount"]).round(2)
    o["重复标记"] = o.duplicated(subset=["order_id", "line_no"], keep="first").map({True: "重复-删除", False: "保留"})
    # 清洗后数据：删除完全重复的多余行，其余仅补充标准化列，不改动业务值
    o_clean = o[o["重复标记"] == "保留"].copy()
    o_clean.to_csv(OUT / "orders_clean_v1.csv", index=False, encoding="utf-8-sig")
    o.to_csv(OUT / "orders_with_flags_v1.csv", index=False, encoding="utf-8-sig")

    # ---------- orders（v2：渠道枚举按 channel_map 映射） ----------
    cmap = read_csv("channel_map.csv")
    mapping = dict(zip(cmap["旧值"], cmap["新值"]))
    o2 = o.copy()
    o2["channel_v2"] = o2["channel"].map(mapping).fillna(o2["channel"].str.strip())
    o2["channel_mapped_flag"] = o2["channel"].isin(mapping.keys()).map({True: "已映射", False: "未覆盖"})
    o2_clean = o2[o2["重复标记"] == "保留"].copy()
    o2_clean.to_csv(OUT / "orders_clean_v2.csv", index=False, encoding="utf-8-sig")

    # ---------- customers v1 ----------
    c = read_csv("customers.csv")
    c.insert(0, "源表行号", range(2, len(c) + 2))
    c["register_date_std"] = norm_date(c["register_date"])
    c["birthday_std"] = norm_date(c["birthday"])
    c["phone_valid"] = c["phone"].str.strip().str.match(r"^1\d{10}$").map({True: "是", False: "否"})
    c["email_valid"] = (c["email"].str.strip().str.contains("@", regex=False)).map({True: "是", False: "否"})
    c.to_csv(OUT / "customers_clean_v1.csv", index=False, encoding="utf-8-sig")

    # ---------- customers v2（新增 is_blacklist、prefer_channel） ----------
    c2 = read_csv("customers_v2.csv")
    c2.insert(0, "源表行号", range(2, len(c2) + 2))
    c2["register_date_std"] = norm_date(c2["register_date"])
    c2["birthday_std"] = norm_date(c2["birthday"])
    c2["prefer_channel_blank"] = c2["prefer_channel"].str.strip().eq("").map({True: "是", False: "否"})
    c2.to_csv(OUT / "customers_clean_v2.csv", index=False, encoding="utf-8-sig")

    # ---------- products ----------
    p = read_csv("products.csv")
    p.insert(0, "源表行号", range(2, len(p) + 2))
    cat_map = {
        "家电": "家用电器", "Home Appliance": "家用电器",
        "Kitchen": "厨房用品", "Food & Beverage": "食品饮料",
        "Personal Care": "个护清洁", "Home Textile": "家居纺织",
        "Digital": "数码配件", "Sports": "运动户外", "Stationery": "文具办公",
    }
    p["category_clean"] = p["category"].str.strip().replace(cat_map)
    p.to_csv(OUT / "products_clean.csv", index=False, encoding="utf-8-sig")

    # ---------- refunds（v2 新增表） ----------
    r = read_csv("refunds.csv")
    r.insert(0, "源表行号", range(2, len(r) + 2))
    r["refund_date_std"] = norm_date(r["refund_date"])
    key_order = set(o["order_id"] + "#" + o["line_no"])
    r["link_status"] = (r["order_id"] + "#" + r["line_no"]).isin(key_order).map({True: "已关联", False: "孤儿-未关联"})
    # 带出原订单行的实付金额、下单日期、订单状态，便于核对退款金额与日期
    ref = o.loc[o["重复标记"] == "保留", ["order_id", "line_no", "order_date_std", "pay_amount", "order_status"]].rename(
        columns={"order_date_std": "原订单日期_std", "pay_amount": "原订单实付", "order_status": "原订单状态"})
    r = r.merge(ref, on=["order_id", "line_no"], how="left")
    r["refund_over_pay"] = (pd.to_numeric(r["refund_amount"], errors="coerce")
                            > pd.to_numeric(r["原订单实付"], errors="coerce")).map({True: "是", False: "否"})
    r.to_csv(OUT / "refunds_clean_v2.csv", index=False, encoding="utf-8-sig")

    print("清洗完成：")
    for fn in sorted(OUT.glob("*.csv")):
        print(f"  {fn.name}: {len(pd.read_csv(fn))} 行")


if __name__ == "__main__":
    main()
