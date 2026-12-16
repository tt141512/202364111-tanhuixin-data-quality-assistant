# -*- coding: utf-8 -*-
# 作者：谭惠馨（学号 202364111）｜《人工智能工具应用实践》期末大作业 题目A
"""
04_可视化.py — 生成报告图表（PNG ≥150dpi、宽度 ≥1200px，中文正常、负号正常）
输出：04_报告/图表/图1..图5_*.png
运行：python 04_可视化.py
"""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MID = ROOT / "02_分析" / "中间结果"
OUT = ROOT / "04_报告" / "图表"
OUT.mkdir(parents=True, exist_ok=True)

# 中文字体与负号
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "SimSun"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["font.size"] = 10.5
plt.rcParams["axes.titlesize"] = 14
plt.rcParams["figure.dpi"] = 150
plt.rcParams["savefig.dpi"] = 150

C1 = "#4C72B0"   # v1 蓝
C2 = "#DD8452"   # v2 橙
C3 = "#8172B3"   # 辅助紫
C4 = "#64B5CD"   # 辅助青
GRID = "#D9D9D9"

score_dim = pd.read_csv(MID / "质量分_按维度对比.csv")
score_tab = pd.read_csv(MID / "质量分_总表.csv")
rules = pd.read_csv(MID / "质量规则清单_含命中数.csv")
detail = pd.read_csv(MID / "规则命中明细.csv")
sens = pd.read_csv(MID / "权重敏感性.csv")
raw_counts = {"orders": 25997, "customers": 2500, "products": 400, "refunds": 200}
tbl_cn = {"orders": "订单表\norders", "customers": "客户表\ncustomers", "products": "商品表\nproducts", "refunds": "退款表\nrefunds"}
tbl_short = {"orders": "订单表", "customers": "客户表", "products": "商品表", "refunds": "退款表"}

# 计分规则并集命中行（去重）
scored_ids = set(rules.loc[rules["是否计分"] == "是", "规则编号"])
prob = {}
for ver in ["v1", "v2"]:
    dd = detail[(detail["版本"] == ver) & (detail["规则编号"].isin(scored_ids))]
    g = dd.groupby("表")["源表行号"].nunique().to_dict()
    prob[ver] = {t: int(g.get(t, 0)) for t in raw_counts}

# ---------- 图1 按质量维度的得分对比 ----------
piv = score_dim.pivot(index="质量维度", columns="版本", values="维度得分").reindex(
    ["完整性", "唯一性", "有效性", "一致性", "参照完整性", "及时性"])
fig, ax = plt.subplots(figsize=(11.5, 6.4))
y = np.arange(len(piv)); h = 0.36
b1 = ax.barh(y + h / 2, piv["v1"], height=h, color=C1, label="v1（变更前，3 张表）")
b2 = ax.barh(y - h / 2, piv["v2"], height=h, color=C2, label="v2（变更后，4 张表）")
for bars in (b1, b2):
    for b in bars:
        w = b.get_width()
        ax.text(w + 0.18, b.get_y() + b.get_height() / 2, f"{w:.2f}", va="center", fontsize=9.6)
deltas = piv["v2"] - piv["v1"]
ax.set_yticks(y)
ax.set_yticklabels([f"{d}（{deltas[d]:+.2f} 分）" for d in piv.index])
ax.invert_yaxis()
ax.set_xlim(60, 102)
ax.set_xlabel("维度得分（分，满分 100；横轴自 60 起以便展示差异）")
ax.set_title("图1  按质量维度的得分对比：v1 与 v2（全表记录数加权，基准日 2026-12-01）", pad=14)
ax.grid(axis="x", color=GRID, linestyle="--", linewidth=0.7, alpha=0.8)
ax.set_axisbelow(True)
for sp in ["top", "right"]:
    ax.spines[sp].set_visible(False)
fig.legend(loc="lower center", bbox_to_anchor=(0.5, 0.062), ncol=2, frameon=False, fontsize=10)
fig.text(0.01, 0.015, "口径：维度得分 = 100 − 100 × 该维度去重命中行数 ÷ 参与统计行数；v1 为 3 表 28,897 行，v2 为 4 表 29,097 行。括号内为 v2 相对 v1 变化。"
                      "数据来源：02_分析/中间结果/质量分_按维度对比.csv。", fontsize=8.6, color="#555555")
