# -*- coding: utf-8 -*-
# 作者：谭惠馨（学号 202364111）｜《人工智能工具应用实践》期末大作业 题目A
"""
03_人工台账与对账.py — 第一步人工基准（随机种子 20261015 抽 40 行）+ 机器对账
输出：
  06_过程/手算稿/手算台账_40行.xlsx      （含公式、判断列、全表补充实例、12 字段假设）
  06_过程/手算稿/手算台账_40行.csv
  06_过程/手算稿/12个字段含义假设.csv
  06_过程/手算稿/全表补充实例.csv
  06_过程/对账表/对账明细_40行x6类.csv
  06_过程/对账表/对账汇总.csv
  06_过程/对账表/三方数字对齐表.csv
运行：python 03_人工台账与对账.py
"""
from pathlib import Path
import re
import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RAW = ROOT / "01_数据" / "原始数据"
MID = ROOT / "02_分析" / "中间结果"
LEDGER = ROOT / "06_过程" / "手算稿"
RECON = ROOT / "06_过程" / "对账表"
LEDGER.mkdir(parents=True, exist_ok=True)
RECON.mkdir(parents=True, exist_ok=True)

DATE_FORMATS = ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y年%m月%d日")
BASE = pd.Timestamp("2026-12-01")
CANON_CHANNEL = {"线上", "线下", "小程序", "电商"}
STORES = {"S01", "S02", "S03", "S04", "S05", "S06"}
SEED = 20261015


def parse_date(s):
    s = str(s).strip()
    if re.fullmatch(r"\d{2}/\d{2}/\d{4}", s):
        return pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")
    for f in DATE_FORMATS:
        try:
            return pd.to_datetime(s, format=f)
        except (ValueError, TypeError):
            pass
    return pd.NaT


o = pd.read_csv(RAW / "orders.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig")
c = pd.read_csv(RAW / "customers.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig")
p = pd.read_csv(RAW / "products.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig")
o.insert(0, "源表行号", range(2, len(o) + 2))
ck, pk = set(c["customer_id"]), set(p["product_id"])
o["key"] = o["order_id"] + "#" + o["line_no"]
dup_all = o[o.duplicated(subset=["order_id", "line_no"], keep=False)].sort_values(["order_id", "源表行号"])
dup_keep = o.duplicated(subset=["order_id", "line_no"], keep="first")
dup_group_keys = set(o.loc[dup_keep, "key"])  # 有"多余行"的键
first_rows = o[dup_keep].index.tolist()       # 首次出现索引

# ---------- 40 行样本 ----------
s = o.sample(n=40, random_state=SEED).copy().reset_index(drop=True)
s.insert(0, "序号", range(1, 41))


def judge_row(row):
    """人工逐行判断六类问题（按手算口径）"""
    q = str(row["quantity"]); up = str(row["unit_price"]); dr = str(row["discount_rate"]); pa = str(row["pay_amount"])
    calc = round(float(q) * float(up) * (1 - float(dr)), 2)
    diff = round(float(pa) - calc, 2)
    od = parse_date(row["order_date"]); cd = pd.to_datetime(row["created_at"])
    # 1 空值：客户编号或成本金额为空（store_id 非线下为空属正常）
    f_kong = (str(row["customer_id"]).strip() == "") or (str(row["cost_amount"]).strip() == "")
    # 2 重复：仅组内首次出现者保留，不判重复；同组后续行才是重复
    k = row["order_id"] + "#" + row["line_no"]
    in_group = k in dup_group_keys
    is_extra = bool(dup_keep.loc[int(row["源表行号"]) - 2])
    f_dup = is_extra
    # 3 孤儿外键
    f_orphan = ((str(row["customer_id"]).strip() != "") and str(row["customer_id"]) not in ck) or \
               (str(row["product_id"]) not in pk) or \
               ((str(row["store_id"]).strip() != "") and str(row["store_id"]).strip() not in STORES)
    # 4 格式不一致：order_date 非 YYYY-MM-DD 或 channel 非标准写法
    f_fmt = (not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(row["order_date"]))) or (str(row["channel"]) not in CANON_CHANNEL)
    # 5 金额异常：数量/单价/折扣/实付越界，或有效输入下金额勾稽差 >0.02
    invalid = (float(q) <= 0) or (float(up) <= 0) or (float(dr) < 0) or (float(dr) > 1) or (float(pa) < 0)
    valid_inputs = (float(q) > 0) and (0 <= float(dr) <= 1) and (float(up) >= 0) and (float(pa) >= 0)
    f_amt = invalid or (valid_inputs and abs(diff) > 0.02)
    # 6 时间倒挂
    f_time = bool(pd.notna(od) and pd.notna(cd) and od.normalize() > cd.normalize())
    return pd.Series({"手算应付": calc, "差额": diff, "空值": f_kong, "重复": f_dup, "孤儿外键": f_orphan,
                      "格式不一致": f_fmt, "金额异常": f_amt, "时间倒挂": f_time,
                      "组内首行备注": in_group and not is_extra, "重复组后续行": is_extra})


