"""기출문제 분류: exams/exams.json + exams/*.csv → 검증 → data/exam_*.json, exams/**/*.md.

CSV 한 줄이 한 문항이다. 문제 원문은 싣지 않고, 번호·배점·정답·유형·핵심 내용과
2022 개정 교육과정 기준 분류(영역 → 세부 분류 → 과목·단원 → 성취기준)만 기록한다.

단원 칸:     "과목::단원" 을 ;로 나열 (과목은 이름만 쓰면 고등학교 과목으로 찾는다. 필요하면 "한문@중::…")
성취기준 칸: 대괄호 없는 코드를 ;로 나열 (예: 12대수01-01). 적은 단원 안의 성취기준이어야 한다.
세부분류 칸: 비우면 단원의 세부 분류를 모두 쓴다. 단원이 여러 세부 분류에 걸칠 때 좁히려면 이름을 적는다.
"""
import csv
import json
import re
from pathlib import Path

AREA_ORDER = ["국어", "수학", "영어", "한국사", "사회탐구", "과학탐구", "직업탐구", "제2외국어/한문"]
AREA_FILE = {a: f"{i:02d}_{a.replace('/', '_')}.md" for i, a in enumerate(AREA_ORDER, 1)}
FULL_MARK = {"국어": 100, "수학": 100, "영어": 100, "한국사": 50, "사회탐구": 50, "과학탐구": 50, "직업탐구": 50,
             "제2외국어/한문": 50}
COMMON = {"국어", "수학"}  # 공통 + 선택 구조
COLS = ["영역", "과목", "범위", "세트", "번호", "배점", "정답", "유형", "내용", "단원", "성취기준", "세부분류", "비고"]


def slug(s):
    return re.sub(r"[^\w]+", "-", s).strip("-")


def anchor(item):
    return f"q-{slug(item['subject'])}-{item['no']}"


def folder(exam):
    return Path(exam["items"]).stem