fig.tight_layout(rect=(0, 0.105, 1, 1))
fig.savefig(OUT / "图1_按质量维度的得分对比.png", bbox_inches="tight")
plt.close(fig)

# ---------- 图2 按表的记录数与问题数对比 ----------
tables = ["orders", "customers", "products", "refunds"]
fig, axes = plt.subplots(1, 2, figsize=(13.2, 6.2), gridspec_kw={"width_ratios": [1, 1.15]})
ax1, ax2 = axes
x = np.arange(len(tables))
recs = [raw_counts[t] for t in tables]
bars = ax1.bar(x, recs, width=0.55, color=[C1, C1, C1, C4])
ax1.set_yscale("log")
ax1.set_ylim(80, 80000)
ax1.set_xticks(x); ax1.set_xticklabels([tbl_cn[t] for t in tables])
ax1.set_ylabel("记录数（条，对数刻度）")
ax1.set_title("（a）各表记录数（条）", fontsize=12)
for b, v in zip(bars, recs):
    ax1.text(b.get_x() + b.get_width() / 2, v * 1.18, f"{v:,}", ha="center", va="bottom", fontsize=9.6)
ax1.grid(axis="y", color=GRID, linestyle="--", linewidth=0.7)
ax1.set_axisbelow(True)
for s in ["top", "right"]:
    ax1.spines[s].set_visible(False)

w = 0.36
p1 = [prob["v1"].get(t, 0) for t in tables]
p2 = [prob["v2"].get(t, 0) for t in tables]
b1 = ax2.bar(x - w / 2, p1, width=w, color=C1, label="v1 问题记录数")
b2 = ax2.bar(x + w / 2, p2, width=w, color=C2, label="v2 问题记录数")
for bars in (b1, b2):
    for b, t in zip(bars, tables):
        v = b.get_height()
        if v <= 0:
            continue
        rate = v / raw_counts[t] * 100
        ax2.text(b.get_x() + b.get_width() / 2, v + 180, f"{int(v):,}\n({rate:.1f}%)", ha="center", va="bottom", fontsize=8.2)
ax2.set_xticks(x); ax2.set_xticklabels([tbl_cn[t] for t in tables])
ax2.set_ylabel("问题记录数（条，计分规则并集去重）")
ax2.set_ylim(0, max(max(p1), max(p2)) * 1.32)
ax2.set_title("（b）问题记录数与占本表比例（条 / %）", fontsize=12)
ax2.grid(axis="y", color=GRID, linestyle="--", linewidth=0.7)
ax2.set_axisbelow(True)
ax2.legend(loc="upper right", frameon=False)
for s in ["top", "right"]:
    ax2.spines[s].set_visible(False)
ref_v = prob["v2"].get("refunds", 0)
ref_rate = ref_v / raw_counts["refunds"] * 100
ax2.annotate(f"v2 新增退款表：\n问题 {ref_v} 条，占 {ref_rate:.1f}%", xy=(3 + w / 2, ref_v), xytext=(1.62, max(max(p1), max(p2)) * 0.42),
             fontsize=9.2, color="#8B4513", arrowprops=dict(arrowstyle="->", color="#8B4513", lw=1.0),
             bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="none", alpha=0.85))
fig.suptitle("图2  按表的记录数与问题数对比（v1 与 v2；基准日 2026-12-01）", fontsize=14, y=1.01)
fig.text(0.01, 0.01, "口径：问题记录数 = 同一张表内计分规则命中的行号去重并集（一行可同时命中多条规则只计 1 次），不含待确认规则 R38；"
                     "orders 为原始 25,997 行（含 250 条重复多余行）。数据来源：规则命中明细.csv、质量规则清单_含命中数.csv。", fontsize=8.4, color="#555555")
fig.tight_layout(rect=(0, 0.05, 1, 0.98))
fig.savefig(OUT / "图2_按表的记录数与问题数对比.png", bbox_inches="tight")
plt.close(fig)