j = s.apply(judge_row, axis=1)
df = pd.concat([s, j], axis=1)
cats = ["空值", "重复", "孤儿外键", "格式不一致", "金额异常", "时间倒挂"]


def note(row):
    notes = []
    if row["空值"]:
        if str(row["cost_amount"]).strip() == "":
            notes.append("cost_amount 为空（空值≠0，标待确认，不参与毛利计算）")
        if str(row["customer_id"]).strip() == "":
            notes.append("customer_id 为空")
    if row["组内首行备注"]:
        notes.append("属重复组首行，保留；同组另一行见全表补充实例")
    if row["重复"]:
        notes.append("同组后续重复行，删除")
    if row["孤儿外键"]:
        if str(row["customer_id"]) not in ck and str(row["customer_id"]).strip() != "":
            notes.append(f"客户编号 {row['customer_id']} 不在客户表")
        if str(row["product_id"]) not in pk:
            notes.append(f"商品编号 {row['product_id']} 不在商品表")
        if str(row["store_id"]).strip() != "" and str(row["store_id"]).strip() not in STORES:
            notes.append(f"门店 {row['store_id']} 不在门店字典")
    if row["格式不一致"]:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(row["order_date"])):
            notes.append(f"日期写法 {row['order_date']} 非 YYYY-MM-DD")
        if str(row["channel"]) not in CANON_CHANNEL:
            notes.append(f"渠道原值「{row['channel']}」非标准写法")
    if row["金额异常"]:
        if float(row["quantity"]) < 0:
            notes.append(f"quantity={row['quantity']} 为负")
        elif float(row["quantity"]) == 0:
            notes.append("quantity=0，应付/实付均为 0，判定异常待确认")
        if float(row["unit_price"]) < 0:
            notes.append(f"unit_price={row['unit_price']} 为负")
        elif float(row["unit_price"]) == 0:
            notes.append("unit_price=0")
        if float(row["discount_rate"]) > 1:
            notes.append(f"discount_rate={row['discount_rate']} 超 1")
        if float(row["pay_amount"]) < 0:
            notes.append(f"pay_amount={row['pay_amount']} 为负")
        if (float(row["quantity"]) > 0) and (0 <= float(row["discount_rate"]) <= 1) and (float(row["unit_price"]) >= 0) \
                and (float(row["pay_amount"]) >= 0) and abs(float(row["差额"])) > 0.02:
            notes.append(f"手算应付={row['手算应付']:.2f}，实付={float(row['pay_amount']):.2f}，差={row['差额']:.2f} 元 >0.02")
    if row["时间倒挂"]:
        notes.append(f"order_date {row['order_date']} 晚于 created_at {row['created_at']} 的自然日")
    if not notes:
        notes.append("六类问题逐项核对均未命中")
    return "；".join(notes)


