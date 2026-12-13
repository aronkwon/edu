"""평가원 문제지 PDF → 문항별 그림·텍스트 (내 컴퓨터 전용).

PDF는 사용자가 평가원에서 직접 받아 exams/_원문/<시험 폴더>/pdf/ 에 둔다(파일 이름 무관, 첫 쪽으로 과목 판별).
    pip install pymupdf
    python3 scripts/crop_papers.py                # 모든 시험
    python3 scripts/crop_papers.py 2027-수능 --detect

exams/<시험 폴더>/crops.json (문항 좌표, 저장소에 포함)이 있으면 그 좌표대로 자르고,
없거나 --detect를 주면 레이아웃(2단, '1.' 번호, '[1~3]' 지문 머리)을 읽어 좌표를 만들어 저장한다.
좌표가 어긋난 문항은 crops.json의 숫자를 고친 뒤 다시 실행하면 된다.
결과: exams/_원문/<시험 폴더>/<영역>/<과목>-<번호>.png·.txt·.md (저장소 제외, 기출 찾기 HTML이 자동으로 읽음)
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exams as exm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DPI = 160
Q = re.compile(r"^(\d{1,2})\s*\.(?:\s|$)")
SEL_START = {"국어": 35, "수학": 23}  # 선택과목이 시작하는 번호
SET = re.compile(r"^\[\s*(\d{1,2})\s*[～~∼\-]\s*(\d{1,2})\s*\]")


def norm(s):
    return re.sub(r"[\s·ㆍ/_]", "", unicodedata.normalize("NFKC", s))


def identify(doc, ex, name=""):
    """파일 경로와 첫 쪽 글자로 영역·과목을 찾는다 → crops.json 키 ('국어', '사회탐구|경제' …)."""
    head = norm(name) + norm(doc[0].get_text()[:400])
    for area, subs in ex["subjects"].items():
        if norm(area + "영역") not in head:
            continue
        if area in exm.COMMON or subs == [area]:  # 국어·수학(공통+선택), 영어·한국사
            return area
        hit = sorted((s for s in subs if norm(s) in head), key=lambda s: -len(norm(s)))
        return f"{area}|{hit[0]}" if hit else None
    return None


def furniture(l, W, H):
    """쪽 번호(쪽 맨 위·아래의 숫자만 있는 줄), '단답형'·'5지선다형' 표시, 쪽 오른쪽 끝의 과목 띠."""
    return (l[4] in ("단답형", "5지선다형") or l[0] > W * .92
            or (re.fullmatch(r"\d{1,2}", l[4]) and (l[1] < H * .15 or l[3] > H * .9)))


def lines(page):
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            t = "".join(s["text"] for s in ln["spans"]).strip()
            if t and abs(ln["dir"][1]) < .5:  # 세로 글씨(쪽 옆 과목 표시)는 뺀다
                yield (*ln["bbox"], t, max(s["size"] for s in ln["spans"]))


def detect(doc, ex, key):
    """{이름: [[쪽, x0, y0, x1, y1], …]} — 이름은 '<과목>-<번호>' 또는 '<과목>-지문-<시작>-<끝>'."""
    area, _, subj = key.partition("|")
    subs = ex["subjects"][area]
    cur, last, boxes, started = subj or subs[0], None, {}, set()
    pages = []
    for page in doc:
        if page.get_text().lstrip().startswith("짝수형"):  # 홀수형만 (국어·수학 PDF는 홀·짝수형이 한 파일)
            break
        top = norm(page.get_text()[:300])
        pages.append((page, next((s for s in subs[1:] if norm(s) in top), None)))  # 선택과목 쪽 머리 '(과목)'
    for pno, (page, hdr) in enumerate(pages):
        W, H = page.rect.width, page.rect.height
        L = list(lines(page))
        if area in exm.COMMON:
            nums = {int(m[1]) for l in L if (m := SET.match(l[4]) or Q.match(l[4]))}
            if hdr:
                cur = hdr
            elif SEL_START[area] in nums and pno + 1 < len(pages) and pages[pno + 1][1]:
                cur = pages[pno + 1][1]  # 선택과목 첫 쪽은 과목 이름이 그림이라 다음 쪽 머리로 판단
        first = min([l[1] for l in L if SET.match(l[4]) or Q.match(l[4])] + [H * .2])
        head = max([l[3] for l in L if l[5] >= 14 and l[3] <= first] + [H * .06])   # 첫 문항 위의 큰 글씨(머리)까지 제외
        foot = min([l[1] for l in L if "저작권" in l[4] or l[1] > H * .955] + [H * .955])
        L = [l for l in L if head <= l[1] and l[3] <= foot and not furniture(l, W, H)]
        G = [tuple(i["bbox"]) for i in page.get_image_info()] + [  # 그림·표·그래프 (긴 세로줄은 단 구분선일 수 있어 뺀다)
            tuple(d["rect"]) for d in page.get_drawings() if d["rect"].width > 2 or d["rect"].height < H * .4]
        G = sorted(g for g in G if head <= g[1] and g[3] <= min(foot, H * .905))
        for c0, c1 in ((0, W / 2), (W / 2, W)):
            col = sorted((l for l in L if c0 - 5 <= l[0] < c1 - 20), key=lambda l: l[1])
            if not col:
                continue
            x0, x1 = min(l[0] for l in col), max(l[2] for l in col)
            g = [r for r in G if c0 - 5 <= r[0] and r[2] <= c1 + 5]
            top = col[0][1]
            bot = max(l[3] for l in col)
            for r in g:  # 단 끝에 이어지는 그림(그래프, 그림으로 된 선택지 등)까지
                if top <= r[1] <= bot + 50:
                    bot = max(bot, r[3])
            marks = []
            for l in col:
                if "확인사항" in norm(l[4]):  # 과목 문제지의 끝
                    marks.append((l[1], None))
                    continue
                m = SET.match(l[4]) or Q.match(l[4])
                if not m or l[0] > x0 + 15:
                    continue
                sl = exm.subj_slug(cur)
                name = f"{sl}-지문-{int(m[1]):02d}-{int(m[2]):02d}" if m.re is SET else f"{sl}-{int(m[1]):02d}"
                if name not in started:  # 보기 속 '1.' 같은 중복은 첫 것만
                    started.add(name)
                    marks.append((l[1], name))
                elif m.re is Q and int(m[1]) == 1:  # 1번이 다시 나오면 짝수형 시작
                    return boxes
            starts = [top] + [y for y, _ in marks]
            ends = [y - 3 for y, _ in marks] + [bot + 3]   # 다음 번호 바로 위까지
            for name, y0, y1 in zip([last] + [k for _, k in marks], starts, ends):
                if name and y1 - y0 > 6:
                    boxes.setdefault(name, []).append([pno] + [round(v, 1) for v in (x0 - 4, y0 - 4, x1 + 3, y1)])
            if marks:
                last = marks[-1][1]
    return boxes


def dump(crops):
    """사람이 고치기 쉽게: 문항 하나 = 한 줄 ("이름": [[쪽, x0, y0, x1, y1], …])."""
    j = lambda v: json.dumps(v, ensure_ascii=False)
    out = []
    for key, ent in sorted(crops.items()):
        rows = ",\n".join(f"    {j(n)}: {j(b)}" for n, b in sorted(ent["items"].items()))
        out.append(f'  {j(key)}: {{"pages": {ent["pages"]}, "items": {{\n{rows}\n  }}}}')
    return "{\n" + ",\n".join(out) + "\n}\n"


def crop(doc, parts, out):
    pix = [doc[p].get_pixmap(clip=pymupdf.Rect(r), dpi=DPI) for p, *r in parts]
    if len(pix) == 1:
        pix[0].save(out.with_suffix(".png"))
    else:  # 여러 단·쪽에 걸친 문항은 세로로 잇는다
        canvas = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, max(p.width for p in pix), sum(p.height for p in pix)), False)
        canvas.clear_with(255)
        y = 0
        for p in pix:
            p.set_origin(0, y)
            canvas.copy(p, p.irect)
            y += p.height
        canvas.save(out.with_suffix(".png"))
    out.with_suffix(".txt").write_text("\n".join(doc[p].get_text("text", clip=pymupdf.Rect(r)) for p, *r in parts).strip() + "\n",
                                       encoding="utf-8")


def preview(ex, local):
    """문항 파일(분류)과 원문을 잇는 미리보기 .md와 시험별 목록."""
    rows = []
    for f in sorted((ROOT / "exams" / ex["folder"]).rglob("*.md")):
        if f.name == "README.md":
            continue
        rel = f.relative_to(ROOT).as_posix()
        base = ROOT / exm.local_base(rel)
        if not base.with_suffix(".png").exists():
            continue
        m, _, _ = exm.parse_front(f.read_text(encoding="utf-8"))
        rng = exm.set_range(m.get("세트", ""))
        pas = ROOT / exm.passage_base(rel, rng, m["과목"]) if rng else None
        md = [f"# {ex['short']} {m['영역']} {m['과목']} {m['번호']}번\n",
              f"[분류·풀이 메모](../../../../{rel}) · {m.get('유형', '')} · {m.get('핵심내용', '')} · 성취기준 {', '.join(m.get('성취기준', [])) or '-'}\n"]
        if pas and pas.with_suffix(".png").exists():
            md.append(f"<details><summary>지문 {m['세트']}</summary>\n\n![지문]({pas.name}.png)\n</details>\n")
        md.append(f"![문항]({base.name}.png)\n")
        base.with_suffix(".md").write_text("\n".join(md), encoding="utf-8")
        rows.append(f"| {m['영역']} | {m['과목']} | [{m['번호']}]({base.relative_to(local).as_posix()}.md) | {m.get('핵심내용', '')} |")
    (local / "README.md").write_text(f"# {ex['name']} 원문 (내 컴퓨터 전용)\n\n| 영역 | 과목 | 번호 | 핵심 내용 |\n|---|---|---|---|\n"
                                     + "\n".join(rows) + "\n", encoding="utf-8")
    return len(rows)


def main(argv):
    redetect = "--detect" in argv
    pdf_dir = next((Path(argv[i + 1]) for i, a in enumerate(argv) if a == "--pdf"), None)
    want = [a for a in argv if not a.startswith("--") and (not pdf_dir or a != str(pdf_dir))]
    for ex in json.loads((ROOT / "exams" / "exams.json").read_text(encoding="utf-8")):
        if want and ex["id"] not in want:
            continue
        local = ROOT / exm.LOCAL / ex["folder"]
        src = pdf_dir or local / "pdf"
        pdfs = sorted(p for p in src.rglob("*.pdf") if not re.search("정답|대본|해설", p.name))  # 압축 푼 하위 폴더 포함
        if not pdfs:
            print(f"{ex['id']}: {pdf_dir or local / 'pdf'}에 PDF가 없습니다. 평가원에서 문제지를 받아 넣으세요.")
            continue
        cpath = ROOT / "exams" / ex["folder"] / "crops.json"
        crops = json.loads(cpath.read_text(encoding="utf-8")) if cpath.exists() else {}
        changed = False
        for pdf in pdfs:
            doc = pymupdf.open(pdf)
            key = identify(doc, ex, pdf.relative_to(src).as_posix())
            if not key:
                print(f"  - {pdf.relative_to(src)}: 분류 대상 과목이 아니라서 건너뜀")
                continue
            ent = crops.get(key)
            if redetect or not ent or ent.get("pages") != len(doc):
                ent = crops[key] = {"pages": len(doc), "items": detect(doc, ex, key)}
                changed = True
            out = local / exm.AREA_DIR[key.split("|")[0]]
            out.mkdir(parents=True, exist_ok=True)
            for name, parts in ent["items"].items():
                crop(doc, parts, out / name)
            print(f"  {pdf.name} → {key}: {len(ent['items'])}개")
        if changed:
            cpath.write_text(dump(crops), encoding="utf-8")
        n = preview(ex, local)
        total = sum(1 for f in (ROOT / "exams" / ex["folder"]).rglob("*.md") if f.name != "README.md")
        print(f"{ex['id']}: 원문 연결 {n}/{total}문항 → {local / 'README.md'}")


if __name__ == "__main__":
    main(sys.argv[1:])
