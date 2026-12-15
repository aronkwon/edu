"""기출 문항 관리 — 문항 하나 = 파일 하나.

    exams/exams.json                         시험 목록(시험 정보, 과목 순서, 평가원 원본 링크)
    exams/<시험>/<영역>/<과목>-<번호>.md      문항 파일: 머리말(--- 사이)에 분류, 본문에 풀이·메모
    exams/<시험>/README.md                   (자동) 시험별 문항 목록
    exams/연결/<영역>/<과목 문서 이름>.md      (자동) 2022 과목별 단원 › 성취기준 › 연결 문항
    exams/_원문/                             문제지 PDF와 문항별 이미지·텍스트 (내 컴퓨터에만, 저장소에 올리지 않음)

문항 파일 머리말의 키
    시험·영역·과목·범위·번호·배점·정답·유형·핵심내용·세트       문항 정보
    성취기준       핵심으로 묻는 성취기준 코드 (예: 12대수03-04). 단원·세부 항목은 여기서 자동으로 정해진다
    관련성취기준   함께 쓰이거나 바탕이 되는 성취기준(보조 연결)
    단원          성취기준을 특정하기 어려울 때만 '과목::단원'으로 적는다
    세부항목      세부 항목 ID를 직접 정할 때 적는다 (예: KOR.READ.INFER). 적으면 성취기준에서 정한 값 대신 쓴다
    개념          성취기준보다 잘게 나눈 자유 태그 (예: 시그마의 성질)
"""
import csv
import json
import re
from pathlib import Path

AREA_ORDER = ["국어", "수학", "영어", "한국사", "사회탐구", "과학탐구", "직업탐구", "제2외국어/한문"]
AREA_DIR = {a: a.replace("/", "_") for a in AREA_ORDER}
FULL_MARK = {"국어": 100, "수학": 100, "영어": 100, "한국사": 50, "사회탐구": 50, "과학탐구": 50, "직업탐구": 50,
             "제2외국어/한문": 50}
COMMON = {"국어", "수학"}  # 공통 + 선택 구조
# 시험의 출제 범위(머리말 '범위')가 영역 안의 한 갈래를 가리키면, 세부 항목을 그 세부 분류로 좁힌다
RANGE_GROUPS = {("국어", "독서"): "KOR.READ", ("국어", "문학"): "KOR.LIT", ("국어", "화법"): "KOR.TALK",
                ("국어", "작문"): "KOR.WRITE", ("국어", "언어"): "KOR.GRAM", ("국어", "매체"): "KOR.MEDIA"}
# 한 성취기준이 두 세부 항목에 걸칠 때 문항 '유형'으로 고른다: (유형 정규식, 남길 항목, 뺄 항목)
TYPE_PICK = [(r"내용 (일치|확인)|어휘|서술 방식|개념 비교", "KOR.READ.LIT", "KOR.READ.INFER"),
             (r"추론|적용", "KOR.READ.INFER", "KOR.READ.LIT")]
KEYS = ["시험", "영역", "과목", "범위", "번호", "배점", "정답", "유형", "핵심내용", "세트",
        "성취기준", "관련성취기준", "단원", "세부항목", "개념", "비고"]
LIST_KEYS = {"성취기준", "관련성취기준", "단원", "세부항목", "개념"}
INT_KEYS = {"번호", "배점"}
LOCAL = "exams/_원문"
CONN = "exams/연결"
DEFAULT_BODY = ("\n## 풀이·메모\n\n"
                "<!-- 풀이 과정, 오답 포인트, 함께 보면 좋은 개념을 자유롭게 적으세요. "
                "위 머리말(--- 사이)은 분류 정보이며 빌드할 때 검증됩니다. -->\n")


# ───────────── 파일 이름 ─────────────
def subj_slug(s):
    return re.sub(r"[\s·]", "", s).replace("Ⅰ", "1").replace("Ⅱ", "2")


def item_rel(exam_folder, area, subj, no):
    return f"exams/{exam_folder}/{AREA_DIR[area]}/{subj_slug(subj)}-{int(no):02d}.md"


def local_base(item_doc):
    """문항 파일 경로 → 내 컴퓨터의 원문 파일 경로(확장자 없음)."""
    p = Path(item_doc)
    return f"{LOCAL}/{p.parts[1]}/{p.parts[2]}/{p.stem}"