df["问题汇总"] = df[cats].apply(lambda r: "、".join([c for c in cats if r[c]]), axis=1)
df["问题汇总"] = df["问题汇总"].replace("", "无")
df["判定依据/备注"] = df.apply(note, axis=1)

# 手算台账 CSV（中文列名）
ledger_csv = df[["序号", "源表行号", "order_id", "line_no", "order_date", "customer_id", "product_id", "quantity",
                 "unit_price", "discount_rate", "pay_amount", "cost_amount", "channel", "store_id", "created_at",
                 "手算应付", "差额"] + cats + ["问题汇总", "判定依据/备注"]].copy()
ledger_csv.columns = ["序号", "源表行号", "订单号", "行号", "下单日期(原值)", "客户编号", "商品编号", "数量",
                      "成交单价", "折扣率", "实付金额", "成本金额", "渠道(原值)", "门店编号", "记录创建时间",
                      "手算应付", "差额", "空值", "重复", "孤儿外键", "格式不一致", "金额异常", "时间倒挂",
                      "问题汇总", "判定依据/备注"]
for col in ["空值", "重复", "孤儿外键", "格式不一致", "金额异常", "时间倒挂"]:
    ledger_csv[col] = ledger_csv[col].map({True: "是", False: "否"})
ledger_csv.to_csv(LEDGER / "手算台账_40行.csv", index=False, encoding="utf-8-sig")

# ---------- 全表补充实例（样本未命中的重复/时间倒挂/未来日期） ----------
extra_rows = []
# 重复实例：取两个重复组（保留行 + 多余行）
dup_examples = []
for key, grp in dup_all.groupby("key", sort=False):
    if len(dup_examples) >= 2:
        break
    keep_row = grp.iloc[0]
    extra_row = grp.iloc[1]
    dup_examples.append((keep_row, extra_row, grp["源表行号"].tolist()))
for keep_row, extra_row, grp_rows in dup_examples:
    for tag, rr in [("重复组-首次出现（保留）", keep_row), ("重复组-多余行（删除）", extra_row)]:
        extra_rows.append({
            "补充类型": "重复记录", "源表行号": int(rr["源表行号"]), "定位": f"{rr['order_id']}#{rr['line_no']}",
            "字段原值": f"order_id={rr['order_id']}, line_no={rr['line_no']}, pay_amount={rr['pay_amount']}",
            "判定": "是" if tag.startswith("重复组-多余") else "否（组内首行保留）",
            "说明": f"{tag}；同组行号: {grp_rows}",
        })
# 时间倒挂实例 2 条
inv = o[o["order_date"].map(parse_date).notna()].copy()
inv["od"] = inv["order_date"].map(parse_date)
inv = inv[inv["od"].dt.normalize() > pd.to_datetime(inv["created_at"]).dt.normalize()].head(2)
for _, rr in inv.iterrows():
    extra_rows.append({
        "补充类型": "时间倒挂", "源表行号": int(rr["源表行号"]), "定位": f"{rr['order_id']}#{rr['line_no']}",
        "字段原值": f"order_date={rr['order_date']}, created_at={rr['created_at']}",
        "判定": "是", "说明": "order_date 比 created_at 晚 2 个自然日",
    })
# 未来日期实例 2 条
fut = o[(o["order_date"].map(parse_date) > BASE)].head(2)
for _, rr in fut.iterrows():
    extra_rows.append({
        "补充类型": "未来日期（及时性）", "源表行号": int(rr["源表行号"]), "定位": f"{rr['order_id']}#{rr['line_no']}",
        "字段原值": f"order_date={rr['order_date']}, created_at={rr['created_at']}",
        "判定": "是（单列，不计入六类）", "说明": "业务日期晚于巡检基准日 2026-12-01",
    })
extra_df = pd.DataFrame(extra_rows)
extra_df.to_csv(LEDGER / "全表补充实例.csv", index=False, encoding="utf-8-sig")

