#!/usr/bin/env python3
"""
성취기준별 학습 콘텐츠 파일의 뼈대를 만든다 (이미 있는 파일은 건드리지 않음).

예:
  python3 scripts/scaffold_content.py --subject "대수@고"
  python3 scripts/scaffold_content.py --domain MATH --exam-only
  python3 scripts/scaffold_content.py --code "[9수02-15]"
"""
import argparse
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def content_path(subject, code):
    f = Path(subject["file"])
    return Path("content") / f.parent.name / f.stem / (code.strip("[]").split("|")[0] + ".md")


def relpath(from_file, to_file):
    return os.path.relpath(ROOT / to_file, (ROOT / from_file).parent).replace(os.sep, "/")


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--subject", help='과목 ID (예: "대수@고")')
    g.add_argument("--domain", help="영역 ID (BASE KOR MATH ENG KHIS SOC SCI VOC FL ETC)")
    g.add_argument("--code", help='성취기준 코드 또는 key (예: "[9수02-15]")')
    ap.add_argument("--exam-only", action="store_true", help="2028 수능 출제·기반 과목만")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    subjects = {s["id"]: s for s in load("subjects.json")}
    domains = {d["id"]: d for d in load("domains.json")}
    stds = load("standards.json")
    by_key = {s["key"]: s for s in stds}
    tpl = (ROOT / "templates" / "학습콘텐츠_템플릿.md").read_text(encoding="utf-8")

    if a.subject:
        if a.subject not in subjects:
            raise SystemExit(f"과목 없음: {a.subject}  (예: 수학@중, 대수@고, 국어@초3-4)")
        targets = [s for s in stds if s["subject_id"] == a.subject]
    elif a.domain:
        targets = [s for s in stds if s["domain"] == a.domain]
    else:
        targets = [s for s in stds if s["key"] == a.code or s["code"] == a.code]
        if not targets:
            raise SystemExit(f"성취기준 없음: {a.code}")
    if a.exam_only:
        targets = [s for s in targets if s["suneung_2028"] in ("출제", "기반")]

    made = 0
    for s in targets:
        sub = subjects[s["subject_id"]]
        path = content_path(sub, s["code"])
        if (ROOT / path).exists():
            continue

        def link(k):
            t = by_key[k]
            tp = content_path(subjects[t["subject_id"]], t["code"])
            return f"- [ ] [`{t['code']}`]({relpath(path, tp)}) {t['content']}"

        text = tpl.format(
            code=s["code"], title=s["content"][:40].rstrip() + ("…" if len(s["content"]) > 40 else ""),
            subject=sub["name"], subject_id=sub["id"], unit=s["area"], domain=domains[sub["domain"]]["name"],
            stage=sub["stage"], typical_grade=s["typical_grade"], suneung_2028=s["suneung_2028"],
            prerequisites=json.dumps([by_key[k]["code"] for k in s["prerequisites"]], ensure_ascii=False),
            next=json.dumps([by_key[k]["code"] for k in s["dependents"]], ensure_ascii=False),
            content=s["content"], subject_link=relpath(path, sub["file"]),
            prereq_list="\n".join(link(k) for k in s["prerequisites"]) or "- (단원 수준 선수 학습은 과목 문서의 '선수 단원'을 참고)",
            next_list="\n".join(link(k) for k in s["dependents"]) or "- (과목 문서의 '후속 단원'을 참고)",
        )
        if not a.dry_run:
            (ROOT / path).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / path).write_text(text, encoding="utf-8")
        made += 1
        print(("(dry) " if a.dry_run else "") + str(path))
    print(f"{made}개 생성")


if __name__ == "__main__":
    main()
