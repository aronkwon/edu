#!/usr/bin/env python3
"""
원천 성취기준 데이터(k-curriculum-2022) + curriculum_config.py
 -> data/*.json, data/edges.csv, curriculum/**.md, docs/04_학년군별_로드맵.md 생성

사용법:
    python3 scripts/build.py --source path/to/k-curriculum-2022/data/standards.json
"""
import argparse
import collections
import csv
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import curriculum_config as cfg  # noqa: E402
import detail_config as dcfg  # noqa: E402
import exams as exm  # noqa: E402
import problems as prb  # noqa: E402
import track_config as tcfg  # noqa: E402

EXAM = {"items": {}, "exams": {}}
STD_BY_KEY = {}

ROOT = Path(__file__).resolve().parents[1]
SOURCE_COMMIT = "817c725d96c68eb8afa33d6ac295b0eb3b7fb3f0"
SOURCE_URL = f"https://raw.githubusercontent.com/greatsong/k-curriculum-2022/{SOURCE_COMMIT}/data/standards.json"

DOMAIN = {d[0]: {"id": d[0], "folder": d[1], "name": d[2], "suneung": d[3]} for d in cfg.DOMAINS}
DOMAIN_ORDER = [d[0] for d in cfg.DOMAINS]

# 세부 분류 체계 (영역 > 세부 분류 > 세부 항목) — scripts/track_config.py
TAX = tcfg.parse_taxonomy()
TAX_BY_DOM = {d["id"]: d for d in TAX}
TRACK, GROUP = {}, {}
for _d in TAX:
    for _g in _d["groups"]:
        GROUP[_g["id"]] = {**_g, "domain": _d["id"]}
        for _i in _g["items"]:
            TRACK[_i["id"]] = {**_i, "group": _g["id"], "gname": _g["name"], "domain": _d["id"]}
TRACK_ORDER = {t: i for i, t in enumerate(TRACK)}
assert list(TAX_BY_DOM) == DOMAIN_ORDER, "track_config 영역 순서가 curriculum_config.DOMAINS와 달라요"


# 세부 항목별 강의 영상 (videos/videos.csv: 유튜브URL 칸이 채워진 줄만 링크)
VIDEO_CSV = ROOT / "videos" / "videos.csv"
YT_URL = re.compile(r"^https://(www\.youtube\.com/watch\?v=|youtube\.com/watch\?v=|youtu\.be/)[\w-]{11}([&?][\w=&.-]*)?$")
VIDEOS = {}

# 세부 항목별 연습 문제 (problems/<세부항목ID>/*.md — scripts/problems.py)
PROBLEMS = []
PROB_BY_TRACK = {}
PROB_BY_STD = {}


def load_videos():
    errs = []
    if not VIDEO_CSV.exists():
        return errs
    with VIDEO_CSV.open(encoding="utf-8-sig", newline="") as fp:
        for n, r in enumerate(csv.DictReader(fp), 2):
            tid, u = (r.get("세부항목") or "").strip(), (r.get("유튜브URL") or "").strip()
            if tid not in TRACK:
                hint = f" (바뀐 ID: {tcfg.RENAMED[tid]})" if tid in tcfg.RENAMED else ""
                errs.append(f"videos/videos.csv {n}행: 없는 세부 항목 ID '{tid}'{hint}")
                continue
            if not u:
                continue
            if not YT_URL.match(u):
                errs.append(f"videos/videos.csv {n}행: 유튜브 주소 형식이 아님 '{u}'")
            if tid in VIDEOS:
                errs.append(f"videos/videos.csv {n}행: {tid} 가 두 번 나옴")
            VIDEOS[tid] = {"url": u, "title": (r.get("제목") or "").strip(), "length": (r.get("길이") or "").strip()}
    return errs


def video_of(tid):
    return {"video": VIDEOS[tid]} if tid in VIDEOS else {}


def track_label(tid, dom=None):
    """'독서 › 추론적 읽기' (다른 영역이면 앞에 영역 이름)"""
    t = TRACK[tid]
    lab = f"{t['gname']} › {t['name']}"
    return lab if dom == t["domain"] else f"{DOMAIN[t['domain']]['name']} › {lab}"

STAGE_ORDER = {"초1-2": 1, "초3-4": 2, "초5-6": 3, "중": 4, "고:공통": 5, "고:전문공통": 5,
               "고:일반선택": 6, "고:진로선택": 7, "고:융합선택": 8}
CAT_LABEL = {"공통": "공통", "선택": "선택", "일반선택": "일반선택", "진로선택": "진로선택",
             "융합선택": "융합선택", "전문공통": "전문공통"}


# ---------------------------------------------------------------------------
# 유틸
# ---------------------------------------------------------------------------
def norm_area(a):
    a = (a or "").replace("⋅", "·").replace("・", "·").strip()
    a = re.sub(r"^\(\d+\)\s*", "", a)
    return a


def natkey(code):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", code)]


def level_of(row):
    gg = row["grade_group"]
    if gg in ("초1-2", "초3-4", "초5-6"):
        return gg
    if gg == "중1-3":
        return "중"
    return "고"


def canon_name(row):
    name = row["subject"]
    name = cfg.SUBJECT_RENAME.get(name, name)
    m = re.match(r"\[10(공국|공수|기수|공영|기영)(\d)-", row["code"])
    if m:
        name = cfg.SPLIT_BY_CODE[m.group(1)] + m.group(2)
    name = re.sub(r"\((진로선택|융합선택)\)$", "", name).strip()
    return name


def safe_file(s):
    s = s.replace("Ⅰ", "1").replace("Ⅱ", "2").replace("·", "_").replace(" ", "_")
    s = re.sub(r"[^\w\-.]", "", s)
    return re.sub(r"_+", "_", s).strip("_")


def esc(s):
    s = (s or "").replace("<", "&lt;").replace(">", "&gt;")
    s = s.replace("*", r"\*").replace("`", "'")
    return s


def esc_block(s):
    return esc(s).strip().replace("\r", "").replace("\n", "<br>")


def stage_key(sub):
    if sub["level"] != "고":
        return sub["level"]
    return f"고:{sub['category']}"


def stage_label(sub):
    lv, cat = sub["level"], sub["category"]
    if lv in ("초1-2", "초3-4", "초5-6"):
        return lv
    if lv == "중":
        return "중1-3" if cat == "공통" else "중_선택"
    return {"공통": "고1_공통", "전문공통": "고_전문공통"}.get(cat, f"고_{cat}")


def stage_text(sub):
    lv, cat = sub["level"], sub["category"]
    if lv.startswith("초"):
        return f"초등 {lv[1:]}학년군"
    if lv == "중":
        return "중학교 1~3학년군" + (" (선택)" if cat == "선택" else "")
    return f"고등학교 {cat}" + (" (특성화고)" if cat == "전문공통" else "")


def short_stage(sub):
    lv, cat = sub["level"], sub["category"]
    if lv.startswith("초"):
        return lv
    if lv == "중":
        return "중" if cat == "공통" else "중(선택)"
    return {"공통": "고1", "전문공통": "고(특성화)"}.get(cat, "고 " + cat.replace("선택", ""))


# ---------------------------------------------------------------------------
# 1. 로드
# ---------------------------------------------------------------------------
def load_source(path):
    p = Path(path)
    if not p.exists():
        print(f"[info] {p} 없음 -> 원천 데이터 내려받기: {SOURCE_URL}")
        p.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(SOURCE_URL, p)
    return json.loads(p.read_text(encoding="utf-8"))


def build_model(rows):
    errors, warnings = [], []
    subj_domain = {}
    for dom, ids in cfg.SUBJECTS.items():
        for sid in ids:
            if sid in subj_domain:
                errors.append(f"과목 중복 배정: {sid}")
            subj_domain[sid] = dom

    subjects, standards = {}, []
    for r in rows:
        if r["subject_group"] in cfg.EXCLUDED_GROUPS:
            continue
        if not r["school_level"] and r["subject"] not in cfg.VOCATIONAL_INCLUDE:
            continue
        name = canon_name(r)
        lv = level_of(r)
        sid = f"{name}@{lv}"
        if sid in cfg.NON_SUNEUNG:  # 수능 비출제 과목은 다루지 않음
            continue
        if sid not in subj_domain:
            errors.append(f"설정에 없는 과목: {sid} ({r['key']})")
            continue
        if sid not in subjects:
            subjects[sid] = {
                "id": sid, "name": name, "level": lv, "domain": subj_domain[sid],
                "subject_group": r["subject_group"],
                "category": cfg.CATEGORY_FIX.get(sid, r["curriculum_category"]),
                "category_source": r["curriculum_category"],
                "source_doc": r["source_doc"], "school_level": r["school_level"] or "고등학교",
            }
        area = norm_area(r["area"])
        if area in ("성취기준", "") or area == name:
            area = name
        standards.append({
            "key": r["key"], "code": r["code"], "subject_id": sid, "area": area,
            "content": r["content"].strip(), "explanation": (r.get("explanation") or "").strip(),
            "application_notes": (r.get("application_notes") or "").strip(),
            "source_book": r["source_book"], "grade_group_source": r["grade_group"],
        })

    for sid, dom in subj_domain.items():
        if sid not in subjects:
            errors.append(f"데이터에 없는 과목(설정 오타?): {sid}")

    # 정렬, 단원 구성
    standards.sort(key=lambda s: (s["subject_id"], natkey(s["code"])))
    units = collections.OrderedDict()
    by_subject = collections.defaultdict(list)
    for s in standards:
        by_subject[s["subject_id"]].append(s)
    for sid in subjects:
        lst = sorted(by_subject[sid], key=lambda s: natkey(s["code"]))
        order = []
        for s in lst:
            if s["area"] not in order:
                order.append(s["area"])
        subjects[sid]["units"] = []
        for i, area in enumerate(order, 1):
            uid = f"{sid}::{area}"
            ustd = [s for s in lst if s["area"] == area]
            notes = next((s["application_notes"] for s in ustd if s["application_notes"]), "")
            units[uid] = {"id": uid, "subject_id": sid, "domain": subjects[sid]["domain"], "name": area,
                          "index": i, "anchor": f"unit-{i:02d}", "standards": [s["key"] for s in ustd],
                          "application_notes": notes, "strands": []}
            subjects[sid]["units"].append(uid)
        for j, s in enumerate(lst, 1):
            s["order"] = j
            s["unit_id"] = f"{sid}::{s['area']}"
        subjects[sid]["standards"] = [s["key"] for s in lst]

    return subjects, units, standards, errors, warnings


# ---------------------------------------------------------------------------
# 2. 관계
# ---------------------------------------------------------------------------
def resolve_ref(ref, subjects, units, errors, ctx):
    sid, _, area = ref.partition("::")
    if sid not in subjects:
        errors.append(f"[{ctx}] 과목 없음: {ref}")
        return []
    if area == "^":
        return [subjects[sid]["units"][0]]
    if area == "*":
        return list(subjects[sid]["units"])
    uid = f"{sid}::{norm_area(area)}"
    if uid not in units:
        errors.append(f"[{ctx}] 단원 없음: {ref}  (가능: {[units[u]['name'] for u in subjects[sid]['units']]})")
        return []
    return [uid]