def set_range(label):
    m = re.match(r"\[(\d+)\s*[~～∼-]\s*(\d+)\]", label or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def passage_base(item_doc, rng, subj):
    p = Path(item_doc)
    return f"{LOCAL}/{p.parts[1]}/{p.parts[2]}/{subj_slug(subj)}-지문-{rng[0]:02d}-{rng[1]:02d}"


# ───────────── 머리말 읽기·쓰기 (YAML의 단순한 부분집합) ─────────────
_SPECIAL = re.compile(r'^[\[\]{}>|*&!%@`#,?:\-"\']|: | #|^\s|\s$|^$')


def _q(v):
    v = str(v)
    if _SPECIAL.search(v) or v.lower() in ("true", "false", "null", "yes", "no", "~") or re.fullmatch(r"[\d.]+", v):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return v


def _unq(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] == '"':
        return re.sub(r'\\(.)', r'\1', v[1:-1])
    if len(v) >= 2 and v[0] == v[-1] == "'":
        return v[1:-1].replace("''", "'")
    return v


def parse_front(text):
    """(meta, body, errors)"""
    if not text.startswith("---\n"):
        return None, text, ["머리말(---)이 없음"]
    end = text.find("\n---", 4)
    if end < 0:
        return None, text, ["머리말 끝(---)이 없음"]
    head, body = text[4:end], text[end + 4:]
    if body.startswith("\n"):
        body = body[1:]
    meta, errs, cur = {}, [], None
    for ln in head.split("\n"):
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        m = re.match(r"^\s+-\s*(.*)$", ln)
        if m:
            if cur is None or not isinstance(meta.get(cur), list):
                errs.append(f"목록 위치가 잘못됨: {ln.strip()}")
                continue
            meta[cur].append(_unq(m.group(1)))
            continue
        m = re.match(r"^([^\s:][^:]*):(.*)$", ln)
        if not m:
            errs.append(f"읽을 수 없는 줄: {ln.strip()}")
            continue
        k, v = m.group(1).strip(), m.group(2).strip()
        cur = k
        if v == "":
            meta[k] = [] if k in LIST_KEYS else ""
        elif v.startswith("[") and v.endswith("]"):
            inner = v[1:-1].strip()
            meta[k] = [_unq(x) for x in re.findall(r'"(?:[^"\\]|\\.)*"|[^,]+', inner)] if inner else []
            meta[k] = [x.strip() for x in meta[k] if x.strip()]
        else:
            meta[k] = _unq(v)
    return meta, body, errs


def dump_front(meta):
    L = ["---"]
    for k in KEYS:
        v = meta.get(k, [] if k in LIST_KEYS else "")
        if k in LIST_KEYS:
            if not v:
                L.append(f"{k}: []")
            else:
                L.append(f"{k}:")
                L += [f"  - {_q(x)}" for x in v]
        elif v == "" or v is None:
            L.append(f'{k}: ""')
        elif k in INT_KEYS:
            L.append(f"{k}: {int(v)}")
        else:
            L.append(f"{k}: {_q(v)}")
    for k, v in meta.items():  # 사용자가 더한 키는 그대로 보존
        if k not in KEYS:
            L.append(f"{k}: {_q(v) if not isinstance(v, list) else '[' + ', '.join(_q(x) for x in v) + ']'}")
    L.append("---")
    return "\n".join(L) + "\n"


def write_item(path, meta, keep_body=True):
    path = Path(path)
    body = DEFAULT_BODY
    if keep_body and path.exists():
        _, old, _ = parse_front(path.read_text(encoding="utf-8"))
        body = old
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_front(meta) + body, encoding="utf-8")