def load(root, subjects, units, std_by_key, domains):
    """exams/ 의 원본을 읽어 검증하고 문항 목록을 돌려준다. 오류가 있으면 (None, None, errors)."""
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
    track_names = {f"{d}/{t}" for d, ts in domains.items() for t in ts}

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
        path = root / "exams" / ex["items"]
        with open(path, encoding="utf-8") as fp:
            rd = csv.DictReader(fp)
            if rd.fieldnames != COLS:
                errs.append(f"{ex['items']}: 열 이름이 다름 {rd.fieldnames}")
                continue
            rows = list(rd)
        for ln, r in enumerate(rows, 2):
            loc = f"{ex['items']}:{ln}"
            area, subj = r["영역"].strip(), r["과목"].strip()
            if area not in AREA_ORDER:
                errs.append(f"{loc}: 알 수 없는 영역 {area}")
                continue
            try:
                no = int(r["번호"])
            except ValueError:
                errs.append(f"{loc}: 번호가 숫자가 아님")
                continue
            iid = f"{ex['id']}:{area}:{subj}:{no}"
            if iid in ids:
                errs.append(f"{loc}: 중복 문항 {iid}")
            ids.add(iid)
            uids = []
            for ref in filter(None, (x.strip() for x in r["단원"].split(";"))):
                uid = resolve(ref)
                if not uid:
                    errs.append(f"{loc}: 없는 단원 {ref}")
                elif uid not in uids:
                    uids.append(uid)
            if not uids:
                errs.append(f"{loc}: 단원이 비어 있음")
            stds = []
            for c in filter(None, (x.strip().strip("[]") for x in r["성취기준"].split(";"))):
                k = by_code.get(c)
                if not k:
                    errs.append(f"{loc}: 없는 성취기준 {c}")
                elif std_by_key[k]["unit_id"] not in uids:
                    errs.append(f"{loc}: 성취기준 {c}가 적은 단원 밖에 있음")
                elif k not in stds:
                    stds.append(k)
            all_tracks = []
            for uid in uids:
                for t in units[uid]["tracks"]:
                    if t not in all_tracks:
                        all_tracks.append(t)
            if r["세부분류"].strip():
                tracks = []
                for n in (x.strip() for x in r["세부분류"].split(";") if x.strip()):
                    hit = [t for t in all_tracks if t == n or t.split("/", 1)[1] == n]
                    if not hit:
                        errs.append(f"{loc}: 세부 분류 '{n}'가 단원의 세부 분류에 없음")
                    tracks += [t for t in hit if t not in tracks]
            else:
                tracks = all_tracks
            for t in tracks:
                if t not in track_names:
                    errs.append(f"{loc}: 정의되지 않은 세부 분류 {t}")
            pts = r["배점"].strip()
            src = ex["sources"].get(f"{area}|{subj}") or ex["sources"].get(f"{area}|*") or {}
            doms = []
            for uid in uids:
                if units[uid]["domain"] not in doms:
                    doms.append(units[uid]["domain"])
            items.append({
                "id": iid, "exam": ex["id"], "area": area, "subject": subj, "range": r["범위"].strip(),
                "set": r["세트"].strip(), "no": no, "points": int(pts) if pts else None, "answer": r["정답"].strip(),
                "type": r["유형"].strip(), "desc": r["내용"].strip(), "units": uids, "standards": stds,
                "tracks": tracks, "domains": doms, "note": r["비고"].strip(),
                "exam2028": any(subjects[units[u]["subject_id"]]["suneung_2028"] == "출제" for u in uids),
                "doc": f"exams/{folder(ex)}/{AREA_FILE[area]}#" + anchor({"subject": subj, "no": no}),
                "paper": src.get("paper", ""), "key": src.get("answer", ""),
            })
        # 배점 합계 검사
        mine = [it for it in items if it["exam"] == ex["id"]]
        groups = {}
        for it in mine:
            groups.setdefault((it["area"], it["subject"]), []).append(it)
        for (area, subj), its in groups.items():
            nos = sorted(i["no"] for i in its)
            if len(set(nos)) != len(nos):
                continue
            if any(i["points"] is None for i in its):
                continue
            total = sum(i["points"] for i in its)
            if area in COMMON:
                if subj == "공통":
                    continue
                common = groups.get((area, "공통"), [])
                if any(i["points"] is None for i in common):
                    continue
                total += sum(i["points"] for i in common)
            if total != FULL_MARK[area]:
                errs.append(f"{ex['items']}: {area} {subj} 배점 합계 {total} (만점 {FULL_MARK[area]})")
    if errs:
        return None, None, errs
    return exams, items, []


def attach(items, units, std_by_key):
    """단원·성취기준에 관련 기출 문항 id 목록을 붙인다."""
    for u in units.values():
        u["exams"] = []
    for s in std_by_key.values():
        s["exams"] = []
    for it in items:
        for uid in it["units"]:
            units[uid]["exams"].append(it["id"])
        for k in it["standards"]:
            std_by_key[k]["exams"].append(it["id"])


def item_label(it, exams_by_id, with_exam=True):
    ex = exams_by_id[it["exam"]]
    head = f"{ex['short']} " if with_exam else ""
    sub = it["subject"] if it["subject"] not in (it["area"], "공통") else ""
    if it["subject"] == "공통":
        sub = f"{it['area']} 공통"
    elif not sub:
        sub = it["area"]
    return f"{head}{sub} {it['no']}번"