def build_relations(subjects, units, standards, errors, warnings):
    std_by_key = {s["key"]: s for s in standards}
    std_by_code = collections.defaultdict(list)
    for s in standards:
        std_by_code[s["code"]].append(s)

    # 과목 관계
    subj_edges = []
    seen = set()
    for a, b, t in cfg.SUBJECT_EDGES:
        for x in (a, b):
            if x not in subjects:
                errors.append(f"과목 관계에 없는 과목: {x}")
        if a in subjects and b in subjects and (a, b, t) not in seen:
            seen.add((a, b, t))
            subj_edges.append({"from": a, "to": b, "type": t})

    # 성취기준 관계 (수학)
    std_edges = []
    for code, pres in cfg.MATH_PREREQ.items():
        if code not in std_by_code:
            errors.append(f"수학 선수관계: 성취기준 없음 {code}")
            continue
        for p in pres:
            if p not in std_by_code:
                errors.append(f"수학 선수관계: 선수 성취기준 없음 {p} (<- {code})")
                continue
            std_edges.append({"from": std_by_code[p][0]["key"], "to": std_by_code[code][0]["key"], "type": "prereq"})
    math_codes = {s["code"] for s in standards if subjects[s["subject_id"]]["domain"] == "MATH"
                  and subjects[s["subject_id"]]["name"] in (
                      "수학", "공통수학1", "공통수학2", "대수", "미적분Ⅰ", "확률과 통계", "기하", "미적분Ⅱ")}
    missing = sorted(math_codes - set(cfg.MATH_PREREQ), key=natkey)
    # 진입점(선수 없음)으로 의도된 성취기준 외에 누락 확인용
    warnings.append(f"수학 선수관계 미지정(진입점) 성취기준 {len(missing)}건: {' '.join(missing)}")

    # 단원 관계
    unit_edges = {}

    def add_u(u, v, strand, src):
        if u == v:
            return
        k = (u, v)
        if k not in unit_edges:
            unit_edges[k] = {"from": u, "to": v, "type": "prereq", "strands": set(), "sources": set()}
        unit_edges[k]["strands"].add(strand)
        unit_edges[k]["sources"].add(src)

    def tag(u, strand):
        if strand not in units[u]["strands"]:
            units[u]["strands"].append(strand)

    # (a) 수동 계통 사슬
    for ci, ch in enumerate(cfg.UNIT_CHAINS):
        steps = [[u for r in step for u in resolve_ref(r, subjects, units, errors, f"chain:{ch['strand']}")]
                 for step in ch["steps"]]
        for step in steps:
            for u in step:
                tag(u, ch["strand"])
        for s1, s2 in zip(steps, steps[1:]):
            for u in s1:
                for v in s2:
                    add_u(u, v, ch["strand"], "chain")

    # (b) 수학: 성취기준 관계에서 단원 관계 도출
    for e in std_edges:
        u, v = std_by_key[e["from"]]["unit_id"], std_by_key[e["to"]]["unit_id"]
        # 같은 과목(학년군) 안의 영역들은 서로 얽혀 진행되므로 단원 관계는 과목 간에만 둔다
        if units[u]["subject_id"] == units[v]["subject_id"]:
            continue
        strand = cfg.MATH_UNIT_STRAND.get(units[v]["name"], units[v]["name"])
        add_u(u, v, strand, "math-standards")
    for uid, u in units.items():
        if u["domain"] == "MATH":
            tag(uid, cfg.MATH_UNIT_STRAND.get(u["name"], u["name"]))

    # (b-2) 대체 과목(기본수학 등)은 짝 과목(공통수학)의 단원 관계를 그대로 복제
    mirror = {}
    for alt, base in getattr(cfg, "MIRROR_SUBJECTS", {}).items():
        amap = {units[u]["name"]: u for u in subjects[alt]["units"]}
        for b_ in subjects[base]["units"]:
            if units[b_]["name"] in amap:
                mirror[b_] = amap[units[b_]["name"]]
        for u in subjects[alt]["units"]:
            tag(u, cfg.MATH_UNIT_STRAND.get(units[u]["name"], units[u]["name"]))
    for (u, v), e in list(unit_edges.items()):
        nu, nv = mirror.get(u, u), mirror.get(v, v)
        if (nu, nv) != (u, v):
            for st in e["strands"]:
                add_u(nu, nv, st, "mirror")

    # (c) 같은 이름의 영역 자동 연결 + (d) 단일 단원 보정
    for e in subj_edges:
        if e["type"] not in ("prereq", "alt"):
            continue
        a, b = subjects[e["from"]], subjects[e["to"]]
        if a["domain"] == "MATH" and b["domain"] == "MATH":
            continue
        an = {units[u]["name"]: u for u in a["units"]}
        matched = False
        for v in b["units"]:
            nm = units[v]["name"]
            if nm in an:
                add_u(an[nm], v, nm, "same-area")
                tag(an[nm], nm)
                tag(v, nm)
                matched = True
        already = any((u, v) in unit_edges for u in a["units"] for v in b["units"])
        if not matched and not already:
            if len(b["units"]) == 1 or len(a["units"]) == 1:
                for u in a["units"]:
                    for v in b["units"]:
                        add_u(u, v, f"{a['name']}→{b['name']}", "single-unit")

    unit_edges = list(unit_edges.values())
    for e in unit_edges:
        e["strands"] = sorted(e["strands"])
        e["sources"] = sorted(e["sources"])
    return subj_edges, unit_edges, std_edges


def track_cells(subjects, std_by_key, tid):
    """세부 항목 하나에 속한 성취기준을 과목별로, 학년 단계 순서로: [(과목ID, [성취기준 key, ...]), ...]"""
    dom_rank = {d: i for i, d in enumerate(DOMAIN_ORDER)}
    out = []
    for d in DOMAIN_ORDER:
        for i, sid in enumerate(cfg.SUBJECTS[d]):
            ks = [k for k in subjects[sid]["standards"] if tid in std_by_key[k]["tracks"]]
            if ks:
                out.append(((subjects[sid]["stage_order"], dom_rank[d] if d != TRACK[tid]["domain"] else -1, i), sid, ks))
    return [(sid, ks) for _, sid, ks in sorted(out)]


def find_cycle(nodes, edges):
    g = collections.defaultdict(list)
    for a, b in edges:
        g[a].append(b)
    color = {}
    stack = []

    def dfs(n):
        color[n] = 1
        stack.append(n)
        for m in g[n]:
            if color.get(m) == 1:
                return stack[stack.index(m):] + [m]
            if not color.get(m):
                r = dfs(m)
                if r:
                    return r
        color[n] = 2
        stack.pop()
        return None

    sys.setrecursionlimit(10000)
    for n in nodes:
        if not color.get(n):
            r = dfs(n)
            if r:
                return r
    return None


def transitive_reduction(nodes, edges):
    g = collections.defaultdict(set)
    for a, b in edges:
        g[a].add(b)
    memo = {}

    def reach(n):
        if n in memo:
            return memo[n]
        r = set()
        for m in g[n]:
            r.add(m)
            r |= reach(m)
        memo[n] = r
        return r

    keep = []
    for a, b in edges:
        if not any(b in reach(c) for c in g[a] if c != b):
            keep.append((a, b))
    return keep


# ---------------------------------------------------------------------------
# 3. 파생 정보 (수능 역할, 경로, 파일)
# ---------------------------------------------------------------------------
def derive(subjects, units, standards, subj_edges, unit_edges, std_edges):
    exam = {sid for lst in cfg.SUNEUNG_2028.values() for sid in lst}
    preds = collections.defaultdict(set)
    for e in subj_edges:
        if e["type"] in ("prereq", "alt"):
            preds[e["to"]].add(e["from"])

    def ancestors(n, acc=None):
        acc = set() if acc is None else acc
        for p in preds[n]:
            if p not in acc:
                acc.add(p)
                ancestors(p, acc)
        return acc

    leads_to = collections.defaultdict(set)
    for x in exam:
        for a in ancestors(x):
            leads_to[a].add(x)
    errs = []
    for sid, s in subjects.items():
        if sid in exam:
            s["suneung_2028"] = "출제"
        elif sid in cfg.SUNEUNG_PAST:
            s["suneung_2028"] = "이전 출제"
        elif leads_to.get(sid):
            s["suneung_2028"] = "기반"
        else:
            errs.append(f"수능과 이어지지 않는 과목: {sid} (출제·이전 출제·기반 어디에도 없음 → NON_SUNEUNG에 넣거나 관계를 더하세요)")
        s["suneung_past"] = cfg.SUNEUNG_PAST.get(sid, [])
        s["leads_to_exam"] = sorted(leads_to.get(sid, []), key=lambda x: list(subjects).index(x))
        s["stage"] = stage_label(s)
        s["stage_order"] = STAGE_ORDER[stage_key(s)]
        if s["level"] == "고":
            t = cfg.TYPICAL_HS_GRADE.get(s["category"], "고2~3")
            if s["category"] == "공통" and s["name"][-1] in "12":
                t = f"고1 ({s['name'][-1]}학기)"
            s["typical_grade"] = t
        elif s["level"] == "중":
            s["typical_grade"] = "중1~3"
        else:
            s["typical_grade"] = s["level"]

    # 파일 경로
    for dom, ids in cfg.SUBJECTS.items():
        for i, sid in enumerate(ids, 1):
            s = subjects[sid]
            s["file"] = f"curriculum/{DOMAIN[dom]['folder']}/{i:02d}_{s['stage']}_{safe_file(s['name'])}.md"
            s["order_in_domain"] = i

    # 세부 분류: 성취기준마다 세부 항목을 정하고(track_config), 단원·과목은 그 합으로
    std_map = {st["key"]: st for st in standards}
    for st in standards:
        ids, why = tcfg.assign(st["code"], st["unit_id"], st["content"])
        bad = [t for t in ids if t not in TRACK]
        if not ids or bad:
            errs.append(f"세부 항목을 정할 수 없음: {st['code']} ({st['unit_id']}) — {why} {bad or ''}")
        st["tracks"] = sorted(ids, key=lambda t: TRACK_ORDER.get(t, 1e9))
        st["track_basis"] = why
    for uid, u in units.items():
        seen = []
        for k in u["standards"]:
            seen += [t for t in std_map[k]["tracks"] if t not in seen]
        u["tracks"] = sorted(seen, key=TRACK_ORDER.get)
        u["summary"] = dcfg.SUMMARY.get(uid, "")
    for k in dcfg.SUMMARY:
        if k not in units:
            errs.append(f"핵심 내용의 단원 없음: {k}")
    for k in dcfg.SUBJECT_SUMMARY:
        if k not in subjects:
            errs.append(f"과목 핵심 내용의 과목 없음: {k}")
    for sid, s in subjects.items():
        s["summary"] = dcfg.SUBJECT_SUMMARY.get(sid, "")
        seen = []
        for uid in s["units"]:
            seen += [t for t in units[uid]["tracks"] if t not in seen]
        s["tracks"] = sorted(seen, key=TRACK_ORDER.get)
    if errs:
        print("\n".join("ERROR " + e for e in errs))
        sys.exit(1)

    for e in subj_edges:
        subjects[e["from"]].setdefault("next", []).append((e["to"], e["type"]))
        subjects[e["to"]].setdefault("prev", []).append((e["from"], e["type"]))
    for e in unit_edges:
        units[e["from"]].setdefault("next", []).append(e["to"])
        units[e["to"]].setdefault("prev", []).append(e["from"])
    std_by_key = {s["key"]: s for s in standards}
    for e in std_edges:
        std_by_key[e["from"]].setdefault("dependents", []).append(e["to"])
        std_by_key[e["to"]].setdefault("prerequisites", []).append(e["from"])
    for s in standards:
        sub = subjects[s["subject_id"]]
        s["domain"] = sub["domain"]
        s["stage"] = sub["stage"]
        s["suneung_2028"] = sub["suneung_2028"]
        s["typical_grade"] = cfg.MATH_M_GRADE.get(s["code"], sub["typical_grade"])
        s.setdefault("prerequisites", [])
        s.setdefault("dependents", [])
    return exam


# ---------------------------------------------------------------------------
# 4. 마크다운 생성
# ---------------------------------------------------------------------------
def rel(from_file, to_file, anchor=None):
    a = Path(from_file).parent
    b = Path(to_file)
    try:
        r = b.relative_to(a).as_posix()
    except ValueError:
        r = Path(*([".."] * len(a.parts))).joinpath(b).as_posix()
    return r + (f"#{anchor}" if anchor else "")


def subj_link(subjects, sid, from_file):
    s = subjects[sid]
    return f"[{s['name']} ({short_stage(s)})]({rel(from_file, s['file'])})"


def unit_link(subjects, units, uid, from_file, with_subject=True):
    u = units[uid]
    s = subjects[u["subject_id"]]
    label = f"{s['name']} ({short_stage(s)}) · {u['name']}" if with_subject else u["name"]
    return f"[{label}]({rel(from_file, s['file'], u['anchor'])})"


BADGE = {"출제": "🎯 2028 수능 출제", "이전 출제": "📜 2025~2027 수능 출제(2015 개정 대응)", "기반": "🧱 수능 기반"}
TYPE_LABEL = {"prereq": "선수", "alt": "대체 경로", "link": "연계"}