# ───────────── 불러오기·검증 ─────────────
def load(root, subjects, units, std_by_key, tracks):
    """tracks: 세부 항목 ID → 정보 (build.TRACK)"""
    errs = []
    root = Path(root)
    meta_path = root / "exams" / "exams.json"
    if not meta_path.exists():
        return [], [], []
    exams = json.loads(meta_path.read_text(encoding="utf-8"))
    by_name = {}
    for sid in subjects:
        by_name.setdefault(sid.split("@")[0], []).append(sid)
    by_code = {s["code"].strip("[]"): k for k, s in std_by_key.items()}

    def resolve(ref):
        s, _, u = ref.partition("::")
        if "@" in s:
            sid = s
        else:
            c = by_name.get(s, [])
            sid = f"{s}@고" if f"{s}@고" in c else (c[0] if len(c) == 1 else None)
        uid = f"{sid}::{u}"
        return uid if uid in units else None

    items, ids = [], set()
    for ex in exams:
        base = root / "exams" / ex["folder"]
        order = {(a, s): (AREA_ORDER.index(a), i) for a, subs in ex["subjects"].items() for i, s in enumerate(subs)}
        mine = []
        for path in sorted(base.rglob("*.md")):
            relp = path.relative_to(root).as_posix()
            if path.name == "README.md":
                continue
            loc = relp
            meta, _, perr = parse_front(path.read_text(encoding="utf-8"))
            errs += [f"{loc}: {e}" for e in perr]
            if meta is None:
                continue
            unknown = [k for k in meta if k not in KEYS]
            if unknown:
                errs.append(f"{loc}: 모르는 키 {unknown}")
            area, subj = meta.get("영역", ""), meta.get("과목", "")
            if meta.get("시험") != ex["id"]:
                errs.append(f"{loc}: 시험 '{meta.get('시험')}'이 폴더의 시험({ex['id']})과 다름")
            if (area, subj) not in order:
                errs.append(f"{loc}: exams.json에 없는 영역·과목 {area}/{subj}")
                continue
            try:
                no = int(meta.get("번호", ""))
                pts = int(meta["배점"]) if str(meta.get("배점", "")).strip() else None
            except ValueError:
                errs.append(f"{loc}: 번호·배점은 숫자여야 함")
                continue
            if relp != item_rel(ex["folder"], area, subj, no):
                errs.append(f"{loc}: 파일 이름은 {item_rel(ex['folder'], area, subj, no)} 이어야 함")
            iid = f"{ex['id']}:{area}:{subj}:{no}"
            if iid in ids:
                errs.append(f"{loc}: 중복 문항 {iid}")
            ids.add(iid)

            def stds_of(key):
                out = []
                for c in meta.get(key, []):
                    k = by_code.get(c.strip().strip("[]"))
                    if not k:
                        errs.append(f"{loc}: 없는 성취기준 {c} ({key})")
                    elif k not in out:
                        out.append(k)
                return out

            core, related = stds_of("성취기준"), stds_of("관련성취기준")
            related = [k for k in related if k not in core]
            uids = []
            for ref in meta.get("단원", []):
                uid = resolve(ref)
                if not uid:
                    errs.append(f"{loc}: 없는 단원 {ref}")
                elif uid not in uids:
                    uids.append(uid)
            for k in core:
                if std_by_key[k]["unit_id"] not in uids:
                    uids.append(std_by_key[k]["unit_id"])
            if not uids:
                errs.append(f"{loc}: 성취기준이나 단원 중 하나는 있어야 함")
            rel_units = []
            for k in related:
                u = std_by_key[k]["unit_id"]
                if u not in uids and u not in rel_units:
                    rel_units.append(u)
            # 세부 항목: 직접 적은 값 > 핵심 성취기준의 세부 항목 > (성취기준이 없으면) 단원의 세부 항목이 하나일 때 그것
            explicit = meta.get("세부항목", [])
            for t in explicit:
                if t not in tracks:
                    import track_config
                    hint = f" → 바뀐 ID {track_config.RENAMED[t]}" if t in track_config.RENAMED else ""
                    errs.append(f"{loc}: 없는 세부 항목 ID {t}{hint} (data/tracks.json 참고)")
            from_std = []
            for k in core:
                from_std += [t for t in std_by_key[k]["tracks"] if t not in from_std]
            dropped = []
            if explicit:
                item_tracks = list(dict.fromkeys(explicit))
            elif from_std:
                item_tracks = from_std
                g = RANGE_GROUPS.get((area, meta.get("범위", "")))
                if g and any(t.startswith(g + ".") for t in item_tracks):
                    dropped = [t for t in item_tracks if not t.startswith(g + ".")]
                    item_tracks = [t for t in item_tracks if t.startswith(g + ".")]
                for pat, keep, drop in TYPE_PICK:
                    if keep in item_tracks and drop in item_tracks and re.search(pat, meta.get("유형", "")):
                        item_tracks.remove(drop)
                        dropped.append(drop)
                        break
            else:
                cand = []
                for uid in uids:
                    cand += [t for t in units[uid]["tracks"] if t not in cand]
                item_tracks = cand if len(cand) == 1 else []
                if len(cand) > 1:
                    errs.append(f"{loc}: 성취기준이 없어 세부 항목을 정할 수 없음 — 세부항목에 적으세요 (단원의 세부 항목: {', '.join(cand)})")
            rel_tracks = [t for t in dropped if t not in item_tracks]
            for k in related:
                rel_tracks += [t for t in std_by_key[k]["tracks"] if t not in item_tracks and t not in rel_tracks]
            src = ex["sources"].get(f"{area}|{subj}") or ex["sources"].get(f"{area}|*") or {}
            doms = []
            for uid in uids:
                if units[uid]["domain"] not in doms:
                    doms.append(units[uid]["domain"])
            rng = set_range(meta.get("세트", ""))
            it = {
                "id": iid, "exam": ex["id"], "area": area, "subject": subj, "range": meta.get("범위", ""),
                "set": meta.get("세트", ""), "no": no, "points": pts, "answer": str(meta.get("정답", "")),
                "type": meta.get("유형", ""), "desc": meta.get("핵심내용", ""), "standards": core, "related": related,
                "units": uids, "rel_units": rel_units, "tracks": item_tracks, "rel_tracks": rel_tracks, "domains": doms,
                "concepts": meta.get("개념", []), "note": meta.get("비고", ""),
                "unit_refs": meta.get("단원", []), "track_refs": explicit,
                "exam2028": any(subjects[units[u]["subject_id"]]["suneung_2028"] == "출제" for u in uids),
                "doc": relp, "local": local_base(relp),
                "passage": passage_base(relp, rng, subj) if rng else "",
                "paper": src.get("paper", ""), "key": src.get("answer", ""),
                "_order": order[(area, subj)] + (no,),
            }
            mine.append(it)
        mine.sort(key=lambda i: i["_order"])
        # 배점 합계 검사
        groups = {}
        for it in mine:
            groups.setdefault((it["area"], it["subject"]), []).append(it)
        for (area, subj), its in groups.items():
            if any(i["points"] is None for i in its):
                continue
            total = sum(i["points"] for i in its)
            if area in COMMON:
                if subj == "공통":
                    continue
                common = groups.get((area, "공통"), [])
                if not common or any(i["points"] is None for i in common):
                    continue
                total += sum(i["points"] for i in common)
            if total != FULL_MARK[area]:
                errs.append(f"{ex['folder']}: {area} {subj} 배점 합계 {total} (만점 {FULL_MARK[area]})")
        items += mine
    for it in items:
        it.pop("_order")
    if errs:
        return None, None, errs
    return exams, items, []


