# -*- coding: utf-8 -*-
# 作者：谭惠馨（学号 202364111）｜《人工智能工具应用实践》期末大作业 题目A
"""
02_巡检引擎.py — 数据资产目录与质量巡检引擎（v1 / v2 双版本）
功能：
  1) 对 orders / customers / products 三张原始表执行 26 条 v1 质量规则；
  2) 按变更单 CR-A-01 装载 refunds、customers_v2、channel_map，执行 v2 规则（共 39 条）；
  3) 规则覆盖 完整性/唯一性/有效性/一致性/参照完整性/及时性 六个维度；
  4) 输出规则清单、命中明细、按表/按维度质量分、权重敏感性、v1/v2 差异；
  5) 输出退款孤儿、超付、日期异常及订单退款状态不一致等核查清单。
运行：python 02_巡检引擎.py
"""
from pathlib import Path
import re
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RAW = ROOT / "01_数据" / "原始数据"
OUT = ROOT / "02_分析" / "中间结果"
OUT.mkdir(parents=True, exist_ok=True)

BASE_DATE = pd.Timestamp("2026-12-01")
STORE_CODES = {"S01", "S02", "S03", "S04", "S05", "S06"}
CANON_CHANNEL = {"线上", "线下", "小程序", "电商"}
CANON_CATEGORY = {"家用电器", "厨房用品", "个护清洁", "食品饮料", "数码配件", "家居纺织", "运动户外", "文具办公"}
REFUND_REASON = {"七天无理由", "质量问题", "发错货", "其他"}
DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y年%m月%d日")
DIM_ORDER = ["完整性", "唯一性", "有效性", "一致性", "参照完整性", "及时性"]
WEIGHTS = {"完整性": 25, "唯一性": 15, "有效性": 20, "一致性": 20, "参照完整性": 10, "及时性": 10}
TABLE_ORDER = ["orders", "customers", "products", "refunds"]
TABLE_CN = {"orders": "订单表 orders", "customers": "客户表 customers", "products": "商品表 products", "refunds": "退款表 refunds"}
TOL = 0.02


def parse_date_str(s):
    s = str(s).strip()
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", s):
        return pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")
    for fmt in DATE_FORMATS:
        try:
            return pd.to_datetime(s, format=fmt)
        except (ValueError, TypeError):
            continue
    return pd.NaT