# ---------- 图3 规则命中数排行（Top 16） ----------
r2 = rules.copy()
r2["排序值"] = r2[["命中数_v1", "命中数_v2"]].fillna(0).max(axis=1)
r2 = r2[(r2["排序值"] > 0) & (r2["是否计分"] == "是")].sort_values("排序值", ascending=False).head(16)
r2["标签"] = r2["规则编号"] + " " + r2["规则名称"]
fig, ax = plt.subplots(figsize=(11.8, 7.2))
yy = np.arange(len(r2)); hh = 0.38
v1 = r2["命中数_v1"].fillna(0).astype(float).values
v2 = r2["命中数_v2"].fillna(0).astype(float).values
ax.barh(yy + hh / 2, v1, height=hh, color=C1, label="v1 命中数")
ax.barh(yy - hh / 2, v2, height=hh, color=C2, label="v2 命中数")
for i in range(len(r2)):
    if v1[i] > 0:
        ax.text(v1[i] + 18, yy[i] + hh / 2, f"{int(v1[i])}", va="center", fontsize=8.8)
    if v2[i] > 0:
        ax.text(v2[i] + 18, yy[i] - hh / 2, f"{int(v2[i])}", va="center", fontsize=8.8)
ax.set_yticks(yy); ax.set_yticklabels(r2["标签"], fontsize=9.2)
ax.invert_yaxis()
ax.set_xlabel("命中记录数（条）")
ax.set_xlim(0, max(v1.max(), v2.max()) * 1.18)
ax.set_title("图3  计分规则命中数排行（Top 16，v1 与 v2 对比）", pad=12)
ax.grid(axis="x", color=GRID, linestyle="--", linewidth=0.7)
ax.set_axisbelow(True)
for s in ["top", "right"]:
    ax.spines[s].set_visible(False)
ax.legend(loc="lower right", frameon=False)
maxv = max(v1.max(), v2.max())
ax.set_xlim(0, maxv * 1.30)
ax.text(maxv * 0.83, len(r2) * 0.60, "R11 销售渠道取值规范\nv1 命中 1,587 → v2 命中 0\n（channel_map 口径统一，非记录被修复）",
        fontsize=9.3, color="#8B4513", va="center",
        bbox=dict(boxstyle="round,pad=0.45", fc="#FFF7EC", ec="#DD8452", lw=0.8, alpha=0.95))
fig.text(0.01, 0.012, "口径：仅列入「是否计分=是」且两版本至少一个命中>0 的规则；v2 新增规则（R27—R39）在 v1 无命中按 0 处理、不绘 v1 柱。"
                      "数据来源：质量规则清单_含命中数.csv。", fontsize=8.4, color="#555555")
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(OUT / "图3_规则命中数排行.png", bbox_inches="tight")
plt.close(fig)

# ---------- 图4 权重敏感性（龙卷风图） ----------
base_score = float(sens["基准综合分"].iloc[0])
dims = sens["质量维度"].tolist()
up = sens["变化+10pp"].astype(float).values
down = sens["变化-10pp"].astype(float).values
fig, ax = plt.subplots(figsize=(11.5, 6.0))
yy = np.arange(len(dims))
ax.barh(yy, up, height=0.5, color=C2, label="该维度权重 +10 个百分点")
ax.barh(yy, down, height=0.5, color=C1, label="该维度权重 −10 个百分点")
for i in range(len(dims)):
    u = up[i]; d = down[i]
    ax.text(u + (0.015 if u >= 0 else -0.015), yy[i] + 0.13, f"+{u:.2f}" if u >= 0 else f"{u:.2f}",
            va="center", ha="left" if u >= 0 else "right", fontsize=9.4)
    ax.text(d + (0.015 if d >= 0 else -0.015), yy[i] - 0.13, f"+{d:.2f}" if d >= 0 else f"{d:.2f}",
            va="center", ha="left" if d >= 0 else "right", fontsize=9.4)