def attach(items, units, std_by_key):
    """단원·성취기준에 연결된 문항 id(핵심 먼저, 관련 다음)와 개수를 붙인다."""
    for u in units.values():
        u["exams"], u["exam_core"] = [], 0
    for s in std_by_key.values():
        s["exams"], s["exam_core"] = [], 0
    for it in items:
        for uid in it["units"]:
            units[uid]["exams"].append(it["id"])
            units[uid]["exam_core"] += 1
        for k in it["standards"]:
            std_by_key[k]["exams"].append(it["id"])
            std_by_key[k]["exam_core"] += 1
    for it in items:
        for uid in it["rel_units"]:
            units[uid]["exams"].append(it["id"])
        for k in it["related"]:
            std_by_key[k]["exams"].append(it["id"])


def conn_path(subject):
    """2022 과목 문서 경로 → 연결표 경로."""
    p = Path(subject["file"])
    return f"{CONN}/{p.parts[1]}/{p.name}"


def item_label(it, exams_by_id, with_exam=True):
    head = f"{exams_by_id[it['exam']]['short']} " if with_exam else ""
    if it["subject"] == "공통":
        sub = f"{it['area']} 공통"
    elif it["subject"] == it["area"]:
        sub = it["area"]
    else:
        sub = it["subject"]
    return f"{head}{sub} {it['no']}번"


