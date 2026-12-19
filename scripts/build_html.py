#!/usr/bin/env python3
"""
data/*.json -> site/*.html  (교육과정 노선도: 전체 지도 + 영역별 상세 페이지)

각 HTML은 데이터와 스크립트를 모두 품은 단일 파일이라, 내려받아 브라우저로 바로 열 수 있습니다.
"""
import csv
import json
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_BLOB = "https://github.com/aronkwon/edu/blob/main/"
FONT = "https://cdn.jsdelivr.net/npm/@fontsource/ibm-plex-sans-kr@5.3.1/{w}.css"

LIGHT = {"BASE": "#8a929c", "KOR": "#257de0", "MATH": "#f47230", "ENG": "#00b894", "KHIS": "#f2a600",
         "SOC": "#ee7fac", "SCI": "#008a17", "VOC": "#6a4ce2", "FL": "#ec4647"}
DARK = {"BASE": "#8f98a3", "KOR": "#338ced", "MATH": "#e76624", "ENG": "#00a888", "KHIS": "#d28e05",
        "SOC": "#e24d8b", "SCI": "#0aac23", "VOC": "#9887ef", "FL": "#eb6263"}


def load(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def page_name(domain):
    return f"{domain['folder']}.html"


CSS = """
:root{--bg:#ffffff;--zone:#f4f6f9;--zone2:#eef1f5;--panel:#ffffff;--ink:#1a1e23;--ink-2:#55606c;--ink-3:#8b949e;
--rule:#e1e5ea;--focus:#1a1e23;--shadow:0 18px 48px rgba(20,30,40,.16)}
%LIGHT%
@media (prefers-color-scheme:dark){:root{--bg:#14171b;--zone:#191d22;--zone2:#1d2228;--panel:#1d2127;--ink:#e9edf1;
--ink-2:#a6afb9;--ink-3:#77818c;--rule:#2b3138;--focus:#e9edf1;--shadow:0 18px 48px rgba(0,0,0,.5)}%DARK%}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 "IBM Plex Sans KR",system-ui,-apple-system,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;word-break:keep-all}
a{color:inherit;text-underline-offset:3px}
a:focus-visible,button:focus-visible,select:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
.page{padding:28px 32px 96px}
.crumb{font-size:14px;color:var(--ink-2);margin:0 0 18px}
h1{font-size:34px;line-height:1.2;font-weight:700;margin:0;letter-spacing:-.01em}
h2{font-size:22px;line-height:1.3;font-weight:700;margin:64px 0 6px}
h3{font-size:16px;margin:28px 0 8px}
p{margin:0 0 10px}
.lead{max-width:70ch;color:var(--ink-2);margin-top:10px}
.title{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.bar{display:inline-block;width:44px;height:12px;border-radius:6px;background:var(--c);flex:none}
.facts{display:flex;flex-wrap:wrap;gap:6px 22px;margin:14px 0 0;color:var(--ink-2);font-size:14px}
.facts b{color:var(--ink);font-weight:600}
.exams{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px;align-items:center}
.exams>span{font-size:14px;color:var(--ink-2);margin-right:4px}
.legend{display:flex;flex-wrap:wrap;gap:10px 22px;margin:22px 0 0;font-size:13px;color:var(--ink-2);align-items:center}
.legend .k{display:inline-flex;align-items:center;gap:8px}
.sw{display:inline-block;width:34px;height:18px;border-radius:9px;border:2px solid var(--c);background:var(--bg)}
.sw.exam{border-width:3px;background:color-mix(in srgb,var(--c) 22%,var(--bg));box-shadow:0 0 0 2px var(--bg),0 0 0 4px var(--c)}
.sw.past{border-color:color-mix(in srgb,var(--c) 45%,var(--bg))}
.sw.foreign{border-style:dashed}
.ln{display:inline-block;width:34px;height:0;border-top:3px solid var(--c)}
.ln.alt{border-top-style:dashed}
.ln.link{border-top:2px dotted var(--ink-3)}
/* 지도 */
.scroller{overflow:auto;margin:18px -32px 0;padding:0 32px 8px;border-top:1px solid var(--rule);border-bottom:1px solid var(--rule);overscroll-behavior-x:contain}
.map{position:relative}
.zone{position:absolute;top:0;bottom:0;background:var(--zone)}
.zone.alt{background:var(--zone2)}
.zonehead{position:absolute;top:12px;font-size:13px;font-weight:600;color:var(--ink-2);white-space:nowrap}
.band{position:absolute;left:0;right:0;border-top:1px solid var(--rule)}
.bandlabel{position:absolute;left:0;width:150px;padding:6px 10px 6px 0;font-size:14px;line-height:1.35}
.bandlabel .bar{width:28px;height:8px;display:block;margin:0 0 6px}
.bandlabel b{display:block;font-size:15px}
.bandlabel a{font-size:13px;color:var(--ink-2)}
svg.edges{position:absolute;left:0;top:0;overflow:visible;pointer-events:none}
.e{fill:none;stroke:var(--c);stroke-width:2.6;stroke-linecap:round;transition:opacity .15s}
.e.alt{stroke-dasharray:7 5}
.e.link,.e.cross{stroke:var(--ink-3);stroke-width:1.6;stroke-dasharray:2 5}
.e.near{stroke-width:1.8;stroke-dasharray:3 5}
.mk{fill:var(--c)}
.mk.gray{fill:var(--ink-3)}
.map.idx .e.cross{opacity:0}
.st{position:absolute;display:flex;flex-direction:column;justify-content:center;gap:1px;padding:6px 12px;min-height:34px;
border:2px solid var(--c);border-radius:17px;background:var(--bg);color:var(--ink);font:inherit;font-size:13.5px;line-height:1.3;
text-align:left;cursor:pointer;transition:opacity .15s}
.st .nm{font-weight:600}
.st .sub{font-size:12px;color:var(--ink-2);font-weight:400}
.st .tag{display:inline-block;font-size:11px;font-weight:700;padding:0 6px;border-radius:7px;margin-right:6px;background:var(--ink);color:var(--bg);vertical-align:1px}
.st.exam{border-width:3px;background:color-mix(in srgb,var(--c) 18%,var(--bg));box-shadow:0 0 0 3px var(--bg),0 0 0 5px var(--c)}
.st.exam .nm{font-weight:700}
.st.past{border-color:color-mix(in srgb,var(--c) 45%,var(--bg))}
.st.past .nm{font-weight:500}
.st.foreign{border-style:dashed;background:var(--bg)}
.st.foreign .nm{font-weight:500;color:var(--ink-2)}
.st:hover{border-color:var(--ink)}
.st.sel,.st.root{outline:3px solid var(--focus);outline-offset:4px}
.map.has-sel .st:not(.on){opacity:.18}
.map.has-sel .e:not(.on){opacity:.06}
.map.has-sel .e.on{stroke-width:3.4;opacity:1}
.map.idx.has-sel .e.cross.on{opacity:.95}
.map.small .st{font-size:12.5px;padding:5px 10px;min-height:30px;border-radius:15px}
.st .sm{font-size:11.5px;line-height:1.4;color:var(--ink-2);font-weight:400;margin-top:2px}
.st .ul{display:flex;flex-wrap:wrap;gap:3px;margin-top:5px}
.st .ul i{font-style:normal;font-size:11px;line-height:1.3;padding:1px 6px;border-radius:7px;border:1px solid color-mix(in srgb,var(--c) 40%,var(--bg));color:var(--ink-2);font-weight:400}
.map.lanes .st{border-radius:12px}
.map.lanes .bandlabel{width:170px}
.bandlabel small{display:block;color:var(--ink-3);font-size:12px;line-height:1.4;margin-top:4px}
.toggle{display:inline-flex;align-items:center;gap:8px;font-size:14px;margin-top:12px;cursor:pointer}
.toggle input{width:18px;height:18px;accent-color:var(--ink)}
.tracks{display:block;font-size:12px;color:var(--ink-3);line-height:1.45;margin-top:4px}
/* 세부 항목 줄 (전체 노선도) */
.st .pts{display:flex;flex-direction:column;gap:3px;margin-top:5px}
.st .pt{position:relative;padding-left:11px;font-size:11px;line-height:1.3;color:var(--ink-3);font-weight:400}
.st .pt.on{color:var(--ink)}
.st .pt.on::before{content:"";position:absolute;left:0;top:.42em;width:6px;height:6px;border-radius:3px;background:var(--c)}
.bandlabel .dom{display:block;margin:0 0 8px}
.bandlabel .dom b{display:inline;font-size:16px}
.bandlabel .dom a{margin-left:8px}
.bandlabel .grp{display:block;font-size:14px;font-weight:600;color:var(--ink)}
.bandlabel ul{list-style:none;margin:4px 0 0;padding:0}
.bandlabel li{font-size:12px;line-height:1.45;color:var(--ink-2);padding-left:11px;position:relative}
.bandlabel li::before{content:"";position:absolute;left:0;top:.55em;width:5px;height:5px;border-radius:3px;background:var(--c)}
.band.first{border-top:2px solid var(--ink-3)}
/* 세부 항목 칸 (영역 노선도) */
.st .sl{display:block;font-size:11px;line-height:1.35;color:var(--ink-2);font-weight:400;margin-top:3px;padding-left:9px;text-indent:-9px}
.st .sl::before{content:"· "}
.st .more{font-size:11px;color:var(--ink-3);margin-top:3px}
.st .exb{display:inline-block;margin-top:4px;font-size:11px;font-weight:600;padding:0 7px;border-radius:8px;background:color-mix(in srgb,var(--c) 20%,var(--bg));color:var(--ink)}
/* 강의 영상 링크 */
a.vid{display:inline-block;font-size:12px;font-weight:600;line-height:1.5;padding:0 8px;border-radius:9px;color:#fff;background:var(--c);text-decoration:none;white-space:nowrap}
a.vid::before{content:"▶ ";font-size:.85em}
a.vid:hover,a.vid:focus-visible{background:var(--ink)}
.bandlabel .lk{display:flex;flex-wrap:wrap;gap:4px 6px;margin-top:5px}
.bandlabel .lk a.ex{font-size:12px;font-weight:600;color:var(--ink-2)}
.bandlabel li a.vid{font-size:10.5px;padding:0 6px;margin-left:4px;vertical-align:1px}
.bandlabel li a.vid::before{content:"▶";font-size:1em}
.gq h4 a.vid{margin-left:8px;vertical-align:1px}
.qhead a.vid{font-size:13px;padding:1px 10px}
/* 영역 페이지의 기출 문항 목록 */
.gq{border-top:1px solid var(--rule);padding:12px 0 8px}
.gq>summary{cursor:pointer;display:flex;align-items:baseline;flex-wrap:wrap;gap:6px 12px;font-size:16px}
.gq>summary small{color:var(--ink-3);font-size:13px}
.gq>summary a{margin-left:auto;font-size:13px;color:var(--ink-2)}
.gq h4{font-size:14px;margin:16px 0 4px;color:var(--ink)}
.gq h4 small{color:var(--ink-3);font-weight:400;margin-left:4px}
.ql{margin:0;padding-left:24px;font-size:14px;line-height:1.55;max-width:110ch}
.ql li{margin:4px 0}
.ql a{font-weight:600}
.ql .ty{display:inline-block;font-size:12px;color:var(--ink-2);border:1px solid var(--rule);border-radius:8px;padding:0 6px;margin:0 4px 0 6px}
.ql .nx{font-size:11.5px;color:var(--ink-3);margin-left:4px}
/* 기출 찾기 */
.xp{display:grid;grid-template-columns:minmax(260px,340px) minmax(0,1fr);gap:28px;margin-top:24px;align-items:start}
.tree{position:sticky;top:16px;max-height:calc(100vh - 32px);overflow:auto;border:1px solid var(--rule);border-radius:14px;padding:8px}
.tree h3{font-size:13px;color:var(--ink-2);font-weight:600;margin:6px 10px 6px}
.tn{display:flex;justify-content:space-between;align-items:baseline;gap:10px;width:100%;text-align:left;font:inherit;font-size:14px;padding:6px 10px;border:0;border-radius:8px;background:none;color:var(--ink);cursor:pointer;line-height:1.35}
.tn small{color:var(--ink-3);font-variant-numeric:tabular-nums;flex:none}
.tn:hover{background:var(--zone2)}
.tn[aria-pressed=true]{background:var(--ink);color:var(--bg)}
.tn[aria-pressed=true] small,.tn[aria-pressed=true] .tx{color:inherit;opacity:.8}
.tn.lv0{font-weight:600}
.tn.lv1{font-weight:600;margin-top:4px}
.tn.lv1 .lb::before{content:"";display:inline-block;width:14px;height:6px;border-radius:3px;background:var(--c);margin-right:8px;vertical-align:2px}
.tn.lv2{padding-left:30px}
.tn.lv3{padding-left:46px;font-size:13.5px}
.tn.lv4{padding-left:62px;font-size:13px}
.tn .tx{display:block;font-size:12px;color:var(--ink-3);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.tn[aria-expanded]::after{content:none}
.qhead{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 14px}
.qhead h2{margin:0;font-size:20px}
.qhead .cnt{color:var(--ink-2);font-size:14px}
.qhead button{font:inherit;font-size:13px;border:1.5px solid var(--rule);background:var(--bg);color:var(--ink);border-radius:12px;padding:2px 10px;cursor:pointer}
.qg{margin-top:26px}
.qg>h3{font-size:15px;margin:0 0 2px;font-weight:700}
.qg>h3 a{font-size:13px;font-weight:400;color:var(--ink-2);margin-left:10px}
.qset{font-size:13px;color:var(--ink-2);padding:14px 4px 4px;border-top:1px solid var(--rule)}
.qr{display:grid;grid-template-columns:62px minmax(0,1fr);gap:4px 14px;width:100%;text-align:left;font:inherit;color:var(--ink);background:none;border:0;border-top:1px solid var(--rule);padding:10px 4px;cursor:pointer}
.qr:hover{background:var(--zone)}
.qr.on{background:var(--zone2)}
.qn b{font-size:18px;display:block;line-height:1.25;font-variant-numeric:tabular-nums}
.qn small{color:var(--ink-3);font-size:12px;white-space:nowrap}
.qt{display:block;font-size:14.5px;line-height:1.45}
.qt i{font-style:normal;color:var(--ink-2)}
.qc{display:flex;flex-wrap:wrap;gap:4px 6px;margin-top:6px}
.tg2{font-size:12px;line-height:1.5;padding:0 8px;border-radius:9px;border:1.5px solid var(--c);color:var(--ink)}
.tg2.un{border-color:var(--rule)}
.tg2.cd{border:0;padding:0 2px;color:var(--ink-2);font-weight:600}
.tg2.x28{border:0;background:color-mix(in srgb,var(--c) 22%,var(--bg));font-weight:600}
.qnote{display:block;font-size:12.5px;color:var(--ink-3);margin-top:4px}
.search{font:inherit;font-size:14px;padding:6px 12px;border-radius:8px;border:1.5px solid var(--rule);background:var(--bg);color:var(--ink);width:min(320px,100%)}
.empty{color:var(--ink-2);padding:24px 0}
.tg2.cd.rl{font-weight:400}
.orig{margin:0 0 14px}
.orig img{display:block;width:100%;height:auto;border:1px solid var(--rule);border-radius:8px;background:#fff}
.orig figcaption{font-size:12.5px;color:var(--ink-2);margin-top:4px}
details.orig summary{cursor:pointer;font-size:13.5px;color:var(--ink-2);margin-bottom:6px}
.drawer li b{font-size:12px;color:var(--ink-2);font-weight:600}
@media (max-width:860px){.xp{grid-template-columns:1fr}.tree{position:static;max-height:60vh}}
.map.small .st .sub{font-size:11px}
/* 칩 */
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0 0}
.chip{font:inherit;font-size:13.5px;padding:5px 12px;border-radius:16px;border:1.5px solid var(--rule);background:var(--bg);color:var(--ink);cursor:pointer}
.chip[aria-pressed=true]{border-color:var(--ink);background:var(--ink);color:var(--bg)}
.chip small{color:var(--ink-3);margin-left:4px}
.chip[aria-pressed=true] small{color:inherit;opacity:.7}
.controls{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:center;margin-top:14px;font-size:14px}
select{font:inherit;font-size:14px;padding:6px 10px;border-radius:8px;border:1.5px solid var(--rule);background:var(--bg);color:var(--ink);max-width:100%}
/* 과목별 단원 */
.stage{margin-top:26px}
.stage>h3{margin:0 0 6px;font-size:14px;color:var(--ink-2);font-weight:600}
.row{display:grid;grid-template-columns:230px 1fr;gap:6px 18px;padding:10px 0;border-top:1px solid var(--rule);align-items:start}
.row .who{display:flex;flex-direction:column;align-items:flex-start;gap:2px}
.pill{font:inherit;font-size:14px;font-weight:600;padding:3px 12px;border-radius:14px;border:2px solid var(--c);background:var(--bg);color:var(--ink);cursor:pointer}
.pill.exam{border-width:3px;background:color-mix(in srgb,var(--c) 18%,var(--bg))}
.pill.past{border-color:color-mix(in srgb,var(--c) 45%,var(--bg));font-weight:500}
.who small{color:var(--ink-3);font-size:12.5px}
.units{display:flex;flex-wrap:wrap;gap:6px}
.u{font:inherit;font-size:13px;padding:3px 10px;border-radius:12px;border:1px solid var(--rule);background:var(--bg);color:var(--ink);cursor:pointer;text-align:left}
.u:hover{border-color:var(--c)}
.u small{color:var(--ink-3);margin-left:4px}
/* 표 */
table{border-collapse:collapse;width:100%;max-width:1100px;font-size:14px;margin-top:14px}
th,td{text-align:left;padding:9px 12px 9px 0;border-top:1px solid var(--rule);vertical-align:top}
th{font-weight:600;color:var(--ink-2);font-size:13px}
.lines{list-style:none;padding:0;margin:14px 0 0;max-width:1100px}
.lines li{display:grid;grid-template-columns:60px 220px 1fr auto;gap:6px 18px;align-items:center;padding:12px 0;border-top:1px solid var(--rule)}
.lines .bar{width:48px}
.lines a{font-weight:600;font-size:16px}
.lines span{color:var(--ink-2);font-size:14px}
.lines em{font-style:normal;color:var(--ink-3);font-size:13px;white-space:nowrap}
/* 상세 서랍 */
.drawer{position:fixed;right:16px;top:16px;bottom:16px;width:min(390px,calc(100vw - 32px));background:var(--panel);
border:1px solid var(--rule);border-radius:16px;box-shadow:var(--shadow);transform:translateX(calc(100% + 32px));
transition:transform .22s ease;display:flex;flex-direction:column;z-index:10}
.drawer.open{transform:none}
.drawer header{padding:18px 20px 12px;border-bottom:1px solid var(--rule);position:relative}
.drawer header .bar{width:32px;height:8px;margin-bottom:10px;display:block}
.drawer header h4{margin:0;font-size:20px;line-height:1.3;padding-right:36px}
.drawer header p{margin:4px 0 0;color:var(--ink-2);font-size:13.5px}
.drawer .x{position:absolute;right:12px;top:12px;width:34px;height:34px;border-radius:17px;border:1px solid var(--rule);background:var(--bg);color:var(--ink);font-size:18px;cursor:pointer}
.drawer .body{padding:6px 20px 24px;overflow:auto;font-size:14px}
.drawer h5{margin:18px 0 6px;font-size:13px;color:var(--ink-2);font-weight:600}
.drawer .go{font:inherit;font-size:13.5px;padding:3px 10px;margin:0 6px 6px 0;border-radius:12px;border:1.5px solid var(--c);background:var(--bg);color:var(--ink);cursor:pointer;text-align:left}
.drawer .note{color:var(--ink-2)}
.drawer ol{padding-left:0;list-style:none;margin:0}
.drawer li{padding:7px 0;border-top:1px solid var(--rule);line-height:1.5}
.drawer li code{font-family:inherit;font-weight:600;font-size:13px;margin-right:6px}
.drawer li .rel{display:block;font-size:12.5px;color:var(--ink-3)}
.drawer .links{margin-top:18px;display:flex;flex-direction:column;gap:6px}
.role{display:inline-block;font-size:12px;font-weight:600;padding:1px 8px;border-radius:9px;border:1.5px solid var(--c);margin-right:6px}
.role.exam{background:color-mix(in srgb,var(--c) 28%,var(--bg))}
footer{margin-top:72px;color:var(--ink-3);font-size:13px;max-width:90ch}
@media (max-width:760px){.page{padding:20px 16px 80px}.scroller{margin:16px -16px 0;padding:0 16px 8px}h1{font-size:27px}
.row{grid-template-columns:1fr}.lines li{grid-template-columns:48px 1fr}.lines li>span,.lines li>em{grid-column:2}
.drawer{top:auto;left:8px;right:8px;bottom:8px;width:auto;height:62vh;transform:translateY(calc(100% + 24px))}}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
"""

COMMON_JS = r"""
const NS='http://www.w3.org/2000/svg';
const $=(s,r=document)=>r.querySelector(s);
const D=JSON.parse(document.getElementById('data').textContent);
const STAGE={1:'초1–2',2:'초3–4',3:'초5–6',4:'중1–3',5:'고1 공통',6:'고 일반선택',7:'고 진로선택',8:'고 융합선택'};
const ROLECLS={'출제':'exam','기반':'base','이전 출제':'past'};
const ROLETXT={'출제':'2028 수능 출제','기반':'수능 기반','이전 출제':'2025~2027 수능 출제 과목 대응(2015 개정)'};
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function div(c){const d=document.createElement('div');d.className=c;return d}
let MAPSEQ=0;

/* 단계(학년 구간)를 열로, 같은 구간 안에서 먼저 배우는 과목은 왼쪽 하위 열로 배치하는 노선도.
   노드 안에 data-port(세부 항목 줄)가 있고 연결에 fp/tp가 있으면 화살표가 그 줄끼리 이어진다.
   그 밖의 화살표는 노드 옆면에 고르게 나눠 붙여, 붙어 있는 노드 사이에서도 겹치지 않게 한다. */
function drawMap(host,cfg){
  host.innerHTML='';
  const mid='m'+(++MAPSEQ);
  const map=div('map'+(cfg.cls?' '+cfg.cls:''));host.appendChild(map);
  const byId=new Map(cfg.nodes.map(n=>[n.id,n]));
  const keyOf=id=>byId.get(id).key||id;
  const edges=cfg.edges.filter(e=>byId.has(e.f)&&byId.has(e.t));
  const subK=new Map(cfg.nodes.map(n=>[keyOf(n.id),0]));
  if(cfg.subcols!==false){
    const intra=edges.filter(e=>e.type!=='link'&&byId.get(e.f).zone===byId.get(e.t).zone&&keyOf(e.f)!==keyOf(e.t));
    for(let i=0;i<60;i++){let ch=false;for(const e of intra){const v=subK.get(keyOf(e.f))+1;if(v>subK.get(keyOf(e.t))){subK.set(keyOf(e.t),v);ch=true}}if(!ch)break}
  }
  const sub=id=>subK.get(keyOf(id));
  const zones=[...new Set(cfg.nodes.map(n=>n.zone))].sort((a,b)=>a-b);
  const cols=[];
  for(const z of zones){const m=Math.max(...cfg.nodes.filter(n=>n.zone===z).map(n=>sub(n.id)));for(let s=0;s<=m;s++)cols.push(z+'|'+s)}
  const colIdx=new Map(cols.map((c,i)=>[c,i]));
  const W=cfg.nodeW,G=cfg.colGap,L=cfg.labelW||0,PAD=26,HEAD=46;
  const colX=i=>L+PAD+i*(W+G);
  const colOf=id=>colIdx.get(byId.get(id).zone+'|'+sub(id));
  zones.forEach((z,zi)=>{
    const ci=cols.filter(c=>+c.split('|')[0]===z).map(c=>colIdx.get(c));
    const x0=colX(Math.min(...ci))-G/2,x1=colX(Math.max(...ci))+W+G/2;
    const zd=div('zone'+(zi%2?' alt':''));zd.style.left=x0+'px';zd.style.width=(x1-x0)+'px';map.appendChild(zd);
    const h=div('zonehead');h.textContent=cfg.zoneLabel(z);h.style.left=(x0+G/2)+'px';map.appendChild(h);
  });
  const els=new Map();
  for(const n of cfg.nodes){
    const b=document.createElement('button');b.type='button';
    b.className='st '+(n.cls||'')+' d-'+n.dom;b.innerHTML=n.html;b.style.width=W+'px';
    b.style.left=colX(colOf(n.id))+'px';b.setAttribute('aria-label',n.label||'');b.dataset.id=n.id;
    map.appendChild(b);els.set(n.id,b);
  }
  const H=new Map([...els].map(([id,b])=>[id,b.offsetHeight]));
  const PY=new Map([...els].map(([id,b])=>[id,new Map([...b.querySelectorAll('[data-port]')].map(p=>[p.dataset.port,p.offsetTop+p.offsetHeight/2]))]));
  const nb=new Map(cfg.nodes.map(n=>[n.id,{p:[],s:[]}]));
  for(const e of edges){if(e.type==='link')continue;nb.get(e.t).p.push(e.f);nb.get(e.f).s.push(e.t)}
  const bands=cfg.bands||[{id:'_'}];const bandOf=id=>byId.get(id).band||'_';
  const groups=new Map();
  for(const n of [...cfg.nodes].sort((a,b)=>a.order-b.order)){const k=bandOf(n.id)+'#'+colOf(n.id);if(!groups.has(k))groups.set(k,[]);groups.get(k).push(n.id)}
  const LH=new Map();
  if(cfg.bands)for(const b of cfg.bands){if(!b.html)continue;const l=div('bandlabel d-'+(b.dom||b.id));l.style.visibility='hidden';l.style.width=(L-12)+'px';l.innerHTML=b.html;map.appendChild(l);LH.set(b.id,l.offsetHeight+12);l.remove()}
  const Y=new Map(),BT=new Map();let total=0;
  const vg=cfg.vgap||16;
  function place(){
    let top=HEAD+(cfg.bands?10:0);
    for(const b of bands){
      let mx=Math.max(cfg.minBand||0,LH.get(b.id)||0);const hs=[];
      for(let c=0;c<cols.length;c++){const ids=groups.get(b.id+'#'+c)||[];hs[c]=ids.reduce((a,id)=>a+H.get(id),0)+Math.max(0,ids.length-1)*vg;mx=Math.max(mx,hs[c])}
      BT.set(b.id,[top,mx]);
      for(let c=0;c<cols.length;c++){const ids=groups.get(b.id+'#'+c)||[];let y=top+(cfg.bands?0:(mx-hs[c])/2);for(const id of ids){Y.set(id,y+H.get(id)/2);y+=H.get(id)+vg}}
      top+=mx+(b.gap!=null?b.gap:(cfg.bandGap||0));
    }
    total=top;
  }
  place();
  for(let it=0;it<5;it++)for(const dir of [1,-1]){
    const order=[...cols.keys()];if(dir<0)order.reverse();
    for(const c of order){for(const b of bands){
      const ids=groups.get(b.id+'#'+c);if(!ids||ids.length<2)continue;
      const key=new Map(ids.map(id=>{const ns=(dir>0?nb.get(id).p:nb.get(id).s).filter(x=>bandOf(x)===b.id&&colOf(x)!==c);
        return [id,ns.length?ns.reduce((a,x)=>a+Y.get(x),0)/ns.length:Y.get(id)+1e5]}));
      ids.sort((a,bb)=>key.get(a)-key.get(bb));
    }place()}
  }
  for(const [id,b] of els)b.style.top=(Y.get(id)-H.get(id)/2)+'px';
  const width=colX(cols.length-1)+W+G/2+PAD,height=total+28;
  map.style.width=width+'px';map.style.height=height+'px';
  if(cfg.bands)for(const b of cfg.bands){const [t,h]=BT.get(b.id);
    const r=div('band'+(b.cls?' '+b.cls:''));r.style.top=(t-10)+'px';map.appendChild(r);
    if(b.html){const l=div('bandlabel d-'+(b.dom||b.id));l.style.top=t+'px';l.style.width=(L-12)+'px';l.innerHTML=b.html;map.appendChild(l)}}
  const svg=document.createElementNS(NS,'svg');svg.classList.add('edges');svg.setAttribute('width',width);svg.setAttribute('height',height);
  const defs=document.createElementNS(NS,'defs');svg.appendChild(defs);
  const doms=new Set(edges.map(e=>e.dom));
  for(const d of [...doms,'gray']){const m=document.createElementNS(NS,'marker');m.setAttribute('id',mid+'-'+d);
    m.setAttribute('viewBox','0 0 10 10');m.setAttribute('refX','9');m.setAttribute('refY','5');m.setAttribute('markerWidth','6');m.setAttribute('markerHeight','6');m.setAttribute('orient','auto-start-reverse');
    const p=document.createElementNS(NS,'path');p.setAttribute('d','M0,0 L10,5 L0,10 z');p.setAttribute('class','mk '+(d==='gray'?'gray':'d-'+d));m.appendChild(p);defs.appendChild(m)}
  // 화살표 끝점: 세부 항목 줄(port)이 있으면 그 줄, 없으면 같은 옆면에 붙는 화살표끼리 고르게 나눔
  const side=new Map();
  const push=(k,e)=>{if(!side.has(k))side.set(k,[]);side.get(k).push(e)};
  for(const e of edges){if(!e.fp)push(e.f+'>',e);if(!e.tp)push(e.t+'<',e)}
  const top=id=>Y.get(id)-H.get(id)/2;
  function endY(id,e,out){
    const port=out?e.fp:e.tp;
    if(port&&PY.get(id).has(port))return top(id)+PY.get(id).get(port);
    const lst=side.get(id+(out?'>':'<'))||[];if(lst.length<2)return Y.get(id);
    const other=x=>Y.get(out?x.t:x.f);
    const sorted=[...lst].sort((a,b)=>other(a)-other(b)),i=sorted.indexOf(e);
    const span=Math.min(H.get(id)-16,(lst.length-1)*9);
    return Y.get(id)-span/2+span*i/(lst.length-1);
  }
  const paths=[];
  for(const e of edges){
    const cf=colOf(e.f),ct=colOf(e.t),y1=endY(e.f,e,true),y2=endY(e.t,e,false);
    let d;
    if(cf===ct){const x=colX(cf)+W,k=26+Math.min(40,Math.abs(y2-y1)/8);d=`M${x} ${y1} C${x+k} ${y1},${x+k} ${y2},${x+2} ${y2}`}
    else{const x1=colX(cf)+W,x2=colX(ct)-3,c=Math.max(24,(x2-x1)*.5);d=`M${x1} ${y1} C${x1+c} ${y1},${x2-c} ${y2},${x2} ${y2}`}
    const p=document.createElementNS(NS,'path');p.setAttribute('d',d);
    const gray=e.type==='link'||e.cross;
    p.setAttribute('class','e '+(gray?'':'d-'+e.dom+' ')+e.type+(e.cross?' cross':''));
    p.setAttribute('marker-end',`url(#${mid}-${gray?'gray':e.dom})`);
    svg.appendChild(p);paths.push({e,el:p});
  }
  map.insertBefore(svg,map.querySelector('.st'));
  const P=new Map(cfg.nodes.map(n=>[n.id,[]])),S=new Map(cfg.nodes.map(n=>[n.id,[]]));
  for(const e of edges){if(e.type==='link')continue;P.get(e.t).push(e.f);S.get(e.f).push(e.t)}
  const clo=(id,adj)=>{const o=new Set(),st=[id];while(st.length){const x=st.pop();for(const y of adj.get(x))if(!o.has(y)){o.add(y);st.push(y)}}return o};
  const sameKey=id=>cfg.nodes.filter(n=>keyOf(n.id)===keyOf(id)).map(n=>n.id);
  let cur=null;
  function select(id,quiet){
    cur=id;map.classList.toggle('has-sel',!!id);
    els.forEach(b=>{b.classList.remove('on','sel');b.setAttribute('aria-pressed','false')});paths.forEach(p=>p.el.classList.remove('on'));
    if(!id||!els.has(id)){if(!quiet&&cfg.onSelect)cfg.onSelect(null);return}
    const seeds=sameKey(id),U=new Set(seeds),Dn=new Set(seeds);
    for(const x of seeds){clo(x,P).forEach(y=>U.add(y));clo(x,S).forEach(y=>Dn.add(y))}
    const on=new Set([...U,...Dn]);
    for(const p of paths){const e=p.e;
      if(e.type==='link'){if(seeds.includes(e.f)||seeds.includes(e.t)){p.el.classList.add('on');on.add(e.f);on.add(e.t)}continue}
      if((U.has(e.f)&&U.has(e.t))||(Dn.has(e.f)&&Dn.has(e.t)))p.el.classList.add('on')}
    on.forEach(x=>els.get(x)&&els.get(x).classList.add('on'));
    for(const x of seeds){const b=els.get(x);b.classList.add('sel');b.setAttribute('aria-pressed','true')}
    const b=els.get(id);
    if(!quiet&&cfg.onSelect)cfg.onSelect(id);
    if(!quiet&&window.innerWidth>760){const sc=host.closest('.scroller'),r=b.getBoundingClientRect(),dr=document.getElementById('drawer');
      const lim=window.innerWidth-(dr&&dr.classList.contains('open')?dr.offsetWidth+48:24);
      if(sc&&r.right>lim)sc.scrollBy({left:r.right-lim,behavior:'smooth'});else if(sc&&r.left<24)sc.scrollBy({left:r.left-24,behavior:'smooth'})}
  }
  map.addEventListener('click',ev=>{const b=ev.target.closest('.st');if(b){select(cur===b.dataset.id?null:b.dataset.id)}else if(!ev.target.closest('a'))select(null)});
  return {select,els,reveal(id){const b=els.get(id);if(b)b.scrollIntoView({block:'nearest',inline:'center',behavior:'smooth'})},get cur(){return cur}};
}

/* 상세 서랍 */
const drawer=$('#drawer');
function openDrawer(dom,title,subtitle,body){
  drawer.className='drawer open d-'+dom;
  drawer.innerHTML=`<header><span class="bar"></span><h4>${title}</h4>${subtitle?`<p>${subtitle}</p>`:''}<button class="x" type="button" aria-label="닫기">×</button></header><div class="body">${body}</div>`;
  drawer.setAttribute('aria-hidden','false');
}
function closeDrawer(){drawer.classList.remove('open');drawer.setAttribute('aria-hidden','true')}
document.addEventListener('keydown',e=>{if(e.key==='Escape'){closeDrawer();window.onEscape&&window.onEscape()}});
"""

DOMAIN_JS = r"""
const DOM=D.domain;
const SUBJ=new Map(D.subjects.map(s=>[s.id,s]));
const UNIT=new Map(D.units.map(u=>[u.id,u]));
const STD=new Map(D.standards.map(s=>[s.k,s]));
const EXI=new Map((D.items||[]).map(i=>[i.id,i]));
const TN=D.tnames;  // 세부 항목 ID → {n: 이름, gn: 세부 분류, d: 영역}
const trLabel=t=>{const x=TN[t];return x?(x.d===DOM.id?`${x.gn} › ${x.n}`:`${D.dnames[x.d]} › ${x.gn} › ${x.n}`):t};
const short=t=>{t=t.replace(/[.。]\s*$/,'');return t.length>44?t.slice(0,43)+'…':t};
function examList(ids,nodeKey){
  if(!ids||!ids.length)return'';
  const MAX=10;
  return `<h5>기출 문항 ${ids.length}개</h5><ol>${ids.slice(0,MAX).map(x=>{const i=EXI.get(x);return i?`<li><a href="기출.html#n=${encodeURIComponent(nodeKey)}&q=${encodeURIComponent(x)}">${esc(i.l)}</a> ${esc(i.de)}</li>`:''}).join('')}</ol>`+
    (ids.length>MAX?`<p class="note">외 ${ids.length-MAX}개</p>`:'')+
    `<div class="links"><a href="기출.html#n=${encodeURIComponent(nodeKey)}">기출 찾기에서 모아 보기</a></div>`;
}
const PAGES=D.pages;
const stageOf=s=>STAGE[s.st]+(s.cat==='선택'?' 선택':s.cat==='전문공통'?' 전문공통(특성화고)':'');
function subjCls(s){return s.d!==DOM.id?'foreign':ROLECLS[s.role]}
function subjHtml(s,expand){
  const tag=s.role==='출제'&&s.d===DOM.id?'<span class="tag">수능</span>':'';
  const sub=s.d!==DOM.id?`${esc(D.dnames[s.d])}`:`성취기준 ${s.n}개${s.cat==='선택'?', 선택 과목':''}`;
  const ul=expand&&s.d===DOM.id&&s.units.length?`<span class="ul">${s.units.map(u=>`<i>${esc(UNIT.get(u).name)}</i>`).join('')}</span>`:'';
  const sm=s.sum&&s.d===DOM.id?`<span class="sm">${esc(s.sum)}</span>`:'';
  return `<span class="nm">${tag}${esc(s.name)}</span><span class="sub">${sub}</span>${sm}${ul}`;
}
function goBtn(kind,id,label,dom){return `<button type="button" class="go d-${dom}" data-go="${kind}" data-id="${esc(id)}">${esc(label)}</button>`}
function subjLabel(s){return `${s.name} (${STAGE[s.st]})`}
function unitLabel(u){const s=SUBJ.get(u.s);return `${s.name} (${STAGE[s.st]}) ${u.name}`}

function showSubject(id){
  const s=SUBJ.get(id);if(!s)return;
  if(s.d!==DOM.id){
    openDrawer(s.d,esc(s.name),`${esc(stageOf(s))}, ${esc(D.dnames[s.d])}`,
      `<p class="note">다른 영역의 과목입니다. 이 영역과 연결된 관계만 이 지도에 표시됩니다.</p><div class="links"><a href="${PAGES[s.d]}#s=${encodeURIComponent(s.id)}">${esc(D.dnames[s.d])} 노선도에서 보기</a><a href="${D.blob}${s.file}" target="_blank" rel="noopener">과목 문서 보기 (GitHub)</a></div>`);
    return;
  }
  const pre=s.pre.map(p=>goBtn('subject',p.id,subjLabel(SUBJ.get(p.id))+(p.type==='alt'?' 대체':p.type==='link'?' 연계':''),SUBJ.get(p.id).d)).join('')||'<span class="note">없음 (출발 과목)</span>';
  const nxt=s.next.map(p=>goBtn('subject',p.id,subjLabel(SUBJ.get(p.id))+(p.type==='alt'?' 대체':p.type==='link'?' 연계':''),SUBJ.get(p.id).d)).join('')||'<span class="note">없음</span>';
  const units=s.units.map(u=>goBtn('unit',u,`${UNIT.get(u).name} (${UNIT.get(u).n})`,s.d)).join('');
  const leads=s.leads.length&&s.role!=='출제'?`<h5>이어지는 수능 출제 과목</h5>${s.leads.map(x=>goBtn('subject',x,SUBJ.has(x)?SUBJ.get(x).name:x,SUBJ.has(x)?SUBJ.get(x).d:DOM.id)).join('')}`:'';
  openDrawer(s.d,esc(s.name),`${esc(stageOf(s))}, 참고 이수 시기 ${esc(s.grade)}`,
    `<p><span class="role ${ROLECLS[s.role]} d-${s.d}">${ROLETXT[s.role]}</span>단원 ${s.units.length}개, 성취기준 ${s.n}개</p>${s.sum?`<p>${esc(s.sum)}</p>`:''}
     ${leads}<h5>앞 과목</h5>${pre}<h5>뒤 과목</h5>${nxt}<h5>단원(영역)</h5>${units}
     <div class="links"><a href="${D.blob}${s.file}" target="_blank" rel="noopener">과목 문서 보기 (GitHub)</a></div>`);
}
function showUnit(id){
  const u=UNIT.get(id);if(!u)return;const s=SUBJ.get(u.s);
  const pre=(u.pre||[]).filter(x=>UNIT.has(x)).map(x=>goBtn('unit',x,unitLabel(UNIT.get(x)),SUBJ.get(UNIT.get(x).s).d)).join('')||'<span class="note">없음</span>';
  const nxt=(u.nxt||[]).filter(x=>UNIT.has(x)).map(x=>goBtn('unit',x,unitLabel(UNIT.get(x)),SUBJ.get(UNIT.get(x).s).d)).join('')||'<span class="note">없음</span>';
  const strands=(u.strands||[]).map(n=>{const i=D.strands.findIndex(t=>t.name===n);return i<0?'':`<button type="button" class="go d-${s.d}" data-go="strand" data-id="${i}">${esc(n)}</button>`}).join('');
  let stds='';
  if(u.stds&&u.stds.length){
    stds='<h5>성취기준</h5><ol>'+u.stds.map(k=>{const t=STD.get(k);if(!t)return'';
      const rel=DOM.id==='MATH'&&(t.pre.length||t.dep.length)?`<span class="rel">${t.pre.length?'선수 '+t.pre.map(x=>STD.get(x)?STD.get(x).c:x).join(', '):''}${t.pre.length&&t.dep.length?' / ':''}${t.dep.length?'후속 '+t.dep.map(x=>STD.get(x)?STD.get(x).c:x).join(', '):''}</span>`:'';
      const g=t.g&&t.g.startsWith('중')&&t.g.length===2?` <span class="rel">참고 학년 ${t.g}</span>`:'';
      const explore=DOM.id==='MATH'?` <button type="button" class="go d-MATH" data-go="std" data-id="${esc(k)}">길 찾기</button>`:'';
      const ex=t.ex&&t.ex.length?` <a class="rel" href="기출.html#n=${encodeURIComponent('s:*|'+k)}">기출 ${t.ex.length}</a>`:'';
      return `<li><code>${esc(t.c)}</code>${esc(t.t)}${explore}${rel}${g}${ex}</li>`}).join('')+'</ol>';
  }else if(s.d!==DOM.id){stds=`<p class="note">다른 영역의 단원입니다.</p><div class="links"><a href="${PAGES[s.d]}#s=${encodeURIComponent(s.id)}">${esc(D.dnames[s.d])} 노선도에서 보기</a></div>`}
  openDrawer(s.d,esc(u.name),`${esc(s.name)}, ${esc(stageOf(s))}`,
    `${u.sum?`<h5>핵심 내용</h5><p>${esc(u.sum)}</p>`:''}${u.tr&&u.tr.length?`<h5>세부 항목</h5><p>${u.tr.map(t=>esc(trLabel(t))).join('<br>')}</p>`:''}${strands?`<h5>계통</h5>${strands}`:''}<h5>선수 단원</h5>${pre}<h5>후속 단원</h5>${nxt}${examList(u.ex,'u:*|'+u.id)}${stds}
     <div class="links"><a href="${D.blob}${s.file}#unit-${String(u.idx).padStart(2,'0')}" target="_blank" rel="noopener">단원 문서 보기 (GitHub)</a></div>`);
}
drawer.addEventListener('click',ev=>{
  if(ev.target.closest('.x')){closeDrawer();subjMap&&subjMap.select(null,true);return}
  const b=ev.target.closest('[data-go]');if(!b)return;const id=b.dataset.id;
  if(b.dataset.go==='subject'){if(subjMap.els.has(id)){subjMap.select(id);subjMap.reveal(id)}else showSubject(id)}
  else if(b.dataset.go==='unit')showUnit(id);
  else if(b.dataset.go==='strand'){pickStrand(+id);$('#strands').scrollIntoView({behavior:'smooth'})}
  else if(b.dataset.go==='std'){explore(id);$('#explorer').scrollIntoView({behavior:'smooth'})}
});

let subjMap,strandMap,stdMap,curStrand=0;
function renderSubjects(){
  const ids=new Set(D.subjects.map(s=>s.id));
  const ex=$('#expand').checked;
  subjMap=drawMap($('#subjmap'),{
    nodes:D.subjects.filter(s=>!s.x).map(s=>({id:s.id,zone:s.st,order:s.d===DOM.id?s.o:1000+s.o,dom:s.d,cls:subjCls(s),html:subjHtml(s,ex),label:`${s.name}, ${stageOf(s)}`})),
    edges:D.sedges.filter(e=>ids.has(e.f)&&ids.has(e.t)).map(e=>{const a=SUBJ.get(e.f),b=SUBJ.get(e.t);const cross=a.d!==b.d;return {f:e.f,t:e.t,type:e.ty,dom:cross?'gray':b.d,cross}}),
    zoneLabel:z=>STAGE[z],nodeW:ex?200:158,colGap:70,vgap:18,
    onSelect:id=>id?showSubject(id):closeDrawer()});
}
let laneMap;
const CELL=new Map();
const vlink=(v,txt)=>v?`<a class="vid" href="${esc(v.url)}" target="_blank" rel="noopener" title="${esc(v.title||'강의 영상')} (YouTube)">${txt}</a>`:'';
function renderLanes(){
  const NEX={};for(const i of D.items||[])for(const t of i.tr)NEX[t]=(NEX[t]||0)+1;
  const nodes=[],edges=[],bands=[];CELL.clear();
  D.tracks.forEach((g,gi)=>g.items.forEach((it,ii)=>{
    const last=ii===g.items.length-1;
    bands.push({id:it.id,dom:DOM.id,gap:last?34:10,cls:ii===0?'first':'',
      html:`${ii===0?`<span class="grp">${esc(g.name)}</span>`:''}<b>${esc(it.name)}</b>${it.desc?`<small>${esc(it.desc)}</small>`:''}`+
        (it.video||NEX[it.id]||it.n_problems?`<span class="lk">${vlink(it.video,'강의'+(it.video&&it.video.length?' '+esc(it.video.length):''))}${NEX[it.id]?`<a class="ex" href="#g-${esc(it.id)}">기출 ${NEX[it.id]}</a>`:''}${it.n_problems?`<a class="ex" href="연습문제.html#q-${esc(it.id.toLowerCase().replace(/\./g,'-'))}">연습 ${it.n_problems}</a>`:''}</span>`:'')});
    for(const c of it.cells){const s=SUBJ.get(c.s);if(!s)continue;
      const id=it.id+'§'+c.s;CELL.set(id,{it,g,s,k:c.k});
      const ex=new Set();for(const k of c.k){const t=STD.get(k);for(const x of (t&&t.ex)||[]){const i=EXI.get(x);if(i&&i.tr.includes(it.id))ex.add(x)}}
      const lines=c.k.map(k=>STD.get(k)).filter(Boolean),MAXL=6;
      nodes.push({id,key:id,zone:s.st,band:it.id,order:(s.d===DOM.id?0:1e4)+s.o,dom:s.d,cls:s.d!==DOM.id?'foreign':ROLECLS[s.role],
        label:`${it.name}: ${s.name} ${STAGE[s.st]}`,
        html:`<span class="nm">${s.role==='출제'&&s.d===DOM.id?'<span class="tag">수능</span>':''}${esc(s.name)}</span><span class="sub">${esc(STAGE[s.st])}${s.d!==DOM.id?' · '+esc(D.dnames[s.d]):''}</span>`+
          lines.slice(0,MAXL).map(t=>`<span class="sl">${esc(short(t.t))}</span>`).join('')+(lines.length>MAXL?`<span class="more">외 ${lines.length-MAXL}개</span>`:'')+
          (ex.size?`<span class="exb">기출 ${ex.size}</span>`:'')});
    }
    for(const [f,t,ty] of D.rowEdges[it.id]||[]){const a=SUBJ.get(f),b=SUBJ.get(t);if(!a||!b)continue;
      edges.push({f:it.id+'§'+f,t:it.id+'§'+t,type:ty==='near'?'near':'prereq',dom:DOM.id})}
  }));
  laneMap=drawMap($('#lanemap'),{cls:'small lanes',labelW:190,minBand:64,bands,nodes,edges,
    zoneLabel:z=>STAGE[z],nodeW:214,colGap:64,vgap:12,
    onSelect:id=>id?showCell(id):closeDrawer()});
}
function showCell(id){
  const c=CELL.get(id);if(!c)return;const {it,g,s}=c;
  const ex=[];for(const k of c.k){const t=STD.get(k);for(const x of (t&&t.ex)||[]){const i=EXI.get(x);if(i&&i.tr.includes(it.id)&&!ex.includes(x))ex.push(x)}}
  const stds=c.k.map(k=>{const t=STD.get(k);if(!t)return'';
    const exn=(t.ex||[]).length?` <a class="rel" href="기출.html#n=${encodeURIComponent('s:'+it.id+'|'+k)}">기출 ${t.ex.length}</a>`:'';
    const uu=UNIT.get(t.u);
    return `<li><code>${esc(t.c)}</code>${esc(t.t)}${uu?` <button type="button" class="go d-${s.d}" data-go="unit" data-id="${esc(t.u)}">${esc(uu.name)}</button>`:''}${exn}</li>`}).join('');
  openDrawer(s.d,esc(it.name),`${esc(g.name)} · ${esc(s.name)} (${esc(STAGE[s.st])})`,
    `<p class="note"><code>${esc(it.id)}</code>${it.desc?' '+esc(it.desc):''}</p><h5>성취기준 ${c.k.length}개</h5><ol>${stds}</ol>${examList(ex,'t:'+it.id)}
     <div class="links">${it.video?`<a href="${esc(it.video.url)}" target="_blank" rel="noopener">▶ ${esc(it.name)} 강의 영상 (YouTube)</a>`:''}<a href="${D.blob}${s.file}" target="_blank" rel="noopener">과목 문서 보기 (GitHub)</a></div>`);
}
function pickStrand(i){
  curStrand=i;
  document.querySelectorAll('#strandchips .chip').forEach((c,j)=>c.setAttribute('aria-pressed',String(j===i)));
  const st=D.strands[i];if(!st)return;
  const ids=[...new Set(st.edges.flat())];
  strandMap=drawMap($('#strandmap'),{
    cls:'small',
    nodes:ids.map(id=>{const u=UNIT.get(id),s=SUBJ.get(u.s);return {id,zone:s.st,order:s.o*100+u.idx,dom:s.d,
      cls:s.d!==DOM.id?'foreign':ROLECLS[s.role],label:unitLabel(u),
      html:`<span class="sub">${esc(s.name)} (${STAGE[s.st]})</span><span class="nm">${esc(u.name)}</span>`}}),
    edges:st.edges.map(([f,t])=>{const a=SUBJ.get(UNIT.get(f).s),b=SUBJ.get(UNIT.get(t).s);return {f,t,type:'prereq',dom:a.d===b.d?b.d:'gray',cross:a.d!==b.d}}),
    zoneLabel:z=>STAGE[z],nodeW:176,colGap:64,vgap:14,
    onSelect:id=>id?showUnit(id):closeDrawer()});
  $('#strandnote').textContent=`단원 ${ids.length}개, 연결 ${st.edges.length}개`;
}
function renderStrandChips(){
  const box=$('#strandchips');
  box.innerHTML=D.strands.map((s,i)=>`<button type="button" class="chip" aria-pressed="false" data-i="${i}">${esc(s.name)}<small>${s.edges.length}</small></button>`).join('');
  box.addEventListener('click',e=>{const c=e.target.closest('.chip');if(c)pickStrand(+c.dataset.i)});
}
function renderUnitList(){
  const box=$('#unitlist');let html='',last=null;
  for(const s of D.subjects.filter(s=>s.d===DOM.id).sort((a,b)=>a.st-b.st||a.o-b.o)){
    const g=stageOf(s);
    if(g!==last){if(last!==null)html+='</div>';html+=`<div class="stage"><h3>${esc(g)}</h3>`;last=g}
    html+=`<div class="row"><div class="who"><button type="button" class="pill d-${s.d} ${ROLECLS[s.role]}" data-s="${esc(s.id)}">${esc(s.name)}</button><small>${ROLETXT[s.role]}, 성취기준 ${s.n}개</small></div>
      <div class="units">${s.units.map(u=>{const x=UNIT.get(u);return `<button type="button" class="u d-${s.d}" data-u="${esc(u)}">${esc(x.name)}<small>${x.n}</small></button>`}).join('')}</div></div>`;
  }
  box.innerHTML=html+'</div>';
  box.addEventListener('click',e=>{const p=e.target.closest('[data-s]'),u=e.target.closest('[data-u]');
    if(p){subjMap.select(p.dataset.s);$('#subjects').scrollIntoView({behavior:'smooth'})}else if(u)showUnit(u.dataset.u)});
}
/* 수학: 성취기준 길 찾기 */
function explore(key){
  if(DOM.id!=='MATH')return;
  const sel=$('#stdpick');if(key)sel.value=key;key=sel.value;
  const up=+$('#updepth').value,dn=+$('#dndepth').value;
  const dist=new Map([[key,0]]);
  let fr=[key];for(let d=1;d<=up&&fr.length;d++){const nx=[];for(const k of fr)for(const p of STD.get(k).pre)if(!dist.has(p)){dist.set(p,-d);nx.push(p)}fr=nx}
  fr=[key];for(let d=1;d<=dn&&fr.length;d++){const nx=[];for(const k of fr)for(const p of STD.get(k).dep)if(!dist.has(p)){dist.set(p,d);nx.push(p)}fr=nx}
  const edges=[];
  for(const [k,z] of dist){const t=STD.get(k);
    if(z<=0)for(const p of t.pre)if(dist.get(p)===z-1)edges.push({f:p,t:k,type:'prereq',dom:'MATH'});
    if(z>=0)for(const p of t.dep)if(dist.get(p)===z+1)edges.push({f:k,t:p,type:'prereq',dom:'MATH'});}
  const subjOrder=k=>SUBJ.get(UNIT.get(STD.get(k).u).s).o;
  stdMap=drawMap($('#stdmap'),{cls:'small',subcols:false,
    nodes:[...dist].map(([k,z])=>{const t=STD.get(k),u=UNIT.get(t.u),s=SUBJ.get(u.s);
      return {id:k,zone:z,order:subjOrder(k)*1000+t.ord,dom:'MATH',cls:z===0?'exam root':ROLECLS[s.role],label:`${t.c} ${t.t}`,
        html:`<span class="sub">${esc(t.c)} ${esc(s.name)}${t.g&&t.g.length===2&&t.g.startsWith('중')?' '+t.g:''}</span><span class="nm">${esc(t.t)}</span>`}}),
    edges,nodeW:214,colGap:64,vgap:12,
    zoneLabel:z=>z===0?'고른 성취기준':z<0?(z===-1?'바로 앞 (선수)':`${-z}단계 앞`):(z===1?'바로 뒤 (후속)':`${z}단계 뒤`),
    onSelect:id=>id?showStd(id):closeDrawer()});
  $('#stdnote').textContent=`선수 ${[...dist.values()].filter(v=>v<0).length}개, 후속 ${[...dist.values()].filter(v=>v>0).length}개`;
}
function showStd(k){
  const t=STD.get(k),u=UNIT.get(t.u),s=SUBJ.get(u.s);
  const lst=a=>a.map(x=>goBtn('std',x,STD.get(x).c,'MATH')).join('')||'<span class="note">없음</span>';
  openDrawer('MATH',esc(t.c),`${esc(s.name)}, ${esc(u.name)}`,
   `<p>${esc(t.t)}</p><p class="note">참고 시기 ${esc(t.g)}</p><h5>바로 앞 성취기준 (선수)</h5>${lst(t.pre)}<h5>바로 뒤 성취기준 (후속)</h5>${lst(t.dep)}
    <h5>단원</h5>${goBtn('unit',u.id,unitLabel(u),'MATH')}
    <div class="links"><a href="${D.blob}${s.file}#unit-${String(u.idx).padStart(2,'0')}" target="_blank" rel="noopener">과목 문서 보기 (GitHub)</a></div>`);
}
function initExplorer(){
  if(DOM.id!=='MATH')return;
  const sel=$('#stdpick');let html='',cur=null;
  for(const t of D.standards){const s=SUBJ.get(UNIT.get(t.u).s);if(!['수학','공통수학1','공통수학2','대수','미적분Ⅰ','확률과 통계','기하','미적분Ⅱ'].includes(s.name))continue;
    const g=`${s.name} (${STAGE[s.st]})`;if(g!==cur){if(cur)html+='</optgroup>';html+=`<optgroup label="${esc(g)}">`;cur=g}
    html+=`<option value="${esc(t.k)}">${esc(t.c)} ${esc(t.t.length>46?t.t.slice(0,46)+'…':t.t)}</option>`}
  sel.innerHTML=html+'</optgroup>';sel.value=D.defaultStd;
  ['#stdpick','#updepth','#dndepth'].forEach(q=>$(q).addEventListener('change',()=>explore()));
}
function renderAll(){
  renderLanes();
  const keep=subjMap&&subjMap.cur;renderSubjects();if(keep)subjMap.select(keep,true);
  pickStrand(curStrand);if(DOM.id==='MATH')explore();
}
window.onEscape=()=>{subjMap&&subjMap.select(null,true)};
/* 기출 문항 목록: 세부 분류 › 세부 항목별 또는 과목별. 문항을 누르면 기출 찾기에서 그 세부 항목을 고른 채로 열림 */
const GX=(D.items||[]).filter(i=>i.tr.some(t=>TN[t]&&TN[t].d===DOM.id));
let gmode='track';
const myTr=i=>i.tr.find(t=>TN[t]&&TN[t].d===DOM.id);
function qrow(i,k){return `<li><a href="기출.html#n=${encodeURIComponent(k)}&q=${encodeURIComponent(i.id)}">${esc(i.l)}</a>${i.ty?`<span class="ty">${esc(i.ty)}</span>`:' '}${esc(i.de)}${i.x28?'':'<span class="nx">(2028 수능 출제 과목 밖)</span>'}</li>`}
function renderExams(){
  const box=$('#glist');if(!box)return;
  if(!GX.length){box.innerHTML='<p class="note">아직 이 영역에 연결된 기출 문항이 없습니다.</p>';return}
  let h='';
  if(gmode==='track'){
    for(const g of D.tracks){
      const gi=GX.filter(i=>i.tr.some(t=>t.startsWith(g.id+'.')));if(!gi.length)continue;
      h+=`<details class="gq" open><summary><b>${esc(g.name)}</b><small>${gi.length}문항</small><a href="기출.html#n=${encodeURIComponent('g:'+g.id)}">기출 찾기에서 모아 보기</a></summary>`;
      for(const it of g.items){const ti=GX.filter(i=>i.tr.includes(it.id));if(!ti.length)continue;
        h+=`<h4 id="g-${esc(it.id)}">${esc(it.name)}<small>${ti.length}문항</small>${vlink(it.video,'강의 영상')}</h4><ol class="ql">${ti.map(i=>qrow(i,'t:'+it.id)).join('')}</ol>`}
      h+='</details>';
    }
  }else{
    const subs=D.subjects.filter(s=>s.d===DOM.id&&!s.x);
    for(const s of subs){const si=GX.filter(i=>i.su.includes(s.id));if(!si.length)continue;
      h+=`<details class="gq" open><summary><b>${esc(s.name)}</b><small>${esc(STAGE[s.st])} · ${si.length}문항</small></summary><ol class="ql">${si.map(i=>qrow(i,'t:'+myTr(i))).join('')}</ol></details>`}
    const other=GX.filter(i=>!i.su.some(x=>subs.some(s=>s.id===x)));
    if(other.length)h+=`<details class="gq" open><summary><b>다른 영역 과목의 단원으로 분류된 문항</b><small>${other.length}문항</small></summary><ol class="ql">${other.map(i=>qrow(i,'t:'+myTr(i))).join('')}</ol></details>`;
  }
  box.innerHTML=h;$('#gnote').textContent=`문항 ${GX.length}개`;
}
$('#gmode').addEventListener('click',e=>{const b=e.target.closest('[data-m]');if(!b)return;gmode=b.dataset.m;
  document.querySelectorAll('#gmode .chip').forEach(c=>c.setAttribute('aria-pressed',String(c===b)));renderExams()});
renderExams();
renderStrandChips();renderUnitList();initExplorer();renderAll();
$('#expand').addEventListener('change',()=>{const k=subjMap.cur;renderSubjects();if(k)subjMap.select(k,true)});
document.fonts&&document.fonts.ready.then(renderAll);
const m=location.hash.match(/^#s=(.+)$/);
if(m){const id=decodeURIComponent(m[1]);if(subjMap.els.has(id)){subjMap.select(id);setTimeout(()=>subjMap.reveal(id),300)}}
"""

INDEX_JS = r"""
const SUBJ=new Map(D.subjects.map(s=>[s.id,s]));
let map;
function stageOf(s){return STAGE[s.st]+(s.cat==='선택'?' 선택':s.cat==='전문공통'?' 전문공통(특성화고)':'')}
/* 한 줄 = 세부 분류. 역(과목) 안의 작은 줄이 세부 항목이고, 같은 세부 항목끼리 화살표로 잇는다. */
function render(){
  const keep=map&&map.cur;
  const bands=[],nodes=[],edges=[];
  for(const d of D.domains){d.groups.forEach((g,gi)=>{
    const last=gi===d.groups.length-1;
    bands.push({id:g.id,dom:d.id,gap:last?30:12,cls:gi===0?'first':'',
      html:(gi===0?`<span class="dom"><span class="bar"></span><b><a href="${d.page}">${esc(d.name)}</a></b><a href="${d.page}#lanes">노선도 보기</a>${d.nex?`<a href="${d.page}#gichul">기출 ${d.nex}문항</a>`:''}</span>`:'')+
        `<span class="grp">${esc(g.name)}</span><ul>${g.items.map(it=>`<li>${esc(it.name)}${it.v?`<a class="vid" href="${esc(it.v)}" target="_blank" rel="noopener" title="${esc(it.name)} 강의 영상 (YouTube)" aria-label="${esc(it.name)} 강의 영상"></a>`:''}</li>`).join('')}</ul>`});
    const ids=new Set(g.items.map(it=>it.id));
    for(const s of D.subjects){
      const has=new Set(s.tracks.filter(t=>ids.has(t)));if(!has.size)continue;
      nodes.push({id:g.id+'§'+s.id,key:s.id,zone:s.st,band:g.id,order:(s.d===d.id?0:1e4)+s.o,dom:s.d,
        cls:(s.d!==d.id?'foreign ':'')+ROLECLS[s.role],label:`${s.name}, ${stageOf(s)}, ${g.name}`,
        html:`<span class="nm">${s.role==='출제'?'<span class="tag">수능</span>':''}${esc(s.name)}</span>`+
          `<span class="pts">${g.items.map(it=>`<span class="pt${has.has(it.id)?' on':''}" data-port="${esc(it.id)}">${esc(it.name)}</span>`).join('')}</span>`});
    }
    for(const it of g.items)for(const [f,t,ty] of D.rows[it.id]||[])
      edges.push({f:g.id+'§'+f,t:g.id+'§'+t,fp:it.id,tp:it.id,type:ty==='near'?'near':'prereq',dom:d.id});
  })}
  map=drawMap($('#bigmap'),{cls:'idx small',labelW:200,minBand:60,bands,nodes,edges,
    zoneLabel:z=>STAGE[z],nodeW:168,colGap:64,vgap:14,
    onSelect:id=>id?show(id.split('§')[1]):closeDrawer()});
  if(keep)map.select(keep,true);
}
const TN={};for(const d of D.domains)for(const g of d.groups)for(const it of g.items)TN[it.id]={n:it.name,gn:g.name,d:d.id};
function show(id){
  const s=SUBJ.get(id),d=D.domains.find(x=>x.id===s.d);
  const rel=(lst)=>lst.map(p=>{const t=SUBJ.get(p.id);return t?`<button type="button" class="go d-${t.d}" data-id="${esc(t.id)}">${esc(t.name)} (${STAGE[t.st]})${p.type==='alt'?' 대체':p.type==='link'?' 연계':''}</button>`:''}).join('')||'<span class="note">없음</span>';
  const leads=s.leads.length&&s.role!=='출제'?`<h5>이어지는 수능 출제 과목</h5>${s.leads.map(x=>`<button type="button" class="go d-${SUBJ.get(x).d}" data-id="${esc(x)}">${esc(SUBJ.get(x).name)}</button>`).join('')}`:'';
  const past=s.past&&s.past.length?`<p class="note">2015 개정 수능 과목 ${s.past.map(esc).join(', ')}에 대응</p>`:'';
  const trs=s.tracks.map(t=>{const x=TN[t];return x?`<li>${x.d!==s.d?esc(D.domains.find(y=>y.id===x.d).name)+' › ':''}${esc(x.gn)} › ${esc(x.n)}</li>`:''}).join('');
  openDrawer(s.d,esc(s.name),`${esc(d.name)}, ${esc(stageOf(s))}`,
    `<p><span class="role ${ROLECLS[s.role]} d-${s.d}">${ROLETXT[s.role]}</span>단원 ${s.nu}개, 성취기준 ${s.n}개</p>${past}${s.sum?`<p>${esc(s.sum)}</p>`:''}${leads}
     <h5>앞 과목</h5>${rel(s.pre)}<h5>뒤 과목</h5>${rel(s.next)}<h5>세부 항목</h5><ul>${trs}</ul><h5>단원(영역)</h5><ol>${s.un.map((n,i)=>`<li><code>${esc(n)}</code>${esc(s.us[i]||'')}</li>`).join('')}</ol>
     <div class="links"><a href="${d.page}#s=${encodeURIComponent(s.id)}">${esc(d.name)} 노선도에서 자세히 보기</a><a href="${D.blob}${s.file}" target="_blank" rel="noopener">과목 문서 보기 (GitHub)</a></div>`);
}
function firstNode(sid){for(const k of map.els.keys())if(k.endsWith('§'+sid))return k;return null}
drawer.addEventListener('click',ev=>{if(ev.target.closest('.x')){closeDrawer();map.select(null,true);return}
  const b=ev.target.closest('[data-id]');if(b){const n=firstNode(b.dataset.id);if(n){map.select(n);map.reveal(n)}else show(b.dataset.id)}});
window.onEscape=()=>map&&map.select(null,true);
render();document.fonts&&document.fonts.ready.then(render);
"""


EXAM_JS = r"""
const EX=new Map(D.exams.map(e=>[e.id,e]));
const IT=D.items, ITM=new Map(IT.map(i=>[i.id,i]));
const U=D.units, S=D.subjects, T=D.stds, DN=Object.fromEntries(D.domains.map(d=>[d.id,d.name]));
const UORD=Object.fromEntries(Object.keys(U).map((k,i)=>[k,i]));
let sel='all', exSel=new Set(D.exams.map(e=>e.id)), area='', q='', only28=false, curQ=null;
const sub=i=>i.s==='공통'?i.a+' 공통':(i.s===i.a?i.a:i.s);
const ilab=i=>`${EX.get(i.e).short} ${sub(i)} ${i.no}번`;
function base(){return IT.filter(i=>exSel.has(i.e)&&(!area||i.a===area||i.a+'|'+i.s===area)&&(!only28||i.x28))}
function split(v){const p=v.indexOf('|');return [v.slice(0,p),v.slice(p+1)]}
const TN={},GN={};for(const d of D.domains)for(const g of d.groups){GN[g.id]={n:g.name,d:d.id};for(const it of g.items)TN[it.id]={n:it.name,g:g.id,gn:g.name,d:d.id,v:it.v}}
const vlink=(v,txt)=>v?`<a class="vid" href="${esc(v.url)}" target="_blank" rel="noopener" title="${esc(v.title||'강의 영상')} (YouTube)">${txt}</a>`:'';
const tlab=t=>TN[t]?`${TN[t].gn} › ${TN[t].n}`:t;
function match(i,k){
  if(k==='all')return true;
  const t=k[0],v=k.slice(2);
  if(t==='d')return i.tr.some(x=>TN[x]&&TN[x].d===v)||i.dm.includes(v);
  if(t==='g')return i.tr.some(x=>TN[x]&&TN[x].g===v);
  if(t==='t')return i.tr.includes(v);
  if(t==='u'){const [tr,u]=split(v);return (i.u.includes(u)||i.ru.includes(u))&&(tr==='*'||i.tr.includes(tr))}
  if(t==='s'){const [tr,st]=split(v);return (i.st.includes(st)||i.rel.includes(st))&&(tr==='*'||i.tr.includes(tr)||i.rel.includes(st))}
  if(t==='c')return i.cc.includes(v);
  return false;
}
function pathOf(k){
  if(k==='all')return '전체 분야';
  const t=k[0],v=k.slice(2);
  if(t==='d')return DN[v];
  if(t==='c')return `개념 › ${v}`;
  if(t==='g')return GN[v]?`${DN[GN[v].d]} › ${GN[v].n}`:v;
  if(t==='t')return TN[v]?`${DN[TN[v].d]} › ${TN[v].gn} › ${TN[v].n}`:v;
  if(t==='u'||t==='s'){const [tr,x]=split(v);const u=t==='u'?x:T[x].u;
    const head=tr==='*'?DN[U[u].d]:pathOf('t:'+tr);
    return t==='u'?`${head} › ${S[U[u].s].n} · ${U[u].n}`:`${head} › ${S[U[u].s].n} ${T[x].c}`}
  return '';
}
function where(k){  // 선택이 속한 [영역, 세부 분류, 세부 항목]
  if(k==='all'||k[0]==='c')return ['','',''];
  const t=k[0],v=k.slice(2);
  if(t==='d')return [v,'',''];
  if(t==='g')return [GN[v]?GN[v].d:'',v,''];
  if(t==='t')return TN[v]?[TN[v].d,TN[v].g,v]:['','',''];
  const [tr,x]=split(v);
  if(tr!=='*'&&TN[tr])return [TN[tr].d,TN[tr].g,tr];
  const u=t==='u'?x:T[x].u;return [U[u].d,'',''];
}
function tn(k,label,n,lv,open,tx){
  return `<button type="button" class="tn lv${lv}" data-k="${esc(k)}" aria-pressed="${sel===k}"${lv>0&&lv<4?` aria-expanded="${open}"`:''}><span class="lb">${label}${tx?`<span class="tx">${esc(tx)}</span>`:''}</span><small>${n}</small></button>`;
}
function renderTree(){
  const B=base();let h='<h3>분야 고르기</h3>'+tn('all','전체',B.length,0,true);
  const [sd,sg,st]=where(sel);
  for(const d of D.domains){
    const di=B.filter(i=>match(i,'d:'+d.id));if(!di.length)continue;
    const open=sd===d.id;
    h+=`<div class="d-${d.id}">`+tn('d:'+d.id,esc(d.name),di.length,1,open);
    if(open)for(const g of d.groups){
      const gi=di.filter(i=>match(i,'g:'+g.id));if(!gi.length)continue;
      const gopen=sg===g.id;
      h+=tn('g:'+g.id,esc(g.name),gi.length,2,gopen);
      if(!gopen)continue;
      for(const it of g.items){
        const ti=gi.filter(i=>i.tr.includes(it.id));if(!ti.length)continue;
        const topen=st===it.id;
        h+=tn('t:'+it.id,esc(it.name),ti.length,3,topen);
        if(!topen)continue;
        const ss=[];for(const i of ti)for(const x of i.st.concat(i.rel))if(T[x].tr.includes(it.id)&&!ss.includes(x))ss.push(x);
        ss.sort((a,b)=>T[a].o-T[b].o);
        for(const x of ss)h+=tn('s:'+it.id+'|'+x,`${esc(S[U[T[x].u].s].n)} <code>${esc(T[x].c)}</code>`,ti.filter(i=>i.st.includes(x)||i.rel.includes(x)).length,4,false,T[x].t);
      }
    }
    h+='</div>';
  }
  $('#tree').innerHTML=h;
}
function row(i){
  const tr=i.tr.map(t=>`<span class="tg2 d-${TN[t]?TN[t].d:''}">${esc(tlab(t))}</span>`).join('');
  const un=i.u.map(u=>`<span class="tg2 un">${esc(S[U[u].s].n)} · ${esc(U[u].n)}</span>`).join('');
  const cd=i.st.map(x=>`<span class="tg2 cd">${esc(T[x].c)}</span>`).join('')+i.rel.map(x=>`<span class="tg2 cd rl">관련 ${esc(T[x].c)}</span>`).join('');
  const x28=i.x28?`<span class="tg2 x28 d-${i.dm[0]}">2028 출제 과목 범위</span>`:'';
  const meta=[i.p?i.p+'점':'',i.ans?'정답 '+i.ans:''].filter(Boolean).join(' · ');
  return `<button type="button" class="qr${curQ===i.id?' on':''}" data-q="${esc(i.id)}"><span class="qn"><b>${i.no}</b><small>${meta}</small></span>`+
    `<span><span class="qt">${i.ty?`<i>${esc(i.ty)}</i> · `:''}${esc(i.de)}</span><span class="qc">${tr}${un}${cd}${x28}</span>${i.nt?`<span class="qnote">${esc(i.nt)}</span>`:''}</span></button>`;
}
function renderList(){
  const ql=q.toLowerCase();
  const B=base().filter(i=>match(i,sel)&&(!ql||[i.de,i.ty,i.nt,i.set,sub(i)].join(' ').toLowerCase().includes(ql)));
  const st_=where(sel)[2],sv=st_&&TN[st_]?TN[st_].v:null;
  let h=`<div class="qhead"><h2>${esc(pathOf(sel))}</h2><span class="cnt">문항 ${B.length}개</span>${sv?`<span class="d-${TN[st_].d}">${vlink(sv,'이 세부 항목 강의 영상'+(sv.length?' · '+esc(sv.length):''))}</span>`:''}${sel!=='all'?'<button type="button" data-k="all">전체 보기</button>':''}</div>`;
  if(!B.length)h+='<p class="empty">조건에 맞는 문항이 없습니다. 시험이나 과목 선택을 넓히거나 검색어를 지워 보세요.</p>';
  let g=null,st=null;
  for(const i of B){
    const gk=i.e+'|'+i.a+'|'+i.s;
    if(gk!==g){if(g)h+='</div>';g=gk;st=null;const e=EX.get(i.e);
      h+=`<div class="qg"><h3>${esc(e.short)} · ${esc(sub(i))}${i.paper?`<a href="${esc(i.paper)}" target="_blank" rel="noopener">평가원 문제지</a>`:''}${i.key?`<a href="${esc(i.key)}" target="_blank" rel="noopener">정답표</a>`:''}</h3>`}
    if(i.set&&i.set!==st){st=i.set;h+=`<div class="qset">${esc(i.set)}</div>`}
    h+=row(i);
  }
  if(g)h+='</div>';
  $('#list').innerHTML=h;
}
function render(){renderTree();renderList();
  try{history.replaceState(null,'',sel==='all'?location.pathname:'#n='+encodeURIComponent(sel))}catch(e){}}
function setSel(k,fromTree){sel=k;render();const L=$('#list');const r=L.getBoundingClientRect();if(r.top<0||(fromTree&&window.innerWidth<=860&&r.top>window.innerHeight*.5))L.scrollIntoView({block:'start',behavior:'smooth'})}
function showItem(id){
  const i=ITM.get(id);if(!i)return;curQ=id;
  document.querySelectorAll('.qr').forEach(b=>b.classList.toggle('on',b.dataset.q===id));
  const go=(k,l,d)=>`<button type="button" class="go d-${d}" data-k="${esc(k)}">${l}</button>`;
  const tr=i.tr.map(t=>go('t:'+t,esc(TN[t]?`${DN[TN[t].d]} › ${tlab(t)}`:t),TN[t]?TN[t].d:'BASE')+(TN[t]&&TN[t].v?`<span class="d-${TN[t].d}">${vlink(TN[t].v,'강의 영상')}</span>`:'')).join('')+
    (i.rt||[]).map(t=>go('t:'+t,'관련 '+esc(tlab(t)),TN[t]?TN[t].d:'BASE')).join('');
  const un=i.u.map(u=>go('u:*|'+u,`${esc(S[U[u].s].n)} · ${esc(U[u].n)}`,U[u].d)+`<a class="note" href="${D.pages[U[u].d]}" style="font-size:12.5px">노선도</a><br>`).join('');
  const sli=(x,role)=>`<li><code>${esc(T[x].c)}</code>${role?`<b>${role}</b> `:''}${esc(T[x].t)} ${go('s:*|'+x,'이 성취기준의 기출',U[T[x].u].d)}</li>`;
  const st=i.st.length||i.rel.length?`<h5>성취기준 (2022 개정)</h5><ol>${i.st.map(x=>sli(x,'')).join('')}${i.rel.map(x=>sli(x,'관련')).join('')}</ol>`:'';
  const cc=i.cc.length?`<h5>개념</h5>${i.cc.map(c=>go('c:'+c,esc(c),i.dm[0]||'BASE')).join('')}`:'';
  const img=`<figure class="orig" hidden><img alt="${esc(ilab(i))} 원문" src="../${i.img}.png" onload="origOk(this)" onerror="this.parentNode.remove()"><figcaption><a href="../${i.img}.png" target="_blank">크게 보기</a> · <a href="../${i.img}.txt" target="_blank">텍스트</a></figcaption></figure>`+
    (i.pas?`<details class="orig" hidden><summary>지문 보기</summary><img alt="지문" src="../${i.pas}.png" onload="origOk(this)" onerror="this.closest('details').remove()"></details>`:'');
  const links=[i.paper?`<a href="${esc(i.paper)}" target="_blank" rel="noopener">평가원 문제지 (PDF)</a>`:'',i.key?`<a href="${esc(i.key)}" target="_blank" rel="noopener">평가원 정답표 (PDF)</a>`:'',`<a href="../${i.doc}" target="_blank">문항 파일 (내 컴퓨터)</a>`,`<a href="${D.blob}${i.doc}" target="_blank" rel="noopener">문항 파일 (GitHub)</a>`].join('');
  openDrawer(i.dm[0]||'BASE',esc(ilab(i)),[i.p?i.p+'점':'',i.ans?'정답 '+i.ans:'',i.ty].filter(Boolean).map(esc).join(' · '),
    img+`<h5>핵심 내용</h5><p>${esc(i.de)}</p>${i.set?`<p class="note">${esc(i.set)}</p>`:''}${i.rg&&i.rg!==i.s?`<p class="note">출제 범위: ${esc(i.rg)}</p>`:''}`+
    `<h5>세부 항목</h5>${tr}<h5>2022 과목 · 단원</h5>${un}${st}${cc}${i.nt?`<h5>비고</h5><p class="note">${esc(i.nt)}</p>`:''}`+
    (i.x28?'<p class="note">2028 수능 출제 과목에 속하는 단원으로 분류된 문항입니다.</p>':'')+`<div class="links">${links}</div>`);
}
document.addEventListener('click',ev=>{
  const k=ev.target.closest('[data-k]');if(k){setSel(k.dataset.k,!!k.closest('#tree'));return}
  const r=ev.target.closest('.qr');if(r){showItem(r.dataset.q);return}
  if(ev.target.closest('.x')){closeDrawer();curQ=null;document.querySelectorAll('.qr.on').forEach(b=>b.classList.remove('on'))}
});
// 시험·과목·검색
$('#exams').innerHTML=D.exams.map(e=>`<button type="button" class="chip" data-e="${esc(e.id)}" aria-pressed="true">${esc(e.short)}<small>${e.n}</small></button>`).join('');
$('#exams').addEventListener('click',ev=>{const b=ev.target.closest('[data-e]');if(!b)return;
  const on=b.getAttribute('aria-pressed')!=='true';if(!on&&exSel.size===1)return;
  b.setAttribute('aria-pressed',on);on?exSel.add(b.dataset.e):exSel.delete(b.dataset.e);render()});
{const opts=['<option value="">전체 영역·과목</option>'];
 for(const a of D.areas){opts.push(`<option value="${esc(a.a)}">${esc(a.a)} (전체)</option>`);
   for(const x of a.subs)if(a.subs.length>1)opts.push(`<option value="${esc(a.a+'|'+x)}">  ${esc(x==='공통'?a.a+' 공통':x)}</option>`)}
 $('#area').innerHTML=opts.join('');}
$('#area').addEventListener('change',e=>{area=e.target.value;render()});
$('#q').addEventListener('input',e=>{q=e.target.value.trim();renderList()});
$('#only28').addEventListener('change',e=>{only28=e.target.checked;render()});
// 주소로 들어온 선택
function fromHash(){  // #n=<분야>, #q=<문항>, 또는 #n=<분야>&q=<문항>
  const ps={};for(const part of location.hash.slice(1).split('&')){const j=part.indexOf('=');if(j>0)ps[part.slice(0,j)]=decodeURIComponent(part.slice(j+1))}
  if(ps.n&&(ps.n==='all'||/^[dgtusc]:/.test(ps.n)))sel=ps.n;
  if(ps.q&&ITM.has(ps.q)){const i=ITM.get(ps.q);exSel.add(i.e);if(area&&i.a!==area&&i.a+'|'+i.s!==area)area=''}
  render();
  if(ps.q&&ITM.has(ps.q)){showItem(ps.q);const b=document.querySelector(`.qr[data-q="${CSS.escape(ps.q)}"]`);b&&b.scrollIntoView({block:'center'})}
}
fromHash();window.addEventListener('hashchange',fromHash);
function origOk(im){const b=im.closest('.orig');b.hidden=false;const n=document.getElementById('orignote');n&&n.remove()}
window.onEscape=()=>{curQ=null;document.querySelectorAll('.qr.on').forEach(b=>b.classList.remove('on'))};
"""


def color_css(colors, scope=""):
    return "".join(f"{scope}.d-{k}{{--c:{v}}}" for k, v in colors.items())


def html_page(title, body, data, js):
    css = CSS.replace("%LIGHT%", color_css(LIGHT)).replace("%DARK%", color_css(DARK))
    fonts = "".join(f'<link rel="stylesheet" href="{FONT.format(w=w)}">' for w in (400, 500, 700))
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return (f'<!doctype html><html lang="ko"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{title}</title>{fonts}<style>{css}</style></head><body>{body}'
            f'<aside id="drawer" class="drawer" aria-hidden="true" aria-live="polite"></aside>'
            f'<script type="application/json" id="data">{payload}</script>'
            f'<script>{COMMON_JS}{js}</script></body></html>')


LEGEND = """<div class="legend" aria-label="범례">
<span class="k d-{d}"><span class="sw exam"></span>2028 수능 출제 과목 (종착역)</span>
<span class="k d-{d}"><span class="sw"></span>수능 기반 과목</span>
<span class="k d-{d}"><span class="sw past"></span>2025~2027 수능 출제 과목 대응 (2015 개정)</span>
<span class="k d-{d}"><span class="sw foreign"></span>다른 영역 과목</span>
<span class="k d-{d}"><span class="ln"></span>먼저 배우는 과목에서 다음 과목으로</span>
<span class="k d-{d}"><span class="ln alt"></span>대체 경로 (기본수학·기본영어)</span>
<span class="k"><span class="ln link"></span>교과 간 연계·다른 영역 연결</span>
</div>"""

FOOT = """<footer>성취기준 원문은 교육부 고시 제2022-33호와 교과별 별책(국가교육과정정보센터)에서, 구조화 데이터는
<a href="https://github.com/greatsong/k-curriculum-2022">greatsong/k-curriculum-2022</a>(CC BY 4.0)에서 가져왔습니다.
과목 분류와 선후 관계는 <a href="{blob}README.md">이 저장소</a>가 설계한 것으로, 교육부가 정한 선수 관계가 아닙니다.
수능 체제는 교육부 「2028 대학입시제도 개편 확정안」과 한국교육과정평가원 발표를 따랐습니다.</footer>"""


def main():
    domains = load("domains.json")
    subjects = load("subjects.json")
    units = load("units.json")
    stds = load("standards.json")
    sedges, uedges = [], []
    with open(ROOT / "data" / "edges.csv", encoding="utf-8-sig") as fp:
        for r in csv.DictReader(fp):
            if r["level"] == "subject":
                sedges.append({"f": r["from"], "t": r["to"], "ty": r["type"]})
            elif r["level"] == "unit":
                uedges.append((r["from"], r["to"], r["strands"].split("|") if r["strands"] else []))

    exams = load("exams.json") if (ROOT / "data" / "exams.json").exists() else []
    items = load("exam_items.json") if (ROOT / "data" / "exam_items.json").exists() else []
    EXS = {e["id"]: e for e in exams}

    def ilabel(i):
        sub = f"{i['area']} 공통" if i["subject"] == "공통" else (i["subject"] if i["subject"] != i["area"] else i["area"])
        return f"{EXS[i['exam']]['short']} {sub} {i['no']}번"

    D = {d["id"]: d for d in domains}
    # 최근 시험이 위로 (한 시험 안에서는 영역·과목·번호 순서 그대로)
    items_new_first = [i for _, i in sorted(enumerate(items), key=lambda x: (tuple(-ord(c) for c in EXS[x[1]["exam"]]["date"]), x[0]))]
    tax = load("tracks.json")["domains"]
    TN = {it["id"]: {"n": it["name"], "g": g["id"], "gn": g["name"], "d": d_["id"]}
          for d_ in tax for g in d_["groups"] for it in g["items"]}
    order = {}
    for d in domains:
        for i, sid in enumerate(d["subjects"]):
            order[sid] = i
    S = {s["id"]: s for s in subjects}
    U = {u["id"]: u for u in units}
    STD = {s["key"]: s for s in stds}

    # 세부 항목 한 줄 안에서 과목을 잇는 화살표: 과목 관계(선수·대체)를 따라가다 같은 줄의 과목을 처음 만나면 잇는다.
    # 과목 관계로 닿지 않는 칸은 바로 앞 학년 단계의 칸에서 점선으로 잇는다.
    adj = {}
    for e in sedges:
        if e["ty"] in ("prereq", "alt"):
            adj.setdefault(e["f"], []).append(e["t"])

    def row_edges(sids):
        inrow, out, has_in = set(sids), [], set()
        for a in sids:
            seen, stack = {a}, [(a, 0)]
            while stack:
                x, dep = stack.pop()
                for y in adj.get(x, []):
                    if y in seen:
                        continue
                    seen.add(y)
                    if y in inrow:  # 중간 과목을 건너뛰면(그 과목엔 이 항목이 없음) 점선
                        out.append([a, y, "prereq" if dep == 0 else "near"])
                        has_in.add(y)
                    else:
                        stack.append((y, dep + 1))
        stg = {x: S[x]["stage_order"] for x in sids}
        for b in sids:
            prev = [stg[a] for a in sids if stg[a] < stg[b]]
            if b not in has_in and prev:
                out += [[a, b, "near"] for a in sids if stg[a] == max(prev)]
        return out

    ROWS = {it["id"]: row_edges([c["s"] for c in it["cells"]]) for d in domains for g in d["tracks"] for it in g["items"]}
    dnames = {d["id"]: d["name"] for d in domains}
    pages = {d["id"]: page_name(d) for d in domains}

    def subj_out(s, full=True):
        o = {"id": s["id"], "name": s["name"], "d": s["domain"], "st": s["stage_order"], "cat": s["category"],
             "role": s["suneung_2028"], "n": s["n_standards"], "o": order[s["id"]], "file": s["file"],
             "grade": s["typical_grade"], "leads": s["leads_to_exam"], "sum": s["summary"],
             "tracks": s["tracks"], "past": s.get("suneung_past", [])}
        if full:
            o.update({"pre": s["prerequisites"], "next": s["next"], "units": s["units"]})
        return o

    def unit_out(u, with_std):
        o = {"id": u["id"], "s": u["subject_id"], "name": u["name"], "idx": u["index"], "n": len(u["standards"]),
             "strands": u["strands"], "pre": u["prerequisites"], "nxt": u["next"],
             "sum": u["summary"], "tr": u["tracks"], "ex": u.get("exams", [])}
        if with_std:
            o["stds"] = u["standards"]
        return o

    out_dir = ROOT / "site"
    out_dir.mkdir(exist_ok=True)

    for d in domains:
        did = d["id"]
        mine = [S[x] for x in d["subjects"]]
        mine_ids = {s["id"] for s in mine}
        my_units = {u for s in mine for u in s["units"]}
        sub_ids = set(mine_ids)
        for e in sedges:
            if e["f"] in mine_ids or e["t"] in mine_ids:
                sub_ids |= {e["f"], e["t"]}
        strands, unit_ids = {}, set(my_units)
        for f, t, sts in uedges:
            if f in my_units or t in my_units:
                unit_ids |= {f, t}
                for st in sts:
                    strands.setdefault(st, []).append([f, t])
        cell_keys = {k for g in d["tracks"] for it in g["items"] for c in it["cells"] for k in c["k"]}
        for g in d["tracks"]:
            for it in g["items"]:
                sub_ids |= {c["s"] for c in it["cells"]}
        unit_ids |= {STD[k]["unit_id"] for k in cell_keys}
        for u in unit_ids:
            sub_ids.add(U[u]["subject_id"])
        my_tracks = {it["id"] for g in d["tracks"] for it in g["items"]}
        extra = {x for s in mine for x in s["leads_to_exam"]} - sub_ids
        sub_list = sorted((S[x] for x in sub_ids), key=lambda s: (s["domain"] != did, s["stage_order"], order[s["id"]], s["id"]))
        data = {
            "domain": {"id": did, "name": d["name"], "suneung": d["suneung"]},
            "dnames": dnames, "pages": pages, "blob": REPO_BLOB,
            "subjects": [subj_out(s, s["domain"] == did) | ({} if s["domain"] == did else {"pre": [], "next": [], "units": []})
                         for s in sub_list]
                        + [subj_out(S[x], False) | {"pre": [], "next": [], "units": [], "x": 1} for x in sorted(extra)],
            "units": [unit_out(U[u], u in my_units) for u in sorted(unit_ids, key=lambda x: (order[U[x]["subject_id"]], U[x]["index"], x))],
            "standards": [{"k": s["key"], "c": s["code"], "u": s["unit_id"], "t": s["content"], "ord": s["order"],
                           "pre": s["prerequisites"], "dep": s["dependents"], "g": s["typical_grade"], "ex": s.get("exams", [])}
                          for s in stds if s["subject_id"] in mine_ids or s["key"] in cell_keys],
            "items": [{"id": i["id"], "l": ilabel(i), "de": i["desc"], "tr": i["tracks"], "ty": i["type"], "x28": i["exam2028"],
                       "su": list(dict.fromkeys(U[u]["subject_id"] for u in i["units"]))}
                      for i in items_new_first if set(i["units"]) & unit_ids or set(i["tracks"]) & my_tracks],
            "sedges": [e for e in sedges if e["f"] in sub_ids and e["t"] in sub_ids and (e["f"] in mine_ids or e["t"] in mine_ids)],
            "strands": [{"name": k, "edges": v} for k, v in strands.items()],
            "tracks": d["tracks"],
            "rowEdges": {it["id"]: ROWS[it["id"]] for g in d["tracks"] for it in g["items"]},
            "tnames": TN,
            "uedges": [[f, t] for f, t, _ in uedges if f in unit_ids and t in unit_ids],
            "defaultStd": "[12미적Ⅰ-02-05]",
        }
        exam = [S[x] for x in d.get("suneung_2028_subjects", [])]
        exam_html = ("<div class=\"exams\"><span>2028 수능 출제</span>" +
                     "".join(f'<button type="button" class="pill exam d-{did}" data-s="{x["id"]}">{x["name"]}</button>' for x in exam) +
                     "</div>") if exam else f'<p class="lead">{d["suneung"]}</p>'
        n_units = sum(len(s["units"]) for s in mine)
        n_std = sum(s["n_standards"] for s in mine)
        math_section = ""
        if did == "MATH":
            math_section = """
<section id="explorer"><h2>성취기준 길 찾기</h2>
<p class="lead">성취기준 하나를 고르면, 그것을 배우기 전에 알아야 할 성취기준을 왼쪽에, 이어서 배우는 성취기준을 오른쪽에 단계별로 보여 줍니다. 초등학교 1학년 내용까지 거슬러 올라갈 수 있습니다.</p>
<div class="controls"><label>성취기준 <select id="stdpick"></select></label>
<label>앞으로 <select id="updepth"><option>1</option><option>2</option><option>3</option><option selected>4</option><option>6</option><option>8</option><option value="99">끝까지</option></select> 단계</label>
<label>뒤로 <select id="dndepth"><option value="0">0</option><option>1</option><option selected>2</option><option>3</option><option value="99">끝까지</option></select> 단계</label>
<span id="stdnote" class="note" style="color:var(--ink-3)"></span></div>
<div class="scroller"><div id="stdmap"></div></div></section>"""
        prob_crumb = ' · <a href="연습문제.html">연습 문제</a>' if any(it.get("n_problems") for g in d["tracks"] for it in g["items"]) else ""
        body = f"""<main class="page d-{did}">
<p class="crumb"><a href="index.html">전체 노선도</a> · <a href="#gichul">이 영역의 기출 문항</a> · <a href="기출.html#n={urllib.parse.quote('d:' + did)}">{d['name']} 기출 찾기</a>{prob_crumb}</p>
<div class="title"><span class="bar"></span><h1>{d['name']} 노선도</h1></div>
{exam_html}
<div class="facts"><span>과목 <b>{len(mine)}</b>개</span><span>단원 <b>{n_units}</b>개</span><span>성취기준 <b>{n_std}</b>개</span></div>
{LEGEND.format(d=did)}
<section id="lanes"><h2>세부 항목별 학년 흐름</h2>
<p class="lead">영역을 세부 분류 › 세부 항목으로 나누고, 세부 항목마다 한 줄씩 학년 단계별로 배우는 성취기준을 놓았습니다. 칸 하나는 한 과목에서 그 세부 항목에 속하는 성취기준이고, 화살표는 과목 순서를 따라 같은 세부 항목끼리 잇습니다(점선은 과목 관계 대신 바로 앞 학년 단계에서 잇는 것). 칸을 누르면 그 줄에서 앞뒤로 이어지는 칸이 밝게 남고, 성취기준 전체와 연결된 기출 문항이 열립니다. '기출' 표시는 그 세부 항목으로 분류된 수능 문항 수입니다.</p>
<div class="scroller"><div id="lanemap"></div></div></section>
<section id="gichul"><h2>기출 문항</h2>
<p class="lead">이 영역의 세부 항목으로 분류된 수능·모의고사 문항입니다. 문항을 누르면 기출 찾기 페이지에서 그 세부 항목이 골라진 채로 문항이 열리고, 원문 그림과 성취기준, 문항 파일 링크를 볼 수 있습니다. 성취기준이 두 세부 항목에 걸친 문항은 양쪽에 모두 나옵니다.</p>
<div class="controls"><div class="chips" id="gmode" role="group" aria-label="묶는 방법" style="margin:0"><button type="button" class="chip" data-m="track" aria-pressed="true">세부 분류별</button><button type="button" class="chip" data-m="subj" aria-pressed="false">과목별</button></div><span id="gnote" class="note"></span></div>
<div id="glist"></div></section>
<section id="subjects"><h2>과목 노선도</h2>
<p class="lead">왼쪽에서 오른쪽으로 학년이 올라갑니다. 같은 구간 안에서는 왼쪽 열을 먼저 배웁니다(예: 공통수학1 다음 공통수학2). 역을 누르면 그 과목 앞뒤로 이어지는 과목만 밝게 남고, 오른쪽에 자세한 내용이 열립니다.</p>
<label class="toggle"><input type="checkbox" id="expand" checked>단원까지 펼치기</label>
<div class="scroller"><div id="subjmap"></div></div></section>
<section id="strands"><h2>단원 계통</h2>
<p class="lead">학년이 바뀌어도 이어지는 단원의 흐름입니다. 계통을 고르면 초등학교부터 고등학교까지 단원이 어떻게 이어지는지 보입니다. 점선 테두리는 다른 영역의 단원입니다.</p>
<div id="strandchips" class="chips" role="group" aria-label="계통 고르기"></div>
<p id="strandnote" style="color:var(--ink-3);font-size:13px;margin:10px 0 0"></p>
<div class="scroller"><div id="strandmap"></div></div></section>
{math_section}
<section><h2>과목별 단원 한눈에</h2>
<p class="lead">이 영역의 모든 과목과 단원입니다. 과목을 누르면 노선도에서 위치를 보여 주고, 단원을 누르면 성취기준과 앞뒤 단원이 열립니다. 숫자는 성취기준 수입니다.</p>
<div id="unitlist"></div></section>
{FOOT.format(blob=REPO_BLOB)}
</main>"""
        js = DOMAIN_JS + "\ndocument.querySelectorAll('.exams [data-s]').forEach(b=>b.addEventListener('click',()=>{subjMap.select(b.dataset.s);subjMap.reveal(b.dataset.s)}));"
        (out_dir / page_name(d)).write_text(html_page(f"{d['name']} 노선도 — 교육과정 지도", body, data, js), encoding="utf-8")

    # ---- 전체 지도 ----
    data = {
        "blob": REPO_BLOB,
        "domains": [{"id": d["id"], "name": d["name"], "page": page_name(d),
                     "nex": sum(1 for i in items if any(TN[t]["d"] == d["id"] for t in i["tracks"])),
                     "groups": [{"id": g["id"], "name": g["name"],
                                 "items": [{"id": it["id"], "name": it["name"], **({"v": it["video"]["url"]} if "video" in it else {})} for it in g["items"]]}
                                for g in d["tracks"]]} for d in domains],
        "subjects": [subj_out(s) | {"nu": len(s["units"]), "un": [U[u]["name"] for u in s["units"]],
                                     "us": [U[u]["summary"] for u in s["units"]]} for s in subjects],
        "rows": ROWS,
    }
    rows = []
    for d in domains:
        mine = [S[x] for x in d["subjects"]]
        exam = [S[x]["name"] for x in d.get("suneung_2028_subjects", [])]
        rows.append(f'<li class="d-{d["id"]}"><span class="bar"></span><a href="{page_name(d)}">{d["name"]}</a>'
                    f'<span>{"출제: " + ", ".join(exam) if exam else d["suneung"]}</span>'
                    f'<em>과목 {len(mine)}개, 성취기준 {sum(s["n_standards"] for s in mine)}개</em></li>')
    n_std = len(stds)
    exam_section = (f'<h2>기출문제 분류</h2><p class="lead">{", ".join(e["name"] for e in exams)} 문항 {len(items)}개를 '
                    f'영역 › 세부 분류 › 세부 항목 › 성취기준으로 분류했습니다. 분야를 고르면 관련 기출을 모아 볼 수 있습니다.</p>'
                    f'<p><a class="pill" style="--c:var(--ink)" href="기출.html">기출 찾기</a>'
                    + (f' <a class="pill" style="--c:#f47230" href="연습문제.html">연습 문제 {sum(it.get("n_problems", 0) for d in domains for g in d["tracks"] for it in g["items"])}문항</a>' if any(it.get("n_problems") for d in domains for g in d["tracks"] for it in g["items"]) else "")
                    + '</p>') if items else ""
    body = f"""<main class="page">
<h1>초1부터 수능까지, 교육과정 노선도</h1>
<p class="lead">2022 개정 교육과정의 과목 {len(subjects)}개를 2028학년도 수능 영역별 노선으로 그렸습니다. 영역마다 세부 분류가 한 줄씩이고, 왼쪽에서 오른쪽으로 학년이 올라갑니다. 역(과목) 안의 작은 줄이 세부 항목이며, 점이 찍힌 항목이 그 과목에서 배우는 것입니다. 화살표는 같은 세부 항목끼리 이어 주므로, 예를 들어 국어 '독서' 줄에서 '추론적 읽기'가 초등학교부터 독서와 작문까지 어떻게 이어지는지 따라갈 수 있습니다. 역을 누르면 그 과목이 들어 있는 모든 줄에서 앞뒤로 이어지는 과목이 밝게 남습니다. 수능에 나오지 않는 교과와 과목은 넣지 않았습니다.</p>
<div class="facts"><span>영역 <b>{len(domains)}</b>개</span><span>과목 <b>{len(subjects)}</b>개</span><span>단원 <b>{len(units)}</b>개</span><span>성취기준 <b>{n_std}</b>개</span></div>
{LEGEND.format(d="KOR").replace('class="k d-KOR"','class="k" style="--c:var(--ink-2)"').replace('<span class="k" style="--c:var(--ink-2)"><span class="sw foreign"></span>다른 영역 과목</span>','')}
<div class="scroller"><div id="bigmap"></div></div>
<h2>영역별 노선도</h2>
<p class="lead">영역마다 모든 과목, 단원 계통, 과목별 단원 목록을 자세히 볼 수 있습니다.</p>
<ul class="lines">{''.join(rows)}</ul>
{exam_section}
<h2>2028학년도 수능 영역과 출제 과목</h2>
<table><thead><tr><th>영역</th><th>출제 과목</th><th>문항과 시간</th><th>평가</th></tr></thead><tbody>
<tr><td>국어</td><td>화법과 언어, 독서와 작문, 문학 (모두 공통 응시)</td><td>45문항, 80분</td><td>상대평가</td></tr>
<tr><td>수학</td><td>대수, 미적분Ⅰ, 확률과 통계 (모두 공통 응시, 미적분Ⅱ와 기하는 제외)</td><td>30문항, 100분</td><td>상대평가</td></tr>
<tr><td>영어</td><td>영어Ⅰ, 영어Ⅱ</td><td>45문항, 70분</td><td>절대평가</td></tr>
<tr><td>한국사</td><td>한국사1, 한국사2 (필수)</td><td>20문항, 30분</td><td>절대평가</td></tr>
<tr><td>사회·과학탐구</td><td>통합사회, 통합과학 (두 과목 모두 응시)</td><td>과목당 25문항, 40분</td><td>상대평가</td></tr>
<tr><td>직업탐구</td><td>성공적인 직업 생활</td><td>25문항, 40분</td><td>상대평가</td></tr>
<tr><td>제2외국어/한문</td><td>독일어, 프랑스어, 스페인어, 중국어, 일본어, 러시아어, 아랍어, 베트남어, 한문 중 하나</td><td>20문항, 30분</td><td>절대평가</td></tr>
</tbody></table>
{FOOT.format(blob=REPO_BLOB)}
</main>"""
    (out_dir / "index.html").write_text(html_page("초1부터 수능까지, 교육과정 노선도", body, data, INDEX_JS), encoding="utf-8")

    # ---- 기출 찾기 ----
    if items:
        area_order = ["국어", "수학", "영어", "한국사", "사회탐구", "과학탐구", "직업탐구", "제2외국어/한문"]
        areas = []
        for a in area_order:
            subs = []
            for i in items:
                if i["area"] == a and i["subject"] not in subs:
                    subs.append(i["subject"])
            if subs:
                areas.append({"a": a, "subs": subs})
        used_u = sorted({u for i in items for u in i["units"] + i["rel_units"]},
                        key=lambda x: ([d["id"] for d in domains].index(U[x]["domain"]), order[U[x]["subject_id"]], U[x]["index"], x))
        used_s = {k for i in items for k in i["standards"] + i["related"]}
        stdmap = {s_["key"]: s_ for s_ in stds}
        data = {
            "blob": REPO_BLOB, "pages": pages,
            "exams": [{"id": e["id"], "short": e["short"], "name": e["name"], "n": e["n_items"]} for e in exams],
            "domains": [{"id": d["id"], "name": d["name"],
                         "groups": [{"id": g["id"], "name": g["name"],
                                     "items": [{"id": it["id"], "name": it["name"], **({"v": it["video"]} if "video" in it else {})} for it in g["items"]]}
                                    for g in d["tracks"]]} for d in domains],
            "areas": areas,
            "units": {u: {"n": U[u]["name"], "s": U[u]["subject_id"], "d": U[u]["domain"], "tr": U[u]["tracks"]} for u in used_u},
            "subjects": {sid: {"n": S[sid]["name"]} for sid in sorted({U[u]["subject_id"] for u in used_u})},
            "stds": {k: {"c": stdmap[k]["code"], "t": stdmap[k]["content"], "u": stdmap[k]["unit_id"], "o": i_, "tr": stdmap[k]["tracks"]}
                     for i_, k in enumerate(sorted(used_s, key=lambda k: (stdmap[k]["unit_id"], stdmap[k]["order"], k)))},
            "items": [{"id": i["id"], "e": i["exam"], "a": i["area"], "s": i["subject"], "rg": i["range"], "set": i["set"],
                       "no": i["no"], "p": i["points"], "ans": i["answer"], "ty": i["type"], "de": i["desc"], "u": i["units"],
                       "st": i["standards"], "rel": i["related"], "ru": i["rel_units"], "cc": i["concepts"],
                       "tr": i["tracks"], "rt": i["rel_tracks"], "dm": i["domains"], "nt": i["note"], "x28": i["exam2028"],
                       "doc": i["doc"], "img": i["local"], "pas": i["passage"], "paper": i["paper"], "key": i["key"]} for i in items],
        }
        n28 = sum(1 for i in items if i["exam2028"])
        ex_names = ", ".join(e["name"] for e in exams)
        body = f"""<main class="page">
<p class="crumb"><a href="index.html">전체 노선도</a> · <a href="연습문제.html">연습 문제</a></p>
<h1>기출문제 분류</h1>
<p class="lead">{ex_names} 문항을 2022 개정 교육과정 기준으로 분류했습니다. 왼쪽에서 분야(영역 › 세부 분류 › 세부 항목 › 성취기준)를 고르면 그 분야의 문항이 모이고, 문항을 누르면 어떤 분야로 분류됐는지와 문항 원문 그림이 열립니다. 원문 그림은 내 컴퓨터의 <code>exams/_원문</code>에서 불러오며(저장소에는 없음), 없으면 평가원 원본 문제지 링크를 쓰세요.</p>
<div class="facts"><span>시험 <b>{len(exams)}</b>개</span><span>문항 <b>{len(items)}</b>개</span><span>2028 수능 출제 과목 범위 <b>{n28}</b>문항</span></div>
<div id="exams" class="chips" role="group" aria-label="시험 고르기"></div>
<div class="controls"><label>시험 영역·과목 <select id="area"></select></label>
<input id="q" class="search" type="search" placeholder="핵심 내용·유형 검색 (예: 수열, 빈칸)" aria-label="문항 검색">
<label class="toggle" style="margin:0"><input type="checkbox" id="only28">2028 수능 출제 과목 범위만</label></div>
<div class="xp"><nav id="tree" class="tree" aria-label="분야 고르기"></nav><section id="list" aria-live="polite"></section></div>
<footer>문항 정보는 한국교육과정평가원이 공개한 문제지·정답표(홀수형)를 바탕으로 하며, 문제의 저작권은 한국교육과정평가원에 있습니다.
핵심 내용 요약과 2022 개정 교육과정 기준 분류는 <a href="{REPO_BLOB}exams/README.md">이 저장소</a>가 작성한 것입니다. 2015 개정 교육과정으로 출제된 시험이므로 2022 교육과정에서 빠지거나 옮겨진 내용은 비고에 적었습니다.</footer>
</main>"""
        (out_dir / "기출.html").write_text(html_page("기출문제 분류 — 교육과정 지도", body, data, EXAM_JS), encoding="utf-8")
    keep = {page_name(d) for d in domains} | {"index.html"} | ({"기출.html"} if items else set()) | {"연습문제.html"}
    for p in out_dir.glob("*.html"):  # 없어진 영역의 옛 페이지 정리
        if p.name not in keep:
            p.unlink()
    print(f"site/: {len(keep)}개 HTML")


if __name__ == "__main__":
    main()