ax.axvline(0, color="#333333", linewidth=1.0)
ax.set_yticks(yy); ax.set_yticklabels(dims)
ax.invert_yaxis()
ax.set_xlim(min(down.min(), up.min()) - 0.16, max(down.max(), up.max()) + 0.16)
ax.set_xlabel("综合质量分相对基准的变化（分）")
ax.set_title(f"图4  质量分权重敏感性：单一维度权重上下调 10 个百分点（v2 基准综合分 {base_score:.2f}）", pad=12)
ax.grid(axis="x", color=GRID, linestyle="--", linewidth=0.7)
ax.set_axisbelow(True)
for s in ["top", "right", "left"]:
    ax.spines[s].set_visible(False)
fig.legend(loc="lower center", bbox_to_anchor=(0.5, 0.062), ncol=2, frameon=False, fontsize=10)
fig.text(0.01, 0.012, "口径：基准权重 完整性25/唯一性15/有效性20/一致性20/参照完整性10/及时性10；调整某维度±10pp 后，其余五维按原比例缩放使总权重仍为100%；"
                      "以 v2 综合质量分 93.95 为基准。数据来源：权重敏感性.csv。", fontsize=8.4, color="#555555")
fig.tight_layout(rect=(0, 0.115, 1, 1))
fig.savefig(OUT / "图4_权重敏感性.png", bbox_inches="tight")
plt.close(fig)

# ---------- 图5 按表质量分 v1 vs v2 ----------
tab = score_tab.pivot(index="表", columns="版本", values="表质量分").reindex(tables)
fig, ax = plt.subplots(figsize=(11.2, 5.8))
x = np.arange(len(tables)); w = 0.34
v1s = tab["v1"].fillna(0).values; v2s = tab["v2"].fillna(0).values
b1 = ax.bar(x - w / 2, v1s, width=w, color=C1, label="v1")
b2 = ax.bar(x + w / 2, v2s, width=w, color=C2, label="v2")
for i, t in enumerate(tables):
    if t != "refunds":
        ax.text(x[i] - w / 2, v1s[i] + 0.12, f"{v1s[i]:.2f}", ha="center", fontsize=9.6)
    else:
        ax.text(x[i] - w / 2, 62.2, "v1 无此表", ha="center", fontsize=8.4, color="#777777")
    ax.text(x[i] + w / 2, v2s[i] + 0.12, f"{v2s[i]:.2f}", ha="center", fontsize=9.6)
ax.set_xticks(x); ax.set_xticklabels([tbl_cn[t] for t in tables])
ax.set_ylim(60, 104)
ax.set_ylabel("表质量分（分，满分 100；纵轴自 60 起）")
ax.set_title("图5  按表的表质量分对比（v1 与 v2，基准日 2026-12-01）", pad=12)
ax.grid(axis="y", color=GRID, linestyle="--", linewidth=0.7)
ax.set_axisbelow(True)
for s in ["top", "right"]:
    ax.spines[s].set_visible(False)
ax.set_title("图5  按表的表质量分对比（v1 与 v2，基准日 2026-12-01）", pad=30)
ax.text(0.5, 1.015, "蓝柱=v1，橙柱=v2；订单表 +1.13 分（渠道映射）｜客户表 −8.57 分（prefer_channel 空值 898 条）｜商品表 0.00｜退款表新增 96.35",
        transform=ax.transAxes, ha="center", va="bottom", fontsize=9.3, color="#8B4513")
fig.text(0.01, 0.012, "口径：表质量分 = 100 − Σ(维度权重 × 该表该维度去重缺陷率)；各表行数：orders 25,997、customers 2,500、products 400、refunds 200。"
                      "数据来源：质量分_总表.csv。", fontsize=8.4, color="#555555")
fig.tight_layout(rect=(0, 0.045, 1, 1))
fig.savefig(OUT / "图5_按表质量分对比.png", bbox_inches="tight")
plt.close(fig)

print("图表已生成：")
for f in sorted(OUT.glob("*.png")):
    from PIL import Image
    im = Image.open(f)
    print(f"  {f.name}: {im.size[0]}x{im.size[1]}px, dpi={im.info.get('dpi')}")
print("问题记录数 v1:", prob["v1"], "v2:", prob["v2"])
print("维度得分:\n", score_dim.head(12).to_string(index=False))
print(sens.to_string(index=False))