# ───────────── 데이터 ─────────────
def write_data(out, exams, items):
    (out / "data" / "exams.json").write_text(json.dumps([
        {k: e[k] for k in ("id", "name", "short", "kind", "year", "date", "curriculum", "form", "index", "folder")}
        | {"n_items": sum(1 for i in items if i["exam"] == e["id"])}
        for e in exams], ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "data" / "exam_items.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(out / "data" / "exam_links.csv", "w", encoding="utf-8", newline="") as fp:
        w = csv.writer(fp, lineterminator="\n")
        w.writerow(["item_id", "kind", "target", "role"])
        for it in items:
            for k in it["standards"]:
                w.writerow([it["id"], "standard", k, "핵심"])
            for k in it["related"]:
                w.writerow([it["id"], "standard", k, "관련"])
            for u in it["units"]:
                w.writerow([it["id"], "unit", u, "핵심"])
            for u in it["rel_units"]:
                w.writerow([it["id"], "unit", u, "관련"])
            for t in it["tracks"]:
                w.writerow([it["id"], "track", t, "핵심"])
            for t in it["rel_tracks"]:
                w.writerow([it["id"], "track", t, "관련"])
            for c in it["concepts"]:
                w.writerow([it["id"], "concept", c, "핵심"])
    export_csv(out / "data" / "exam_items.csv", items)


def export_csv(path, items):
    """모든 문항을 한 표로 (스프레드시트에서 훑어보기용, exam_tools.py import로 되돌릴 수 있음)."""
    cols = ["시험"] + KEYS[1:]
    with open(path, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp, lineterminator="\n")
        w.writerow(cols + ["파일"])
        for it in items:
            codes = lambda ks: ";".join(k.strip("[]") for k in ks)
            w.writerow([it["exam"], it["area"], it["subject"], it["range"], it["no"], it["points"] or "", it["answer"],
                        it["type"], it["desc"], it["set"], codes(it["standards"]), codes(it["related"]),
                        ";".join(it["unit_refs"]), ";".join(it["track_refs"]),
                        ";".join(it["concepts"]), it["note"], it["doc"]])


# ───────────── 문서 ─────────────
def _esc(s):
    return str(s).replace("<", "&lt;").replace(">", "&gt;").replace("|", "\\|").replace("\n", " ")


def render(out, exams, items, subjects, units, std_by_key, domain_info, rel):
    exams_by_id = {e["id"]: e for e in exams}
    by_id = {i["id"]: i for i in items}
    base = out / "exams"
    base.mkdir(exist_ok=True)

    def std_link(k, f):
        s = std_by_key[k]
        sub = subjects[s["subject_id"]]
        return f"[`{s['code']}`]({rel(f, conn_path(sub), 's-' + s['code'].strip('[]'))})"

    def unit_link(uid, f):
        u = units[uid]
        sub = subjects[u["subject_id"]]
        return f"[{sub['name']} · {u['name']}]({rel(f, conn_path(sub), u['anchor'])})"

    def links_cell(it, f):
        parts = []
        for uid in it["units"]:
            ks = [k for k in it["standards"] if std_by_key[k]["unit_id"] == uid]
            parts.append(unit_link(uid, f) + (" " + " ".join(std_link(k, f) for k in ks) if ks else ""))
        if it["related"]:
            parts.append("관련 " + " ".join(std_link(k, f) for k in it["related"]))
        return "<br>".join(parts)

    # 시험별 문서
    for ex in exams:
        mine = [i for i in items if i["exam"] == ex["id"]]
        f = f"exams/{ex['folder']}/README.md"
        L = [f"# {ex['name']}\n",
             f"> [기출 분류 처음으로](../README.md) · 시행 {ex['date']} · {ex['curriculum']} · {ex['form']} 기준 · "
             f"[평가원 문제·정답 공개 페이지]({ex['index']})\n",
             f"문항 {len(mine)}개. 문항 하나가 파일 하나이며, 번호를 누르면 문항 파일(분류·풀이 메모)이 열립니다. "
             "성취기준·단원을 누르면 같은 성취기준으로 연결된 다른 기출을 모아 둔 연결표로 갑니다.\n"]
        L.append("| 영역 | 과목 | 문항 | 2028 수능 출제 과목 범위 |\n|---|---|---|---|")
        for area in AREA_ORDER:
            for s in ex["subjects"].get(area, []):
                si = [i for i in mine if i["area"] == area and i["subject"] == s]
                if si:
                    anchor = "s-" + subj_slug(s) if s != "공통" else "s-" + subj_slug(area) + "-공통"
                    L.append(f"| {area} | [{s}](#{anchor}) | {len(si)} | {sum(1 for i in si if i['exam2028'])} |")
        L.append("")
        if ex.get("excluded"):
            L.append(f"> {ex['excluded']}\n")
        for area in AREA_ORDER:
            subs = [s for s in ex["subjects"].get(area, []) if any(i["area"] == area and i["subject"] == s for i in mine)]
            if not subs:
                continue
            L.append(f"## {area}\n")
            for s in subs:
                si = [i for i in mine if i["area"] == area and i["subject"] == s]
                anchor = "s-" + subj_slug(s) if s != "공통" else "s-" + subj_slug(area) + "-공통"
                L.append(f"<a id=\"{anchor}\"></a>\n")
                L.append(f"### {area} 공통\n" if s == "공통" else f"### {s}\n")
                src = si[0]
                links = []
                if src["paper"]:
                    links.append(f"[문제지(평가원)]({src['paper']})")
                if src["key"]:
                    links.append(f"[정답표(평가원)]({src['key']})")
                links.append(f"폴더 [`{AREA_DIR[area]}/`]({AREA_DIR[area]}/)")
                L.append(" · ".join(links) + "\n")
                notes = sorted({i["note"].split("; ")[0] for i in si if i["note"].startswith("2015 ")})
                if notes:
                    L.append("> " + " / ".join(notes) + "\n")
                L.append("| 번호 | 배점 | 정답 | 유형 | 핵심 내용 | 2022 단원 · 성취기준 |\n|---|---|---|---|---|---|")
                cur = None
                for i in si:
                    if i["set"] and i["set"] != cur:
                        cur = i["set"]
                        L.append(f"| | | | | **{_esc(cur)}** | |")
                    L.append(f"| [{i['no']}]({rel(f, i['doc'])}) | {i['points'] or ''} | {i['answer']} | {_esc(i['type'])} | "
                             f"{_esc(i['desc'])} | {links_cell(i, f)} |")
                L.append("")
        (base / ex["folder"]).mkdir(parents=True, exist_ok=True)
        (base / ex["folder"] / "README.md").write_text("\n".join(L), encoding="utf-8")

    # 연결표: 2022 과목별
    conn_root = out / CONN
    by_subject = {}
    for uid, u in units.items():
        if u.get("exams"):
            by_subject.setdefault(u["subject_id"], []).append(uid)
    written = set()
    order_ex = {e["id"]: (e["date"], e["id"]) for e in exams}

    def sort_items(ids):
        return sorted(ids, key=lambda x: (tuple(-ord(c) for c in order_ex[by_id[x]["exam"]][0]), x))

    for sid, uids in sorted(by_subject.items(), key=lambda kv: subjects[kv[0]]["file"]):
        sub = subjects[sid]
        f = conn_path(sub)
        uids = [u for u in sub["units"] if u in uids]
        n_core = len({x for u in uids for x in units[u]["exams"] if u in by_id[x]["units"]})
        n_all = len({x for u in uids for x in units[u]["exams"]})
        L = [f"# {sub['name']} ({sub['stage'].replace('_', ' ')}) — 기출 문항 연결\n",
             f"> [과목 문서]({rel(f, sub['file'])}) · [기출 분류 처음으로]({rel(f, 'exams/README.md')}) · "
             f"[기출 찾기(HTML)]({rel(f, 'site/기출.html')})\n",
             f"이 과목의 단원·성취기준에 연결된 기출 문항 {n_all}개(핵심 {n_core}개)를 모았습니다. "
             "**핵심**은 그 성취기준을 직접 묻는 문항, **관련**은 바탕이나 보조로 쓰이는 문항입니다. 최근 시험이 위에 옵니다.\n",
             "| 단원 | 성취기준 | 핵심 | 관련 |\n|---|---|---|---|"]
        for uid in uids:
            u = units[uid]
            for k in u["standards"]:
                s = std_by_key[k]
                if s.get("exams"):
                    code = s["code"].strip("[]")
                    L.append(f"| [{u['name']}](#{u['anchor']}) | [`{s['code']}`](#s-{code}) | {s['exam_core']} | "
                             f"{len(s['exams']) - s['exam_core']} |")
            only = [x for x in u["exams"] if not (set(by_id[x]["standards"] + by_id[x]["related"]) & set(u["standards"]))]
            if only:
                L.append(f"| [{u['name']}](#{u['anchor']}) | (단원 전체) | {len(only)} | |")
        L.append("")
        for uid in uids:
            u = units[uid]
            L.append(f"<a id=\"{u['anchor']}\"></a>\n")
            L.append(f"## {u['index']}. {u['name']}\n")
            for k in u["standards"]:
                s = std_by_key[k]
                if not s.get("exams"):
                    continue
                code = s["code"].strip("[]")
                L.append(f"<a id=\"s-{code}\"></a>\n")
                L.append(f"### `{s['code']}` {_esc(s['content'])}\n")
                L.append("| 시험 | 문항 | 연결 | 유형 | 핵심 내용 |\n|---|---|---|---|---|")
                for x in sort_items(s["exams"]):
                    it = by_id[x]
                    role = "핵심" if k in it["standards"] else "관련"
                    L.append(f"| {exams_by_id[it['exam']]['short']} | [{item_label(it, exams_by_id, False)}]({rel(f, it['doc'])}) | "
                             f"{role} | {_esc(it['type'])} | {_esc(it['desc'])} |")
                L.append("")
            only = [x for x in u["exams"] if not (set(by_id[x]["standards"] + by_id[x]["related"]) & set(u["standards"]))]
            if only:
                L.append("### 단원 전체에 연결된 문항 (성취기준 미지정)\n")
                L.append("| 시험 | 문항 | 유형 | 핵심 내용 | 비고 |\n|---|---|---|---|---|")
                for x in sort_items(only):
                    it = by_id[x]
                    L.append(f"| {exams_by_id[it['exam']]['short']} | [{item_label(it, exams_by_id, False)}]({rel(f, it['doc'])}) | "
                             f"{_esc(it['type'])} | {_esc(it['desc'])} | {_esc(it['note'])} |")
                L.append("")
        p = out / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(L), encoding="utf-8")
        written.add(p.resolve())
    # 더 이상 연결이 없는 과목의 옛 연결표 정리
    if conn_root.exists():
        for p in conn_root.rglob("*.md"):
            if p.resolve() not in written:
                p.unlink()

    # 전체 README
    L = ["# 기출문제 분류\n",
         "> [저장소 처음으로](../README.md) · [기출 찾기(HTML)](../site/기출.html)\n",
         "수능·모의고사 문항을 **문항 하나 = 파일 하나**로 관리하고, 각 문항을 2022 개정 교육과정의 **성취기준**에 연결합니다. "
         "영역 › 세부 분류 › 세부 항목과 과목·단원은 성취기준에서 자동으로 정해지므로, 문항 파일에는 성취기준만 적으면 됩니다.\n",
         "## 수록 시험\n",
         "| 시험 | 시행일 | 교육과정 | 문항 |\n|---|---|---|---|"]
    for ex in exams:
        n = sum(1 for i in items if i["exam"] == ex["id"])
        L.append(f"| [{ex['name']}]({ex['folder']}/README.md) | {ex['date']} | {ex['curriculum']} | {n} |")
    L.append("")
    L.append("## 세부 항목별 문항 수\n")
    L.append("문항은 성취기준을 거쳐 세부 항목(영역 › 세부 분류 › 세부 항목)에 연결됩니다. 세부 항목 ID는 교육과정이 바뀌어도 그대로라서, "
             "2015 개정 기출과 2022 개정 기출이 같은 줄에 모입니다.\n")
    L.append("| 영역 | 세부 분류 | 세부 항목 | " + " | ".join(e["short"] for e in exams) + " |")
    L.append("|---|---|---|" + "---|" * len(exams))
    for d, info in domain_info.items():
        for g in info["groups"]:
            for t in g["items"]:
                cnt = [sum(1 for i in items if i["exam"] == e["id"] and t["id"] in i["tracks"]) for e in exams]
                if any(cnt):
                    L.append(f"| {info['name']} | {g['name']} | {t['name']} `{t['id']}` | " + " | ".join(str(c) for c in cnt) + " |")
    L.append("")
    L.append("## 교과과정에서 기출로 가는 길: 연결표\n")
    L.append("2022 과목마다 연결표가 하나씩 있습니다. 단원 › 성취기준 순으로 연결된 문항이 모여 있어, 문항이 늘어도 과목 문서는 "
             "그대로 두고 연결표만 길어집니다. 과목 문서의 단원·성취기준에는 문항 수와 연결표 링크만 표시됩니다.\n")
    L.append("| 영역 | 연결표 |\n|---|---|")
    for d, info in domain_info.items():
        subs = [s for s in sorted(by_subject, key=lambda x: subjects[x]["file"]) if subjects[s]["domain"] == d]
        if subs:
            L.append(f"| {info['name']} | " + ", ".join(
                f"[{subjects[s]['name']}]({rel('exams/README.md', conn_path(subjects[s]))})" for s in subs) + " |")
    L.append("")
    L.append("## 문항 파일\n")
    L.append("`exams/<시험>/<영역>/<과목>-<번호>.md` 한 파일이 한 문항입니다. 맨 위 `---` 사이가 분류 정보(머리말)이고, "
             "그 아래 본문에는 풀이나 메모를 자유롭게 적습니다. GitHub에서 열면 머리말이 표로 보입니다.\n")
    L.append("```yaml\n---\n시험: 2027-수능\n영역: 수학\n과목: 공통\n범위: 수학Ⅰ\n번호: 18\n배점: 3\n정답: \"5\"\n"
             "유형: 계산(단답)\n핵심내용: Σ의 성질과 자연수의 거듭제곱의 합\n세트: \"\"\n성취기준:\n  - 12대수03-04\n  - 12대수03-05\n"
             "관련성취기준: []\n단원: []\n세부항목: []\n개념:\n  - 시그마의 성질\n비고: \"\"\n---\n```\n")
    L.append("| 키 | 뜻 |\n|---|---|")
    L.append("| 성취기준 | 문항이 **핵심으로 묻는** 성취기준 코드. 단원·세부 항목·영역은 여기서 자동으로 정해집니다 |")
    L.append("| 관련성취기준 | 바탕이 되거나 함께 쓰이는 성취기준(보조 연결). 연결표에 '관련'으로 표시됩니다 |")
    L.append("| 단원 | 성취기준을 특정하기 어려울 때만 `과목::단원`으로 적습니다 (예: `한국지리 탐구::환경과 지속가능성 탐구`) |")
    L.append("| 세부항목 | 세부 항목 ID를 직접 정할 때 (예: `KOR.READ.INFER`). 성취기준이 없거나, 성취기준의 세부 항목 중 일부만 묻는 문항에 적습니다 |")
    L.append("| 개념 | 성취기준보다 잘게 나눈 자유 태그. 기출 찾기에서 검색·필터에 쓰입니다 |")
    L.append("| 세트 | 국어·영어처럼 지문을 함께 쓰는 문항 묶음 (예: `[1~3] 독서 이론: 디지털 문서 읽기`) |")
    L.append("")
    L.append("빌드(`python3 scripts/build.py`)할 때 성취기준·단원·세부 항목이 실제로 있는지, 파일 이름과 번호가 맞는지, "
             "배점 합계가 만점과 같은지 검사합니다.\n")
    L.append("## 문항 원문 (내 컴퓨터에만)\n")
    L.append("문제지 저작권은 한국교육과정평가원(지문은 원저작자)에 있어 이 저장소에는 원문을 싣지 않습니다. "
             "대신 문항별 **좌표**(`exams/<시험>/crops.json`)만 두고, 원문은 각자 받은 PDF에서 잘라 씁니다.\n")
    L.append("1. 평가원 누리집에서 문제지 PDF를 직접 받아 `exams/_원문/<시험 폴더>/pdf/`에 넣습니다(파일 이름은 상관없음).")
    L.append("2. `pip install pymupdf` 후 `python3 scripts/crop_papers.py`를 실행합니다.")
    L.append("3. `exams/_원문/<시험 폴더>/<영역>/`에 문항별 그림(`.png`)·텍스트(`.txt`)·미리보기(`.md`)가 생기고, "
             "`exams/_원문/<시험 폴더>/README.md`에 전체 목록이 만들어집니다. 기출 찾기 HTML은 원문 그림을 자동으로 보여 줍니다.\n")
    L.append("`crops.json`이 없으면 레이아웃(2단, `1.` 번호, `[1~3]` 지문 머리)을 읽어 좌표를 만들고 저장합니다. "
             "어긋난 문항은 `crops.json`의 숫자(쪽, x0, y0, x1, y1)를 고쳐 다시 실행하면 되고, `--detect`로 처음부터 다시 잡을 수 있습니다. "
             "`exams/_원문/`은 `.gitignore`로 저장소에서 빠집니다.\n")
    L.append("## 새 시험 더하기\n")
    L.append("1. `exams/exams.json`에 시험 정보(폴더 이름, 영역별 과목 순서, 평가원 링크)를 더합니다.")
    L.append("2. 문항 분류는 표로 한꺼번에 적는 것이 편합니다. `data/exam_items.csv`와 같은 열의 CSV를 만들고 "
             "`python3 scripts/exam_tools.py import 새시험.csv`를 실행하면 문항 파일이 만들어집니다(이미 있는 파일은 머리말만 고치고 본문 메모는 그대로 둡니다).")
    L.append("3. `python3 scripts/build.py`로 문서·연결표·HTML을 다시 만들고, 문제지 PDF가 있으면 `crop_papers.py`로 원문을 자릅니다.")
    L.append("\n모든 문항을 한 표로 보려면 `data/exam_items.csv`(자동 생성)를 스프레드시트로 여세요. 연결 관계만 필요하면 `data/exam_links.csv`를 쓰면 됩니다.\n")
    L.append("## 주의\n")
    L.append("핵심 내용과 분류는 이 저장소가 작성한 것입니다. 2015 개정 교육과정으로 출제된 시험은 2022 과목에 대응시켰고, "
             "2022에서 빠지거나 옮겨진 내용은 비고에 적었습니다. 그림·도표로만 제시된 자료는 정답 선지로 시기·대상을 추정했으며 비고에 표시했습니다.\n")
    (base / "README.md").write_text("\n".join(L), encoding="utf-8")
    return by_subject