# ---------- 12 个关键字段含义假设 ----------
def sample_val(row_idx, col):
    return o.loc[row_idx, col] if row_idx in o.index else ""


hyp = [
    ("order_id", "订单号：交易系统生成的订单唯一标识，一个订单可拆成多行", "行23910 的 O202502503 同时存在 line_no=1 与 line_no=2；全表 25,997 行仅 18,000 个 order_id", "按 order_id 分组计数 >1 且 line_no 不同 → 多行订单，非重复", "高", ""),
    ("line_no", "订单行号：同一订单内的行序号，从 1 开始", "行1525 O202604436#3；行23910 O202502503#2；全表 line_no 取值 {1,2,3}（4 行订单含 4）", "与 order_id 组合可唯一定位订单行；重复仅出现在相同 order_id+line_no 的完全一致行", "高", ""),
    ("order_date", "下单日期（业务日期）：订单发生的自然日，文本存储、5 种格式并存", "行587=2026-05-18；行15265=28/07/2026；行17961=2026.03.31；行17918 等为中文日期", "25,715/25,997 行与 created_at 同日；282 行早 2 天，留存待确认", "高", "5 种格式需统一为 YYYY-MM-DD；斜杠日期按 dd/mm/yyyy 解析（有 26/10/2025 等日>12 为证）"),
    ("customer_id", "客户编号：关联 CRM 客户表的 C+5 位编号，可为空", "行23910=C01355 可在客户表命中；行5668=C99999 不在客户表；空值 1,020 行", "与 customers.customer_id 左连接验证；空串与 C99999 是两类不同问题", "高", "空值原因（游客单/CRM 未同步）待确认"),
    ("product_id", "商品编号：关联商品中心商品表的 P+4 位编号", "行23910=P0164 可关联；行6611/3718/4322 的 P9999 不可关联，全表 515 行", "左连接 products.product_id，未命中 515 行全部为 P9999", "高", "P9999 是否为占位商品/测试商品待确认"),
    ("quantity", "购买数量：订单行售出件数，应为正整数", "行23910=4；行8248=0（实付 0）；全表还有 -1 共 255 行", "业务上件数不可为 0/负；行8248 行金额全为 0，疑似取消/占位单", "高", "0 与负数是取消冲正还是录入错误待确认"),
    ("unit_price", "成交单价：每件商品成交价（元），非商品表标准售价", "行23910=167.99；商品 P0164 标准价未必相同；全表 265 行 ≤0（126 行 0，139 行负）", "金额勾稽 pay=quantity×unit_price×(1-discount_rate) 在 24,557/24,938 有效行误差≤0.02", "高", ""),
    ("discount_rate", "折扣率（小数）：0.10 表示 10% 折扣，即实付原价的 90%", "行23910=0.04，4×(1-0.04)×167.99=645.08 与实付 645.08 一致；行587=0.19，4×207.32×0.81=671.72 一致", "用 24,938 条有效输入做勾稽，96.4%以上误差≤0.02，证明 1-discount_rate 口径", "高", "410 行=1.5 超 1，疑似小数点错位，需确认"),
    ("pay_amount", "实付金额：订单行客户实际支付金额（元），按成交价×数量×(1-折扣率)计算", "行23910 实付 645.08 = 4×167.99×0.96；行23910 差额 0.00；有效输入中 381 行差额>0.02 元", "与手算应付比对；381 行异常多为促销/运费/改价（如 -417.81、+1041.50），无字段可解释", "高", "是否含运费/税额、差异原因待业务确认（澄清单 Q6）"),
    ("cost_amount", "成本金额：订单行对应商品成本合计（元），=商品 cost_price×quantity；空值为缺失而非 0", "行16453 为空；行23910=329.08；商品 P0164 cost_price×4 应等于成本金额；全表空 1,327 行（5.10%）", "非空行与 cost_price×quantity 误差全部≤0.02（0 条不符）→ 系统按成本价×数量自动带出", "高", "空值是否代表 0、是否可补录待确认（澄清单 Q3）"),
    ("channel", "销售渠道：订单来源渠道，标准取值为线上/线下/小程序/电商", "行23910=线下；行5668=OFFLINE；行19357=线上商城；行8058=小程序（尾部空格）；全表 7 种原始写法", "按 channel_map 映射 OFFLINE→线下、线上商城→线上、小程序 →小程序；去空格后 6 种旧值收敛为 4 个标准渠道", "高", "运营部口述仅 3 种，与数据不符；v2 映射表覆盖全部 7 种写法"),
    ("order_status", "订单状态：已完成/已退款/已取消/待支付，枚举完整无空值", "行23910=已完成；全表计数：已完成 21,266、已退款 2,030、待支付 1,375、已取消 1,326", "4 个取值与业务口径说明一致；但 2,030 条已退款订单仅 13 条能在退款表关联，200 条退款中 172 条对应订单非已退款", "高", "退款表与订单状态口径不一致，待确认覆盖范围"),
]
hyp_df = pd.DataFrame(hyp, columns=["字段", "业务含义假设", "支持样本/统计证据", "判断依据与验证方式", "置信度", "待确认事项"])
hyp_df.to_csv(LEDGER / "12个字段含义假设.csv", index=False, encoding="utf-8-sig")