def content_path(sub, code):
    stem = Path(sub["file"]).stem
    return f"content/{Path(sub['file']).parent.name}/{stem}/{code.strip('[]').split('|')[0]}.md"


def render_subject(subjects, units, std_by_key, sid, out=None):
    s = subjects[sid]
    f = s["file"]
    dom = DOMAIN[s["domain"]]
    L = []
    L.append(f"# {s['name']} — {stage_text(s)}\n")
    L.append(f"> [{dom['name']}](README.md) · {BADGE[s['suneung_2028']]} · 성취기준 {len(s['standards'])}개\n")
    L.append("| 항목 | 내용 |\n|---|---|")
    L.append(f"| 수능 영역(분류) | {dom['name']} |")
    L.append(f"| 교과(군) | {s['subject_group']} |")
    L.append(f"| 학교급·학년군 | {stage_text(s)} |")
    L.append(f"| 과목 구분 | {s['category']}"
             + (f" (원천 데이터 표기: {s['category_source']} → 교육부 편제 기준으로 보정)" if s['category'] != s['category_source'] else "")
             + " |")
    L.append(f"| 2028 수능 | {BADGE[s['suneung_2028']]} |")
    if s["suneung_past"]:
        L.append(f"| 대응하는 2015 개정 수능 과목 | {', '.join(s['suneung_past'])} (2025~2027학년도 수능) |")
    if s["leads_to_exam"] and s["suneung_2028"] != "출제":
        L.append(f"| 이어지는 수능 출제과목 | " + ", ".join(subj_link(subjects, x, f) for x in s["leads_to_exam"]) + " |")
    if s.get("summary"):
        L.append(f"| 과목 핵심 내용 | {esc(s['summary'])} |")
    if s.get("tracks"):
        L.append(f"| 세부 항목 | {'<br>'.join(track_label(t, s['domain']) for t in s['tracks'])} |")
    L.append(f"| 참고 이수 시기 | {s['typical_grade']} |")
    L.append(f"| 근거 문서 | {s['source_doc']} |")
    L.append("")
    prev = s.get("prev", [])
    nxt = s.get("next", [])
    if prev or nxt:
        L.append("## 과목 계통\n")
        if prev:
            L.append("- **앞 과목**: " + ", ".join(f"{subj_link(subjects, x, f)}" + (f" _({TYPE_LABEL[t]})_" if t != "prereq" else "") for x, t in prev))
        if nxt:
            L.append("- **뒤 과목**: " + ", ".join(f"{subj_link(subjects, x, f)}" + (f" _({TYPE_LABEL[t]})_" if t != "prereq" else "") for x, t in nxt))
        L.append("")
    L.append("## 단원(영역) 목차\n")
    L.append("| # | 단원(영역) | 핵심 내용 | 성취기준 |\n|---|---|---|---|")
    for uid in s["units"]:
        u = units[uid]
        L.append(f"| {u['index']:02d} | [{u['name']}](#{u['anchor']}) | {esc(u['summary'])} | {len(u['standards'])} |")
    L.append("")
    show_std_rel = s["domain"] == "MATH"
    for uid in s["units"]:
        u = units[uid]
        L.append(f"<a id=\"{u['anchor']}\"></a>\n")
        L.append(f"## {u['index']:02d}. {u['name']}\n")
        L.append("- **세부 항목**: " + ", ".join(track_label(t, s["domain"]) for t in u["tracks"]))
        if u["summary"]:
            L.append(f"- **핵심 내용**: {esc(u['summary'])}")
        if u["strands"]:
            L.append(f"- **계통**: {', '.join(u['strands'])}")
        pv = [p for p in u.get("prev", [])]
        nx = [n for n in u.get("next", [])]
        if pv:
            L.append("- **선수 단원**: " + " / ".join(unit_link(subjects, units, p, f) for p in pv))
        if nx:
            L.append("- **후속 단원**: " + " / ".join(unit_link(subjects, units, n, f) for n in nx))
        if u.get("exams"):
            n_rel = len(u["exams"]) - u["exam_core"]
            L.append(f"- **기출 문항**: {u['exam_core']}개" + (f" (관련 {n_rel}개 더)" if n_rel else "")
                     + f" → [연결표]({rel(f, exm.conn_path(s), u['anchor'])})")
        if u["application_notes"]:
            L.append(f"- <details><summary>적용 시 고려사항</summary>{esc_block(u['application_notes'])}</details>")
        L.append("")
        for k in u["standards"]:
            st = std_by_key[k]
            cp = content_path(s, st["code"])
            done = out is not None and (out / cp).exists()
            link = f" [📘 학습자료]({rel(f, cp)})" if done else ""
            L.append(f"- [{'x' if done else ' '}] **`{st['code']}`** {esc(st['content'])}{link}")
            meta = []
            if show_std_rel:
                if st["prerequisites"]:
                    meta.append("선수: " + ", ".join(f"`{std_by_key[p]['code']}`" for p in st["prerequisites"]))
                if st["dependents"]:
                    meta.append("후속: " + ", ".join(f"`{std_by_key[d]['code']}`" for d in st["dependents"]))
            if len(u["tracks"]) > 1:
                meta.append("세부 항목: " + ", ".join(track_label(t, s["domain"]) for t in st["tracks"]))
            if st["code"] in cfg.MATH_M_GRADE:
                meta.append(f"참고 학년: {cfg.MATH_M_GRADE[st['code']]}")
            if st.get("exams"):
                meta.append(f"[기출 {len(st['exams'])}]({rel(f, exm.conn_path(s), 's-' + st['code'].strip('[]'))})")
            pl = PROB_BY_STD.get(st["code"])
            if pl:
                target = pl[0]["file"] if len(pl) == 1 else f"problems/{pl[0]['track']}/README.md"
                meta.append(f"[연습 {len(pl)}]({rel(f, target)})")
            if meta:
                L.append("  - " + " · ".join(meta))
            if st["explanation"]:
                L.append(f"  - <details><summary>성취기준 해설</summary>{esc_block(st['explanation'])}</details>")
        L.append("")
    L.append("---\n<sub>원문: 교육부 고시 제2022-33호 및 별책(국가교육과정정보센터 NCIC). 구조화 데이터: "
             "[greatsong/k-curriculum-2022](https://github.com/greatsong/k-curriculum-2022) (CC BY 4.0). "
             "분류·관계: 이 저장소.</sub>\n")
    return "\n".join(L)


def mermaid_subjects(subjects, subj_edges, dom):
    ids = [sid for sid in cfg.SUBJECTS[dom]]
    ext = []
    for e in subj_edges:
        if e["to"] in ids and e["from"] not in ids and e["from"] not in ext:
            ext.append(e["from"])
        if e["from"] in ids and e["to"] not in ids and e["to"] not in ext and e["type"] != "link":
            ext.append(e["to"])
    nid = {sid: f"n{i}" for i, sid in enumerate(ids + ext)}
    L = ["```mermaid", "flowchart LR"]
    groups = collections.OrderedDict()
    for sid in sorted(ids, key=lambda x: (subjects[x]["stage_order"], cfg.SUBJECTS[dom].index(x))):
        groups.setdefault(subjects[sid]["stage"], []).append(sid)
    for gi, (g, lst) in enumerate(groups.items()):
        L.append(f'  subgraph g{gi}["{g.replace("_", " ")}"]')
        for sid in lst:
            L.append(f'    {nid[sid]}["{subjects[sid]["name"]}"]')
        L.append("  end")
    for sid in ext:
        s = subjects[sid]
        L.append(f'  {nid[sid]}["{s["name"]} ({short_stage(s)})"]')
    for e in subj_edges:
        if e["from"] in nid and e["to"] in nid and (e["from"] in ids or e["to"] in ids):
            arrow = {"prereq": "-->", "alt": "-.->|대체|", "link": "-.-"}[e["type"]]
            L.append(f"  {nid[e['from']]} {arrow} {nid[e['to']]}")
    cls = collections.defaultdict(list)
    for sid in ids:
        cls[{"출제": "exam", "기반": "base"}.get(subjects[sid]["suneung_2028"], "past")].append(nid[sid])
    for sid in ext:
        cls["out"].append(nid[sid])
    L.append("  classDef exam fill:#ffd54f,stroke:#b28704,color:#000,font-weight:bold")
    L.append("  classDef base fill:#e3f2fd,stroke:#1e88e5,color:#000")
    L.append("  classDef past fill:#f3e5f5,stroke:#8e24aa,color:#000")
    L.append("  classDef out fill:#fff,stroke:#bbb,color:#777,stroke-dasharray: 4 3")
    for c, lst in cls.items():
        if lst:
            L.append(f"  class {','.join(lst)} {c}")
    L.append("```")
    return "\n".join(L)


def mermaid_units(subjects, units, unit_edges, uids, title):
    uset = set(uids)
    edges = [(e["from"], e["to"]) for e in unit_edges if e["from"] in uset and e["to"] in uset]
    edges = transitive_reduction(uids, edges)
    nid = {u: f"u{i}" for i, u in enumerate(uids)}
    L = [f"**{title}**\n", "```mermaid", "flowchart LR"]
    groups = collections.OrderedDict()
    for u in uids:
        s = subjects[units[u]["subject_id"]]
        groups.setdefault(f"{s['name']} ({short_stage(s)})", []).append(u)
    for gi, (g, lst) in enumerate(groups.items()):
        L.append(f'  subgraph h{gi}["{g}"]')
        for u in lst:
            L.append(f'    {nid[u]}["{units[u]["name"]}"]')
        L.append("  end")
    for a, b in edges:
        L.append(f"  {nid[a]} --> {nid[b]}")
    L.append("```")
    return "\n".join(L)


def layered(nodes, edges):
    """계통 사슬을 단계(최장 경로 깊이)별로 묶는다."""
    preds = collections.defaultdict(set)
    for a, b in edges:
        preds[b].add(a)
    depth = {}

    def d(n, seen=()):
        if n in depth:
            return depth[n]
        if n in seen:
            return 0
        v = 0 if not preds[n] else 1 + max(d(p, seen + (n,)) for p in preds[n])
        depth[n] = v
        return v

    for n in nodes:
        d(n)
    layers = collections.defaultdict(list)
    for n in nodes:
        layers[depth[n]].append(n)
    return [layers[k] for k in sorted(layers)]