def read_raw(name):
    df = pd.read_csv(RAW / name, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.insert(0, "源表行号", range(2, len(df) + 2))
    return df


# ======================= 载入与派生列 =======================
o = read_raw("orders.csv")
c = read_raw("customers.csv")
p = read_raw("products.csv")
r = read_raw("refunds.csv")
c2 = read_raw("customers_v2.csv")
cmap = pd.read_csv(RAW / "channel_map.csv", dtype=str, encoding="utf-8-sig")
mapping = dict(zip(cmap["旧值"], cmap["新值"]))

for df, cols in [(o, ["quantity", "unit_price", "discount_rate", "pay_amount", "cost_amount"])]:
    for col in cols:
        df[col + "_n"] = pd.to_numeric(df[col], errors="coerce")
o["od"] = o["order_date"].map(parse_date_str)
o["cd"] = pd.to_datetime(o["created_at"], errors="coerce")
o["calc_pay"] = (o["quantity_n"] * o["unit_price_n"] * (1 - o["discount_rate_n"])).round(2)
o["pay_diff"] = (o["pay_amount_n"] - o["calc_pay"]).abs()
o["channel_map_v2"] = o["channel"].map(mapping).fillna(o["channel"].str.strip())
o["store_blank"] = o["store_id"].str.strip().eq("")

c["reg_dt"] = c["register_date"].map(parse_date_str)
c["birth_dt"] = c["birthday"].map(parse_date_str)

p["cost_price_n"] = pd.to_numeric(p["cost_price"], errors="coerce")
p["unit_price_n"] = pd.to_numeric(p["unit_price"], errors="coerce")
cat_clean = p["category"].str.strip().replace({
    "家电": "家用电器", "Home Appliance": "家用电器", "Kitchen": "厨房用品", "Food & Beverage": "食品饮料",
    "Personal Care": "个护清洁", "Home Textile": "家居纺织", "Digital": "数码配件", "Sports": "运动户外", "Stationery": "文具办公"})
p["category_clean"] = cat_clean

r["refund_n"] = pd.to_numeric(r["refund_amount"], errors="coerce")
r["refund_dt"] = r["refund_date"].map(parse_date_str)
o_key = set((o["order_id"] + "#" + o["line_no"]))
o_dedup = o.drop_duplicates(subset=["order_id", "line_no"], keep="first").copy()
o_dedup["order_key"] = o_dedup["order_id"] + "#" + o_dedup["line_no"]
o_dedup["od_std"] = o_dedup["od"].dt.strftime("%Y-%m-%d")
ref_map = o_dedup.set_index("order_key")[["od_std", "pay_amount", "order_status"]]
r["key"] = r["order_id"] + "#" + r["line_no"]
r["linked"] = r["key"].isin(o_key)
r = r.join(ref_map, on="key")
r["refund_dt_gt_base"] = r["refund_dt"] > BASE_DATE
# 同一订单行累计退款
cum = r[r["linked"]].groupby("key")["refund_n"].sum()
r["cum_refund"] = r["key"].map(cum)
r["cum_over_pay"] = r["linked"] & (r["cum_refund"] > pd.to_numeric(r["pay_amount"], errors="coerce"))

# 成本勾稽（订单行 -> 商品成本价 × 数量）
o_p = o.merge(p[["product_id", "cost_price_n"]], on="product_id", how="left")
o_p.index = o.index

# ======================= 规则定义 =======================
rules = []          # 元数据
hits_v1 = {}        # rid -> boolean Series（对应基础表）
hits_v2 = {}
detail_rows = []


def reg(rid, name, dim, table, fields, version, condition, threshold, severity, scored, note=""):
    rules.append(dict(规则编号=rid, 规则名称=name, 质量维度=dim, 适用表=table, 检查字段=fields,
                      生效版本=version, 判定条件=condition, 阈值或参数=threshold, 严重级别=severity,
                      是否计分=scored, 口径说明=note))


def record(rid, table, mask, field, value_series, evidence_series, version):
    df = {"orders": o, "customers": c, "products": p, "refunds": r}[table]
    sub = df.loc[mask.fillna(False)].copy()
    if len(sub) == 0:
        return
    if table == "orders":
        loc = "行" + sub["源表行号"].astype(str) + " | " + sub["order_id"] + "#" + sub["line_no"]
    elif table == "customers":
        loc = "行" + sub["源表行号"].astype(str) + " | " + sub["customer_id"]
    elif table == "products":
        loc = "行" + sub["源表行号"].astype(str) + " | " + sub["product_id"]
    else:
        loc = "行" + sub["源表行号"].astype(str) + " | " + sub["refund_id"]
    ev = evidence_series.loc[mask.fillna(False)] if evidence_series is not None else ""
    val = value_series.loc[mask.fillna(False)] if value_series is not None else ""
    d = pd.DataFrame({
        "版本": version, "规则编号": rid, "表": table, "源表行号": sub["源表行号"].values,
        "定位": loc.values, "字段": field,
        "原值": val.values if hasattr(val, "values") else [val] * len(sub),
        "证据说明": ev.values if hasattr(ev, "values") else [ev] * len(sub),
    })
    detail_rows.append(d)


# ---------- 完整性 ----------
reg("R01", "订单客户编号非空", "完整性", "orders", "customer_id", "v1+",
    "customer_id 去空格后为空", "空串即命中", "中", "是", "客户维度分析的归属键，缺失则订单无法归因到客户")
reg("R02", "订单成本金额非空", "完整性", "orders", "cost_amount", "v1+",
    "cost_amount 去空格后为空", "空串即命中", "中", "是", "毛利分析依赖成本金额；空值不等同 0")
reg("R03", "客户手机号非空", "完整性", "customers", "phone", "v1+",
    "phone 去空格后为空", "空串即命中", "中", "是", "CRM 触达与客服核验关键字段")

# ---------- 唯一性 ----------
reg("R04", "订单行业务键唯一", "唯一性", "orders", "order_id+line_no", "v1+",
    "按 order_id+line_no 排序后，完全相同的多余行（保留首次出现）", "keep=first", "高", "是",
    "order_id 可重复（多行订单），必须用 order_id+line_no 复合键")
reg("R05", "商品主键唯一", "唯一性", "products", "product_id", "v1+",
    "product_id 重复出现（保留首次）", "keep=first", "高", "是", "商品主键")
reg("R06", "客户主键唯一", "唯一性", "customers", "customer_id", "v1+",
    "customer_id 重复出现（保留首次）", "keep=first", "高", "是", "客户主键")

# ---------- 有效性 ----------
reg("R07", "折扣率取值有效", "有效性", "orders", "discount_rate", "v1+",
    "discount_rate < 0 或 > 1", "[0,1]", "高", "是", "1.5 表示折扣率 150%，超出业务合理区间")
reg("R08", "购买数量为正整数", "有效性", "orders", "quantity", "v1+",
    "quantity <= 0", ">0", "高", "是", "0 或负数数量不具备业务含义")
reg("R09", "成交单价为正数", "有效性", "orders", "unit_price", "v1+",
    "unit_price <= 0", ">0", "高", "是", "0 元或负单价疑似录入错误/冲红，需业务复核")
reg("R10", "实付金额非负", "有效性", "orders", "pay_amount", "v1+",
    "pay_amount < 0", ">=0", "高", "是", "实付为负仅应出现在冲正单，当前无冲正标识，按异常登记")
reg("R11", "销售渠道取值规范", "有效性", "orders", "channel", "v1+",
    "channel 原始字符串不在标准集合 {线上,线下,小程序,电商} 中（区分大小写与首尾空格）", "精确匹配", "中", "是",
    "v1 命中 1587；v2 经 channel_map 映射后命中 0，属口径统一而非问题消失")
reg("R12", "下单日期格式规范", "有效性", "orders", "order_date", "v1+",
    "order_date 不匹配 YYYY-MM-DD", "正则 ^\\d{4}-\\d{2}-\\d{2}$", "低", "是", "格式问题，可在清洗阶段无损转换")
reg("R13", "客户注册日期格式规范", "有效性", "customers", "register_date", "v1+",
    "register_date 不匹配 YYYY-MM-DD", "正则 ^\\d{4}-\\d{2}-\\d{2}$", "低", "是", "")
reg("R14", "客户生日格式规范", "有效性", "customers", "birthday", "v1+",
    "birthday 不匹配 YYYY-MM-DD", "正则 ^\\d{4}-\\d{2}-\\d{2}$", "低", "是", "")
reg("R15", "手机号格式有效", "有效性", "customers", "phone", "v1+",
    "phone 非空且不匹配 ^1\\d{10}$", "11 位、以 1 开头", "中", "是", "空值归完整性 R03，本条只查非空值")
reg("R16", "邮箱格式有效", "有效性", "customers", "email", "v1+",
    "email 非空且不包含 @", "含 @", "低", "是", "空值不在本条重复计分")
reg("R17", "商品品类取值规范", "有效性", "products", "category", "v1+",
    "category 原始值不在 8 个标准品类中（含英文别名、尾部空格）", "8 个标准品类", "中", "是",
    "34 条不规范写法可 100% 映射到标准 8 品类")

# ---------- 一致性 ----------
reg("R18", "实付金额与数量单价折扣勾稽", "一致性", "orders", "pay_amount", "v1+",
    "在 quantity>0、discount_rate∈[0,1]、unit_price>=0、pay_amount>=0 的可比行中，|pay_amount - round(quantity×unit_price×(1-discount_rate),2)| > 0.02",
    "绝对误差 ≤ 0.02 元", "高", "是", "先排除已由 R07/R08 判为无效的输入，避免同一行跨维度重复归因；有效输入 24,938 行")
reg("R19", "成本金额与商品成本价勾稽", "一致性", "orders", "cost_amount", "v1+",
    "cost_amount 非空且商品可关联时，|cost_amount - cost_price×quantity| > 0.02", "绝对误差 ≤ 0.02 元", "中", "是",
    "结果为 0 命中，说明系统按 cost_price×quantity 自动生成；空值由 R02 负责")
# 线下订单必须有门店
line_offline = o["channel"].str.strip().eq("线下")
reg("R20", "线下订单必须填写门店", "一致性", "orders", "store_id", "v1+",
    "channel 去空格后为「线下」且 store_id 为空", "业务约束", "中", "是", "结果 0 命中，说明线下订单均带门店")
reg("R21", "下单日期不得晚于创建时间", "一致性", "orders", "order_date,created_at", "v1+",
    "order_date 解析值 > created_at 解析值（时间倒挂）", "order_date ≤ created_at", "高", "是",
    "282 条均表现为 order_date 比 created_at 晚 2 天，疑似跨时区或补录错误")

# ---------- 参照完整性 ----------
reg("R22", "订单客户编号可关联客户表", "参照完整性", "orders", "customer_id", "v1+",
    "customer_id 非空且不存在于 customers.customer_id", "内连接外键", "高", "是",
    "空值由 R01 负责，不重复计入参照完整性；孤儿值 C99999")
reg("R23", "订单商品编号可关联商品表", "参照完整性", "orders", "product_id", "v1+",
    "product_id 不存在于 products.product_id", "内连接外键", "高", "是", "孤儿值 P9999")
reg("R24", "门店编号可关联门店字典", "参照完整性", "orders", "store_id", "v1+",
    "store_id 非空且不在 {S01..S06}", "门店字典", "高", "是", "S99 为非字典门店；仅线上/线下混合渠道出现")

# ---------- 及时性 ----------
reg("R25", "订单业务日期不晚于基准日", "及时性", "orders", "order_date,created_at", "v1+",
    "order_date > 2026-12-01 或 created_at > 2026-12-01 23:59:59", "基准日 2026-12-01", "中", "是",
    "未来日期 195 条，order_date 与 created_at 同时越界，且两列一致")
reg("R26", "客户注册日期不晚于基准日", "及时性", "customers", "register_date", "v1+",
    "register_date 解析值 > 2026-12-01", "基准日 2026-12-01", "低", "是", "结果 0 命中")

# ---------- 分配 mask（v1） ----------
masks_v1 = {
    "R01": o["customer_id"].str.strip().eq(""),
    "R02": o["cost_amount"].str.strip().eq(""),
    "R03": c["phone"].str.strip().eq(""),
    "R04": o.duplicated(subset=["order_id", "line_no"], keep="first"),
    "R05": p["product_id"].duplicated(keep="first"),
    "R06": c["customer_id"].duplicated(keep="first"),
    "R07": (o["discount_rate_n"] < 0) | (o["discount_rate_n"] > 1),
    "R08": o["quantity_n"] <= 0,
    "R09": o["unit_price_n"] <= 0,
    "R10": o["pay_amount_n"] < 0,
    "R11": ~o["channel"].isin(CANON_CHANNEL),
    "R12": ~o["order_date"].str.match(r"^\d{4}-\d{2}-\d{2}$"),
    "R13": ~c["register_date"].str.match(r"^\d{4}-\d{2}-\d{2}$"),
    "R14": ~c["birthday"].str.match(r"^\d{4}-\d{2}-\d{2}$"),
    "R15": c["phone"].str.strip().ne("") & ~c["phone"].str.strip().str.match(r"^1\d{10}$"),
    "R16": c["email"].str.strip().ne("") & ~c["email"].str.contains("@", regex=False),
    "R17": ~p["category"].isin(CANON_CATEGORY),
    "R18": (o["quantity_n"] > 0) & o["discount_rate_n"].between(0, 1) & (o["unit_price_n"] >= 0)
           & (o["pay_amount_n"] >= 0) & (o["pay_diff"] > TOL),
    "R19": o["cost_amount"].str.strip().ne("") & o_p["cost_price_n"].notna()
           & ((o["cost_amount_n"] - o_p["cost_price_n"] * o["quantity_n"]).abs() > TOL),
    "R20": line_offline & o["store_blank"],
    "R21": o["od"].notna() & o["cd"].notna() & (o["od"].dt.normalize() > o["cd"].dt.normalize()),
    "R22": o["customer_id"].str.strip().ne("") & ~o["customer_id"].isin(set(c["customer_id"])),
    "R23": ~o["product_id"].isin(set(p["product_id"])),
    "R24": o["store_id"].str.strip().ne("") & ~o["store_id"].str.strip().isin(STORE_CODES),
    "R25": (o["od"] > BASE_DATE) | (o["cd"] > BASE_DATE + pd.Timedelta(hours=23, minutes=59, seconds=59)),
    "R26": c["reg_dt"] > BASE_DATE,
}

# 证据列（字段原值 + 命中原因）
evidence = {
    "R01": ("customer_id", o["customer_id"], "customer_id 为空串"),
    "R02": ("cost_amount", o["cost_amount"], "cost_amount 为空串"),
    "R03": ("phone", c["phone"], "phone 为空串"),
    "R04": ("order_id#line_no", o["order_id"] + "#" + o["line_no"], "该(order_id,line_no)重复，保留首次出现，本行为多余记录"),
    "R05": ("product_id", p["product_id"], "product_id 重复"),
    "R06": ("customer_id", c["customer_id"], "customer_id 重复"),
    "R07": ("discount_rate", o["discount_rate"], "折扣率超出[0,1]"),
    "R08": ("quantity", o["quantity"], "数量 <= 0"),
    "R09": ("unit_price", o["unit_price"], "成交单价 <= 0"),
    "R10": ("pay_amount", o["pay_amount"], "实付金额 < 0"),
    "R11": ("channel", o["channel"], "渠道原始写法不在标准集合"),
    "R12": ("order_date", o["order_date"], "日期非 YYYY-MM-DD 写法"),
    "R13": ("register_date", c["register_date"], "日期非 YYYY-MM-DD 写法"),
    "R14": ("birthday", c["birthday"], "日期非 YYYY-MM-DD 写法"),
    "R15": ("phone", c["phone"], "手机号不是 11 位 1 开头"),
    "R16": ("email", c["email"], "邮箱含 @（格式异常）"),
    "R17": ("category", p["category"], "品类含英文别名或尾部空格"),
    "R18": ("pay_amount", o["pay_amount"], "实付与计算值差额=" + o["pay_diff"].round(2).astype(str)),
    "R19": ("cost_amount", o["cost_amount"], "成本金额与 cost_price*quantity 不一致"),
    "R20": ("store_id", o["store_id"], "线下订单 store_id 为空"),
    "R21": ("order_date/created_at", o["order_date"] + " / " + o["created_at"], "order_date 晚于 created_at"),
    "R22": ("customer_id", o["customer_id"], "customer_id 不在客户表"),
    "R23": ("product_id", o["product_id"], "product_id 不在商品表"),
    "R24": ("store_id", o["store_id"], "store_id 不在门店字典 S01-S06"),
    "R25": ("order_date/created_at", o["order_date"] + " / " + o["created_at"], "业务日期晚于基准日 2026-12-01"),
    "R26": ("register_date", c["register_date"], "注册日期晚于基准日"),
}
rule_table = {r["规则编号"]: r["适用表"] for r in rules}

for rid, mask in masks_v1.items():
    mask = mask.fillna(False)
    hits_v1[rid] = mask
    fld, vals, ev = evidence[rid]
    record(rid, rule_table[rid], mask, fld, vals, pd.Series(ev, index=vals.index), "v1")
    v2_mask = mask
    if rid == "R11":
        # v2：按 channel_map 映射后的渠道参与判定
        v2_mask = ~o["channel_map_v2"].isin(CANON_CHANNEL)
    hits_v2[rid] = v2_mask.fillna(False)
    record(rid, rule_table[rid], v2_mask.fillna(False), fld, vals, pd.Series(ev, index=vals.index), "v2")

# ---------- v2 新增规则 ----------
# R27 退款可关联订单行
reg("R27", "退款记录可关联订单行", "参照完整性", "refunds", "order_id+line_no", "v2",
    "refund 的 order_id+line_no 不存在于订单表（去重后）", "复合外键", "高", "是", "15 条孤儿退款，须挂起并回溯源单")
reg("R28", "退款流水号唯一", "唯一性", "refunds", "refund_id", "v2",
    "refund_id 重复出现（保留首次）", "keep=first", "高", "是", "退款主键")
reg("R29", "退款金额为正数", "有效性", "refunds", "refund_amount", "v2",
    "refund_amount <= 0", ">0", "高", "是", "负数/0 元退款疑似冲正或录入错误，需业务确认")
reg("R30", "单笔退款不超过原订单行实付", "一致性", "refunds", "refund_amount,pay_amount", "v2",
    "已关联订单行且 refund_amount > 对应 pay_amount", "refund ≤ pay_amount", "高", "是", "防止超额退款")
reg("R31", "退款日期不早于原订单日期", "一致性", "refunds", "refund_date,order_date", "v2",
    "已关联且 refund_date < 原订单 order_date", "refund_date ≥ order_date", "中", "是", "时间倒挂")
reg("R32", "退款日期不晚于基准日", "及时性", "refunds", "refund_date", "v2",
    "refund_date > 2026-12-01", "基准日 2026-12-01", "中", "是", "未来日期退款 12 条")
reg("R33", "退款原因取值规范", "有效性", "refunds", "refund_reason", "v2",
    "refund_reason 不在 {七天无理由,质量问题,发错货,其他}", "4 个枚举值", "低", "是", "")
reg("R34", "同一订单行累计退款不超过实付", "一致性", "refunds", "refund_amount", "v2",
    "按 order_id+line_no 汇总 refund_amount 后 > 对应订单行 pay_amount", "累计退款 ≤ pay_amount", "高", "是",
    "允许同一订单行分次部分退款；按订单行累计判断")
reg("R35", "黑名单标记非空且取值有效", "有效性", "customers", "is_blacklist", "v2",
    "is_blacklist 为空或不在 {是,否}", "{是,否}", "中", "是", "v2 新增字段；取值分布：是 68、否 2432")
reg("R36", "偏好渠道非空", "完整性", "customers", "prefer_channel", "v2",
    "prefer_channel 去空格后为空", "空串即命中", "低", "是",
    "v2 新增字段，898 条为空（35.92%）；是否必填需业务确认，暂按低严重度计分")
reg("R37", "偏好渠道取值规范", "有效性", "customers", "prefer_channel", "v2",
    "prefer_channel 非空且不在 {线上,线下,小程序,电商}", "4 个枚举值", "低", "是", "非空值 0 条非法")
reg("R38", "订单状态与退款记录一致性（待确认）", "一致性", "refunds", "order_status", "v2",
    "已关联订单行且原订单 order_status != 已退款", "状态一致", "中", "否",
    "不计入质量分：退款表可能仅覆盖部分时间段/样本，200 条退款 vs 2030 条已退款订单，口径须澄清单确认")
reg("R39", "渠道映射表覆盖全部历史取值", "有效性", "orders", "channel", "v2",
    "orders.channel 原始值不在 channel_map.旧值 集合中", "映射表全覆盖", "低", "是",
    "验证映射完整性：7 种原始写法全部被 7 行映射覆盖，映射后无旧值")

rule_table.update({r["规则编号"]: r["适用表"] for r in rules})
masks_v2_new = {
    "R27": ~r["linked"],
    "R28": r["refund_id"].duplicated(keep="first"),
    "R29": r["refund_n"] <= 0,
    "R30": r["linked"] & (r["refund_n"] > pd.to_numeric(r["pay_amount"], errors="coerce")),
    "R31": r["linked"] & (r["refund_dt"] < pd.to_datetime(r["od_std"], errors="coerce")),
    "R32": r["refund_dt"] > BASE_DATE,
    "R33": ~r["refund_reason"].isin(REFUND_REASON),
    "R34": r["cum_over_pay"].fillna(False),
    "R35": c2["is_blacklist"].str.strip().eq("") | ~c2["is_blacklist"].str.strip().isin({"是", "否"}),
    "R36": c2["prefer_channel"].str.strip().eq(""),
    "R37": c2["prefer_channel"].str.strip().ne("") & ~c2["prefer_channel"].str.strip().isin(CANON_CHANNEL),
    "R38": r["linked"] & (r["order_status"].fillna("") != "已退款"),
    "R39": ~o["channel"].isin(mapping.keys()),
}
ev2 = {
    "R27": ("order_id#line_no", r["key"], "订单表中不存在该订单行（孤儿退款）"),
    "R28": ("refund_id", r["refund_id"], "refund_id 重复"),
    "R29": ("refund_amount", r["refund_amount"], "退款金额 <= 0"),
    "R30": ("refund_amount", r["refund_amount"], "退款金额 > 原订单实付 " + r["pay_amount"].fillna("").astype(str)),
    "R31": ("refund_date", r["refund_date"] + " < 订单日期 " + r["od_std"].fillna(""), "退款日期早于下单日期"),
    "R32": ("refund_date", r["refund_date"], "退款日期晚于基准日 2026-12-01"),
    "R33": ("refund_reason", r["refund_reason"], "退款原因不在枚举集合"),
    "R34": ("refund_amount", r["refund_amount"], "同订单行累计退款 " + r["cum_refund"].fillna(0).round(2).astype(str) + " > 实付 " + r["pay_amount"].fillna("").astype(str)),
    "R35": ("is_blacklist", c2["is_blacklist"], "黑名单标记为空或非法"),
    "R36": ("prefer_channel", c2["prefer_channel"], "偏好渠道为空"),
    "R37": ("prefer_channel", c2["prefer_channel"], "偏好渠道不在 4 个标准渠道中"),
    "R38": ("order_status", r["order_status"].fillna(""), "已关联退款但原订单状态非「已退款」"),
    "R39": ("channel", o["channel"], "渠道原始值未被映射表覆盖"),
}
for rid, mask in masks_v2_new.items():
    mask = mask.fillna(False)
    hits_v2[rid] = mask
    fld, vals, ev = ev2[rid]
    tbl = rule_table[rid]
    # customers 表规则用 c2 定位
    if tbl == "customers":
        tmp = c2.copy()
        tmp["源表行号"] = range(2, len(tmp) + 2)
        sub = tmp.loc[mask.values]
        if len(sub):
            detail_rows.append(pd.DataFrame({
                "版本": "v2", "规则编号": rid, "表": tbl, "源表行号": sub["源表行号"].values,
                "定位": ("行" + sub["源表行号"].astype(str) + " | " + sub["customer_id"]).values,
                "字段": fld, "原值": sub[fld].values, "证据说明": ev if isinstance(ev, str) else ev.loc[mask.values].values,
            }))
    else:
        record(rid, tbl, mask, fld, vals, pd.Series(ev, index=vals.index), "v2")

# ======================= 规则清单与命中汇总 =======================
counts_v1 = {rid: int(m.sum()) for rid, m in hits_v1.items()}
counts_v2 = {rid: int(m.sum()) for rid, m in hits_v2.items()}
rule_df = pd.DataFrame(rules)
rule_df["命中数_v1"] = rule_df["规则编号"].map(counts_v1).fillna(0).astype(int)
rule_df["命中数_v2"] = rule_df["规则编号"].map(counts_v2).fillna(0).astype(int)
rule_df["命中率_v1"] = (rule_df["命中数_v1"] / rule_df["适用表"].map(
    {"orders": len(o), "customers": len(c), "products": len(p), "refunds": len(r)})) * 100
rule_df["命中率_v1"] = rule_df["命中率_v1"].round(2)
rule_df["命中数_v1"] = rule_df.apply(lambda x: x["命中数_v1"] if x["生效版本"] in ("v1+", "v1") else np.nan, axis=1)
rule_df["命中率_v1"] = rule_df.apply(lambda x: x["命中率_v1"] if x["生效版本"] in ("v1+", "v1") else np.nan, axis=1)
rule_df.to_csv(OUT / "质量规则清单_含命中数.csv", index=False, encoding="utf-8-sig")

detail = pd.concat(detail_rows, ignore_index=True)
detail.to_csv(OUT / "规则命中明细.csv", index=False, encoding="utf-8-sig")

# 质量画像（缺失率/唯一值/Top5）
prof_rows = []
for tname, df in [("orders", o), ("customers", c), ("products", p), ("refunds", r)]:
    raw_cols = [x for x in df.columns if x in pd.read_csv(RAW / f"{tname}.csv", nrows=1, encoding="utf-8-sig").columns]
    for col in raw_cols:
        s = df[col].astype(str)
        blank = int((s.str.strip() == "").sum())
        vc = s[s.str.strip() != ""].value_counts().head(5)
        prof_rows.append({
            "表": tname, "字段": col, "总行数": len(df), "空值数": blank,
            "空值率%": round(blank / len(df) * 100, 2), "唯一值数": int(s[s.str.strip() != ""].nunique()),
            "Top5取值": "；".join(f"{k}({v})" for k, v in vc.items()),
        })
pd.DataFrame(prof_rows).to_csv(OUT / "原始数据质量画像.csv", index=False, encoding="utf-8-sig")

# 重复与主键检查
pk_rows = [
    {"表": "orders", "候选键": "order_id", "总行数": len(o), "唯一值数": o["order_id"].nunique(),
     "重复行数": int(o.duplicated(subset=["order_id"]).sum()), "是否主键": "否（多行订单）",
     "说明": f"{o.groupby('order_id').size().gt(1).sum()} 个订单含多行，共 {len(o)} 行 / {o['order_id'].nunique()} 个订单"},
    {"表": "orders", "候选键": "order_id+line_no", "总行数": len(o), "唯一值数": int((o["order_id"] + "#" + o["line_no"]).nunique()),
     "重复行数": int(o.duplicated(subset=["order_id", "line_no"]).sum()), "是否主键": "是（清洗后）",
     "说明": "重复均为整行完全一致，保留首次出现，删除 250 条多余行"},
    {"表": "products", "候选键": "product_id", "总行数": len(p), "唯一值数": p["product_id"].nunique(), "重复行数": int(p["product_id"].duplicated().sum()), "是否主键": "是", "说明": "400 行全部唯一"},
    {"表": "customers", "候选键": "customer_id", "总行数": len(c), "唯一值数": c["customer_id"].nunique(), "重复行数": int(c["customer_id"].duplicated().sum()), "是否主键": "是", "说明": "2,500 行全部唯一"},
    {"表": "refunds", "候选键": "refund_id", "总行数": len(r), "唯一值数": r["refund_id"].nunique(), "重复行数": int(r["refund_id"].duplicated().sum()), "是否主键": "是", "说明": "200 行全部唯一；order_id+line_no 有 2 个键各出现 2 次（分次部分退款）"},
]
pd.DataFrame(pk_rows).to_csv(OUT / "重复与主键检查.csv", index=False, encoding="utf-8-sig")

# ======================= 质量分模型 =======================
def table_defect(df_len, hit_masks, rids, dim):
    """(表,维度)去重命中行数 -> 缺陷率"""
    sel = [hit_masks[rid] for rid in rids if rid in hit_masks]
    if not sel:
        return 0, 0.0
    union = np.zeros(df_len, dtype=bool)
    for m in sel:
        union |= m.values.astype(bool)
    return int(union.sum()), float(union.mean())


def version_scores(rule_df, hit_masks, version):
    rows = []
    tables = ["orders", "customers", "products"] + (["refunds"] if version == "v2" else [])
    lengths = {"orders": len(o), "customers": len(c), "products": len(p), "refunds": len(r)}
    rv = rule_df[(rule_df["生效版本"] == "v1+") | (rule_df["生效版本"] == version)]
    rv = rv[rv["是否计分"] == "是"]
    for t in tables:
        for d in DIM_ORDER:
            rids = rv[(rv["适用表"] == t) & (rv["质量维度"] == d)]["规则编号"].tolist()
            cnt, rate = table_defect(lengths[t], hit_masks, rids, d)
            rows.append({"版本": version, "表": t, "质量维度": d, "计分规则数": len(rids),
                         "缺陷记录数": cnt, "表行数": lengths[t], "缺陷率": round(rate, 6),
                         "维度权重": WEIGHTS[d] / 100, "维度失分": round(WEIGHTS[d] * rate, 4)})
        tdf = pd.DataFrame([x for x in rows if x["表"] == t])
        raw_score = 100 - tdf["维度失分"].sum()
        score = round(raw_score, 2)
        # 写回表级得分
        for x in rows:
            if x["表"] == t:
                x["表质量分"] = score
                x["表质量分_raw"] = raw_score
    out = pd.DataFrame(rows)
    return out


score_detail_v1 = version_scores(rule_df, hits_v1, "v1")
score_detail_v2 = version_scores(rule_df, hits_v2, "v2")
score_detail = pd.concat([score_detail_v1, score_detail_v2], ignore_index=True)
score_detail.to_csv(OUT / "质量分明细_按表维度.csv", index=False, encoding="utf-8-sig")

# 表级 + 综合
summary_rows = []
for ver, det in [("v1", score_detail_v1), ("v2", score_detail_v2)]:
    tsum = det.groupby(["表", "表质量分", "表质量分_raw", "表行数"], as_index=False).first()[["表", "表质量分", "表质量分_raw", "表行数"]]
    total_rows = tsum["表行数"].sum()
    overall = round((tsum["表行数"] * tsum["表质量分_raw"]).sum() / total_rows, 2)
    for _, x in tsum.iterrows():
        summary_rows.append({"版本": ver, "表": x["表"], "表名": TABLE_CN[x["表"]], "表行数": int(x["表行数"]),
                             "表质量分": x["表质量分"], "记录数占比%": round(x["表行数"] / total_rows * 100, 2),
                             "综合质量分": overall})
score_summary = pd.DataFrame(summary_rows)
score_summary.to_csv(OUT / "质量分_总表.csv", index=False, encoding="utf-8-sig")

# 维度得分对比（v1 vs v2 全行加权）
dim_rows = []
for ver, det in [("v1", score_detail_v1), ("v2", score_detail_v2)]:
    base_n = det.groupby("表")["表行数"].first()
    for d in DIM_ORDER:
        sub = det[det["质量维度"] == d]
        weighted_rate = (sub["缺陷率"] * sub["表行数"]).sum() / sub["表行数"].sum()
        rows_n = sub["缺陷记录数"].sum()
        dim_rows.append({"版本": ver, "质量维度": d, "缺陷记录数": int(rows_n), "统计行数": int(sub["表行数"].sum()),
                         "加权缺陷率%": round(weighted_rate * 100, 3), "维度得分": round(100 * (1 - weighted_rate), 2)})
dim_score = pd.DataFrame(dim_rows)
dim_score.to_csv(OUT / "质量分_按维度对比.csv", index=False, encoding="utf-8-sig")

# 权重敏感性（基于 v2 综合质量分）
def overall_with_weights(det, weights):
    w = {k: v / sum(weights.values()) for k, v in weights.items()}
    total = det.groupby("表")["表行数"].first().sum()
    overall = 0.0
    for t, g in det.groupby("表"):
        n = g["表行数"].iloc[0]
        # 用 defect rate 与权重重算
        dr = dict(zip(g["质量维度"], g["缺陷率"]))
        score = 100 * (1 - sum(w[d] * dr.get(d, 0) for d in DIM_ORDER))
        overall += n * score
    return overall / total


base_overall = overall_with_weights(score_detail_v2, WEIGHTS)
sens_rows = []
for d in DIM_ORDER:
    row = {"质量维度": d, "基准权重%": WEIGHTS[d], "基准综合分": round(base_overall, 2)}
    for delta in (10, -10):
        w2 = dict(WEIGHTS)
        w2[d] = w2[d] + delta
        others = [k for k in DIM_ORDER if k != d]
        rest = sum(WEIGHTS[k] for k in others)
        for k in others:
            w2[k] = WEIGHTS[k] * (100 - w2[d]) / rest
        sc = overall_with_weights(score_detail_v2, w2)
        tag = "+10pp" if delta > 0 else "-10pp"
        row[f"调整后权重{tag}"] = round(w2[d], 2)
        row[f"综合分{tag}"] = round(sc, 2)
        row[f"变化{tag}"] = round(sc - base_overall, 2)
    sens_rows.append(row)
sens = pd.DataFrame(sens_rows)
# 等权对照
eq = overall_with_weights(score_detail_v2, {d: 100 / 6 for d in DIM_ORDER})
sens.attrs["equal_weight_score"] = eq
sens.to_csv(OUT / "权重敏感性.csv", index=False, encoding="utf-8-sig")

# 规则分类汇总
rule_sum = rule_df.groupby(["质量维度"]).agg(规则数=("规则编号", "count"),
                                            v1命中合计=("命中数_v1", "sum"), v2命中合计=("命中数_v2", "sum")).reset_index()
rule_sum.to_csv(OUT / "规则维度汇总.csv", index=False, encoding="utf-8-sig")

# ======================= 变更专项输出 =======================
# 渠道映射影响
chan_raw = o["channel"].value_counts().rename_axis("旧值").reset_index(name="记录数")
chan_raw["新值"] = chan_raw["旧值"].map(mapping)
chan_raw["是否标准旧值"] = chan_raw["旧值"].isin(CANON_CHANNEL).map({True: "是", False: "否"})
chan_raw["清洗后"] = chan_raw["新值"].fillna(chan_raw["旧值"].str.strip())
chan_raw.to_csv(OUT / "渠道映射影响_v1v2.csv", index=False, encoding="utf-8-sig")

# 退款异常清单
linked = r[r["linked"]].copy()
unlinked = r[~r["linked"]].copy()
unlinked.to_csv(OUT / "退款孤儿清单.csv", index=False, encoding="utf-8-sig")
over = linked[linked["refund_n"] > pd.to_numeric(linked["pay_amount"], errors="coerce")].copy()
over["超出金额"] = (over["refund_n"] - pd.to_numeric(over["pay_amount"])).round(2)
over.to_csv(OUT / "退款超付清单.csv", index=False, encoding="utf-8-sig")
bad_date = linked[linked["refund_dt"] < pd.to_datetime(linked["od_std"], errors="coerce")].copy()
bad_date.to_csv(OUT / "退款日期早于下单清单.csv", index=False, encoding="utf-8-sig")
future = r[r["refund_dt"] > BASE_DATE].copy()
future.to_csv(OUT / "退款未来日期清单.csv", index=False, encoding="utf-8-sig")
# 订单状态 vs 退款记录
refund_keys = set(r["key"])
o["有退款记录"] = (o["order_id"] + "#" + o["line_no"]).isin(refund_keys)
status_tab = pd.crosstab(o["order_status"], o["有退款记录"]).reset_index()
status_tab.to_csv(OUT / "订单状态与退款记录交叉表.csv", index=False, encoding="utf-8-sig")
lack_refund = o[(o["order_status"] == "已退款") & (~o["有退款记录"])].copy()
lack_refund.to_csv(OUT / "已退款订单缺退款记录.csv", index=False, encoding="utf-8-sig")
non_refund_with_refund = linked[linked["order_status"].fillna("") != "已退款"].copy()
non_refund_with_refund.to_csv(OUT / "非已退款订单存在退款记录.csv", index=False, encoding="utf-8-sig")

# v1 vs v2 差异
diff_rows = [
    {"项目": "表数量", "v1": 3, "v2": 4, "差异": "+1（refunds.csv，200 行）", "说明": "新增退款表纳入血缘"},
    {"项目": "字段总数", "v1": 31, "v2": 33, "差异": "+2（is_blacklist、prefer_channel）", "说明": "customers_v2 新增 2 字段"},
    {"项目": "订单行数（原始）", "v1": len(o), "v2": len(o), "差异": 0, "说明": "订单原始数据未变"},
    {"项目": "订单行数（清洗后）", "v1": len(o_dedup), "v2": len(o_dedup), "差异": 0, "说明": "删除 250 条完全重复行"},
    {"项目": "客户数", "v1": len(c), "v2": len(c2), "差异": 0, "说明": "客户主键与 9 个原有字段完全一致"},
    {"项目": "商品数", "v1": len(p), "v2": len(p), "差异": 0, "说明": "未变更"},
    {"项目": "质量规则数（计分）", "v1": int((rule_df["生效版本"].isin(["v1+", "v1"])) & (rule_df["是否计分"] == "是")).sum() if False else int(((rule_df["生效版本"].isin(["v1+", "v1"])) & (rule_df["是否计分"] == "是")).sum()),
     "v2": int((rule_df["是否计分"] == "是").sum()), "差异": "+%d" % (int((rule_df["是否计分"] == "是").sum()) - int(((rule_df["生效版本"].isin(["v1+", "v1"])) & (rule_df["是否计分"] == "是")).sum())),
     "说明": "新增退款表 8 条计分规则 + 客户 v2 3 条 + 渠道映射 1 条；另设 1 条待确认观察规则 R38"},
    {"项目": "渠道取值数（原始/映射后）", "v1": int(o["channel"].nunique()), "v2": int(o["channel_map_v2"].nunique()), "差异": "-3（7→4）", "说明": "7 种原始写法映射为 4 个标准渠道"},
    {"项目": "R11 渠道不规范命中数", "v1": counts_v1["R11"], "v2": counts_v2["R11"], "差异": f"-{counts_v1['R11'] - counts_v2['R11']}", "说明": "口径统一，不是记录被修复"},
    {"项目": "综合质量分", "v1": float(score_summary[score_summary['版本'] == 'v1']['综合质量分'].iloc[0]),
     "v2": float(score_summary[score_summary['版本'] == 'v2']['综合质量分'].iloc[0]),
     "差异": round(float(score_summary[score_summary['版本'] == 'v2']['综合质量分'].iloc[0]) - float(score_summary[score_summary['版本'] == 'v1']['综合质量分'].iloc[0]), 2),
     "说明": "v2 含退款新表与客户新字段，口径不同，分数不可直接比较，须分表解读"},
]
diff_df = pd.DataFrame(diff_rows)
def _fmt_num(x):
    if isinstance(x, (int, float, np.integer, np.floating)):
        f = float(x)
        return str(int(f)) if f.is_integer() else f"{f:.2f}"
    return x
for _c in ["v1", "v2"]:
    diff_df[_c] = diff_df[_c].map(_fmt_num)
diff_df.to_csv(OUT / "v1_v2_差异汇总.csv", index=False, encoding="utf-8-sig")

# 保存规则对象运行摘要
print("=== 规则命中（v1 / v2） ===")
print(rule_df[["规则编号", "规则名称", "质量维度", "适用表", "命中数_v1", "命中数_v2"]].to_string(index=False))
print("\n=== 质量分（表级） ===")
print(score_summary.to_string(index=False))
print("\n=== 维度得分 ===")
print(dim_score.to_string(index=False))
print("\n=== 权重敏感性（v2 综合分） ===")
print(sens.to_string(index=False))
print("等权对照综合分:", round(eq, 2))
print("\n=== 退款核对 ===")
print("link:", r["linked"].value_counts().to_dict(), "cum_over_pay:", int(r["cum_over_pay"].sum()))
print("订单状态x有退款记录:\n", status_tab.to_string(index=False))