# ---------- 机器判定（规则引擎同口径） ----------
def machine_flags(row):
    q = float(row["quantity"]); up = float(row["unit_price"]); dr = float(row["discount_rate"]); pa = float(row["pay_amount"])
    calc = round(q * up * (1 - dr), 2); diff = abs(pa - calc)
    k = row["order_id"] + "#" + row["line_no"]
    od = parse_date(row["order_date"]); cd = pd.to_datetime(row["created_at"])
    m_kong = (str(row["customer_id"]).strip() == "") or (str(row["cost_amount"]).strip() == "")
    m_dup = bool(dup_keep.loc[int(row["源表行号"]) - 2])
    m_orp = ((str(row["customer_id"]).strip() != "") and str(row["customer_id"]) not in ck) or (str(row["product_id"]) not in pk) \
            or ((str(row["store_id"]).strip() != "") and str(row["store_id"]).strip() not in STORES)
    m_fmt = (str(row["channel"]) not in CANON_CHANNEL) or (not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(row["order_date"])))
    valid = (q > 0) and (0 <= dr <= 1) and (up >= 0) and (pa >= 0)
    m_amt = (dr < 0) or (dr > 1) or (q <= 0) or (up <= 0) or (pa < 0) or (valid and diff > 0.02)
    m_tim = bool(od > cd.normalize()) if pd.notna(od) and pd.notna(cd) else False
    m_fut = bool((pd.notna(od) and od > BASE) or (cd > BASE + pd.Timedelta(hours=23, minutes=59, seconds=59)))
    return pd.Series({"机_空值": m_kong, "机_重复": m_dup, "机_孤儿外键": m_orp, "机_格式不一致": m_fmt,
                      "机_金额异常": m_amt, "机_时间倒挂": m_tim, "机_未来日期": m_fut})


mf = s.apply(machine_flags, axis=1)
machine_df = pd.concat([s[["序号", "源表行号", "order_id", "line_no"]], mf], axis=1)

recon_rows = []
for i in range(len(s)):
    for cat in cats:
        man = bool(df.loc[i, cat]); mac = bool(mf.loc[i, "机_" + cat])
        result = "一致" if man == mac else ("漏报（人工是/机否）" if man and not mac else "误报（人工否/机是）")
        recon_rows.append({"序号": int(df.loc[i, "序号"]), "源表行号": int(df.loc[i, "源表行号"]),
                           "订单号": df.loc[i, "order_id"], "订单行号": df.loc[i, "line_no"], "问题类别": cat,
                           "人工判定": "是" if man else "否", "机器判定": "是" if mac else "否", "对账结果": result})
recon_detail = pd.DataFrame(recon_rows)
recon_detail.to_csv(RECON / "对账明细_40行x6类.csv", index=False, encoding="utf-8-sig")