def render_domain_readme(subjects, units, unit_edges, subj_edges, dom, stats):
    D = DOMAIN[dom]
    f = f"curriculum/{D['folder']}/README.md"
    ids = cfg.SUBJECTS[dom]
    L = [f"# {D['name']}\n"]
    L.append(f"> 2028학년도 수능: **{D['suneung']}**\n")
    exam = cfg.SUNEUNG_2028.get(dom, [])
    if exam:
        L.append("**수능 출제 과목**: " + ", ".join(subj_link(subjects, x, f) for x in exam) + "\n")
    n_std = sum(len(subjects[x]["standards"]) for x in ids)
    L.append(f"과목 {len(ids)}개 · 단원(영역) {sum(len(subjects[x]['units']) for x in ids)}개 · 성취기준 {n_std}개\n")
    L.append("## 과목 목록\n")
    L.append("| 학교급·구분 | 과목 | 2028 수능 | 핵심 내용 | 단원 | 성취기준 |\n|---|---|---|---|---|---|")
    for sid in ids:
        s = subjects[sid]
        brief = s["summary"] or ", ".join(units[u]["name"] for u in s["units"] if units[u]["name"] != s["name"])
        if not brief and len(s["units"]) == 1:
            brief = units[s["units"][0]]["summary"]
        L.append(f"| {s['stage'].replace('_', ' ')} | [{s['name']}]({rel(f, s['file'])}) | {BADGE[s['suneung_2028']]} | "
                 f"{esc(brief)} | {len(s['units'])} | {len(s['standards'])} |")
    L.append("")
    std = STD_BY_KEY
    L.append("## 세부 분류별 학년 흐름\n")
    L.append("영역을 **세부 분류 › 세부 항목** 두 단계로 나누고, 세부 항목마다 학년 단계가 올라가며 어떤 성취기준을 배우는지 "
             "순서대로 모았습니다. 성취기준마다 세부 항목이 정해져 있어(`scripts/track_config.py`), 같은 단원(예: 국어 '읽기')도 "
             "사실적 읽기·추론적 읽기처럼 여러 세부 항목으로 나뉩니다. 세부 항목 ID(예: `KOR.READ.INFER`)는 교육과정이 바뀌어도 "
             "그대로이며, 기출 문항도 이 ID로 연결됩니다. _(다른 영역)_ 표시는 다른 영역 과목의 성취기준이 이 세부 항목으로 "
             "이어지는 경우입니다.\n")
    L.append("| 세부 분류 | 세부 항목 |\n|---|---|")
    for g in TAX_BY_DOM[dom]["groups"]:
        L.append(f"| {g['name']} | " + "<br>".join(f"[{i['name']}](#{i['id'].lower().replace('.', '-')})" for i in g["items"]) + " |")
    L.append("")
    for g in TAX_BY_DOM[dom]["groups"]:
        L.append(f"### {g['name']}\n")
        if g["desc"]:
            L.append(f"{g['desc']}\n")
        for it in g["items"]:
            L.append(f"<a id=\"{it['id'].lower().replace('.', '-')}\"></a>\n")
            L.append(f"#### {it['name']} `{it['id']}`\n")
            if it["desc"]:
                L.append(f"{it['desc']}\n")
            if it["id"] in VIDEOS:
                v = VIDEOS[it["id"]]
                L.append(f"▶ **강의 영상**: [{it['name']} (YouTube)]({v['url']})" + (f" · {v['length']}" if v["length"] else "") + "\n")
            pset = PROB_BY_TRACK.get(it["id"])
            if pset:
                n_d = collections.Counter(p["difficulty"] for p in pset)
                pfile = f"{prb.DIR}/{it['id']}/README.md"
                L.append(f"✏️ **연습문제**: [{len(pset)}문항]({rel(f, pfile)})"
                         + " (" + " · ".join(f"{k} {n_d[k]}" for k in prb.DIFF if n_d[k]) + ")"
                         + " — 자체 제작, 정답·풀이·오답 포인트 포함\n")
            cells = track_cells(subjects, std, it["id"])
            if not cells:
                L.append("_2022 개정 교육과정에는 이 세부 항목에 해당하는 성취기준이 없습니다._\n")
                continue
            L.append("| 학년 단계 | 과목 · 단원 | 성취기준 | 기출 |\n|---|---|---|---|")
            for sid, ks in cells:
                sub = subjects[sid]
                other = "" if sub["domain"] == dom else " _(다른 영역)_"
                badge = " 🎯" if sub["suneung_2028"] == "출제" and sub["domain"] == dom else ""
                for uid in sub["units"]:
                    uk = [k for k in ks if std[k]["unit_id"] == uid]
                    if not uk:
                        continue
                    nex = len({x for k in uk for x in std[k].get("exams", [])
                               if it["id"] in EXAM["items"][x]["tracks"]})
                    codes = " ".join(f"`{std[k]['code']}`" for k in uk)
                    L.append(f"| {sub['stage'].replace('_', ' ')} | {unit_link(subjects, units, uid, f)}{badge}{other} | "
                             f"{codes} | {nex or ''} |")
            L.append("")
    items_all = list(EXAM["items"].values())
    dom_items = [i for i in items_all if any(TRACK[t]["domain"] == dom for t in i["tracks"])]
    if dom_items:
        exs = list(EXAM["exams"].values())
        L.append("## 세부 항목별 기출 문항\n")
        L.append("수능·모의고사 문항을 성취기준과 세부 항목에 연결한 결과입니다. 과목 이름을 누르면 그 과목의 "
                 "단원 › 성취기준별로 연결 문항을 모아 둔 연결표가 열립니다. 문항 분류 방법은 [기출문제 분류]("
                 + rel(f, "exams/README.md") + ")에 있습니다.\n")
        L.append("| 세부 분류 | 세부 항목 | " + " | ".join(e["short"] for e in exs) + " | 연결표 | 강의 |\n|---|---|" + "---|" * len(exs) + "---|---|")
        for g in TAX_BY_DOM[dom]["groups"]:
            for it in g["items"]:
                its = [i for i in dom_items if it["id"] in i["tracks"]]
                if not its:
                    continue
                sids = []
                for i in its:
                    for uid in i["units"]:
                        sid = units[uid]["subject_id"]
                        if sid not in sids:
                            sids.append(sid)
                sids.sort(key=lambda x: subjects[x]["file"])
                cnt = [sum(1 for i in its if i["exam"] == e["id"]) for e in exs]
                links = ", ".join(f"[{subjects[x]['name']}]({rel(f, exm.conn_path(subjects[x]))})" for x in sids)
                vid = f"[▶ 영상]({VIDEOS[it['id']]['url']})" if it["id"] in VIDEOS else ""
                L.append(f"| {g['name']} | {it['name']} | " + " | ".join(str(c) for c in cnt) + f" | {links} | {vid} |")
        L.append("")
    L.append("## 과목 계통도\n")
    L.append("노란색 = 2028 수능 출제, 파란색 = 출제 과목으로 이어지는 기반 과목, 보라색 = 2025~2027 수능 출제 과목(2015 개정)에 대응하는 과목, 점선 상자 = 다른 영역 과목. "
             "실선 = 선수, 점선 화살표 = 대체 경로, 점선 = 교과 간 연계.\n")
    L.append(mermaid_subjects(subjects, subj_edges, dom))
    L.append("")
    if dom == "MATH":
        L.append("## 단원 계통도 (성취기준 선수관계에서 도출, 중복 경로 생략)\n")
        el = [u for sid in ids[:4] for u in subjects[sid]["units"]]
        L.append(mermaid_units(subjects, units, unit_edges, el, "초등 → 중학교"))
        L.append("")
        hs = ["수학@중", "공통수학1@고", "공통수학2@고", "대수@고", "미적분Ⅰ@고", "확률과 통계@고", "기하@고", "미적분Ⅱ@고"]
        hl = [u for sid in hs for u in subjects[sid]["units"]]
        L.append(mermaid_units(subjects, units, unit_edges, hl, "중학교 → 고등학교 (수능 출제 과목 + 기하·미적분Ⅱ)"))
        L.append("")
    # 계통(strand)
    dom_units = {u for sid in ids for u in subjects[sid]["units"]}
    strands = collections.OrderedDict()
    for e in unit_edges:
        if e["from"] in dom_units or e["to"] in dom_units:
            for st in e["strands"]:
                strands.setdefault(st, []).append((e["from"], e["to"]))
    if strands:
        L.append("## 단원 계통 (학년이 올라가며 이어지는 흐름)\n")
        L.append("계통마다 정확한 연결은 그림으로, 단계별 단원 목록은 그 아래 링크로 보여 줍니다. "
                 "다른 영역의 단원도 함께 표시됩니다(예: 한국사 계통 안의 초등 사회 역사 단원). "
                 "같은 과목 안 단원 순서는 각 과목 문서의 단원 번호를 따릅니다.\n")
        for si, (st, edges) in enumerate(strands.items()):
            nodes = []
            for a, b in edges:
                for x in (a, b):
                    if x not in nodes:
                        nodes.append(x)
            L.append(f"### {st}\n")
            if len(edges) <= 45:
                nid = {u: f"s{si}_{i}" for i, u in enumerate(nodes)}
                M = ["```mermaid", "flowchart LR"]
                for u in nodes:
                    sub = subjects[units[u]["subject_id"]]
                    M.append(f'  {nid[u]}["{sub["name"]} ({short_stage(sub)})<br/>{units[u]["name"]}"]')
                for a, b in transitive_reduction(nodes, edges):
                    M.append(f"  {nid[a]} --> {nid[b]}")
                M.append("```")
                L.append("\n".join(M))
                L.append("")
            by_stage = collections.OrderedDict()
            for u in sorted(nodes, key=lambda u: (subjects[units[u]["subject_id"]]["stage_order"],
                                                   cfg.SUBJECTS[subjects[units[u]["subject_id"]]["domain"]].index(units[u]["subject_id"]),
                                                   units[u]["index"])):
                by_stage.setdefault(short_stage(subjects[units[u]["subject_id"]]), []).append(u)
            L.append("<br>\n".join(f"**{stg}** " + " · ".join(unit_link(subjects, units, u, f) for u in lst)
                                     for stg, lst in by_stage.items()))
            L.append("")
    L.append("\n---\n[← 전체 목차](../../README.md)\n")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# 5. 메인
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=str(ROOT / "source" / "standards.json"))
    ap.add_argument("--out", default=str(ROOT))
    args = ap.parse_args()
    out = Path(args.out)

    rows = load_source(args.source)
    subjects, units, standards, errors, warnings = build_model(rows)
    if errors:
        print("\n".join("ERROR " + e for e in errors))
        sys.exit(1)
    subj_edges, unit_edges, std_edges = build_relations(subjects, units, standards, errors, warnings)
    for name, nodes, edges in (
        ("과목", list(subjects), [(e["from"], e["to"]) for e in subj_edges if e["type"] != "link"]),
        ("단원", list(units), [(e["from"], e["to"]) for e in unit_edges]),
        ("성취기준", [s["key"] for s in standards], [(e["from"], e["to"]) for e in std_edges]),
    ):
        cyc = find_cycle(nodes, edges)
        if cyc:
            errors.append(f"{name} 관계에 순환: {' -> '.join(cyc)}")
    if errors:
        print("\n".join("ERROR " + e for e in errors))
        sys.exit(1)

    exam = derive(subjects, units, standards, subj_edges, unit_edges, std_edges)
    std_by_key = {s["key"]: s for s in standards}
    STD_BY_KEY.update(std_by_key)

    # ---- 기출문제 분류 ----
    exams, items, eerrs = exm.load(ROOT, subjects, units, std_by_key, TRACK)
    if eerrs:
        print("\n".join("ERROR " + e for e in eerrs[:80]))
        print(f"기출 분류 오류 {len(eerrs)}건")
        sys.exit(1)
    exm.attach(items, units, std_by_key)
    EXAM["items"] = {i["id"]: i for i in items}
    EXAM["exams"] = {e["id"]: e for e in exams}
    verrs = load_videos()
    if verrs:
        print("\n".join("ERROR " + e for e in verrs))
        sys.exit(1)

    # ---- 연습 문제 ----
    global PROBLEMS, PROB_BY_TRACK, PROB_BY_STD
    PROBLEMS, perrs = prb.load(ROOT, std_by_key, TRACK)
    if perrs:
        print("\n".join("ERROR " + e for e in perrs))
        print(f"연습 문제 오류 {len(perrs)}건")
        sys.exit(1)
    PROB_BY_TRACK = prb.group_by_track(PROBLEMS)
    PROB_BY_STD = {}
    for _p in PROBLEMS:
        for _c in _p["standards"]:
            PROB_BY_STD.setdefault(f"[{_c}]", []).append(_p)

    # ---- data ----
    (out / "data").mkdir(parents=True, exist_ok=True)
    domains_out = []
    for d in DOMAIN_ORDER:
        ids = cfg.SUBJECTS[d]
        domains_out.append({**DOMAIN[d], "suneung_2028_subjects": cfg.SUNEUNG_2028.get(d, []),
                            "tracks": [{"id": g["id"], "name": g["name"], "desc": g["desc"],
                                        "items": [{"id": it["id"], "name": it["name"], "desc": it["desc"], **video_of(it["id"]),
                                                   "n_problems": len(PROB_BY_TRACK.get(it["id"], [])),
                                                   "cells": [{"s": sid, "k": ks} for sid, ks in track_cells(subjects, std_by_key, it["id"])]}
                                                  for it in g["items"]]}
                                       for g in TAX_BY_DOM[d]["groups"]],
                            "subjects": ids, "n_units": sum(len(subjects[x]["units"]) for x in ids),
                            "n_standards": sum(len(subjects[x]["standards"]) for x in ids)})
    (out / "data/domains.json").write_text(json.dumps(domains_out, ensure_ascii=False, indent=1), encoding="utf-8")

    subj_out = []
    for d in DOMAIN_ORDER:
        for sid in cfg.SUBJECTS[d]:
            s = subjects[sid]
            subj_out.append({k: s[k] for k in ("id", "name", "domain", "subject_group", "level", "category",
                                               "category_source", "stage", "stage_order", "typical_grade",
                                               "suneung_2028", "leads_to_exam", "tracks", "summary", "file", "source_doc")}
                            | {"prerequisites": [{"id": x, "type": t} for x, t in s.get("prev", [])],
                               "next": [{"id": x, "type": t} for x, t in s.get("next", [])],
                               "units": s["units"], "n_standards": len(s["standards"])})
    (out / "data/subjects.json").write_text(json.dumps(subj_out, ensure_ascii=False, indent=1), encoding="utf-8")

    units_out = []
    for d in DOMAIN_ORDER:
        for sid in cfg.SUBJECTS[d]:
            for uid in subjects[sid]["units"]:
                u = units[uid]
                units_out.append({"id": uid, "subject_id": sid, "domain": u["domain"], "name": u["name"],
                                  "index": u["index"], "tracks": u["tracks"], "summary": u["summary"], "strands": u["strands"],
                                  "prerequisites": u.get("prev", []), "next": u.get("next", []),
                                  "standards": u["standards"], "application_notes": u["application_notes"],
                                  "exams": u["exams"]})
    (out / "data/units.json").write_text(json.dumps(units_out, ensure_ascii=False, indent=1), encoding="utf-8")

    std_out = []
    for d in DOMAIN_ORDER:
        for sid in cfg.SUBJECTS[d]:
            for k in subjects[sid]["standards"]:
                s = std_by_key[k]
                std_out.append({x: s[x] for x in ("key", "code", "domain", "subject_id", "unit_id", "area", "order",
                                                  "stage", "typical_grade", "suneung_2028", "tracks", "content", "explanation",
                                                  "prerequisites", "dependents", "source_book", "exams")})
    (out / "data/standards.json").write_text(json.dumps(std_out, ensure_ascii=False, indent=1), encoding="utf-8")

    # 세부 분류 체계와 성취기준 → 세부 항목 대응표 (교육과정 판마다 한 장)
    n_std = collections.Counter(t for s in std_out for t in s["tracks"])
    n_item = collections.Counter(t for i in items for t in i["tracks"])
    (out / "data/tracks.json").write_text(json.dumps({
        "about": "영역 > 세부 분류 > 세부 항목. 세부 항목 ID는 교육과정이 바뀌어도 바꾸지 않는다. 설정: scripts/track_config.py",
        "curriculum": tcfg.CURRENT,
        "domains": [{"id": d["id"], "name": DOMAIN[d["id"]]["name"],
                     "groups": [{"id": g["id"], "name": g["name"], "desc": g["desc"],
                                 "items": [{"id": it["id"], "name": it["name"], "desc": it["desc"],
                                            "n_standards": n_std[it["id"]], "n_exam_items": n_item[it["id"]],
                                            "n_problems": len(PROB_BY_TRACK.get(it["id"], [])), **video_of(it["id"])}
                                           for it in g["items"]]} for g in d["groups"]]} for d in TAX],
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    for old in (out / "data").glob("track_map_*.csv"):
        old.unlink()
    with open(out / f"data/track_map_{tcfg.CURRENT.replace(' ', '')}.csv", "w", newline="", encoding="utf-8-sig") as fp:
        w = csv.writer(fp)
        w.writerow(["성취기준", "과목", "단원", "세부항목ID", "세부항목", "근거"])
        for s in std_out:
            st = std_by_key[s["key"]]
            w.writerow([s["code"], subjects[s["subject_id"]]["name"], st["area"], ";".join(s["tracks"]),
                        ";".join(track_label(t) for t in s["tracks"]), st["track_basis"]])

    with open(out / "data/edges.csv", "w", newline="", encoding="utf-8-sig") as fp:
        w = csv.writer(fp)
        w.writerow(["level", "from", "to", "type", "strands", "basis"])
        for e in subj_edges:
            w.writerow(["subject", e["from"], e["to"], e["type"], "", "curated"])
        for e in unit_edges:
            w.writerow(["unit", e["from"], e["to"], e["type"], "|".join(e["strands"]), "|".join(e["sources"])])
        for e in std_edges:
            w.writerow(["standard", e["from"], e["to"], e["type"], "", "curated"])

    exm.write_data(out, exams, items)
    prb.write_data(out, PROBLEMS)

    # ---- markdown ----
    exm.render(out, exams, items, subjects, units, std_by_key,
               {d: {"name": DOMAIN[d]["name"], "groups": TAX_BY_DOM[d]["groups"]} for d in DOMAIN_ORDER},
               rel)
    prb.render(out, PROBLEMS, subjects, std_by_key, TRACK, VIDEOS, {d: DOMAIN[d]["name"] for d in DOMAIN_ORDER})
    written = set()
    for d in DOMAIN_ORDER:
        folder = out / "curriculum" / DOMAIN[d]["folder"]
        folder.mkdir(parents=True, exist_ok=True)
        for sid in cfg.SUBJECTS[d]:
            (out / subjects[sid]["file"]).write_text(render_subject(subjects, units, std_by_key, sid, out), encoding="utf-8")
            written.add((out / subjects[sid]["file"]).resolve())
        (folder / "README.md").write_text(
            render_domain_readme(subjects, units, unit_edges, subj_edges, d, None), encoding="utf-8")
        written.add((folder / "README.md").resolve())
    for p in sorted((out / "curriculum").rglob("*.md")):  # 없어진 과목·영역의 옛 문서 정리
        if p.resolve() not in written:
            p.unlink()
    for p in sorted((out / "curriculum").iterdir()):
        if p.is_dir() and not any(p.iterdir()):
            p.rmdir()

    render_roadmap(out, subjects, units)
    render_structure_doc(out, subjects)
    render_design_doc(out, subjects, units, subj_edges, unit_edges, std_edges, rows)
    stats = {
        "subjects": len(subjects), "units": len(units), "standards": len(standards),
        "subject_edges": len(subj_edges), "unit_edges": len(unit_edges), "standard_edges": len(std_edges),
        "exams": len(exams), "exam_items": len(items), "problem_items": len(PROBLEMS),
        "by_domain": {d: {"subjects": len(cfg.SUBJECTS[d]),
                          "units": sum(len(subjects[x]["units"]) for x in cfg.SUBJECTS[d]),
                          "standards": sum(len(subjects[x]["standards"]) for x in cfg.SUBJECTS[d])} for d in DOMAIN_ORDER},
    }
    (out / "data/stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    render_root_readme(out, subjects, stats, out)
    prb.render_site(out, PROBLEMS, subjects, std_by_key, TRACK, VIDEOS, {d: DOMAIN[d]["name"] for d in DOMAIN_ORDER})
    import build_html
    build_html.ROOT = out
    build_html.main()
    for w_ in warnings:
        print("WARN", w_)
    print(json.dumps(stats, ensure_ascii=False))


def render_roadmap(out, subjects, units):
    f = "docs/04_학년군별_로드맵.md"
    L = ["# 학년군별 로드맵\n",
         "학년군(단계)마다 수능 영역별로 어떤 과목과 단원을 배우는지 한눈에 보는 표입니다. "
         "단원 이름을 누르면 해당 과목 문서의 단원으로 이동합니다.\n",
         "> 초등·중학교의 학년 배치는 학년군 단위로 고시되며, 실제 학년·학기 배치는 교과서와 학교에 따라 다릅니다. "
         "고등학교는 2022 개정 교육과정(고교학점제)의 과목 구분 순서로 묶었습니다.\n"]
    stages = collections.OrderedDict()
    for d in DOMAIN_ORDER:
        for sid in cfg.SUBJECTS[d]:
            s = subjects[sid]
            stages.setdefault((s["stage_order"], s["stage"]), collections.OrderedDict()).setdefault(d, []).append(sid)
    for (_, st), doms in sorted(stages.items()):
        L.append(f"## {st.replace('_', ' ')}\n")
        for d, sids in doms.items():
            L.append(f"### {DOMAIN[d]['name']}\n")
            for sid in sids:
                s = subjects[sid]
                L.append(f"- {subj_link(subjects, sid, f)} — {BADGE[s['suneung_2028']]}, 성취기준 {len(s['standards'])}개")
                L.append("  - " + " · ".join(unit_link(subjects, units, u, f, with_subject=False) for u in s["units"]))
            L.append("")
    (out / "docs").mkdir(exist_ok=True)
    (out / f).write_text("\n".join(L), encoding="utf-8")



# ---------------------------------------------------------------------------
# 6. 루트 README, 편제 문서
# ---------------------------------------------------------------------------
MATRIX_COLS = [("초1-2", [1]), ("초3-4", [2]), ("초5-6", [3]), ("중1-3", [4]), ("고1 공통", [5]),
               ("고 일반선택", [6]), ("고 진로·융합선택", [7, 8])]


def count_content(out, subjects):
    done = 0
    for s in subjects.values():
        for k in s["standards"]:
            pass
    root = out / "content"
    if root.exists():
        done = sum(1 for p in root.rglob("*.md") if p.name != "README.md")
    return done


def render_root_readme(out, subjects, stats, _):
    f = "README.md"
    L = []
    L.append("# 대한민국 초·중·고 교육과정 지도 — 2028 수능 영역 기준\n")
    L.append("초등학교 1학년부터 고등학교 3학년까지의 **2022 개정 교육과정 성취기준 전체**를 "
             "**2028학년도 대학수학능력시험(수능) 영역** 기준으로 분류하고, 학년이 올라가며 이어지는 "
             "**선후(계통) 관계**를 과목·단원·성취기준 3단계로 기록한 저장소입니다. "
             "각 성취기준에 대응하는 학습 콘텐츠를 이 구조 위에 쌓아 가는 것을 목표로 합니다.\n")
    L.append("| 기준 | 내용 |\n|---|---|")
    L.append("| 교육과정 | 2022 개정 교육과정 (교육부 고시 제2022-33호) — 2024년 초1·2부터 연차 적용, 2027년 전 학년 적용 |")
    L.append("| 분류 | 2028학년도 수능 영역 (국어·수학·영어·한국사·탐구(사회/과학/직업)·제2외국어/한문) › 세부 분류 › 세부 항목 |")
    L.append("| 범위 | 수능 출제 과목, 2025~2027 수능(2015 개정)에 나온 과목의 2022 대응 과목, 그리로 이어지는 초·중·고 기반 과목. "
             "수능에 나오지 않는 교과(실과·기술·가정·정보·체육·음악·미술·교양)와 과목은 다루지 않음 |")
    L.append(f"| 규모 | 과목 {stats['subjects']}개 · 단원(영역) {stats['units']}개 · 성취기준 {stats['standards']}개 |")
    L.append(f"| 관계 | 과목 {stats['subject_edges']}개 · 단원 {stats['unit_edges']}개 · 수학 성취기준 {stats['standard_edges']}개 선후 관계 |")
    L.append("")
    L.append("## 한눈에 보기: 수능 영역 × 학년군\n")
    L.append("🎯 = 2028 수능 출제 과목. 셀의 숫자는 성취기준 수입니다. 영역 이름을 누르면 영역별 계통도로 이동합니다.\n")
    head = "| 영역 | " + " | ".join(c for c, _ in MATRIX_COLS) + " |"
    L.append(head)
    L.append("|" + "---|" * (len(MATRIX_COLS) + 1))
    for d in DOMAIN_ORDER:
        D = DOMAIN[d]
        cells = []
        for _, orders in MATRIX_COLS:
            sids = [sid for sid in cfg.SUBJECTS[d] if subjects[sid]["stage_order"] in orders]
            if not sids:
                cells.append("")
            elif len(sids) <= 4:
                cells.append("<br>".join(
                    f"{'🎯 ' if subjects[x]['suneung_2028'] == '출제' else ''}[{subjects[x]['name']}]({subjects[x]['file']}) "
                    f"({len(subjects[x]['standards'])})" for x in sids))
            else:
                ex = [x for x in sids if subjects[x]["suneung_2028"] == "출제"]
                n = sum(len(subjects[x]["standards"]) for x in sids)
                txt = f"{len(sids)}과목 ({n})"
                if ex and len(ex) <= 3:
                    txt = "<br>".join(f"🎯 [{subjects[x]['name']}]({subjects[x]['file']})" for x in ex) + f"<br>외 {len(sids) - len(ex)}과목"
                elif ex and len(ex) == len(sids):
                    txt = f"🎯 {len(ex)}과목 중 택1 ({n})"
                elif ex:
                    txt = f"🎯 {len(ex)}과목<br>외 {len(sids) - len(ex)}과목 ({n})"
                cells.append(txt)
        L.append(f"| [{D['name']}](curriculum/{D['folder']}/README.md) | " + " | ".join(cells) + " |")
    L.append("")
    L.append("> 초1-2 열의 국어·수학 외 사회·과학·도덕의 출발점은 통합교과(바른 생활·슬기로운 생활)이며, "
             "중학교 역사(세계사+한국사)는 한국사 영역에, 도덕·윤리는 사회탐구 영역에 넣었습니다. "
             "중학교 선택(생활 외국어·한문·교양)과 특성화고 전문공통(성공적인 직업 생활)도 해당 영역에 포함됩니다.\n")
    L.append("## 한눈에 보는 관계도 (HTML)\n")
    L.append("[`site/index.html`](site/index.html)은 전체 과목을 수능 영역별 노선으로 그린 **교육과정 노선도**이고, "
             f"`site/` 아래 영역별 HTML {len(DOMAIN_ORDER)}개는 그 영역의 세부 항목별 학년 흐름·과목·단원 계통을 자세히 보여 줍니다. "
             "역(과목)을 누르면 앞뒤로 이어지는 과목이 밝게 표시되고, 단원을 누르면 성취기준이 열립니다. "
             "수학 페이지에는 성취기준 하나의 선수·후속 경로를 단계별로 보는 '성취기준 길 찾기'가 있습니다.\n")
    L.append("| 페이지 | 내용 |\n|---|---|")
    L.append(f"| [전체 노선도](site/index.html) | {len(DOMAIN_ORDER)}개 영역 › 세부 분류 × 학년 단계, 과목 {len(subjects)}개와 세부 항목 단위 연결 |")
    for d in DOMAIN_ORDER:
        L.append(f"| [{DOMAIN[d]['name']}](site/{DOMAIN[d]['folder']}.html) | 과목 {len(cfg.SUBJECTS[d])}개, 세부 항목별 학년 흐름·과목 노선도·단원 계통 |")
    if EXAM["items"]:
        L.append(f"| [기출 찾기](site/기출.html) | 기출 {len(EXAM['items'])}문항을 분야(영역 › 세부 분류 › 세부 항목 › 성취기준)별로 모아 보기 |")
    L.append("\n보는 방법: 저장소를 내려받아 `site/index.html`을 브라우저로 여세요(인터넷이 연결되어 있으면 IBM Plex Sans KR 글꼴을 불러옵니다). "
             "GitHub 화면에서는 HTML 소스만 보입니다. 저장소를 공개로 바꾸고 Settings → Pages에서 `main` 브랜치의 `/ (root)`를 선택하면 "
             "`https://aronkwon.github.io/edu/site/`에서 바로 볼 수 있습니다. HTML은 `build.py`가 `data/`에서 함께 다시 만듭니다.\n")
    L.append("## 세부 분류 체계: 영역 › 세부 분류 › 세부 항목\n")
    L.append(f"영역마다 세부 분류를 두고, 세부 분류를 다시 세부 항목으로 나눴습니다(세부 항목 {len(TRACK)}개). "
             "성취기준 하나하나가 세부 항목에 연결되고, 기출 문항도 성취기준을 거쳐 세부 항목에 연결됩니다. "
             "세부 항목 ID(예: `KOR.READ.INFER`)는 교육과정이 바뀌어도 그대로 두고, 교육과정 판마다 "
             "'성취기준 → 세부 항목' 대응표(`data/track_map_*.csv`)를 따로 만듭니다. 설정은 `scripts/track_config.py`, "
             f"전체 목록은 `data/tracks.json`입니다.\n")
    L.append("| 영역 | 세부 분류 | 세부 항목 |\n|---|---|---|")
    for d in DOMAIN_ORDER:
        D = DOMAIN[d]
        for gi, g in enumerate(TAX_BY_DOM[d]["groups"]):
            head = f"[{D['name']}](curriculum/{D['folder']}/README.md)" if gi == 0 else ""
            L.append(f"| {head} | {g['name']} | " + ", ".join(i["name"] for i in g["items"]) + " |")
    L.append("")
    if EXAM["items"]:
        its = list(EXAM["items"].values())
        L.append("## 기출문제 분류\n")
        L.append("수능·모의고사 문항을 **문항 하나 = 파일 하나**로 관리하고, 각 문항을 2022 개정 교육과정의 **성취기준**에 연결합니다"
                 "(핵심·관련 두 단계). 과목 문서의 단원·성취기준에는 연결 문항 수와 **연결표** 링크가 붙고, 연결표에는 그 과목의 "
                 "단원 › 성취기준별로 문항이 모여 있습니다. [기출 찾기](site/기출.html)에서는 분야를 골라 문항을 모아 볼 수 있습니다. "
                 "문제 원문은 저작권 때문에 저장소에 올리지 않고, 평가원 PDF로 내 컴퓨터에서 문항별 이미지·텍스트를 만들어 씁니다.\n")
        L.append("| 시험 | 문항 | 문항 목록 |\n|---|---|---|")
        for e in EXAM["exams"].values():
            n = sum(1 for i in its if i["exam"] == e["id"])
            L.append(f"| {e['name']} | {n} | [exams/{e['folder']}](exams/{e['folder']}/README.md) |")
        L.append("\n문항 파일 형식, 연결 방식, 새 시험을 더하는 방법은 [exams/README.md](exams/README.md)에 있습니다.\n")
    L.append("## 2028학년도 수능 영역과 출제 과목\n")
    L.append("| 영역 | 출제 과목 (2022 개정 교육과정) | 문항·시간 | 평가 |\n|---|---|---|---|")
    L.append("| 국어 | 화법과 언어, 독서와 작문, 문학 (선택과목 없이 공통 응시) | 45문항 · 80분 | 상대평가 |")
    L.append("| 수학 | 대수, 미적분Ⅰ, 확률과 통계 (공통 응시, 미적분Ⅱ·기하 제외) | 30문항(단답형 9) · 100분 | 상대평가 |")
    L.append("| 영어 | 영어Ⅰ, 영어Ⅱ | 45문항(듣기 17) · 70분 | 절대평가 |")
    L.append("| 한국사 | 한국사1, 한국사2 (필수) | 20문항 · 30분 | 절대평가 |")
    L.append("| 사회·과학탐구 | 통합사회(1·2), 통합과학(1·2) — 두 과목 모두 응시 | 과목당 25문항 · 40분 | 상대평가 |")
    L.append("| 직업탐구 | 성공적인 직업 생활 | 25문항 · 40분 | 상대평가 |")
    L.append("| 제2외국어/한문 | 독일어·프랑스어·스페인어·중국어·일본어·러시아어·아랍어·베트남어·한문 중 택1 | 20문항 · 30분 | 절대평가 |")
    L.append("\n자세한 내용과 근거: [docs/01_수능_2028_체제.md](docs/01_수능_2028_체제.md)\n")
    L.append("## 폴더 구조\n")
    L.append("```text")
    L.append("├── README.md                     ← 지금 이 문서")
    L.append("├── docs/")
    L.append("│   ├── 01_수능_2028_체제.md        ← 수능 영역·출제 과목·문항 수")
    L.append("│   ├── 02_교육과정_편제와_적용시기.md ← 2022 개정 교육과정 구조, 고교 과목 편제표")
    L.append("│   ├── 03_분류기준과_데이터구조.md   ← 분류 원칙, 관계 설계, JSON 스키마, 보정 내역")
    L.append("│   └── 04_학년군별_로드맵.md        ← 학년군별로 배우는 과목·단원 (자동 생성)")
    L.append("├── curriculum/                   ← 수능 영역별 폴더 (자동 생성)")
    for d in DOMAIN_ORDER:
        D = DOMAIN[d]
        L.append(f"│   ├── {D['folder']}/  README.md(계통도) + 과목별 문서 {len(cfg.SUBJECTS[d])}개")
    L.append("├── data/                         ← 기계 가독 데이터 (자동 생성)")
    L.append("│   ├── domains.json · subjects.json · units.json · standards.json")
    L.append("│   ├── edges.csv                 ← 모든 선후 관계 (과목·단원·성취기준)")
    L.append("│   ├── exams.json · exam_items.json · exam_items.csv ← 기출 시험·문항 (자동 생성)")
    L.append("│   ├── exam_links.csv            ← 문항 ↔ 성취기준·단원·세부 항목·개념 연결 (자동 생성)")
    L.append("│   ├── tracks.json               ← 세부 분류 체계(영역 › 세부 분류 › 세부 항목)와 개수")
    L.append("│   ├── track_map_2022개정.csv     ← 성취기준 → 세부 항목 대응표 (교육과정 판마다 한 장)")
    L.append("│   └── stats.json")
    L.append("├── exams/                        ← 기출문제 분류")
    L.append("│   ├── exams.json                ← 시험 목록·과목 순서·평가원 원본 링크 (직접 관리)")
    L.append("│   ├── 2027학년도_수능/          ← 문항 파일 797개: <영역>/<과목>-<번호>.md (직접 관리) + README.md (자동)")
    L.append("│   │   └── crops.json            ← 문항별 자르기 좌표 (원문 없이 좌표만)")
    L.append("│   ├── 연결/                     ← 2022 과목별 단원 › 성취기준 › 연결 문항 (자동 생성)")
    L.append("│   └── _원문/                    ← 문제지 PDF·문항별 이미지·텍스트 (내 컴퓨터에만, 저장소 제외)")
    L.append("├── videos/                       ← 세부 항목별 강의 영상 (원고·자막·업로드 정보, 영상 파일은 제외)")
    L.append("│   ├── videos.csv                ← 세부 항목 ↔ 유튜브 주소 (직접 관리, 빌드하면 링크가 붙음)")
    L.append("│   └── <세부항목ID>/강의.md       ← 원고. scripts/make_video.py 가 영상·자막·썸네일을 만듦")
    L.append("├── site/                         ← 노선도·기출 찾기·연습 문제 HTML (자동 생성)")
    L.append("├── content/                      ← 학습 콘텐츠를 쌓아 갈 곳 (성취기준 1개 = 파일 1개)")
    L.append("├── problems/                     ← 세부 항목별 연습·변형 문항 (문항 1개 = 파일 1개, 직접 관리)")
    L.append("│   ├── README.md                 ← 문항 작성 규칙·머리말 키·검산 규칙 (직접 관리)")
    L.append("│   └── <세부항목ID>/             ← <번호>_<난이도>_<주제>.md + README.md(자동: 목록·정답·검산)")
    L.append("├── templates/                    ← 학습 콘텐츠 템플릿")
    L.append("└── scripts/")
    L.append("    ├── curriculum_config.py      ← 분류·관계를 사람이 관리하는 설정 파일")
    L.append("    ├── track_config.py           ← 세부 분류 체계와 교육과정 판별 '성취기준 → 세부 항목' 규칙")
    L.append("    ├── detail_config.py          ← 단원·과목별 핵심 내용 설정 파일")
    L.append("    ├── build.py                  ← 원천 데이터 + 설정 → curriculum/, data/, docs/04 생성")
    L.append("    ├── build_html.py             ← data/ → site/*.html (노선도·기출 찾기)")
    L.append("    ├── exams.py                  ← 문항 파일 검증 → data/, exams/ 목록·연결표")
    L.append("    ├── problems.py               ← 연습 문제 검증 → data/, problems/ 목록·사이트 페이지")
    L.append("    ├── exam_tools.py             ← 문항 파일 ↔ CSV 가져오기·내보내기")
    L.append("    ├── crop_papers.py            ← 내가 받은 평가원 PDF + crops.json 좌표 → 문항별 그림·텍스트")
    L.append("    ├── validate.py               ← 참조 무결성·순환 검사")
    L.append("    └── scaffold_content.py       ← 콘텐츠 파일 뼈대 만들기")
    L.append("```\n")
    L.append("## 선후(계통) 관계는 어떻게 만들었나\n")
    L.append("| 단계 | 범위 | 만드는 방법 |\n|---|---|---|")
    L.append("| 과목 | 전 과목 | 교육과정 편제(공통→일반선택→진로·융합선택)와 각 과목 문서의 연계 설명을 바탕으로 직접 지정 (`SUBJECT_EDGES`) |")
    L.append("| 단원(영역) | 전 과목 | ① 같은 이름의 영역은 과목 순서를 따라 자동 연결(예: 국어 '읽기' 초1-2→…→공통국어2) "
             "② 이름이 바뀌는 연결은 계통 사슬로 직접 지정(예: 과학 '힘과 우리 생활'→'물체의 운동'→'힘의 작용'→…) "
             "③ 수학은 성취기준 관계에서 자동 도출 |")
    L.append("| 성취기준 | 수학 (초1 ~ 미적분Ⅱ·기하) | 성취기준마다 선수 성취기준을 직접 지정 (`MATH_PREREQ`, 513개 관계) |")
    L.append("")
    L.append("관계는 **학습 순서를 정하기 위한 설계안**입니다. 교육부 문서가 성취기준 사이의 선수 관계를 명시하지 않으므로, "
             "단원·성취기준 수준의 관계는 이 저장소의 판단이며 검토·수정 대상입니다. "
             "수정은 `scripts/curriculum_config.py`(세부 분류는 `scripts/track_config.py`, 핵심 내용은 `scripts/detail_config.py`)만 고친 뒤 `python3 scripts/build.py`를 다시 실행하면 됩니다.\n")
    L.append("## 데이터 사용 예\n")
    L.append("```python\nimport json\nstd = {s['key']: s for s in json.load(open('data/standards.json', encoding='utf-8'))}\n"
             "# 미적분Ⅰ '접선의 방정식' 성취기준의 선수 성취기준을 거슬러 올라가기\n"
             "def ancestors(key, seen=None):\n    seen = set() if seen is None else seen\n"
             "    for p in std[key]['prerequisites']:\n        if p not in seen:\n            seen.add(p); ancestors(p, seen)\n    return seen\n"
             "for k in sorted(ancestors('[12미적Ⅰ-02-05]')):\n    print(k, std[k]['content'])\n```\n")
    L.append("## 학습 콘텐츠 쌓기\n")
    L.append(f"- 성취기준 하나에 마크다운 파일 하나: `content/<영역 폴더>/<과목 문서 이름>/<성취기준 코드>.md`")
    L.append("- 뼈대 만들기: `python3 scripts/scaffold_content.py --subject \"대수@고\"` (선수·후속 성취기준이 미리 채워진 파일 생성)")
    L.append("- `build.py`를 다시 실행하면 콘텐츠가 있는 성취기준은 과목 문서에서 체크(☑)되고 링크가 붙습니다.")
    L.append(f"- 현재 작성된 콘텐츠: {count_content(out, subjects)}개 / {stats['standards']}개")
    L.append("- 자세한 규칙: [content/README.md](content/README.md)\n")
    L.append("## 연습 문제 (problems/)\n")
    L.append("- 세부 항목마다 자체 제작 연습·변형 문항을 문항 하나 = 파일 하나로 둡니다: `problems/<세부항목ID>/<번호>_<난이도>_<주제>.md`")
    L.append("- 기출과 달리 문제·정답·단계별 풀이·오답 포인트를 모두 싣고, 막혔을 때 돌아갈 선수 성취기준을 링크합니다.")
    L.append(f"- 현재 연습 문제: {len(PROBLEMS)}문항 / 세부 항목 {len(PROB_BY_TRACK)}개"
             + (" — " + ", ".join(f"[{TRACK[t]['name']}](problems/{t}/README.md) {len(v)}문항" for t, v in PROB_BY_TRACK.items()) if PROB_BY_TRACK else ""))
    L.append(f"- 브라우저에서 풀어 보기: [site/연습문제.html](site/연습문제.html) · 목록·정답: [problems/](problems/README.md)\n")
    L.append("## 다시 생성하기\n")
    L.append("```bash\npython3 scripts/build.py      # source/standards.json이 없으면 고정된 원천 커밋에서 내려받음\npython3 scripts/validate.py\n```\n")
    L.append("## 출처와 라이선스\n")
    L.append("- 성취기준 원문: 교육부 고시 제2022-33호 「초·중등학교 교육과정」 및 교과별 별책 — "
             "[국가교육과정정보센터(NCIC)](https://ncic.re.kr)")
    L.append(f"- 구조화 원천 데이터: [greatsong/k-curriculum-2022](https://github.com/greatsong/k-curriculum-2022) "
             f"(데이터 CC BY 4.0, 커밋 `{SOURCE_COMMIT[:7]}`)")
    L.append("- 2028 수능 체제: 교육부 「2028 대학입시제도 개편 확정안」(2023.12.27), "
             "교육부·한국교육과정평가원 2028학년도 수능 시험·점수 체제 발표(2025.1.20), 평가원 「2028학년도 수능 예시문항 안내」")
    L.append("- 원천 데이터를 고친 부분(과목명·과목 구분)은 [docs/03](docs/03_분류기준과_데이터구조.md#원천-데이터-보정-내역)에 모두 적었습니다.")
    L.append("- 이 저장소가 더한 분류·관계 데이터의 라이선스는 저장소 소유자가 정합니다. 재배포 시 [NOTICE.md](NOTICE.md)의 출처 표기를 유지해 주세요.\n")
    (out / f).write_text("\n".join(L), encoding="utf-8")


def render_structure_doc(out, subjects):
    f = "docs/02_교육과정_편제와_적용시기.md"
    L = ["# 2022 개정 교육과정: 편제와 적용 시기\n"]
    L.append("## 적용 시기\n")
    L.append("| 연도 | 새 교육과정 적용 학년 |\n|---|---|")
    L.append("| 2024 | 초1·2 |\n| 2025 | 초3·4, 중1, 고1 |\n| 2026 | 초5·6, 중2, 고2 |\n| 2027 | 중3, 고3 (전 학년 적용 완료) |")
    L.append("\n2028학년도 수능(2027년 11월 시행)이 2022 개정 교육과정으로 배운 학생이 치르는 첫 수능입니다.\n")
    L.append("## 학교급별 구조\n")
    L.append("- **초등학교 1~2학년**: 국어, 수학, 통합교과(바른 생활·슬기로운 생활·즐거운 생활)")
    L.append("- **초등학교 3~6학년**: 국어, 사회/도덕, 수학, 과학/실과(실과는 5~6학년), 체육, 음악/미술, 영어")
    L.append("- **중학교**: 국어, 사회(역사 포함)/도덕, 수학, 과학/기술·가정/정보, 체육, 음악/미술, 영어, "
             "선택(한문·생활 외국어·보건·진로와 직업·환경 등)")
    L.append("- **고등학교(고교학점제)**: 3년간 192학점(교과 174 + 창의적 체험활동 18). 1학점 = 50분 × 16회. "
             "과목은 공통 → 일반선택 → 진로선택 → 융합선택으로 구분")
    L.append("- 고등학교 교과군: 국어, 수학, 영어, 사회(역사·도덕 포함), 과학, 체육, 예술, 기술·가정/정보/제2외국어/한문/교양\n")
    L.append("> 성취기준 수준의 학년 배치는 '학년군' 단위로만 고시됩니다. 같은 학년군 안의 학년·학기 배치는 교과서(검정)와 학교 교육과정에 따라 다릅니다. "
             "이 저장소는 중학교 수학에 한해 교과서 공통 배치를 '참고 학년'으로 표시했습니다.\n")
    L.append("## 고등학교 과목 편제표 (이 저장소에 수록된 과목)\n")
    L.append("🎯 = 2028 수능 출제 과목\n")
    groups = collections.OrderedDict()
    for d in DOMAIN_ORDER:
        for sid in cfg.SUBJECTS[d]:
            s = subjects[sid]
            if s["level"] != "고":
                continue
            groups.setdefault(s["subject_group"], collections.OrderedDict()).setdefault(s["category"], []).append(sid)
    L.append("| 교과(군) | 공통 | 일반선택 | 진로선택 | 융합선택 |\n|---|---|---|---|---|")
    for g, cats in groups.items():
        row = []
        for c in ("공통", "일반선택", "진로선택", "융합선택"):
            items = cats.get(c, []) + (cats.get("전문공통", []) if c == "공통" else [])
            row.append(", ".join(f"{'🎯' if subjects[x]['suneung_2028'] == '출제' else ''}[{subjects[x]['name']}](../{subjects[x]['file']})" for x in items))
        L.append(f"| {g} | " + " | ".join(row) + " |")
    L.append("\n- 공통수학1·2 ↔ 기본수학1·2, 공통영어1·2 ↔ 기본영어1·2는 학교가 대체 편성할 수 있는 관계입니다.")
    L.append("- 성공적인 직업 생활은 특성화고 등 직업계고의 전문 공통 과목(직업탐구 출제 과목)입니다.")
    L.append("- 과학·체육·예술 계열 전문 교과(고급 수학, 고급 물리학 등)와 산업수요 맞춤형 전문교과는 이 저장소 범위에서 제외했습니다.\n")
    L.append("## 중학교 선택 과목\n")
    mids = [sid for d in DOMAIN_ORDER for sid in cfg.SUBJECTS[d] if subjects[sid]["level"] == "중" and subjects[sid]["category"] == "선택"]
    L.append(", ".join(f"[{subjects[x]['name']}](../{subjects[x]['file']})" for x in mids) + "\n")
    L.append("## 출처\n")
    L.append("- 교육부 고시 제2022-33호 「초·중등학교 교육과정」 총론 및 교과별 별책 (NCIC)")
    L.append("- 적용 시기: 교육부 「2022 개정 초·중등학교 및 특수교육 교육과정 확정·발표」(2022.12.22)")
    (out / f).write_text("\n".join(L), encoding="utf-8")


def render_design_doc(out, subjects, units, subj_edges, unit_edges, std_edges, rows):
    f = "docs/03_분류기준과_데이터구조.md"
    L = ["# 분류 기준과 데이터 구조\n"]
    L.append("## 1. 분류 원칙: 2028학년도 수능 영역\n")
    L.append("모든 과목을 2028학년도 수능 영역에 대응시켜 폴더를 나눴습니다. 수능에 직접 나오지 않는 과목도 "
             "그 과목이 이어지는 수능 영역에 넣어, 초등학교 1학년부터 수능까지의 흐름을 한 폴더 안에서 볼 수 있게 했습니다.\n")
    L.append("| 폴더 | 수능 영역 | 들어가는 교과·과목 | 비고 |\n|---|---|---|---|")
    notes = {
        "BASE": "초1-2 바른 생활·슬기로운 생활", "KOR": "국어 전 과목", "MATH": "수학 전 과목(기본수학 포함)",
        "ENG": "영어 전 과목(기본영어 포함)", "KHIS": "중학교 역사, 한국사1·2",
        "SOC": "초·중 사회, 도덕, 통합사회, 2015 수능 사탐 과목에 대응하는 선택 과목", "SCI": "초·중 과학, 통합과학, 2015 수능 과탐 과목에 대응하는 선택 과목",
        "VOC": "성공적인 직업 생활(특성화고 전문 공통)", "FL": "중학교 생활 외국어·한문, 고교 제2외국어·한문",
    }
    why = {
        "BASE": "사회·과학·도덕·예체능의 출발점. 과목 관계로 3학년 교과와 연결",
        "KHIS": "중학교 역사는 세계사+한국사로 구성. 한국사 단원은 한국사 계통, 세계사 단원은 사회탐구 '세계사' 계통에 연결. "
                "초등 사회의 역사 단원도 한국사 계통으로 연결",
        "SOC": "도덕·윤리는 통합사회의 윤리 영역으로 이어지므로 사회탐구에 포함",
        "VOC": "직업계고 과목. 실과·기술·가정·진로와 직업과 '연계'로 연결",
        "FL": "고교 일반선택 9과목이 수능 출제 과목(택1)",
    }
    for d in DOMAIN_ORDER:
        L.append(f"| `{DOMAIN[d]['folder']}` | {DOMAIN[d]['name']} | {notes[d]} | {why.get(d, '')} |")
    L.append("\n범위에서 뺀 것: 수능에 나오지 않는 교과(실과·기술·가정·정보·체육·음악·미술·교양)와, 출제 교과 안에서도 "
             f"2025~2028학년도 수능 어디에도 나오지 않는 과목 {len(cfg.NON_SUNEUNG)}개(`NON_SUNEUNG`: 경제 수학, 영어 회화, 제2외국어 심화·문화 등), "
             "과학·체육·예술 계열 전문 교과, 산업수요 맞춤형 전문교과(성공적인 직업 생활 제외).\n")
    L.append("## 2. 수능과의 관계 표시\n")
    L.append("| 표시 | 뜻 |\n|---|---|")
    L.append("| 🎯 출제 | 2028학년도 수능 출제 과목 |")
    L.append("| 🧱 기반 | 과목 관계(선수·대체 경로)를 거슬러 올라가 출제 과목에 닿는 과목 (예: 초1-2 수학 → … → 대수) |")
    L.append("| 📜 이전 출제 | 2028 수능에는 없지만 2025~2027학년도 수능(2015 개정)에 나온 과목에 대응하는 2022 과목 (예: 기하, 미적분Ⅱ, 물리학, 경제). "
             "2015 개정 기출(수능·모의고사)을 연결하려고 남김 (`SUNEUNG_PAST`) |")
    L.append("")
    L.append("## 2-1. 세부 분류 체계: 영역 › 세부 분류 › 세부 항목\n")
    L.append("영역 아래를 두 단계로 나눴습니다. **세부 분류**는 영역 안의 큰 갈래(예: 국어 '독서', 수학 '함수'), "
             "**세부 항목**은 학년이 올라가며 한 줄로 이어지는 내용(예: '추론적 읽기', '지수함수와 로그함수')입니다. "
             "성취기준 하나하나가 세부 항목에 연결되므로, 한 단원(예: 국어 '읽기')도 여러 세부 항목으로 나뉩니다. "
             "다른 영역 과목의 성취기준이 들어오기도 합니다(예: 초등 사회의 역사 단원 → 한국사 '선사·고대', 통합과학 → 물리·화학·생명과학·지구과학).\n")
    L.append("**교육과정이 바뀌어도 쓰도록**: 세부 항목에는 고정 ID(`영역.세부분류.세부항목`, 예: `KOR.READ.INFER`)를 줍니다. "
             "ID는 바꾸거나 지우지 않고 이름·설명만 고칩니다. 교육과정이 바뀌면 `scripts/track_config.py`의 `MAPS`에 "
             "새 판의 '성취기준 → 세부 항목' 규칙을 더하면 되고, 기출 문항은 세부 항목 ID로 이어져 있어 판이 달라도 같은 줄에 모입니다. "
             "규칙으로 정한 결과는 판마다 `data/track_map_<판>.csv`로 나와 검토할 수 있습니다.\n")
    L.append("| 영역 | 세부 분류 | 세부 항목 (ID) |\n|---|---|---|")
    for d in DOMAIN_ORDER:
        for gi, g in enumerate(TAX_BY_DOM[d]["groups"]):
            L.append(f"| {DOMAIN[d]['name'] if gi == 0 else ''} | {g['name']} | "
                     + ", ".join(f"{i['name']} `{i['id']}`" for i in g["items"]) + " |")
    n_sum = sum(1 for u in units.values() if u["summary"])
    L.append(f"\n**핵심 내용**: 학년 단계가 달라도 이름이 같은 단원(예: 국어 '읽기', 수학 '수와 연산', 영어 '이해') {n_sum}개에, "
             "그 단계의 성취기준에서 달라지는 내용을 뽑아 짧게 적었습니다(`SUMMARY`). 이름만으로 내용이 드러나는 단원(예: 과학 '힘과 우리 생활')은 비워 두었습니다.\n")
    L.append("## 3. 식별자(ID) 규칙\n")
    L.append("| 대상 | 형식 | 예 |\n|---|---|---|")
    L.append("| 과목 | `과목명@학교급` (학교급: 초1-2·초3-4·초5-6·중·고) | `수학@중`, `미적분Ⅰ@고` |")
    L.append("| 단원(영역) | `과목ID::영역명` | `수학@중::변화와 관계` |")
    L.append("| 성취기준 | 교육부 성취기준 코드(원천 데이터의 `key`) | `[9수02-15]` |")
    L.append("\n같은 코드가 두 과목에 쓰인 11건(「심화 영어 독해와 작문」·「심화 독일어」, 「스포츠 문화」·「스페인어권 문화」)은 "
             "원천 데이터처럼 한쪽을 `코드|과목명` 형식의 key로 구분합니다. 조인할 때는 `code`가 아니라 `key`를 쓰세요.\n")
    L.append("## 4. 선후(계통) 관계 설계\n")
    L.append("| 단계 | 개수 | 만드는 방법 |\n|---|---|---|")
    L.append(f"| 과목 | {len(subj_edges)} | `SUBJECT_EDGES`에 직접 지정. 유형: `prereq`(선수), `alt`(대체 경로: 기본수학·기본영어), `link`(교과 간 연계) |")
    src = collections.Counter(x for e in unit_edges for x in e["sources"])
    L.append(f"| 단원 | {len(unit_edges)} | `chain` 계통 사슬 직접 지정 {src['chain']}개 · `same-area` 같은 이름 영역 자동 연결 {src['same-area']}개 · "
             f"`math-standards` 수학 성취기준 관계에서 도출 {src['math-standards']}개 · `mirror` 기본수학에 공통수학 관계 복제 {src['mirror']}개 · "
             f"`single-unit` 단원이 하나인 과목 연결 {src['single-unit']}개 (중복 포함) |")
    L.append(f"| 성취기준 | {len(std_edges)} | 수학(초1-2 ~ 대수·미적분Ⅰ·확률과 통계·기하·미적분Ⅱ) 성취기준마다 선수 성취기준을 직접 지정 (`MATH_PREREQ`) |")
    L.append("")
    L.append("- **계통(strand)**: 학년이 올라가며 이어지는 하나의 흐름에 붙인 이름입니다(예: 과학 `물리-힘과 운동`, 사회 `경제`, 국어 `읽기`). "
             "단원은 여러 계통에 속할 수 있습니다.")
    L.append("- **같은 과목 안의 단원 순서**는 관계로 넣지 않고 `index`(단원 번호)로 나타냅니다. 학년군 안에서는 여러 영역이 번갈아 진행되기 때문입니다. "
             "수학은 같은 학년군 안의 순서도 성취기준 관계로 표현했습니다(예: `[9수01-10]` 근호 계산 ← `[9수02-10]` 다항식 계산).")
    L.append("- 모든 관계는 빌드할 때 순환(A→B→A)이 없는지 검사합니다.")
    L.append("- 교육부 문서는 성취기준 간 선수 관계를 명시하지 않습니다. 단원·성취기준 관계는 교육과정 문서의 내용 체계와 성취기준 해설을 바탕으로 한 "
             "**이 저장소의 설계안**이며, 교사·전문가 검토로 다듬어 갈 대상입니다.\n")
    L.append("## 5. 데이터 파일\n")
    L.append("| 파일 | 내용 | 주요 필드 |\n|---|---|---|")
    L.append(f"| `data/domains.json` | 수능 영역 {len(DOMAIN_ORDER)}개 | `id`, `folder`, `name`, `suneung`, `suneung_2028_subjects`, `subjects`, `tracks`(세부 분류 › 세부 항목 › 학년 단계별 성취기준) |")
    L.append("| `data/subjects.json` | 과목 | `id`, `name`, `domain`, `level`, `category`(보정값), `category_source`(원천값), `stage`, `typical_grade`, "
             "`suneung_2028`(출제/이전 출제/기반), `suneung_past`(대응하는 2015 수능 과목), `leads_to_exam`, `tracks`(세부 항목 ID), `prerequisites[{id,type}]`, `next[{id,type}]`, `units`, `file` |")
    L.append("| `data/units.json` | 단원(영역) | `id`, `subject_id`, `name`, `index`, `tracks`, `strands`, `prerequisites`, `next`, `standards`, `application_notes` |")
    L.append("| `data/standards.json` | 성취기준 | `key`, `code`, `subject_id`, `unit_id`, `order`, `content`, `explanation`, "
             "`tracks`(세부 항목 ID), `prerequisites`, `dependents`(수학), `typical_grade`(중학교 수학은 참고 학년), `suneung_2028`, `source_book` |")
    L.append("| `data/tracks.json` | 세부 분류 체계 | `domains[].groups[].items[]` — `id`(고정), `name`, `desc`, `n_standards`, `n_exam_items`, `video`(강의 영상이 있을 때 `url`·`title`·`length`) |")
    L.append(f"| `data/track_map_{tcfg.CURRENT.replace(' ', '')}.csv` | 성취기준 → 세부 항목 대응표 | `성취기준`, `과목`, `단원`, `세부항목ID`, `세부항목`, `근거`(정한 규칙) |")
    L.append("| `data/edges.csv` | 모든 관계 | `level`(subject/unit/standard), `from`, `to`, `type`, `strands`, `basis` |")
    L.append("| `data/problems.json` | 연습·변형 문항(자체 제작) | `items[]` — `id`, `track`(세부 항목), `order`, `file`, `title`, `difficulty`, `type`, `answer`, `standards`, `related`, `prerequisites`, `concepts`, `source`, `check` |")
    L.append("")
    L.append("## 6. 원천 데이터 보정 내역\n")
    L.append("원천 데이터([greatsong/k-curriculum-2022](https://github.com/greatsong/k-curriculum-2022))의 성취기준 본문·해설은 그대로 두고, "
             "분류에 쓰는 과목명·과목 구분만 교육부 편제 기준으로 바꿨습니다.\n")
    L.append("### 과목 구분(공통/일반/진로/융합/선택)\n")
    L.append("| 과목 | 원천 데이터 | 보정 |\n|---|---|---|")
    for d in DOMAIN_ORDER:
        for sid in cfg.SUBJECTS[d]:
            s = subjects[sid]
            if s["category"] != s["category_source"]:
                L.append(f"| {s['name']} ({short_stage(s)}) | {s['category_source']} | {s['category']} |")
    L.append("\n### 과목명\n")
    raw = sorted({r["subject"] for r in rows if canon_name(r) != r["subject"]
                  and r["subject_group"] not in cfg.EXCLUDED_GROUPS and (r["school_level"] or r["subject"] in cfg.VOCATIONAL_INCLUDE)})
    L.append("| 원천 데이터 | 이 저장소 |\n|---|---|")
    for name in raw:
        targets = sorted({canon_name(r) for r in rows if r["subject"] == name})
        L.append(f"| {name} | {', '.join(targets)} |")
    L.append("\n- 영역(단원) 이름의 가운뎃점 `⋅`은 `·`로, 앞의 `(1) ` 번호는 지웠습니다. 영역 이름이 `성취기준`인 단일 영역 과목은 과목명을 단원 이름으로 썼습니다.")
    L.append("- 「성공적인 직업 생활」은 원천 데이터에 학교급이 비어 있어 고등학교(특성화고)로 지정했습니다.\n")
    L.append("## 7. 고치는 방법\n")
    L.append("1. `scripts/curriculum_config.py`에서 과목 배정(`SUBJECTS`), 과목 관계(`SUBJECT_EDGES`), 단원 계통(`UNIT_CHAINS`), "
             "수학 성취기준 관계(`MATH_PREREQ`)를 고칩니다.")
    L.append("2. `python3 scripts/build.py` → `python3 scripts/validate.py` 를 실행합니다. 오타(없는 단원·성취기준)나 순환이 있으면 빌드가 멈추고 위치를 알려 줍니다.")
    L.append("3. `curriculum/`, `data/`, `docs/04`, `README.md`는 자동 생성물이므로 직접 고치지 않습니다.\n")
    (out / f).write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
