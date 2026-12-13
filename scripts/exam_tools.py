"""문항 파일 ↔ CSV.

    python3 scripts/exam_tools.py import 표.csv     CSV 한 줄 = 문항 하나 → exams/<시험>/<영역>/<과목>-<번호>.md
                                                    이미 있는 파일은 머리말만 바꾸고 본문(풀이·메모)은 그대로 둔다
    python3 scripts/exam_tools.py export 표.csv     지금 문항 파일을 CSV 하나로 (빌드하면 data/exam_items.csv에도 생김)

CSV 열: 시험, 영역, 과목, 범위, 번호, 배점, 정답, 유형, 핵심내용, 세트, 성취기준, 관련성취기준, 단원, 세부분류, 개념, 비고
목록 칸(성취기준·관련성취기준·단원·세부분류·개념)은 ;로 나눈다. 엑셀에서 저장한 UTF-8(BOM) CSV도 읽는다.
"""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exams as exm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def cmd_import(path):
    exams = {e["id"]: e for e in json.loads((ROOT / "exams" / "exams.json").read_text(encoding="utf-8"))}
    n_new = n_upd = 0
    with open(path, encoding="utf-8-sig") as fp:
        for ln, r in enumerate(csv.DictReader(fp), 2):
            ex = exams.get(r["시험"].strip())
            if not ex:
                sys.exit(f"{path}:{ln}: exams.json에 없는 시험 '{r['시험']}'")
            meta = {}
            for k in exm.KEYS:
                v = (r.get(k) or "").strip()
                meta[k] = [x.strip() for x in v.split(";") if x.strip()] if k in exm.LIST_KEYS else v
            area, subj = meta["영역"], meta["과목"]
            if subj not in ex["subjects"].get(area, []):
                sys.exit(f"{path}:{ln}: exams.json의 {ex['id']}에 없는 영역·과목 {area}/{subj}")
            target = ROOT / exm.item_rel(ex["folder"], area, subj, int(meta["번호"]))
            if target.exists():
                n_upd += 1
            else:
                n_new += 1
            exm.write_item(target, meta, keep_body=True)
    print(f"새 문항 {n_new}개, 고친 문항 {n_upd}개. 이제 python3 scripts/build.py로 검증·생성하세요.")


def cmd_export(path):
    exams = json.loads((ROOT / "exams" / "exams.json").read_text(encoding="utf-8"))
    rows = []
    for ex in exams:
        for p in sorted((ROOT / "exams" / ex["folder"]).rglob("*.md")):
            if p.name == "README.md":
                continue
            meta, _, errs = exm.parse_front(p.read_text(encoding="utf-8"))
            if errs:
                sys.exit(f"{p}: {errs}")
            rows.append(meta)
    with open(path, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp, lineterminator="\n")
        w.writerow(exm.KEYS)
        for m in rows:
            w.writerow([";".join(m.get(k, [])) if k in exm.LIST_KEYS else m.get(k, "") for k in exm.KEYS])
    print(f"문항 {len(rows)}개 → {path}")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("import", "export"):
        sys.exit(__doc__)
    {"import": cmd_import, "export": cmd_export}[sys.argv[1]](sys.argv[2])
