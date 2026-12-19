#!/usr/bin/env python3
"""
생성물 검사: ID 고유성, 참조 무결성, 순환, 파일 존재, 마크다운 내부 링크·앵커.
실패하면 종료 코드 1.
"""
import collections
import csv
import json
import re
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
errors = []


def load(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def err(msg):
    errors.append(msg)


def has_cycle(nodes, edges):
    indeg = collections.Counter()
    g = collections.defaultdict(list)
    for a, b in edges:
        g[a].append(b)
        indeg[b] += 1
    q = [n for n in nodes if indeg[n] == 0]
    seen = 0
    while q:
        n = q.pop()
        seen += 1
        for m in g[n]:
            indeg[m] -= 1
            if indeg[m] == 0:
                q.append(m)
    return seen != len(nodes)


def main():
    domains = load("domains.json")
    subjects = load("subjects.json")
    units = load("units.json")
    stds = load("standards.json")
    stats = load("stats.json")

    S = {s["id"]: s for s in subjects}
    U = {u["id"]: u for u in units}
    K = {s["key"]: s for s in stds}
    for name, lst, key in (("과목", subjects, "id"), ("단원", units, "id"), ("성취기준", stds, "key")):
        dup = [k for k, v in collections.Counter(x[key] for x in lst).items() if v > 1]
        if dup:
            err(f"{name} ID 중복: {dup[:5]}")
    if (len(subjects), len(units), len(stds)) != (stats["subjects"], stats["units"], stats["standards"]):
        err("stats.json 개수 불일치")

    for d in domains:
        for sid in d["subjects"]:
            if sid not in S:
                err(f"영역 {d['id']}의 과목 없음: {sid}")
    for s in subjects:
        for p in s["prerequisites"] + s["next"]:
            if p["id"] not in S:
                err(f"과목 관계 대상 없음: {s['id']} -> {p['id']}")
        for u in s["units"]:
            if u not in U or U[u]["subject_id"] != s["id"]:
                err(f"과목 단원 불일치: {s['id']} / {u}")
        if not (ROOT / s["file"]).exists():
            err(f"과목 문서 없음: {s['file']}")
    for u in units:
        for p in u["prerequisites"] + u["next"]:
            if p not in U:
                err(f"단원 관계 대상 없음: {u['id']} -> {p}")
        for k in u["standards"]:
            if k not in K or K[k]["unit_id"] != u["id"]:
                err(f"단원 성취기준 불일치: {u['id']} / {k}")
    for s in stds:
        if s["subject_id"] not in S or s["unit_id"] not in U:
            err(f"성취기준 소속 없음: {s['key']}")
        for p in s["prerequisites"] + s["dependents"]:
            if p not in K:
                err(f"성취기준 관계 대상 없음: {s['key']} -> {p}")
        if not s["content"].strip():
            err(f"성취기준 본문 비어 있음: {s['key']}")

    ids = {"subject": set(S), "unit": set(U), "standard": set(K)}
    edges = collections.defaultdict(list)
    with open(ROOT / "data" / "edges.csv", encoding="utf-8-sig") as fp:
        for r in csv.DictReader(fp):
            if r["from"] not in ids[r["level"]] or r["to"] not in ids[r["level"]]:
                err(f"edges.csv 대상 없음: {r}")
            if r["type"] != "link":
                edges[r["level"]].append((r["from"], r["to"]))
    for lv, e in edges.items():
        if has_cycle(ids[lv], e):
            err(f"{lv} 관계에 순환 있음")

    # 노선도 HTML
    for d in domains:
        if not (ROOT / "site" / f"{d['folder']}.html").exists():
            err(f"노선도 HTML 없음: site/{d['folder']}.html")
    if not (ROOT / "site" / "index.html").exists():
        err("노선도 HTML 없음: site/index.html")

    # 기출 분류
    items_path = ROOT / "data" / "exam_items.json"
    if items_path.exists():
        items = json.loads(items_path.read_text(encoding="utf-8"))
        unit_ids = {u["id"] for u in units}
        std_keys = {s["key"] for s in stds}
        for it in items:
            for u in it["units"]:
                if u not in unit_ids:
                    err(f"기출 {it['id']}: 없는 단원 {u}")
            for k in it["standards"]:
                if k not in std_keys:
                    err(f"기출 {it['id']}: 없는 성취기준 {k}")
            if not it["tracks"]:
                err(f"기출 {it['id']}: 세부 분류 없음")
        if not (ROOT / "site" / "기출.html").exists():
            err("기출 HTML 없음: site/기출.html")

    # 연습 문제
    prob_path = ROOT / "data" / "problems.json"
    if prob_path.exists():
        pdata = json.loads(prob_path.read_text(encoding="utf-8"))
        std_keys = {s["key"] for s in stds}
        track_ids = {it["id"] for g in domains for gg in g["tracks"] for it in gg["items"]}
        seen_pid = set()
        for it in pdata["items"]:
            pid = it["id"]
            if pid in seen_pid:
                err(f"연습 문제 ID 중복: {pid}")
            seen_pid.add(pid)
            if it["track"] not in track_ids:
                err(f"연습 문제 {pid}: 없는 세부 항목 {it['track']}")
            for c in it["standards"] + it["related"] + it["prerequisites"]:
                if f"[{c}]" not in std_keys:
                    err(f"연습 문제 {pid}: 없는 성취기준 {c}")
            if not it["answer"]:
                err(f"연습 문제 {pid}: 정답 없음")
            if not (ROOT / it["file"]).exists():
                err(f"연습 문제 {pid}: 파일 없음 {it['file']}")
        if pdata.get("n_items") != len(pdata["items"]):
            err("data/problems.json: n_items 불일치")
        on_disk = [p for p in (ROOT / "problems").glob("*/*.md") if p.name.upper() != "README.MD"]
        if len(on_disk) != len(pdata["items"]):
            err(f"data/problems.json: 문항 {len(pdata['items'])}개, problems/ 파일 {len(on_disk)}개 — 빌드를 다시 실행하세요")
        for tid in {it["track"] for it in pdata["items"]}:
            if not (ROOT / "problems" / tid / "README.md").exists():
                err(f"연습 문제 목록 없음: problems/{tid}/README.md")
        if not (ROOT / "site" / "연습문제.html").exists():
            err("연습 문제 HTML 없음: site/연습문제.html")

    # 마크다운 링크·앵커
    anchors = {}
    md_files = [p for p in ROOT.rglob("*.md") if not {"node_modules", "source", "templates"} & set(p.parts)]
    for p in md_files:
        anchors[p.resolve()] = set(re.findall(r'<a id="([^"]+)"></a>', p.read_text(encoding="utf-8")))
    n_links = 0
    pending = 0
    for p in md_files:
        txt = p.read_text(encoding="utf-8")
        txt = re.sub(r"```.*?```", "", txt, flags=re.S)
        for m in re.finditer(r"\]\(([^)\s]+)\)", txt):
            target = m.group(1)
            if re.match(r"^[a-z]+://", target) or target.startswith("mailto:"):
                continue
            n_links += 1
            path, _, anchor = target.partition("#")
            dest = (p.parent / urllib.parse.unquote(path)).resolve() if path else p.resolve()
            if not dest.exists():
                # 콘텐츠끼리의 링크는 상대 파일이 아직 작성되지 않았을 수 있다(작성되면 자동으로 살아남)
                if "content" in p.relative_to(ROOT).parts and "content" in dest.relative_to(ROOT).parts:
                    pending += 1
                    continue
                err(f"깨진 링크: {p.relative_to(ROOT)} -> {target}")
                continue
            if anchor and dest.suffix == ".md" and anchor.startswith(("unit-", "q-", "s-")) and anchor not in anchors.get(dest, set()):
                err(f"없는 앵커: {p.relative_to(ROOT)} -> {target}")

    if errors:
        print("\n".join("ERROR " + e for e in errors[:50]))
        print(f"오류 {len(errors)}건")
        sys.exit(1)
    print(f"OK: 과목 {len(subjects)} · 단원 {len(units)} · 성취기준 {len(stds)} · "
          f"관계 {sum(len(v) for v in edges.values())} · "
          f"연습 문제 {len(pdata['items']) if prob_path.exists() else 0} · "
          f"문서 {len(md_files)} · 내부 링크 {n_links}"
          + (f" (아직 작성 전인 콘텐츠로의 링크 {pending}개)" if pending else ""))


if __name__ == "__main__":
    main()