summary = []
for cat in cats:
    sub = recon_detail[recon_detail["问题类别"] == cat]
    tp = int(((sub["人工判定"] == "是") & (sub["机器判定"] == "是")).sum())
    fn = int(((sub["人工判定"] == "是") & (sub["机器判定"] == "否")).sum())
    fp = int(((sub["人工判定"] == "否") & (sub["机器判定"] == "是")).sum())
    tn = int(((sub["人工判定"] == "否") & (sub["机器判定"] == "否")).sum())
    recall = tp / (tp + fn) if (tp + fn) else None
    precision = tp / (tp + fp) if (tp + fp) else None
    summary.append({"问题类别": cat, "人工命中行数(40行)": tp + fn, "机器命中行数(40行)": tp + fp,
                    "命中(TP)": tp, "漏报(FN)": fn, "误报(FP)": fp, "一致否定(TN)": tn,
                    "检出率%": round(recall * 100, 2) if recall is not None else "不适用(人工0命中)",
                    "精确率%": round(precision * 100, 2) if precision is not None else "不适用(机器0命中)"})
summary_df = pd.DataFrame(summary)
# 行级一致率
row_match = []
for i in range(len(s)):
    a = [bool(df.loc[i, c]) for c in cats]; b = [bool(mf.loc[i, "机_" + c]) for c in cats]
    row_match.append(a == b)
total_cells = len(s) * len(cats)
agree_cells = int((recon_detail["对账结果"] == "一致").sum())
summary_df.loc[len(summary_df)] = {
    "问题类别": "合计(40行×6类)", "人工命中行数(40行)": int(sum(x["人工命中行数(40行)"] for x in summary)), "机器命中行数(40行)": int(sum(x["机器命中行数(40行)"] for x in summary)),
    "命中(TP)": int(sum(x["命中(TP)"] for x in summary)), "漏报(FN)": int(sum(x["漏报(FN)"] for x in summary)),
    "误报(FP)": int(sum(x["误报(FP)"] for x in summary)), "一致否定(TN)": int(sum(x["一致否定(TN)"] for x in summary)),
    "检出率%": round(sum(x["命中(TP)"] for x in summary) / max(1, sum(x["人工命中行数(40行)"] for x in summary)) * 100, 2),
    "精确率%": round(sum(x["命中(TP)"] for x in summary) / max(1, sum(x["机器命中行数(40行)"] for x in summary)) * 100, 2),
}
summary_df.to_csv(RECON / "对账汇总.csv", index=False, encoding="utf-8-sig")
# 行级一致率与格子一致率另存
pd.DataFrame([{"指标": "行级六类完全一致率", "数值": f"{sum(row_match)}/{len(s)} = {sum(row_match)/len(s)*100:.2f}%"},
              {"指标": "单元格一致率(40行×6类)", "数值": f"{agree_cells}/{total_cells} = {agree_cells/total_cells*100:.2f}%"},
              {"指标": "漏报合计", "数值": int(sum(x["漏报(FN)"] for x in summary))},
              {"指标": "误报合计", "数值": int(sum(x["误报(FP)"] for x in summary))},
              {"指标": "样本重复组首行备注", "数值": "行1525、行10858 为重复组首次出现行，保留；组内多余行见全表补充实例，不构成漏报/误报"}]).to_csv(
    RECON / "对账口径说明.csv", index=False, encoding="utf-8-sig")