def write_data(out, exams, items):
    (out / "data" / "exams.json").write_text(json.dumps([
        {k: e[k] for k in ("id", "name", "short", "kind", "year", "date", "curriculum", "form", "index", "excluded")}
        | {"folder": f"exams/{folder(e)}", "n_items": sum(1 for i in items if i["exam"] == e["id"])}
        for e in exams], ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "data" / "exam_items.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")


def _esc(s):
    return s.replace("<", "&lt;").replace(">", "&gt;").replace("|", "\\|").replace("\n", " ")


def render(out, exams, items, subjects, units, std_by_key, domain_info, rel, unit_link_fn):
    """exams/README.md, exams/<시험>/README.md, exams/<시험>/<영역>.md 작성."""
    exams_by_id = {e["id"]: e for e in exams}
    base = out / "exams"
    base.mkdir(exist_ok=True)
    dname = {d: v["name"] for d, v in domain_info.items()}

    def track_text(t):
        return t.split("/", 1)[1]

    # 시험별 문서
    for ex in exams:
        mine = [i for i in items if i["exam"] == ex["id"]]
        fdir = base / folder(ex)
        fdir.mkdir(exist_ok=True)
        for area in AREA_ORDER:
            its = [i for i in mine if i["area"] == area]
            if not its:
                continue
            fpath = f"exams/{folder(ex)}/{AREA_FILE[area]}"
            L = [f"# {ex['name']} — {area}\n",
                 f"> [{ex['short']} 전체](README.md) · [기출 분류 처음으로](../README.md) · {ex['curriculum']} 시험 · "
                 f"{ex['form']} 기준 · 문항 {len(its)}개\n",
                 "각 문항을 **2022 개정 교육과정** 기준으로 분류했습니다: 영역 › 세부 분류 › 과목·단원 › 성취기준. "
                 "문제 원문은 싣지 않으며, 과목마다 한국교육과정평가원 원본 문제지·정답표 링크를 달았습니다.\n"]
            subs = []
            for i in its:
                if i["subject"] not in subs:
                    subs.append(i["subject"])
            if len(subs) > 1:
                L.append("**과목**: " + " · ".join(f"[{s}](#{slug('s-' + s)})" for s in subs) + "\n")
            for s in subs:
                si = [i for i in its if i["subject"] == s]
                L.append(f"<a id=\"{slug('s-' + s)}\"></a>\n")
                title = f"{area} {s}" if s == "공통" else s
                L.append(f"## {title}\n")
                src = si[0]
                links = []
                if src["paper"]:
                    links.append(f"[문제지(평가원)]({src['paper']})")
                if src["key"]:
                    links.append(f"[정답표(평가원)]({src['key']})")
                pts = sum(i["points"] or 0 for i in si)
                L.append(" · ".join(links + [f"문항 {len(si)}개" + (f", 배점 합 {pts}점" if all(i['points'] for i in si) else "")]) + "\n")
                notes = sorted({i["note"].split(";")[0] for i in si if i["note"].startswith("2015 ")})
                if notes:
                    L.append("> " + " / ".join(notes) + "\n")
                L.append("| 번호 | 배점 | 정답 | 유형 | 핵심 내용 | 세부 분류 | 2022 과목 · 단원 | 성취기준 | 비고 |")
                L.append("|---|---|---|---|---|---|---|---|---|")
                cur_set = None
                for i in si:
                    if i["set"] and i["set"] != cur_set:
                        cur_set = i["set"]
                        L.append(f"| | | | | **{_esc(cur_set)}** | | | | |")
                    ul = "<br>".join(unit_link_fn(u, fpath) for u in i["units"])
                    sc = ", ".join(f"`{std_by_key[k]['code']}`" for k in i["standards"])
                    tr = "<br>".join(track_text(t) for t in i["tracks"])
                    note = i["note"]
                    if note.startswith("2015 "):
                        note = "; ".join(note.split("; ")[1:])
                    rng = f" _({i['range']})_" if i["range"] not in (i["subject"], "") and area in ("국어", "수학") else ""
                    L.append(f"| <a id=\"{anchor(i)}\"></a>{i['no']} | {i['points'] or ''} | {i['answer']} | {_esc(i['type'])}{rng} | "
                             f"{_esc(i['desc'])} | {tr} | {ul} | {sc} | {_esc(note)} |")
                L.append("")
            (base / folder(ex) / AREA_FILE[area]).write_text("\n".join(L), encoding="utf-8")

        # 시험 README
        L = [f"# {ex['name']} 문항 분류\n",
             f"> [기출 분류 처음으로](../README.md) · 시행 {ex['date']} · {ex['curriculum']} · {ex['form']} 기준 · "
             f"[평가원 문제·정답 공개 페이지]({ex['index']})\n",
             f"문항 {len(mine)}개를 2022 개정 교육과정 기준(영역 › 세부 분류 › 과목·단원 › 성취기준)으로 분류했습니다.\n"]
        L.append("| 영역 | 과목 | 문항 | 2028 수능 출제 과목 범위 |\n|---|---|---|---|")
        for area in AREA_ORDER:
            its = [i for i in mine if i["area"] == area]
            subs = []
            for i in its:
                if i["subject"] not in subs:
                    subs.append(i["subject"])
            for s in subs:
                si = [i for i in its if i["subject"] == s]
                n28 = sum(1 for i in si if i["exam2028"])
                L.append(f"| {area} | [{s}]({AREA_FILE[area]}#{slug('s-' + s)}) | {len(si)} | {n28} |")
        L.append("")
        L.append("'2028 수능 출제 과목 범위'는 분류된 단원이 2028학년도 수능 출제 과목(화법과 언어, 독서와 작문, 문학, 대수, 미적분Ⅰ, "
                 "확률과 통계, 영어Ⅰ·Ⅱ, 한국사1·2, 통합사회1·2, 통합과학1·2, 성공적인 직업 생활)에 속하는 문항 수입니다.\n")
        if ex.get("excluded"):
            L.append(f"> {ex['excluded']}\n")
        # 세부 분류별 문항 수
        L.append("## 세부 분류별 문항 수\n")
        L.append("| 영역 | 세부 분류 | 문항 |\n|---|---|---|")
        for d, info in domain_info.items():
            for t in info["tracks"]:
                n = sum(1 for i in mine if f"{d}/{t}" in i["tracks"])
                if n:
                    L.append(f"| {info['name']} | {t} | {n} |")
        L.append("")
        (fdir / "README.md").write_text("\n".join(L), encoding="utf-8")

    # 전체 README
    L = ["# 기출문제 분류\n",
         "> [저장소 처음으로](../README.md) · [기출 찾기(HTML)](../site/기출.html)\n",
         "수능과 모의고사 문항을 **2022 개정 교육과정** 기준으로 분류합니다. 문항마다 영역 › 세부 분류 › 과목·단원 › 성취기준을 붙여, "
         "교육과정 문서의 단원·성취기준에서 관련 기출을 찾아갈 수 있게 했습니다. 문제 원문은 싣지 않고 한국교육과정평가원 원본 링크를 답니다.\n",
         "## 수록 시험\n",
         "| 시험 | 시행일 | 교육과정 | 문항 |\n|---|---|---|---|"]
    for ex in exams:
        n = sum(1 for i in items if i["exam"] == ex["id"])
        L.append(f"| [{ex['name']}]({folder(ex)}/README.md) | {ex['date']} | {ex['curriculum']} | {n} |")
    L.append("")
    L.append("## 영역·세부 분류별 문항 수\n")
    L.append("| 영역 | 세부 분류 | " + " | ".join(e["short"] for e in exams) + " |")
    L.append("|---|---|" + "---|" * len(exams))
    for d, info in domain_info.items():
        for t in info["tracks"]:
            cnt = [sum(1 for i in items if i["exam"] == e["id"] and f"{d}/{t}" in i["tracks"]) for e in exams]
            if any(cnt):
                L.append(f"| {info['name']} | {t} | " + " | ".join(str(c) for c in cnt) + " |")
    L.append("")
    L.append("## 분류 방법\n")
    L.append("- **원본**: 시험마다 `exams/<시험>.csv` 한 파일에 한 줄이 한 문항입니다. 시험 정보와 원본 링크는 `exams/exams.json`에 있습니다.")
    L.append("- **열**: 영역, 과목(시험지의 과목), 범위(국어 독서·문학·화법·작문·언어·매체, 수학 수학Ⅰ·Ⅱ 등), 세트(지문 묶음), 번호, 배점, 정답, 유형, "
             "내용(핵심 내용 요약), 단원, 성취기준, 세부분류, 비고")
    L.append("- **단원**: `과목::단원`을 `;`로 나열합니다(예: `대수::수열`). 과목 이름만 쓰면 고등학교 과목으로 찾습니다.")
    L.append("- **성취기준**: 대괄호 없이 코드를 `;`로 나열합니다(예: `12대수03-04`). 적은 단원 안의 성취기준이어야 합니다.")
    L.append("- **세부 분류**: 비우면 단원의 세부 분류를 그대로 씁니다. 국어 '독서와 작문'처럼 한 단원이 여러 세부 분류(읽기·쓰기)에 걸치면 해당하는 것만 적습니다.")
    L.append("- **2015 → 2022 대응**: 2027학년도까지의 수능은 2015 개정 교육과정으로 출제되므로, 과목을 2022 개정 과목에 대응시켰습니다"
             "(예: 수학Ⅰ → 대수, 수학Ⅱ → 미적분Ⅰ, 미적분 → 미적분Ⅱ, 생활과 윤리 → 현대사회와 윤리, 물리학Ⅱ → 역학과 에너지·전자기와 양자). "
             "2022 교육과정에서 빠지거나 다른 과목으로 옮겨진 내용은 비고에 적었습니다.")
    L.append("- **검증**: `python3 scripts/build.py`가 단원·성취기준·세부 분류가 실제로 있는지, 성취기준이 적은 단원 안에 있는지, "
             "배점 합계가 만점과 맞는지 확인합니다.")
    L.append("- **새 시험 추가**: CSV를 하나 만들고 `exams/exams.json`에 시험 정보를 더한 뒤 빌드하면 문서·데이터·HTML에 모두 반영됩니다.")
    L.append("- **주의**: 핵심 내용과 분류는 이 저장소가 작성한 것입니다. 그림·도표로만 제시된 자료는 정답 선지로 시기·대상을 추정했으며, 비고에 표시했습니다.\n")
    (base / "README.md").write_text("\n".join(L), encoding="utf-8")


def unit_refs_md(ids, items_by_id, exams_by_id, from_file, rel):
    """단원·성취기준 문서에 넣을 기출 링크 문자열."""
    by_exam = {}
    for iid in ids:
        it = items_by_id[iid]
        by_exam.setdefault(it["exam"], []).append(it)
    parts = []
    for eid, its in by_exam.items():
        ex = exams_by_id[eid]
        links = []
        for i in its:
            path, _, anc = i["doc"].partition("#")
            links.append(f"[{item_label(i, exams_by_id, False)}]({rel(from_file, path, anc)})")
        parts.append(f"{ex['short']} " + ", ".join(links))
    return " / ".join(parts)


def compact_refs_md(its, exams_by_id, from_file, rel):
    """문항 목록을 '2027 수능 — 국어 공통 1·2·3 / 화법과 작문 39' 꼴의 링크 문자열로."""
    parts = []
    by_exam = {}
    for i in its:
        by_exam.setdefault(i["exam"], []).append(i)
    for eid, xs in by_exam.items():
        groups = {}
        for i in xs:
            lab = f"{i['area']} 공통" if i["subject"] == "공통" else i["subject"]
            groups.setdefault(lab, []).append(i)
        segs = []
        for lab, g in groups.items():
            nums = []
            for i in sorted(g, key=lambda x: x["no"]):
                path, _, anc = i["doc"].partition("#")
                nums.append(f"[{i['no']}]({rel(from_file, path, anc)})")
            segs.append(f"{lab} " + "·".join(nums))
        parts.append(f"{exams_by_id[eid]['short']} — " + " / ".join(segs))
    return "<br>".join(parts)
