# -*- coding: utf-8 -*-
# 作者：谭惠馨（学号 202364111）｜《人工智能工具应用实践》期末大作业 题目A
"""
05_生成应用.py — 生成单文件离线应用 03_应用/index.html
读取 02_分析/数据字典.csv、02_分析/中间结果/*.csv，嵌入 JSON，无需联网或服务端。
运行：python 05_生成应用.py
"""
from pathlib import Path
import json
import math
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MID = ROOT / "02_分析" / "中间结果"
APP = ROOT / "03_应用"
APP.mkdir(parents=True, exist_ok=True)


def read(name):
    return pd.read_csv(MID / name, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def num_or_none(v):
    if v is None:
        return None
    s = str(v).strip()
    if s in ("", "nan", "None"):
        return None
    try:
        f = float(s)
        return int(f) if f.is_integer() else round(f, 4)
    except ValueError:
        return s


dic = pd.read_csv(ROOT / "02_分析" / "数据字典.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig")
rules = read("质量规则清单_含命中数.csv")
scores = read("质量分_总表.csv")
dims = read("质量分_按维度对比.csv")
sens = read("权重敏感性.csv")
diff = read("v1_v2_差异汇总.csv")
chan = read("渠道映射影响_v1v2.csv")
status_tab = read("订单状态与退款记录交叉表.csv")
refund_orphan = read("退款孤儿清单.csv")
refund_over = read("退款超付清单.csv")
refund_future = read("退款未来日期清单.csv")
refund_baddate = read("退款日期早于下单清单.csv")
detail = read("规则命中明细.csv")

rule_list = []
for _, r in rules.iterrows():
    rule_list.append({
        "id": r["规则编号"], "name": r["规则名称"], "dim": r["质量维度"], "table": r["适用表"],
        "fields": r["检查字段"], "ver": r["生效版本"], "cond": r["判定条件"], "threshold": r["阈值或参数"],
        "sev": r["严重级别"], "scored": r["是否计分"] == "是", "note": r["口径说明"],
        "v1": num_or_none(r["命中数_v1"]), "v2": num_or_none(r["命中数_v2"]),
        "rate_v1": None if str(r["命中率_v1"]).strip() in ("", "nan") else round(float(r["命中率_v1"]), 2),
    })

# 明细压缩为数组，减小体积
DETAIL_COLS = ["版本", "规则编号", "表", "源表行号", "定位", "字段", "原值", "证据说明"]
detail_arr = []
for col in DETAIL_COLS:
    detail[col] = detail[col].fillna("").astype(str)
detail_arr = detail[DETAIL_COLS].values.tolist()

score_recs = scores.to_dict(orient="records")
for r in score_recs:
    r["表行数"] = int(float(r["表行数"])); r["表质量分"] = float(r["表质量分"]); r["综合质量分"] = float(r["综合质量分"]); r["记录数占比%"] = float(r["记录数占比%"])
dim_recs = dims.to_dict(orient="records")
for r in dim_recs:
    for k in ["缺陷记录数", "统计行数"]:
        r[k] = int(float(r[k]))
    for k in ["加权缺陷率%", "维度得分"]:
        r[k] = float(r[k])
sens_recs = sens.to_dict(orient="records")
for r in sens_recs:
    for k, v in list(r.items()):
        if k != "质量维度":
            r[k] = float(v)

data = {
    "meta": {"title": "云栖生活用品有限公司 · 数据资产目录与质量巡检助手", "version": "v2",
             "baseDate": "2026-12-01", "seed": 20261015, "student": "202364111 谭惠馨"},
    "dict": dic.to_dict(orient="records"),
    "rules": rule_list,
    "detail": detail_arr,
    "detailCols": DETAIL_COLS,
    "scores": score_recs,
    "dims": dim_recs,
    "sens": sens_recs,
    "diff": diff.to_dict(orient="records"),
    "chan": chan.to_dict(orient="records"),
    "statusTab": status_tab.to_dict(orient="records"),
    "orphan": refund_orphan[["refund_id", "order_id", "line_no", "refund_date", "refund_amount", "refund_reason"]].to_dict(orient="records"),
    "over": refund_over[["refund_id", "order_id", "line_no", "refund_amount", "pay_amount", "超出金额"]].to_dict(orient="records"),
    "future": refund_future[["refund_id", "order_id", "line_no", "refund_date", "refund_amount"]].to_dict(orient="records"),
    "baddate": refund_baddate[["refund_id", "order_id", "line_no", "refund_date", "od_std", "refund_amount"]].to_dict(orient="records"),
    "tables": [
        {"name": "orders", "cn": "订单表", "rows": 25997, "rowsClean": 25747, "cols": 14, "system": "交易系统",
         "grain": "一行 = 一个订单行（同一 order_id 可 1—4 行）", "pk": "order_id + line_no（复合主键）",
         "theme": "交易 / 销售", "update": "实时", "owner": "交易系统管理员", "desc": "订单行级明细，含金额、折扣、渠道、状态与时间；250 条完全重复多余行已识别。"},
        {"name": "customers", "cn": "客户表", "rows": 2500, "rowsClean": 2500, "cols": 11, "system": "CRM",
         "grain": "一行 = 一个客户（customer_id 唯一）", "pk": "customer_id", "theme": "客户 / 会员",
         "update": "新增/变更时", "owner": "CRM 系统管理员", "desc": "客户主数据；v1 9 字段，v2 新增 is_blacklist、prefer_channel 两个字段。"},
        {"name": "products", "cn": "商品表", "rows": 400, "rowsClean": 400, "cols": 8, "system": "商品中心",
         "grain": "一行 = 一个 SKU", "pk": "product_id", "theme": "商品 / 供应链",
         "update": "调价/变更时", "owner": "商品中心数据管理员", "desc": "商品主数据；品类存在 22 种写法，可 100% 归并为 8 个标准品类。"},
        {"name": "refunds", "cn": "退款表（v2 新增）", "rows": 200, "rowsClean": 200, "cols": 6, "system": "交易系统",
         "grain": "一行 = 一笔退款流水（同一订单行可分次退款）", "pk": "refund_id", "theme": "交易 / 售后",
         "update": "实时", "owner": "交易系统退款岗", "desc": "变更单 CR-A-01 新增；200 条中 185 条可关联订单行、15 条孤儿，12 条超付/累计超付。"},
    ],
    "lineage": [
        {"from": "orders.customer_id", "to": "customers.customer_id", "rel": "N : 1", "card": "一个客户对应多个订单行",
         "stat": "24,700 行可关联｜空 1,020｜孤儿 277（C99999）", "status": "部分异常", "rule": "R01 / R22"},
        {"from": "orders.product_id", "to": "products.product_id", "rel": "N : 1", "card": "一个商品对应多个订单行",
         "stat": "25,482 行可关联｜孤儿 515（P9999）", "status": "部分异常", "rule": "R23"},
        {"from": "orders.store_id", "to": "门店字典 S01—S06", "rel": "N : 1", "card": "门店非独立物理表，由业务字典约束",
         "stat": "非空 7,668 行｜S99 孤儿 176｜线下 7,404 全覆盖", "status": "部分异常", "rule": "R20 / R24"},
        {"from": "refunds.(order_id,line_no)", "to": "orders.(order_id,line_no)", "rel": "N : 1", "card": "同一订单行可分次部分退款（200 条覆盖 199 个订单行键）",
         "stat": "185 条可关联｜15 条孤儿｜单笔超付 10｜累计超付 12", "status": "新增-异常", "rule": "R27 / R30 / R34"},
        {"from": "channel_map.旧值", "to": "orders.channel", "rel": "7 : 1", "card": "7 种历史写法 → 4 个标准渠道（多对一映射）",
         "stat": "线上商城→线上、OFFLINE→线下、'小程序 '→小程序", "status": "v2 口径统一", "rule": "R11 / R39"},
    ],
}

payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

HTML = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>数据资产目录与质量巡检助手 · 题目A</title>
<style>
:root{--bg:#f5f7fa;--card:#fff;--line:#e5e8ee;--text:#1f2937;--muted:#6b7280;--blue:#2f5d8a;--blue-l:#eaf1f8;--blue2:#4c72b0;--orange:#c2713a;--orange-l:#fdf1e7;--green:#2e7d5b;--red:#b4453a;--radius:12px}
*{box-sizing:border-box}html,body{margin:0;padding:0}body{font-family:"Microsoft YaHei","PingFang SC","Noto Sans CJK SC",Arial,sans-serif;background:var(--bg);color:var(--text);font-size:14px;line-height:1.6}
a{color:var(--blue)}
.topbar{height:64px;background:#fff;border-bottom:1px solid var(--line);display:flex;align-items:center;gap:18px;padding:0 22px;position:sticky;top:0;z-index:20}
.brand{display:flex;flex-direction:column;min-width:320px}.brand b{font-size:16px;letter-spacing:.2px}.brand span{font-size:11px;color:var(--muted)}
.search{flex:1;max-width:520px;margin-left:12px;position:relative}.search input{width:100%;height:36px;border:1px solid var(--line);border-radius:9px;padding:0 12px 0 34px;background:#fafbfc;font-size:13px;outline:none}
.search input:focus{border-color:var(--blue2);background:#fff}.search:before{content:"⌕";position:absolute;left:12px;top:5px;color:var(--muted);font-size:18px}
.badge{margin-left:auto;display:flex;gap:8px;align-items:center;flex-wrap:wrap}.badge span{font-size:12px;background:var(--blue-l);color:var(--blue);padding:4px 10px;border-radius:99px}.badge span.o{background:var(--orange-l);color:var(--orange)}
.layout{display:flex;min-height:calc(100vh - 64px)}.side{width:210px;flex:0 0 210px;background:#fff;border-right:1px solid var(--line);padding:16px 12px;position:sticky;top:64px;height:calc(100vh - 64px);overflow:auto}
.nav{display:flex;flex-direction:column;gap:3px}.nav button{border:0;background:transparent;text-align:left;padding:10px 12px;border-radius:8px;font-size:13.5px;color:#374151;cursor:pointer;display:flex;align-items:center;gap:9px}
.nav button:hover{background:#f3f5f8}.nav button.active{background:var(--blue-l);color:var(--blue);font-weight:700}.nav .ico{width:18px;text-align:center;opacity:.8}
.side-foot{margin-top:22px;padding:12px;border-top:1px dashed var(--line);font-size:11.5px;color:var(--muted);line-height:1.8}
.main{flex:1;padding:22px 26px 48px;min-width:0}
.page-title{display:flex;align-items:flex-end;gap:12px;margin-bottom:4px}.page-title h1{font-size:20px;margin:0}.page-title p{margin:0 0 2px;color:var(--muted);font-size:12.5px}
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:16px 18px;margin-bottom:16px;box-shadow:0 1px 2px rgba(15,23,42,.03)}
.card h2{font-size:15px;margin:0 0 10px}.card h3{font-size:13.5px;margin:12px 0 6px}
.kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:12px;margin-bottom:16px}.kpi{background:#fff;border:1px solid var(--line);border-radius:12px;padding:14px 15px}.kpi .v{font-size:24px;font-weight:700;color:var(--blue);line-height:1.2}.kpi .l{font-size:12px;color:var(--muted);margin-top:5px}.kpi .d{font-size:11px;color:var(--orange);margin-top:3px}
.grid2{display:grid;grid-template-columns:1.05fr .95fr;gap:16px}.grid3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}
table.tbl{width:100%;border-collapse:collapse;font-size:12.8px}table.tbl th{background:#f7f9fc;color:#3b4a5d;text-align:left;padding:8px 9px;border-bottom:1px solid var(--line);font-weight:600;white-space:nowrap;position:sticky;top:0}
table.tbl td{padding:7px 9px;border-bottom:1px solid #eef0f4;vertical-align:top}table.tbl tr:hover td{background:#fafcff}.table-wrap{overflow:auto;max-height:560px;border:1px solid var(--line);border-radius:9px}table.tbl.dict{min-width:1640px}table.tbl.dict td{white-space:normal}table.tbl.dict th{white-space:nowrap}
.mono{font-family:Consolas,"SFMono-Regular",monospace;font-size:12px}.muted{color:var(--muted)}.small{font-size:11.8px}.right{text-align:right}.nowrap{white-space:nowrap}
.pill{display:inline-block;padding:1px 8px;border-radius:99px;font-size:11px;background:#eef2f7;color:#475569;white-space:nowrap}.pill.high{background:#fbe9e7;color:#b4453a}.pill.mid{background:#fdf1e7;color:#a85a22}.pill.low{background:#eaf1f8;color:#2f5d8a}.pill.ok{background:#e8f5ee;color:#2e7d5b}.pill.v2{background:#fdf1e7;color:#c2713a}
.bars .row{display:flex;align-items:center;gap:10px;margin:7px 0}.bars .name{width:230px;font-size:12.5px;color:#374151;flex:0 0 auto}.bars .track{flex:1;height:16px;background:#eef1f5;border-radius:4px;overflow:hidden;position:relative}.bars .fill{height:100%;background:linear-gradient(90deg,#4c72b0,#6b94c7);border-radius:4px}.bars .val{width:78px;text-align:right;font-size:12px;color:#1f2937;font-variant-numeric:tabular-nums}
.tablecard{cursor:pointer;transition:.15s;border:1px solid var(--line);background:#fff;border-radius:12px;padding:15px 16px}.tablecard:hover{border-color:var(--blue2);box-shadow:0 4px 14px rgba(47,93,138,.10)}.tablecard .t{display:flex;align-items:center;gap:8px;font-weight:700;font-size:14.5px}.tablecard .meta{font-size:12px;color:var(--muted);margin:8px 0 5px}.tablecard .desc{font-size:12.3px;color:#4b5563}
.filters{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:10px}.filters input,.filters select{height:32px;border:1px solid var(--line);border-radius:7px;padding:0 9px;font-size:12.5px;background:#fff;color:#374151;outline:none}.filters input{min-width:210px}
.insight{padding:8px 12px;border-left:3px solid var(--orange);background:#fffaf5;margin:8px 0;border-radius:0 6px 6px 0;font-size:13px}
.lineage-wrap{overflow:auto}.lineage-svg{min-width:900px;width:100%}.legend{display:flex;gap:16px;font-size:12px;color:var(--muted);margin-top:8px;flex-wrap:wrap}
.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;vertical-align:-2px;margin-right:4px}
.change-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}.change{border:1px solid var(--line);border-radius:10px;padding:13px 14px;background:#fff}.change .tag{font-size:11px;color:var(--orange);font-weight:700}.change b{display:block;margin:3px 0 6px;font-size:13.5px}.change p{margin:0;font-size:12.4px;color:#4b5563}
.btn{display:inline-block;border:1px solid var(--line);background:#fff;color:var(--blue);border-radius:7px;padding:4px 10px;font-size:12px;cursor:pointer;margin-left:6px}.btn:hover{background:var(--blue-l);border-color:var(--blue2)}
.pager{display:flex;align-items:center;gap:8px;margin-top:10px;font-size:12.5px;color:var(--muted)}.pager button{border:1px solid var(--line);background:#fff;border-radius:6px;padding:3px 9px;cursor:pointer}.pager button:disabled{opacity:.4;cursor:default}
.code{font-family:Consolas,monospace;font-size:11.8px;background:#f6f8fa;border:1px solid #e8ebf0;border-radius:6px;padding:2px 6px;color:#334155;white-space:normal;word-break:break-all}
.hidden{display:none}.empty{padding:26px;text-align:center;color:var(--muted)}
.split{display:grid;grid-template-columns:1.2fr .8fr;gap:16px}.stat-list{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}.stat{border:1px solid var(--line);border-radius:9px;padding:10px 12px}.stat b{display:block;font-size:19px;color:var(--blue)}.stat span{font-size:11.8px;color:var(--muted)}
.note{font-size:11.8px;color:var(--muted);margin-top:8px;line-height:1.7}
@media(max-width:1100px){.kpis{grid-template-columns:repeat(3,1fr)}.grid2,.split{grid-template-columns:1fr}.change-grid{grid-template-columns:1fr}.topbar{height:auto;flex-wrap:wrap;padding:10px 14px}.layout{flex-direction:column}.side{width:100%;height:auto;position:static;border-right:0;border-bottom:1px solid var(--line)}.nav{flex-direction:row;flex-wrap:wrap}.main{padding:16px}}
</style>
</head>
<body>
<div class="topbar">
  <div class="brand"><b>云栖生活 · 数据资产目录与质量巡检助手</b><span>题目 A ｜ 离线单文件应用 ｜ 变更单 CR-A-01 已纳入 v2</span></div>
  <div class="search"><input id="globalSearch" placeholder="搜索字段名 / 业务含义 / 表名，回车跳转数据字典…"></div>
  <div class="badge"><span>巡检基准日 2026-12-01</span><span>随机种子 20261015</span><span class="o">v2 · 4 表 33 字段 39 条规则</span></div>
</div>
<div class="layout">
  <aside class="side">
    <div class="nav" id="nav"></div>
    <div class="side-foot">
      数据均为课程模拟脱敏数据，仅用于教学。<br>
      原始文件只读；清洗结果另存。<br>
      质量分与命中数可回到源表行号复核。
    </div>
  </aside>
  <main class="main" id="main"></main>
</div>
<script id="app-data" type="application/json">__DATA__</script>
<script>
const DATA = JSON.parse(document.getElementById('app-data').textContent);
const RULE_BY_ID = Object.fromEntries(DATA.rules.map(r => [r.id, r]));
const TBL_CN = {orders:'订单表', customers:'客户表', products:'商品表', refunds:'退款表'};
const DIM_CN = ['完整性','唯一性','有效性','一致性','参照完整性','及时性'];
const NAV = [
  ['overview','总览','◈'],['assets','数据资产','▦'],['dict','数据字典','≡'],['lineage','数据血缘','⇄'],
  ['quality','质量巡检','◉'],['rules','规则库','✓'],['changes','变更响应','↻'],['ledger','问题台账','☰']
];
const state = {view:'overview', ver:'v2', dictQ:'', dictTable:'all', ruleDim:'all', ruleTable:'all', ruleVer:'v2',
  ledgerVer:'v2', ledgerTable:'all', ledgerRule:'all', ledgerQ:'', page:1, pageSize:40, qVer:'v2'};

function esc(s){return String(s===null||s===undefined?'':s).replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));}
function fmt(n){return n===null||n===undefined?'—':Number(n).toLocaleString('zh-CN');}
function pct(n,d){return d? (n/d*100).toFixed(2)+'%':'—';}
function sevPill(s){const cls=s==='高'?'high':(s==='中'?'mid':'low');return `<span class="pill ${cls}">${esc(s)}</span>`;}

function renderNav(){
  document.getElementById('nav').innerHTML = NAV.map(([k,label,ico])=>
    `<button class="${state.view===k?'active':''}" onclick="go('${k}')"><span class="ico">${ico}</span>${label}</button>`).join('');
}
function go(v){state.view=v; state.page=1; try{history.replaceState(null,'','#'+v);}catch(e){} renderNav(); render(); window.scrollTo({top:0,behavior:'instant'});}

function render(){const el=document.getElementById('main'); const fn={overview:viewOverview,assets:viewAssets,dict:viewDict,lineage:viewLineage,quality:viewQuality,rules:viewRules,changes:viewChanges,ledger:viewLedger}[state.view]; el.innerHTML=fn(); bindView();}

/* ---------- 总览 ---------- */
function viewOverview(){
  const s = DATA.scores.filter(x=>x['版本']==='v2');
  const overall = s.length? s[0]['综合质量分'] : '—';
  const dims2 = DATA.dims.filter(x=>x['版本']==='v2');
  const dims1 = Object.fromEntries(DATA.dims.filter(x=>x['版本']==='v1').map(x=>[x['质量维度'],x['维度得分']]));
  const issues = {orders:5783,customers:1743,products:34,refunds:42};
  const issueTotal = Object.values(issues).reduce((a,b)=>a+b,0);
  const kpi = [
    ['4', '张业务表（v2）', '订单/客户/商品 + 退款表'],
    ['33', '个字段', 'v1 31 + 客户新增 2'],
    ['29,097', '条记录（v2 原始口径）', 'orders 25,997 为主'],
    [overall.toFixed(2), 'v2 综合质量分', 'v1 93.65 → +0.30'],
    ['39', '条质量规则', '计分 38 条 · 覆盖六维度'],
    [fmt(issueTotal), '问题记录（计分规则并集）', '按表去重，退款表 42 条'],
  ];
  const kpiHtml = `<div class="kpis">${kpi.map(k=>`<div class="kpi"><div class="v">${k[0]}</div><div class="l">${k[1]}</div><div class="d">${k[2]}</div></div>`).join('')}</div>`;
  const scoreRows = ['orders','customers','products','refunds'].map(t=>{
    const a=DATA.scores.find(x=>x['版本']==='v1'&&x['表']===t), b=DATA.scores.find(x=>x['版本']==='v2'&&x['表']===t);
    const d = a&&b ? (b['表质量分']-a['表质量分']) : null;
    return `<tr><td><b>${TBL_CN[t]}</b> <span class="mono muted">${t}</span></td><td class="right">${fmt(b['表行数'])}</td><td class="right">${a?a['表质量分'].toFixed(2):'—'}</td><td class="right"><b>${b['表质量分'].toFixed(2)}</b></td><td class="right">${d===null?'新增':(d>=0?'+':'')+d.toFixed(2)}</td></tr>`;
  }).join('');
  const dimBars = dims2.map(d=>{
    const w = Math.max(0, Math.min(100, (d['维度得分']-60)/40*100));
    return `<div class="row"><div class="name">${d['质量维度']}<span class="muted small">（v1 ${dims1[d['质量维度']]?.toFixed(2)??'—'}）</span></div><div class="track"><div class="fill" style="width:${w.toFixed(1)}%"></div></div><div class="val">${d['维度得分'].toFixed(2)}</div></div>`;
  }).join('');
  return `<div class="page-title"><h1>资产总览</h1><p>数据资产 × 质量规则 × 变更响应 一页看清</p></div>
  ${kpiHtml}
  <div class="grid2">
    <div class="card"><h2>按表的表质量分（v1 → v2）</h2>
      <div class="table-wrap" style="max-height:none"><table class="tbl"><thead><tr><th>表</th><th class="right">行数</th><th class="right">v1</th><th class="right">v2</th><th class="right">变化</th></tr></thead><tbody>${scoreRows}</tbody></table></div>
      <div class="note">综合质量分 = Σ(表行数 × 表质量分) ÷ Σ表行数；v2 为 93.95，因订单表占 89.35% 行数，综合分主要受订单表驱动。</div>
    </div>
    <div class="card"><h2>按质量维度的得分（v2，全表记录数加权；横轴自 60 起）</h2><div class="bars">${dimBars}</div>
      <div class="note">有效性由 83.61 升至 88.78（R11 渠道映射 1,587→0）；完整性由 91.64 降至 88.75（客户表 prefer_channel 空值 898 条）。</div>
    </div>
  </div>
  <div class="card"><h2>三条关键结论（先结论，后证据）</h2>
    <div class="insight"><b>① 订单表是资产主体，也是风险主体。</b>订单表 25,997 行占全部记录 89.35%，问题记录 5,783 条；其中 R01 客户编号空 1,020、R02 成本空 1,327、R10 实付为负 784、R07 折扣率 1.5 共 410 条，均可用源表行号定位。</div>
    <div class="insight"><b>② v2 渠道映射使订单表有效性提升，不是质量问题“消失”。</b>R11 命中数 1,587 → 0，是 channel_map 把 7 种历史写法映射到 4 个标准渠道；映射表保留旧值→新值对照，可审计。</div>
    <div class="insight"><b>③ 综合分微升掩盖了客户表下滑。</b>订单表 94.07→95.20，但客户表 88.57→80.00（新增 prefer_channel 空值 898 条，完整率仅 64.08%）；退款表新增 200 条中 42 条命中计分规则（21.0%）。</div>
  </div>`;
}

/* ---------- 数据资产 ---------- */
function viewAssets(){
  const cards = DATA.tables.map(t=>`<div class="tablecard" onclick="filterDictTable('${t.name}')">
    <div class="t">${t.cn} <span class="pill">${t.system}</span> <span class="mono muted">${t.name}</span></div>
    <div class="meta">粒度：${esc(t.grain)}<br>候选主键：<b>${esc(t.pk)}</b> ｜ 主题域：${t.theme} ｜ 字段：${t.cols} ｜ 行数：${fmt(t.rows)}${t.rows!==t.rowsClean?'（清洗后 '+fmt(t.rowsClean)+'）':''}</div>
    <div class="desc">${esc(t.desc)}</div>
    <div class="note">责任人：${t.owner} ｜ 更新频率：${t.update} ｜ 点击查看该表字段 →</div>
  </div>`).join('');
  return `<div class="page-title"><h1>数据资产目录</h1><p>4 张表 · 33 个字段 · 主题域 / 粒度 / 主键 / 来源系统</p></div>
  <div class="grid2" style="grid-template-columns:1fr 1fr">${cards}</div>
  <div class="card"><h2>主题域划分</h2>
    <table class="tbl"><thead><tr><th>主题域</th><th>包含表</th><th>核心资产</th><th>质量关注点</th></tr></thead><tbody>
      <tr><td>交易 / 销售</td><td>orders（25997）、refunds（200，v2）</td><td>订单行、退款流水</td><td>金额勾稽 R18（381）、负实付 R10（784）、时间倒挂 R21（282）</td></tr>
      <tr><td>客户 / 会员</td><td>customers（2500，v2 +2 字段）</td><td>客户主数据、黑名单、偏好渠道</td><td>手机/邮箱缺失与格式、prefer_channel 空 898</td></tr>
      <tr><td>商品 / 供应链</td><td>products（400）</td><td>SKU、标准价/成本价、品类</td><td>品类 34 条英文/空格写法（R17）</td></tr>
      <tr><td>参照 / 字典</td><td>channel_map（7）、门店字典 S01—S06</td><td>渠道映射、门店编码</td><td>渠道 7→4 映射、S99 孤儿 176（R24）</td></tr>
    </tbody></table>
  </div>`;
}
function filterDictTable(t){state.dictTable=t; state.dictQ=''; state.view='dict'; renderNav(); render();}

/* ---------- 数据字典 ---------- */
function viewDict(){
  const tables = ['all',...new Set(DATA.dict.map(r=>r['表名']))];
  const opts = tables.map(t=>`<option value="${t}" ${state.dictTable===t?'selected':''}>${t==='all'?'全部表':TBL_CN[t]+' '+t}</option>`).join('');
  const q = state.dictQ.trim().toLowerCase();
  const rows = DATA.dict.filter(r=>{
    if(state.dictTable!=='all' && r['表名']!==state.dictTable) return false;
    if(!q) return true;
    return Object.values(r).join(' ').toLowerCase().includes(q);
  });
  const body = rows.map(r=>`<tr><td class="mono">${esc(r['表名'])}</td><td class="mono"><b>${esc(r['字段名'])}</b></td><td>${esc(r['业务含义'])}</td><td>${esc(r['数据类型'])}</td><td>${esc(r['是否必填'])}</td><td>${esc(r['取值范围或约束'])}</td><td>${esc(r['来源系统'])}</td><td>${esc(r['责任人'])}</td><td>${esc(r['更新频率'])}</td><td>${esc(r['敏感级别'])}</td><td class="small">${esc(r['判断依据'])}</td></tr>`).join('');
  return `<div class="page-title"><h1>数据字典</h1><p>33 个字段 × 模板 9 项属性（业务含义/类型/必填/取值/来源/责任人/频率/敏感级别/判断依据）</p></div>
  <div class="card">
    <div class="filters"><input id="dictQ" placeholder="搜索字段/含义/取值（如 channel、日期、空值）" value="${esc(state.dictQ)}"><select id="dictTable">${opts}</select><span class="muted small">命中 ${rows.length} / ${DATA.dict.length} 个字段</span></div>
    <div class="table-wrap"><table class="tbl dict"><thead><tr><th>表名</th><th>字段名</th><th>业务含义</th><th>类型</th><th>必填</th><th>取值范围或约束</th><th>来源系统</th><th>责任人</th><th>更新频率</th><th>敏感级别</th><th>判断依据（样本证据）</th></tr></thead><tbody>${body||'<tr><td colspan="11"><div class="empty">没有匹配字段</div></td></tr>'}</tbody></table></div>
    <div class="note">数据来源：02_分析/数据字典.csv；v2 新增字段 is_blacklist、prefer_channel 已纳入（共 33 行）。字段 9 项属性不含表名与字段名两个标识列。</div>
  </div>`;
}

/* ---------- 数据血缘 ---------- */
function viewLineage(){
  const rows = DATA.lineage.map(r=>`<tr><td class="mono">${esc(r.from)}</td><td class="mono">${esc(r.to)}</td><td class="nowrap">${esc(r.rel)}</td><td>${esc(r.card)}</td><td class="small">${esc(r.stat)}</td><td>${r.status.includes('异常')?'<span class="pill high">'+esc(r.status)+'</span>':'<span class="pill ok">'+esc(r.status)+'</span>'}</td><td class="mono">${esc(r.rule)}</td></tr>`).join('');
  return `<div class="page-title"><h1>数据血缘关系（v2）</h1><p>3 张业务表 + 新增退款表 + 渠道映射表 + 门店字典</p></div>
  <div class="card lineage-wrap">
    <svg class="lineage-svg" viewBox="0 0 960 440" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="数据血缘图">
      <defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#4c72b0"/></marker>
      <marker id="arr2" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#c2713a"/></marker></defs>
      <rect x="0" y="0" width="960" height="440" fill="#fbfcfe" rx="10"/>
      <rect x="30" y="30" width="200" height="86" rx="10" fill="#eaf1f8" stroke="#4c72b0" stroke-width="1.4"/>
      <text x="130" y="60" text-anchor="middle" font-size="15" font-weight="700" fill="#1f3b57">商品表 products</text><text x="130" y="82" text-anchor="middle" font-size="12" fill="#475569">400 行 · 8 字段</text><text x="130" y="101" text-anchor="middle" font-size="11" fill="#64748b">主键 product_id</text>
      <rect x="30" y="315" width="200" height="86" rx="10" fill="#eaf1f8" stroke="#4c72b0" stroke-width="1.4"/>
      <text x="130" y="345" text-anchor="middle" font-size="15" font-weight="700" fill="#1f3b57">客户表 customers</text><text x="130" y="367" text-anchor="middle" font-size="12" fill="#475569">2,500 行 · v2 11 字段</text><text x="130" y="386" text-anchor="middle" font-size="11" fill="#64748b">主键 customer_id</text>
      <rect x="380" y="150" width="220" height="126" rx="12" fill="#dce9f6" stroke="#2f5d8a" stroke-width="2"/>
      <text x="490" y="185" text-anchor="middle" font-size="17" font-weight="700" fill="#17324d">订单表 orders</text><text x="490" y="208" text-anchor="middle" font-size="12" fill="#334e68">25,997 行 · 14 字段</text><text x="490" y="228" text-anchor="middle" font-size="12" fill="#334e68">主键 order_id + line_no</text><text x="490" y="250" text-anchor="middle" font-size="11" fill="#5b7088">清洗后 25,747 行（去重 250）</text>
      <rect x="740" y="40" width="190" height="86" rx="10" fill="#fdf1e7" stroke="#c2713a" stroke-width="1.4"/>
      <text x="835" y="70" text-anchor="middle" font-size="15" font-weight="700" fill="#7c3e12">退款表 refunds</text><text x="835" y="92" text-anchor="middle" font-size="12" fill="#7c4a22">200 行 · v2 新增</text><text x="835" y="111" text-anchor="middle" font-size="11" fill="#8a5a36">主键 refund_id</text>
      <rect x="740" y="315" width="190" height="86" rx="10" fill="#f1eef8" stroke="#8172b3" stroke-width="1.4"/>
      <text x="835" y="345" text-anchor="middle" font-size="15" font-weight="700" fill="#443a6b">channel_map</text><text x="835" y="367" text-anchor="middle" font-size="12" fill="#574c7d">7 行 · 旧值→新值</text><text x="835" y="386" text-anchor="middle" font-size="11" fill="#6b6190">7 种写法 → 4 标准渠道</text>
      <rect x="400" y="350" width="180" height="70" rx="10" fill="#eef7f1" stroke="#2e7d5b" stroke-width="1.3" stroke-dasharray="5 3"/>
      <text x="490" y="378" text-anchor="middle" font-size="14" font-weight="700" fill="#1f5a41">门店字典 S01—S06</text><text x="490" y="399" text-anchor="middle" font-size="11" fill="#3f6b57">非物理表 · 6 个合法门店</text>
      <path d="M230,73 C310,73 300,190 380,190" fill="none" stroke="#4c72b0" stroke-width="1.8" marker-end="url(#arr)"/>
      <text x="238" y="120" font-size="11.5" fill="#2f4f6f">product_id  N : 1</text><text x="238" y="137" font-size="10.8" fill="#64748b">可关联 25,482 ｜ 孤儿 515</text>
      <path d="M230,358 C310,358 300,250 380,250" fill="none" stroke="#4c72b0" stroke-width="1.8" marker-end="url(#arr)"/>
      <text x="238" y="290" font-size="11.5" fill="#2f4f6f">customer_id  N : 1</text><text x="238" y="307" font-size="10.8" fill="#64748b">可关联 24,700 ｜ 空 1,020 ｜ 孤儿 277</text>
      <path d="M740,83 C675,83 690,185 600,185" fill="none" stroke="#c2713a" stroke-width="1.8" marker-end="url(#arr2)"/>
      <text x="608" y="34" font-size="11" fill="#7c3e12">refund 复合键 N : 1</text><text x="622" y="140" font-size="10.6" fill="#8a5a36">关联 185 ｜ 孤儿 15</text>
      <path d="M740,358 C675,358 690,258 600,258" fill="none" stroke="#8172b3" stroke-width="1.8" marker-end="url(#arr)"/>
      <text x="608" y="292" font-size="11" fill="#443a6b">channel 7→4 映射</text><text x="608" y="308" font-size="10.6" fill="#6b6190">覆盖 25,997 行</text>
      <path d="M490,276 L490,350" fill="none" stroke="#2e7d5b" stroke-width="1.6" stroke-dasharray="5 3" marker-end="url(#arr)"/>
      <text x="500" y="300" font-size="11" fill="#1f5a41">store_id → 门店字典</text><text x="500" y="316" font-size="10.6" fill="#3f6b57">S99 不在字典 176 条</text>
    </svg>
    <div class="legend"><span><i style="background:#4c72b0"></i>主外键引用（N:1）</span><span><i style="background:#c2713a"></i>v2 新增退款→订单行</span><span><i style="background:#8172b3"></i>渠道枚举映射</span><span><i style="background:#2e7d5b"></i>业务字典约束（非物理表）</span></div>
  </div>
  <div class="card"><h2>血缘关系与参照完整性核对</h2><div class="table-wrap" style="max-height:none"><table class="tbl"><thead><tr><th>从表.字段</th><th>主表.字段</th><th>基数</th><th>关系说明</th><th>核对结果</th><th>状态</th><th>关联规则</th></tr></thead><tbody>${rows}</tbody></table></div>
  <div class="note">结论：orders 是事实表中心；customers / products 为维表；refunds 以复合键 (order_id, line_no) 回挂订单行；门店无独立物理表，仅 S01—S06 业务字典；channel_map 为 v2 新增多对一映射。所有核对均按复合键/业务键，不以 order_id 单列关联。</div></div>`;
}

/* ---------- 质量巡检 ---------- */
function viewQuality(){
  const ver = state.qVer;
  const dimRows = DATA.dims.filter(d=>d['版本']===ver).map(d=>`<tr><td>${d['质量维度']}</td><td class="right">${fmt(d['缺陷记录数'])}</td><td class="right">${fmt(d['统计行数'])}</td><td class="right">${Number(d['加权缺陷率%']).toFixed(3)}%</td><td class="right"><b>${Number(d['维度得分']).toFixed(2)}</b></td></tr>`).join('');
  const scoreRows = DATA.scores.filter(d=>d['版本']===ver).map(d=>`<tr><td>${d['表名']}</td><td class="right">${fmt(d['表行数'])}</td><td class="right">${Number(d['记录数占比%']).toFixed(2)}%</td><td class="right"><b>${Number(d['表质量分']).toFixed(2)}</b></td></tr>`).join('');
  const sensRows = DATA.sens.map(d=>`<tr><td>${d['质量维度']}</td><td class="right">${d['基准权重%']}%</td><td class="right">${d['调整后权重+10pp']}</td><td class="right">${Number(d['综合分+10pp']).toFixed(2)}</td><td class="right">${Number(d['变化+10pp'])>0?'+':''}${Number(d['变化+10pp']).toFixed(2)}</td><td class="right">${d['调整后权重-10pp']}</td><td class="right">${Number(d['综合分-10pp']).toFixed(2)}</td><td class="right">${Number(d['变化-10pp'])>0?'+':''}${Number(d['变化-10pp']).toFixed(2)}</td></tr>`).join('');
  const topRules = DATA.rules.filter(r=>["R01","R02","R03","R04","R07","R08","R09","R10","R11","R12","R14","R13","R17","R18","R21","R22","R23","R24","R25","R27","R29","R30","R32","R34","R36"].includes(r.id)).map(r=>{
    const c = ver==='v1' ? r.v1 : r.v2;
    return `<tr><td class="mono">${r.id}</td><td>${esc(r.name)}</td><td>${r.dim}</td><td>${r.table}</td><td>${sevPill(r.sev)}</td><td class="right"><b>${c===null?'—':fmt(c)}</b></td><td><button class="btn" onclick="jumpLedger('${ver}','${r.id}')">看证据</button></td></tr>`;
  }).join('');
  return `<div class="page-title"><h1>质量巡检结果</h1><p>质量分模型 · 权重敏感性 · 规则命中排行（可回到源表行号）</p></div>
  <div class="filters"><label>查看版本：</label><select id="qVer"><option value="v1" ${ver==='v1'?'selected':''}>v1（3 表 · 26 条规则）</option><option value="v2" ${ver==='v2'?'selected':''}>v2（4 表 · 39 条规则，含变更）</option></select><span class="muted small">综合质量分：${ver==='v1'? '93.65':'93.95'}（表行数加权；与权重敏感性基准一致）</span></div>
  <div class="grid2">
    <div class="card"><h2>按表质量分（${ver}）</h2><table class="tbl"><thead><tr><th>表</th><th class="right">行数</th><th class="right">记录占比</th><th class="right">表质量分</th></tr></thead><tbody>${scoreRows}</tbody><tfoot><tr><td><b>综合（加权）</b></td><td class="right"><b>${ver==='v1'?fmt(28897):fmt(29097)}</b></td><td class="right">100%</td><td class="right"><b>${ver==='v1'?'93.65':'93.95'}</b></td></tr></tfoot></table>
      <div class="note">模型：表质量分 = 100 − Σ(维度权重 × 该表该维度去重缺陷率)；权重 完整性25 / 唯一性15 / 有效性20 / 一致性20 / 参照完整性10 / 及时性10；同表同维度多规则命中同一行只计 1 次，跨维度按权重分别计分。规则级命中数可重叠，因此命中数之和 ≠ 问题记录数（图2 为并集去重）。</div></div>
    <div class="card"><h2>按质量维度得分（${ver}）</h2><table class="tbl"><thead><tr><th>维度</th><th class="right">缺陷记录数</th><th class="right">统计行数</th><th class="right">加权缺陷率</th><th class="right">维度得分</th></tr></thead><tbody>${dimRows}</tbody></table>
      <div class="note">${ver==='v2'?'v2 有效性 88.78（v1 83.61）来自 R11 渠道映射；完整性 88.75（v1 91.64）因客户表 prefer_channel 空 898 条。':'v1 有效性 83.61 主要受渠道 1,587、日期格式 792、数量 522、负实付 784 影响。'}</div></div>
  </div>
  <div class="card"><h2>权重敏感性（单一维度 ±10 个百分点，其余五维按原比例缩放）</h2>
    <table class="tbl"><thead><tr><th>维度</th><th class="right">基准权重</th><th class="right">+10pp 后权重</th><th class="right">综合分(+10pp)</th><th class="right">变化</th><th class="right">−10pp 后权重</th><th class="right">综合分(−10pp)</th><th class="right">变化</th></tr></thead><tbody>${sensRows}</tbody></table>
    <div class="note">基准综合分 93.95（v2，未四舍五入表级分加权）；等权对照（六维各 16.67%）综合分为 95.05。敏感性排序：完整性 ±0.69 &gt; 有效性 ±0.65 &gt; 唯一性/及时性 ±0.61 &gt; 一致性 ±0.47 &gt; 参照完整性 ±0.30——结论对权重不敏感，排序稳定。</div>
  </div>
  <div class="card"><h2>重点规则命中数（${ver}）</h2><div class="table-wrap" style="max-height:520px"><table class="tbl"><thead><tr><th>规则</th><th>规则名称</th><th>维度</th><th>表</th><th>严重级别</th><th class="right">命中数</th><th>操作</th></tr></thead><tbody>${topRules}</tbody></table></div>
  <div class="note">全部 39 条规则及命中数见「规则库」；任意规则点击「看证据」可跳转到问题台账按规则过滤，逐行查看源表行号、主键定位、原值与证据说明。</div></div>`;
}
function jumpLedger(ver, rid){state.ledgerVer=ver; state.ledgerRule=rid; state.ledgerTable='all'; state.ledgerQ=''; state.page=1; state.view='ledger'; renderNav(); render(); window.scrollTo({top:0,behavior:'instant'});}

/* ---------- 规则库 ---------- */
function viewRules(){
  const dims = ['all',...DIM_CN]; const tables=['all','orders','customers','products','refunds'];
  const filt = DATA.rules.filter(r=>{
    if(state.ruleDim!=='all' && r.dim!==state.ruleDim) return false;
    if(state.ruleTable!=='all' && r.table!==state.ruleTable) return false;
    return true;
  });
  const rows = filt.map(r=>`<tr><td class="mono">${r.id}</td><td>${esc(r.name)}${r.scored?'':' <span class="pill">不计分</span>'}</td><td>${r.dim}</td><td>${r.table}</td><td class="small">${esc(r.cond)}</td><td class="small">${esc(r.threshold)}</td><td>${sevPill(r.sev)}</td><td class="right">${r.v1===null?'—':fmt(r.v1)}</td><td class="right"><b>${r.v2===null?'—':fmt(r.v2)}</b></td><td><button class="btn" onclick="jumpLedger('${state.ruleVer}','${r.id}')">看证据</button></td></tr>`).join('');
  return `<div class="page-title"><h1>质量规则库</h1><p>39 条规则覆盖完整性 / 唯一性 / 有效性 / 一致性 / 参照完整性 / 及时性</p></div>
  <div class="card"><div class="filters">
    <select id="ruleDim"><option value="all">全部维度</option>${dims.slice(1).map(d=>`<option value="${d}" ${state.ruleDim===d?'selected':''}>${d}</option>`).join('')}</select>
    <select id="ruleTable"><option value="all">全部表</option>${tables.slice(1).map(t=>`<option value="${t}" ${state.ruleTable===t?'selected':''}>${TBL_CN[t]} ${t}</option>`).join('')}</select>
    <span class="muted small">显示 ${filt.length} / 39 条；R01—R26 为 v1 基础规则，R27—R39 为 v2 新增/变更相关规则</span></div>
    <div class="table-wrap" style="max-height:640px"><table class="tbl"><thead><tr><th>编号</th><th>规则名称</th><th>维度</th><th>表</th><th>判定条件</th><th>阈值/参数</th><th>级别</th><th class="right">v1 命中</th><th class="right">v2 命中</th><th>证据</th></tr></thead><tbody>${rows||'<tr><td colspan="10"><div class="empty">无匹配规则</div></td></tr>'}</tbody></table></div>
    <div class="note">口径说明：R11 在 v2 按 channel_map 映射后取值判定，所以命中 1,587 → 0 是口径统一；R38 为「退款表与原订单状态一致性（待确认）」不计分，因退款表 200 条 vs 已退款订单 2,030 条，疑似仅部分覆盖，须澄清单确认。</div></div>`;
}

/* ---------- 变更响应 ---------- */
function viewChanges(){
  const diffRows = DATA.diff.map(r=>`<tr><td>${esc(r['项目'])}</td><td class="right">${esc(r['v1'])}</td><td class="right"><b>${esc(r['v2'])}</b></td><td>${esc(r['差异'])}</td><td class="small">${esc(r['说明'])}</td></tr>`).join('');
  const chanRows = DATA.chan.map(r=>`<tr><td class="mono">${esc(r['旧值'])}</td><td class="mono">${esc(r['新值'])}</td><td class="right">${fmt(r['记录数'])}</td><td>${r['是否标准旧值']}</td><td>${esc(r['清洗后'])}</td></tr>`).join('');
  const sTab = DATA.statusTab.map(r=>`<tr><td>${esc(r.order_status)}</td><td class="right">${fmt(r['False'])}</td><td class="right">${fmt(r['True'])}</td><td class="right">${fmt(Number(r['False'])+Number(r['True']))}</td></tr>`).join('');
  const orphanRows = DATA.orphan.map(r=>`<tr><td class="mono">${r.refund_id}</td><td class="mono">${r.order_id}</td><td>${r.line_no}</td><td>${r.refund_date}</td><td class="right">${Number(r.refund_amount).toFixed(2)}</td><td>${r.refund_reason}</td></tr>`).join('');
  const overRows = DATA.over.map(r=>`<tr><td class="mono">${r.refund_id}</td><td class="mono">${r.order_id}</td><td>${r.line_no}</td><td class="right">${Number(r.refund_amount).toFixed(2)}</td><td class="right">${Number(r.pay_amount).toFixed(2)}</td><td class="right"><b>${Number(r['超出金额']).toFixed(2)}</b></td></tr>`).join('');
  return `<div class="page-title"><h1>变更响应（CR-A-01）</h1><p>新增退款表 · 客户表新增 2 字段 · 渠道枚举改名 → v2 重跑</p></div>
  <div class="change-grid">
    <div class="change"><div class="tag">变更一</div><b>新增退款表 refunds.csv（200 行）</b><p>纳入血缘：refunds.(order_id,line_no) → orders.(order_id,line_no)，N:1，同一订单行可分次退款（200 条覆盖 199 个订单行键，1 个订单行 2 笔）。新增 R27—R34、R38：孤儿 15、超付 10、累计超付 12、非正金额 10、日期早于下单 1、未来日期 12。</p></div>
    <div class="change"><div class="tag">变更二</div><b>客户表新增 is_blacklist、prefer_channel</b><p>is_blacklist：否 2,432 / 是 68，无空值；prefer_channel：空 898（35.92%），非空 1,602 条全为 4 个标准渠道。新增 R35—R37：空值 898 命中 R36；客户表质量分 88.57 → 80.00。</p></div>
    <div class="change"><div class="tag">变更三</div><b>渠道枚举改名 channel_map（7 行）</b><p>线上商城→线上、OFFLINE→线下、'小程序 '→小程序；7 种原始写法全部覆盖，映射后标准 4 渠道无旧值。R11 命中 1,587 → 0，订单表 94.07 → 95.20；属口径统一而非质量问题消失。</p></div>
  </div>
  <div class="card"><h2>v1 与 v2 差异表</h2><div class="table-wrap" style="max-height:none"><table class="tbl"><thead><tr><th>项目</th><th class="right">v1</th><th class="right">v2</th><th>差异</th><th>说明</th></tr></thead><tbody>${diffRows}</tbody></table></div></div>
  <div class="grid2">
    <div class="card"><h2>渠道映射前后对照（7 种写法 → 4 标准值）</h2><table class="tbl"><thead><tr><th>旧值</th><th>新值</th><th class="right">记录数</th><th>是否标准旧值</th><th>清洗后</th></tr></thead><tbody>${chanRows}</tbody></table>
      <div class="note">R11 v1 命中 = 线上商城 809 + '小程序 ' 514 + OFFLINE 264 = 1,587；v2 映射后全部归入标准集合，命中 0。旧值→新值映射表保留，可审计。</div></div>
    <div class="card"><h2>被推翻 / 需修正的历史结论</h2>
      <div class="insight"><b>推翻①「渠道只有三种」</b>（运营部口述）：原始 7 种写法、去空格 6 种旧值；标准 4 渠道（线上、线下、小程序、电商）。</div>
      <div class="insight"><b>推翻②「order_id 是主键、一单一行」</b>（IT 口述）：18,000 个订单号对应 25,997 行，6,435 个订单含 2—4 行；主键为 order_id+line_no。</div>
      <div class="insight"><b>推翻③「cost_amount 每个订单都有」</b>（财务口述）：空 1,327 条（5.10%），空值不是 0，不参与毛利计算。</div>
      <div class="insight"><b>推翻④「注册日期格式统一」</b>（客服口述）：非 YYYY-MM-DD 683 条（27.32%），5 种写法并存。</div>
      <div class="insight"><b>修正⑤「渠道不规范是订单表有效性首要问题（v1 命中 1,587）」</b>：v2 映射后 0 命中，应改为「历史口径已统一」，不得再计入 v2 缺陷。</div>
      <div class="insight"><b>新增待确认⑥「已退款订单与退款流水不一致」</b>：订单状态已退款 2,030 条，仅 13 条能关联退款记录；200 条退款中 172 条对应订单并非已退款。疑似退款表仅部分时段，列 R38 不计分，转澄清单。</div>
    </div>
  </div>
  <div class="card"><h2>新增退款表质量核查（R27—R34）</h2>
    <div class="stat-list"><div class="stat"><b>15</b><span>孤儿退款（无法关联订单行）</span></div><div class="stat"><b>10</b><span>单笔退款 &gt; 订单行实付</span></div><div class="stat"><b>12</b><span>同一订单行累计退款 &gt; 实付</span></div><div class="stat"><b>10</b><span>退款金额 ≤ 0（负 7、0 元 3）</span></div><div class="stat"><b>1</b><span>退款日期早于下单日期（已关联）</span></div><div class="stat"><b>12</b><span>退款日期晚于基准日 2026-12-01</span></div></div>
    <div class="grid2" style="margin-top:12px">
      <div><h3>退款孤儿清单（前 10 条，共 15 条）</h3><div class="table-wrap" style="max-height:260px"><table class="tbl"><thead><tr><th>退款号</th><th>订单号</th><th>行号</th><th>退款日期</th><th class="right">退款金额</th><th>原因</th></tr></thead><tbody>${orphanRows}</tbody></table></div></div>
      <div><h3>单笔退款超付清单（10 条）</h3><div class="table-wrap" style="max-height:260px"><table class="tbl"><thead><tr><th>退款号</th><th>订单号</th><th>行号</th><th class="right">退款金额</th><th class="right">原实付</th><th class="right">超出</th></tr></thead><tbody>${overRows}</tbody></table></div></div>
    </div>
    <h3 style="margin-top:14px">订单状态 × 是否存在退款记录（订单表 25,997 行）</h3>
    <table class="tbl"><thead><tr><th>order_status</th><th class="right">无退款记录</th><th class="right">有退款记录</th><th class="right">合计</th></tr></thead><tbody>${sTab}</tbody></table>
    <div class="note">口径冲突说明：已退款订单 2,030 条中仅 13 条能找到退款流水；同时 185 条已关联退款中 172 条对应订单状态为已完成/待支付/已取消。结论：退款表可能仅覆盖部分时间窗，不足以推翻订单状态；按「待确认」处理，不纳入质量分，已提交澄清单 Q7。</div>
  </div>`;
}

/* ---------- 问题台账 ---------- */
function viewLedger(){
  const d = DATA.detail; // [版本,规则,表,行号,定位,字段,原值,证据]
  const q = state.ledgerQ.trim().toLowerCase();
  const rows = d.filter(r=>{
    if(state.ledgerVer!=='all' && r[0]!==state.ledgerVer) return false;
    if(state.ledgerTable!=='all' && r[2]!==state.ledgerTable) return false;
    if(state.ledgerRule!=='all' && r[1]!==state.ledgerRule) return false;
    if(q && !(r[1]+' '+r[2]+' '+r[3]+' '+r[4]+' '+r[5]+' '+r[6]+' '+r[7]).toLowerCase().includes(q)) return false;
    return true;
  });
  const total = rows.length, pages = Math.max(1, Math.ceil(total/state.pageSize));
  if(state.page>pages) state.page=pages;
  const start=(state.page-1)*state.pageSize, pageRows=rows.slice(start,start+state.pageSize);
  const ruleOpts = ['all',...DATA.rules.map(r=>r.id)].map(id=>`<option value="${id}" ${state.ledgerRule===id?'selected':''}>${id==='all'?'全部规则':id+' '+RULE_BY_ID[id].name}</option>`).join('');
  const body = pageRows.map(r=>`<tr><td><span class="pill ${r[0]==='v2'?'v2':''}">${r[0]}</span></td><td class="mono"><b>${r[1]}</b> <span class="muted small">${esc(RULE_BY_ID[r[1]]?.name||'')}</span></td><td>${TBL_CN[r[2]]||r[2]}</td><td class="right mono">${r[3]}</td><td class="mono small">${esc(r[4])}</td><td class="mono small">${esc(r[5])}</td><td class="small">${esc(r[6])||'<span class="muted">（空）</span>'}</td><td class="small">${esc(r[7])}</td></tr>`).join('');
  return `<div class="page-title"><h1>问题台账（规则命中明细）</h1><p>任一条命中均可按「源表行号 + 主键定位」回到原始 CSV 复核</p></div>
  <div class="card"><div class="filters">
      <select id="ledgerVer"><option value="all" ${state.ledgerVer==='all'?'selected':''}>全部版本</option><option value="v1" ${state.ledgerVer==='v1'?'selected':''}>v1</option><option value="v2" ${state.ledgerVer==='v2'?'selected':''}>v2</option></select>
      <select id="ledgerTable"><option value="all" ${state.ledgerTable==='all'?'selected':''}>全部表</option>${['orders','customers','products','refunds'].map(t=>`<option value="${t}" ${state.ledgerTable===t?'selected':''}>${TBL_CN[t]} ${t}</option>`).join('')}</select>
      <select id="ledgerRule" style="max-width:330px">${ruleOpts}</select>
      <input id="ledgerQ" placeholder="搜索行号/定位/原值/证据，如 C99999、行1443" value="${esc(state.ledgerQ)}">
      <span class="muted small">共 ${fmt(total)} 条命中｜第 ${state.page} / ${pages} 页</span>
    </div>
    <div class="table-wrap" style="max-height:620px"><table class="tbl"><thead><tr><th>版本</th><th>规则</th><th>表</th><th class="right">源表行号</th><th>定位（主键）</th><th>字段</th><th>原值</th><th>证据说明</th></tr></thead><tbody>${body||'<tr><td colspan="8"><div class="empty">没有匹配的命中记录</div></td></tr>'}</tbody></table></div>
    <div class="pager"><button ${state.page<=1?'disabled':''} onclick="pageGo(${state.page-1})">上一页</button><button ${state.page>=pages?'disabled':''} onclick="pageGo(${state.page+1})">下一页</button><span>每页 ${state.pageSize} 条；源表行号含表头（首条数据为第 2 行）。</span></div>
  </div>`;
}
function pageGo(p){state.page=p; render();}

/* ---------- 事件绑定 ---------- */
function bindView(){
  const el = id => document.getElementById(id);
  if(state.view==='dict'){
    if(el('dictQ')) el('dictQ').addEventListener('input', e=>{state.dictQ=e.target.value; const pos=e.target.selectionStart; render(); const n=document.getElementById('dictQ'); if(n){n.focus(); n.setSelectionRange(pos,pos);}});
    if(el('dictTable')) el('dictTable').addEventListener('change', e=>{state.dictTable=e.target.value; render();});
  }
  if(state.view==='quality' && el('qVer')) el('qVer').addEventListener('change', e=>{state.qVer=e.target.value; render();});
  if(state.view==='rules'){
    if(el('ruleDim')) el('ruleDim').addEventListener('change', e=>{state.ruleDim=e.target.value; render();});
    if(el('ruleTable')) el('ruleTable').addEventListener('change', e=>{state.ruleTable=e.target.value; render();});
  }
  if(state.view==='ledger'){
    if(el('ledgerVer')) el('ledgerVer').addEventListener('change', e=>{state.ledgerVer=e.target.value; state.page=1; render();});
    if(el('ledgerTable')) el('ledgerTable').addEventListener('change', e=>{state.ledgerTable=e.target.value; state.page=1; render();});
    if(el('ledgerRule')) el('ledgerRule').addEventListener('change', e=>{state.ledgerRule=e.target.value; state.page=1; render();});
    if(el('ledgerQ')) el('ledgerQ').addEventListener('input', e=>{state.ledgerQ=e.target.value; state.page=1; const pos=e.target.selectionStart; render(); const n=document.getElementById('ledgerQ'); if(n){n.focus(); n.setSelectionRange(pos,pos);}});
  }
}
document.getElementById('globalSearch').addEventListener('keydown', e=>{
  if(e.key==='Enter'){ state.dictQ=e.target.value; state.dictTable='all'; state.view='dict'; renderNav(); render(); }
});
const initialView=(location.hash||'#overview').slice(1); if(NAV.some(n=>n[0]===initialView)){state.view=initialView;} renderNav(); render();
</script>
</body>
</html>
'''

html = HTML.replace("__DATA__", payload)
out = APP / "index.html"
out.write_text(html, encoding="utf-8")
print(f"已生成 {out}，大小 {out.stat().st_size/1024:.1f} KB，规则 {len(rule_list)} 条，字段 {len(dic)} 个，明细 {len(detail_arr)} 行")
