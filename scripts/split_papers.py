"""평가원 문제지 PDF → 문항별 이미지·텍스트 (내 컴퓨터에서만 쓰는 도구).

    pip install pymupdf pillow
    python3 scripts/split_papers.py                 # exams.json의 모든 시험
    python3 scripts/split_papers.py 2027-수능 --debug

입력: exams/_원문/<시험 폴더>/pdf/*.pdf  (파일 이름은 상관없음, 첫 쪽 내용으로 과목을 알아냄)
출력: exams/_원문/<시험 폴더>/<영역>/<과목>-<번호>.png · .txt · .md
      지문 묶음은 <과목>-지문-<시작>-<끝>.png · .txt
이 폴더는 .gitignore로 저장소에서 빠집니다(문제지 저작권: 한국교육과정평가원·원저작자).
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

try:
    import pymupdf as fitz
except ImportError:  # 옛 이름
    import fitz
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exams as exm  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DPI = 170
Q_RE = re.compile(r"^(\d{1,2})\s*\.(?:\s|$)")
SET_RE = re.compile(r"^\[\s*(\d{1,2})\s*[～~∼\-]\s*(\d{1,2})\s*\]")
AREA_WORDS = {"국어": "국어 영역", "수학": "수학 영역", "영어": "영어 영역", "한국사": "한국사 영역",
              "사회탐구": "사회탐구 영역", "과학탐구": "과학탐구 영역", "직업탐구": "직업탐구 영역",
              "제2외국어/한문": "제2외국어/한문 영역"}


def norm(s):
    s = unicodedata.normalize("NFKC", s)  # Ⅰ → I 등
    return re.sub(r"[\s·ㆍ・]", "", s)


def page_lines(page):
    """[(x0, y0, x1, y1, text, max_size, bold)] — 한 줄씩."""
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            spans = [s for s in ln["spans"] if s["text"].strip()]
            if not spans:
                continue
            x0 = min(s["bbox"][0] for s in spans)
            y0 = min(s["bbox"][1] for s in spans)
            x1 = max(s["bbox"][2] for s in spans)
            y1 = max(s["bbox"][3] for s in spans)
            text = "".join(s["text"] for s in spans).strip()
            bold = any(("Bold" in s["font"]) or (s["flags"] & 16) for s in spans[:2])
            out.append((x0, y0, x1, y1, text, max(s["size"] for s in spans), bold))
    return out


def detect_subject(doc, ex):
    """PDF가 어느 영역(과 탐구·제2외국어라면 어느 과목)인지."""
    first = norm(doc[0].get_text())
    area = next((a for a, w in AREA_WORDS.items() if norm(w) in first), None)
    if not area:
        return None, None
    subs = ex["subjects"][area]
    if len(subs) == 1 or area in exm.COMMON:
        return area, None
    hits = [s for s in subs if norm(s) in first]
    hits.sort(key=lambda s: -len(norm(s)))  # '물리학Ⅱ'가 '물리학Ⅰ'보다 먼저 맞지 않도록 긴 이름 우선
    return area, (hits[0] if hits else None)


def page_subject(page_text, area, ex, current):
    """국어·수학: 선택과목 쪽의 머리에 과목 이름이 나온다."""
    if area not in exm.COMMON:
        return current
    head = norm(page_text[:400])
    for s in ex["subjects"][area][1:]:
        if norm(s) in head:
            return s
    return current


def layout(page, lines):
    W, H = page.rect.width, page.rect.height
    body = [l for l in lines if l[1] > H * 0.06 and l[3] < H * 0.965]
    # 머리(시험 이름·영역·쪽 번호): 위쪽 큰 글씨와 그 위
    top = min((l[1] for l in body if Q_RE.match(l[4]) or SET_RE.match(l[4])), default=H * 0.12)
    head_y = max([l[3] for l in lines if l[3] < top and (l[5] > 13 or l[1] < H * 0.1)], default=H * 0.08)
    foot_y = min([l[1] for l in lines if "저작권" in l[4] or (l[1] > H * 0.94 and re.fullmatch(r"\d+", l[4]))],
                 default=H * 0.965)
    mid = W / 2
    left = [l for l in body if l[2] <= mid + 8 and head_y <= l[1] < foot_y]
    right = [l for l in body if l[0] >= mid - 8 and head_y <= l[1] < foot_y]
    cols = []
    for c in (left, right):
        if c:
            cols.append((min(l[0] for l in c), max(l[2] for l in c), c))
    return head_y, foot_y, cols


def split_pdf(pdf, ex, out_dir, debug=False):
    doc = fitz.open(pdf)
    area, subj = detect_subject(doc, ex)
    if not area:
        print(f"  ? {pdf.name}: 영역을 알 수 없음 — 건너뜀")
        return {}
    cur = subj or ex["subjects"][area][0]
    pieces = {}   # key → [(page_no, rect)]
    order = []
    last = None
    for pno, page in enumerate(doc):
        lines = page_lines(page)
        cur = page_subject(page.get_text(), area, ex, cur)
        head_y, foot_y, cols = layout(page, lines)
        for cx0, cx1, cl in cols:
            ind = min(l[0] for l in cl)
            marks = []
            for l in sorted(cl, key=lambda l: l[1]):
                m = SET_RE.match(l[4])
                if m and l[0] < ind + 30:
                    marks.append((l[1], ("set", cur, int(m.group(1)), int(m.group(2)))))
                    continue
                m = Q_RE.match(l[4])
                if m and l[0] < ind + 14:
                    n = int(m.group(1))
                    marks.append((l[1], ("q", cur, n)))
            # 같은 번호가 연달아 나오면(보기 안의 '1.' 등) 첫 것만
            seen, clean = set(), []
            for y, k in marks:
                if k in seen:
                    continue
                seen.add(k)
                clean.append((y, k))
            ys = [head_y] + [y for y, _ in clean] + [foot_y]
            keys = [last] + [k for _, k in clean]
            for i, k in enumerate(keys):
                y0, y1 = ys[i], ys[i + 1]
                if k is None or y1 - y0 < 8:
                    continue
                # 이 구간에 글자가 있어야 한다
                if not any(y0 - 2 <= l[1] < y1 for l in cl):
                    continue
                rect = fitz.Rect(cx0 - 6, max(y0 - 4, head_y), cx1 + 6, y1 - 3)
                pieces.setdefault(k, []).append((pno, rect))
                if k not in order:
                    order.append(k)
            if clean:
                last = clean[-1][1]
    # 저장
    res = {}
    adir = out_dir / exm.AREA_DIR[area]
    adir.mkdir(parents=True, exist_ok=True)
    for k in order:
        imgs, texts = [], []
        for pno, rect in pieces[k]:
            pix = doc[pno].get_pixmap(clip=rect, dpi=DPI)
            imgs.append(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
            texts.append(doc[pno].get_text("text", clip=rect))
        w = max(i.width for i in imgs)
        canvas = Image.new("RGB", (w, sum(i.height for i in imgs) + 12 * (len(imgs) - 1)), "white")
        y = 0
        for im in imgs:
            canvas.paste(im, (0, y))
            y += im.height + 12
        if k[0] == "q":
            name = f"{exm.subj_slug(k[1])}-{k[2]:02d}"
        else:
            name = f"{exm.subj_slug(k[1])}-지문-{k[2]:02d}-{k[3]:02d}"
        canvas.save(adir / f"{name}.png", optimize=False)
        (adir / f"{name}.txt").write_text("\n".join(texts).strip() + "\n", encoding="utf-8")
        res[k] = name
    if debug:
        dbg = out_dir / "_debug"
        dbg.mkdir(exist_ok=True)
        for pno, page in enumerate(doc):
            for k, lst in pieces.items():
                for p, r in lst:
                    if p == pno:
                        color = (1, 0, 0) if k[0] == "q" else (0, 0, 1)
                        page.draw_rect(r, color=color, width=1.2)
                        page.insert_text((r.x0 + 2, r.y0 + 9), f"{k[1]} {k[2]}" + ("" if k[0] == "q" else f"~{k[3]}"),
                                         fontsize=8, color=color)
            page.get_pixmap(dpi=60).save(dbg / f"{pdf.stem}-p{pno + 1:02d}.png")
    res["_area"] = area
    return res


def write_previews(out_dir, ex, found):
    """원문 미리보기 .md (분류 파일과 이미지·텍스트를 한곳에서)."""
    for path in sorted((ROOT / "exams" / ex["folder"]).rglob("*.md")):
        if path.name == "README.md":
            continue
        meta, _, _ = exm.parse_front(path.read_text(encoding="utf-8"))
        if not meta:
            continue
        rel = path.relative_to(ROOT).as_posix()
        base = ROOT / exm.local_base(rel)
        if not base.with_suffix(".png").exists():
            continue
        rng = exm.set_range(meta.get("세트", ""))
        L = [f"# {ex['short']} {meta['영역']} {meta['과목']} {meta['번호']}번\n",
             f"[분류·풀이 메모](../../../../{rel}) · {meta.get('유형', '')} · {meta.get('핵심내용', '')}\n"]
        if rng:
            pb = ROOT / exm.passage_base(rel, rng, meta["과목"])
            if pb.with_suffix(".png").exists():
                L.append(f"<details><summary>지문 {meta.get('세트', '')}</summary>\n\n![지문]({pb.name}.png)\n\n</details>\n")
        L.append(f"![문항]({base.name}.png)\n")
        txt = base.with_suffix(".txt").read_text(encoding="utf-8")
        L.append("<details><summary>추출한 텍스트 (수식·그림은 빠질 수 있음)</summary>\n\n```text\n" + txt + "```\n\n</details>\n")
        base.with_suffix(".md").write_text("\n".join(L), encoding="utf-8")


def main(argv):
    debug = "--debug" in argv
    want = [a for a in argv if not a.startswith("--")]
    exams = json.loads((ROOT / "exams" / "exams.json").read_text(encoding="utf-8"))
    for ex in exams:
        if want and ex["id"] not in want:
            continue
        out_dir = ROOT / exm.LOCAL / ex["folder"]
        pdfs = sorted((out_dir / "pdf").glob("*.pdf"))
        if not pdfs:
            print(f"{ex['id']}: {out_dir / 'pdf'}에 PDF가 없음")
            continue
        print(f"{ex['id']}: PDF {len(pdfs)}개")
        found = {}
        for pdf in pdfs:
            r = split_pdf(pdf, ex, out_dir, debug)
            area = r.pop("_area", None)
            if area:
                qs = sorted({(k[1], k[2]) for k in r if k[0] == "q"}, key=lambda x: (x[0], x[1]))
                sets = sum(1 for k in r if k[0] == "set")
                print(f"  {pdf.name}: {area} — 문항 {len(qs)}개, 지문 {sets}개")
                found.update(r)
        # 분류 파일과 맞춰 보기
        missing = []
        for path in sorted((ROOT / "exams" / ex["folder"]).rglob("*.md")):
            if path.name == "README.md":
                continue
            rel = path.relative_to(ROOT).as_posix()
            if not (ROOT / exm.local_base(rel)).with_suffix(".png").exists():
                missing.append(rel)
        write_previews(out_dir, ex, found)
        print(f"  원문 그림이 없는 문항 {len(missing)}개" + (": " + ", ".join(Path(m).stem for m in missing[:20]) if missing else ""))


if __name__ == "__main__":
    main(sys.argv[1:])