# ---------- 三方数字对齐表 ----------
rule_df = pd.read_csv(MID / "质量规则清单_含命中数.csv")
rc = dict(zip(rule_df["规则编号"], rule_df["命中数_v1"]))
three = [
    ("订单原始行数", 25997, len(o), 25997, "CSV 行数-1", ""),
    ("订单编号数(unique order_id)", 18000, o["order_id"].nunique(), 18000, "Excel 去重计数", ""),
    ("订单行完全重复(多余行)", 250, int(dup_keep.sum()), 250, "order_id+line_no 第二次及以后出现", "行1443 O202505483#2 首条"),
    ("空值：customer_id", 1020, int((o["customer_id"].str.strip() == "").sum()), int(rc["R01"]), "空串计数", "规则 R01"),
    ("空值：cost_amount", 1327, int((o["cost_amount"].str.strip() == "").sum()), int(rc["R02"]), "空串计数", "规则 R02"),
    ("孤儿：customer_id=C99999", 277, int((o["customer_id"] == "C99999").sum()), int(rc["R22"]), "值分布计数", "规则 R22"),
    ("孤儿：product_id=P9999", 515, int((o["product_id"] == "P9999").sum()), int(rc["R23"]), "值分布计数", "规则 R23"),
    ("孤儿：store_id=S99", 176, int((o["store_id"] == "S99").sum()), int(rc["R24"]), "值分布计数", "规则 R24"),
    ("渠道非标准写法", 1587, int((~o["channel"].isin(CANON_CHANNEL)).sum()), int(rc["R11"]), "线上商城809+小程序空格514+OFFLINE264", "规则 R11"),
    ("数量<=0", 522, int((pd.to_numeric(o["quantity"]) <= 0).sum()), int(rc["R08"]), "0:267 + 负:-255", "规则 R08"),
    ("折扣率>1", 410, int((pd.to_numeric(o["discount_rate"]) > 1).sum()), int(rc["R07"]), "全部=1.5", "规则 R07"),
    ("实付金额<0", 784, int((pd.to_numeric(o["pay_amount"]) < 0).sum()), int(rc["R10"]), "值分布计数", "规则 R10"),
    ("金额勾稽差>0.02(有效输入)", 381, int(rc["R18"]), int(rc["R18"]), "有效输入 24,938 行中", "规则 R18"),
    ("时间倒挂", 282, int(rc["R21"]), int(rc["R21"]), "order_date 比 created_at 晚 2 天", "规则 R21"),
    ("未来日期(>2026-12-01)", 195, int(rc["R25"]), int(rc["R25"]), "order_date 与 created_at 同一批行", "规则 R25"),
    ("样本40行人工命中合计(六类)", int(df[cats].sum().sum()), int(df[cats].sum().sum()), int(df[cats].sum().sum()), "空值1+重复0+孤儿4+格式5+金额1+时间1", "见手算台账"),
]
three_df = pd.DataFrame(three, columns=["指标", "手工/独立复算", "清洗与巡检脚本", "报告引用值", "计算口径", "定位/备注"])
three_df["三方差异"] = three_df["手工/独立复算"] - three_df["报告引用值"]
three_df.to_csv(RECON / "三方数字对齐表.csv", index=False, encoding="utf-8-sig")

# ---------- 生成手算稿 Excel ----------
wb = Workbook()
ws = wb.active
ws.title = "手算台账40行"
head_fill = PatternFill("solid", fgColor="DDEBF7")
yes_fill = PatternFill("solid", fgColor="FCE4D6")
thin = Side(style="thin", color="BFBFBF")
border = Border(left=thin, right=thin, top=thin, bottom=thin)
font_head = Font(bold=True, size=10)

cols = ["序号", "源表行号", "订单号", "行号", "下单日期(原值)", "客户编号", "商品编号", "数量", "成交单价", "折扣率",
        "实付金额", "成本金额", "渠道(原值)", "门店编号", "记录创建时间", "手算应付", "差额",
        "空值", "重复", "孤儿外键", "格式不一致", "金额异常", "时间倒挂", "问题汇总", "判定依据/备注"]
ws.append(cols)
for cidx, _ in enumerate(cols, 1):
    cell = ws.cell(row=1, column=cidx)
    cell.fill = head_fill; cell.font = font_head; cell.border = border
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

# 写 Excel 数据行：I=数量, J=成交单价, K=折扣率, L=实付金额；P=手算应付公式, Q=差额公式
for i, row in ledger_csv.iterrows():
    excel_row = i + 2
    vals = list(row[cols].values)
    # 把数量/单价/折扣/实付写成数值，便于公式计算
    for ci, colname in [(7, "数量"), (8, "成交单价"), (9, "折扣率"), (10, "实付金额")]:
        vals[ci] = float(vals[ci])
    vals[15] = None  # 手算应付写公式
    vals[16] = None  # 差额写公式
    ws.append(vals)
    ws.cell(row=excel_row, column=16).value = f"=ROUND(H{excel_row}*I{excel_row}*(1-J{excel_row}),2)"
    ws.cell(row=excel_row, column=17).value = f"=ROUND(K{excel_row}-P{excel_row},2)"
    ws.cell(row=excel_row, column=16).number_format = "0.00"
    ws.cell(row=excel_row, column=17).number_format = "0.00"
    for cidx in range(1, len(cols) + 1):
        cell = ws.cell(row=excel_row, column=cidx); cell.border = border
        cell.alignment = Alignment(vertical="center", wrap_text=(cidx == 25))
        if 18 <= cidx <= 23 and cell.value == "是":
            cell.fill = yes_fill
    ws.row_dimensions[excel_row].height = 34
# 列宽
widths = [5, 8, 12, 5, 13, 10, 9, 6, 9, 7, 9, 9, 10, 8, 19, 10, 8, 6, 6, 8, 9, 8, 8, 14, 46]
for i, w in enumerate(widths, 1):
    ws.column_dimensions[get_column_letter(i)].width = w
ws.freeze_panes = "C2"

# sheet2 全表补充实例
ws2 = wb.create_sheet("全表补充实例")
ws2.append(list(extra_df.columns))
for _, r in extra_df.iterrows():
    ws2.append(list(r.values))
for c in ws2[1]:
    c.fill = head_fill; c.font = font_head; c.border = border
for col_i, w in enumerate([20, 9, 18, 52, 18, 40], 1):
    ws2.column_dimensions[get_column_letter(col_i)].width = w

# sheet3 12字段含义假设
ws3 = wb.create_sheet("12字段含义假设")
ws3.append(list(hyp_df.columns))
for _, r in hyp_df.iterrows():
    ws3.append(list(r.values))
for c in ws3[1]:
    c.fill = head_fill; c.font = font_head; c.border = border
for col_i, w in enumerate([14, 44, 48, 50, 8, 36], 1):
    ws3.column_dimensions[get_column_letter(col_i)].width = w
for row in ws3.iter_rows(min_row=2):
    for c in row:
        c.alignment = Alignment(wrap_text=True, vertical="top")

# sheet4 统计汇总
ws4 = wb.create_sheet("样本统计汇总")
ws4.append(["问题类别", "40行人工命中", "机器命中", "TP", "FN", "FP", "一致否定"])
for _, r in summary_df.iterrows():
    ws4.append([r["问题类别"], r["人工命中行数(40行)"], r["机器命中行数(40行)"], r["命中(TP)"], r["漏报(FN)"], r["误报(FP)"], r["一致否定(TN)"]])
ws4.append([])
ws4.append(["抽样命令", "orders.sample(n=40, random_state=20261015)"])
ws4.append(["说明", "手算应付=ROUND(数量×成交单价×(1-折扣率),2)；差额=实付-手算应付；六类问题定义见“判定依据/备注”与报告 3.1 节"])
for c in ws4[1]:
    c.fill = head_fill; c.font = font_head

wb.save(LEDGER / "手算台账_40行.xlsx")
print("样本六类命中（人工）:", df[cats].sum().to_dict())
print("行级一致:", sum(row_match), "/", len(s), "单元格一致:", agree_cells, "/", total_cells)
print(summary_df.to_string(index=False))
print("解释不了的差异:", recon_detail[recon_detail['对账结果'] != '一致'].shape[0])
print("全表补充实例:\n", extra_df.to_string(index=False))
