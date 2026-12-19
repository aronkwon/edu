"""연습 문제 관리 — 문항 하나 = 파일 하나.

    problems/<세부항목ID>/<번호>_<난이도>_<주제>.md   문항 파일: 머리말(--- 사이)에 분류, 본문에 문제·정답·풀이
    problems/<세부항목ID>/README.md                 (자동) 세부 항목별 문항 목록·정답·학습 순서
    problems/README.md                              (직접 관리) 작성 규칙
    data/problems.json                              (자동) 사이트·다른 문서가 쓰는 데이터

문항 파일 머리말의 키
    문항ID          세트 안에서 고유한 ID (예: SEQ-01). 사이트 앵커는 q-<문항ID>
    세부항목        data/tracks.json 의 세부 항목 ID (예: MATH.SEQ.PATTERN)
    난이도          기초 · 표준 · 준킬러 · 킬러
    유형            단답형 · 객관식 · 서술형
    정답            정답 (숫자도 따옴표로)
    성취기준        핵심으로 묻는 성취기준 코드. 그 세부 항목에 속해야 한다
    관련성취기준    함께 쓰이는 성취기준
    선수성취기준    막혔을 때 돌아갈 성취기준
    개념            자유 태그
    출처            자체 제작 등
    검산            정답을 확인한 근거 한 줄
"""
import collections
import html
import json
import re
from pathlib import Path

from exams import _unq  # 머리말 값 풀기(따옴표)만 빌려 쓴다

DIR = "problems"
KEYS = ["문항ID", "세부항목", "난이도", "유형", "정답", "성취기준", "관련성취기준", "선수성취기준",
        "개념", "출처", "검산"]
LIST_KEYS = {"성취기준", "관련성취기준", "선수성취기준", "개념"}
DIFF = {"기초": 1, "표준": 2, "준킬러": 3, "킬러": 4}
TYPES = {"단답형", "객관식", "서술형"}
REQUIRED_SECTIONS = ["문제", "정답", "풀이", "오답 포인트", "막혔을 때 돌아갈 곳"]

REPO_BLOB = "https://github.com/aronkwon/edu/blob/main/"


# ───────────── 머리말 ─────────────
def parse_front(text):
    """(meta, body, errors) — YAML의 단순한 부분집합만 읽는다."""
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
            meta[k] = [x.strip() for x in re.findall(r'"(?:[^"\\]|\\.)*"|[^,]+', inner) if x.strip()] if inner else []
            meta[k] = [_unq(x) for x in meta[k]]
        else:
            meta[k] = _unq(v)
    return meta, body, errs


def sections_of(body):
    """본문의 '## 제목' 별 내용 → {제목: 마크다운}"""
    out, cur, buf = collections.OrderedDict(), None, []
    for ln in body.split("\n"):
        m = re.match(r"^##\s+(.+?)\s*$", ln)
        if m:
            if cur is not None:
                out[cur] = "\n".join(buf).strip()
            cur, buf = m.group(1), []
            continue
        if cur is not None:
            buf.append(ln)
    if cur is not None:
        out[cur] = "\n".join(buf).strip()
    return out


def clean_code(c):
    return (c or "").strip().strip("[]").split("|")[0].strip()


# ───────────── 읽기·검사 ─────────────
def load(root, std_by_key, tracks):
    """(problems, errors) — problems는 정렬된 목록"""
    root = Path(root)
    base = root / DIR
    errs, probs, seen = [], [], {}
    if not base.exists():
        return probs, errs
    for folder in sorted(p for p in base.iterdir() if p.is_dir()):
        tid = folder.name
        if tid not in tracks:
            errs.append(f"{DIR}/{tid}: 없는 세부 항목 ID")
            continue
        for f in sorted(folder.glob("*.md")):
            if f.name.upper() == "README.MD" or f.name.startswith("_"):
                continue
            rel = f.relative_to(root).as_posix()
            meta, body, perrs = parse_front(f.read_text(encoding="utf-8"))
            for e in perrs:
                errs.append(f"{rel}: {e}")
            if meta is None:
                continue
            pid = (meta.get("문항ID") or "").strip()
            if not pid:
                errs.append(f"{rel}: 문항ID 없음")
                continue
            if pid in seen:
                errs.append(f"{rel}: 문항ID '{pid}' 가 {seen[pid]} 와 겹침")
                continue
            seen[pid] = rel
            if (meta.get("세부항목") or "").strip() != tid:
                errs.append(f"{rel}: 세부항목이 폴더 이름({tid})과 다름")
            diff = (meta.get("난이도") or "").strip()
            if diff not in DIFF:
                errs.append(f"{rel}: 난이도 '{diff}' (기초·표준·준킬러·킬러 중 하나)")
            typ = (meta.get("유형") or "").strip()
            if typ not in TYPES:
                errs.append(f"{rel}: 유형 '{typ}' (단답형·객관식·서술형 중 하나)")
            ans = (meta.get("정답") or "").strip()
            if not ans:
                errs.append(f"{rel}: 정답 없음")
            core = [clean_code(c) for c in meta.get("성취기준") or []]
            related = [clean_code(c) for c in meta.get("관련성취기준") or []]
            prereq = [clean_code(c) for c in meta.get("선수성취기준") or []]
            for label, codes in (("성취기준", core), ("관련성취기준", related), ("선수성취기준", prereq)):
                for c in codes:
                    k = f"[{c}]"
                    if k not in std_by_key:
                        errs.append(f"{rel}: {label} '{c}' 가 standards.json 에 없음")
            hit = [c for c in core if f"[{c}]" in std_by_key and tid in std_by_key[f"[{c}]"]["tracks"]]
            if not hit:
                errs.append(f"{rel}: 핵심 성취기준 중 {tid} 에 속하는 것이 없음")
            secs = sections_of(body)
            for s in REQUIRED_SECTIONS:
                if s not in secs:
                    errs.append(f"{rel}: '## {s}' 절 없음")
            title = ""
            for ln in body.split("\n"):
                if ln.startswith("# "):
                    title = ln[2:].strip()
                    break
            m = re.match(r"^(\d+)", f.stem)
            order = int(m.group(1)) if m else 999
            if not title:
                errs.append(f"{rel}: 제목(#) 없음")
            name = title[len(pid):].strip() if title.startswith(pid) else title
            probs.append({
                "id": pid, "track": tid, "order": order, "file": rel, "title": title, "name": name,
                "difficulty": diff, "type": typ, "answer": ans,
                "standards": core, "related": related, "prereqs": prereq,
                "concepts": [c.strip() for c in meta.get("개념") or [] if c.strip()],
                "source": (meta.get("출처") or "").strip(),
                "check": (meta.get("검산") or "").strip(),
                "sections": secs,
            })
    probs.sort(key=lambda p: (list(tracks).index(p["track"]), p["order"], p["id"]))
    return probs, errs


def group_by_track(probs):
    g = collections.OrderedDict()
    for p in probs:
        g.setdefault(p["track"], []).append(p)
    return g


# ───────────── 마크다운 → HTML (사이트용, 쓰는 문법만) ─────────────
def _fix_link(url, base_dir):
    if re.match(r"^[a-z]+://", url) or url.startswith("#"):
        return url
    path, _, frag = url.partition("#")
    target = (Path(base_dir) / path).as_posix()
    parts = []
    for seg in target.split("/"):
        if seg == "..":
            if parts:
                parts.pop()
        elif seg not in (".", ""):
            parts.append(seg)
    return REPO_BLOB + "/".join(parts) + (f"#{frag}" if frag else "")


def inline(s, base_dir=""):
    s = html.escape(s, quote=False)
    # 링크를 먼저 바꾼다. 링크 이름에 `코드`나 [대괄호]가 들어가도 되도록 한 단계 겹친 대괄호를 허용한다.
    s = re.sub(r"\[((?:[^\[\]]|\[[^\[\]]*\])*)\]\(([^)\s]+)\)",
               lambda m: f'<a href="{html.escape(_fix_link(m.group(2), base_dir), quote=True)}">{m.group(1)}</a>', s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return s


def md(text, base_dir=""):
    lines = text.split("\n")
    out, i = [], 0
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            i += 1
            continue
        if ln.lstrip().startswith("|"):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(lines[i].strip())
                i += 1
            cells = [[c.strip() for c in r.strip("|").split("|")] for r in rows if not re.fullmatch(r"\|[\s:|-]+\|", r)]
            if cells:
                head, body = cells[0], cells[1:]
                out.append("<table><thead><tr>" + "".join(f"<th>{inline(c, base_dir)}</th>" for c in head) + "</tr></thead><tbody>"
                           + "".join("<tr>" + "".join(f"<td>{inline(c, base_dir)}</td>" for c in r) + "</tr>" for r in body)
                           + "</tbody></table>")
            continue
        m = re.match(r"^(#{3,4})\s+(.*)$", ln)
        if m:
            lv = len(m.group(1))
            out.append(f"<h{lv}>{inline(m.group(2), base_dir)}</h{lv}>")
            i += 1
            continue
        if ln.lstrip().startswith("> "):
            buf = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                buf.append(lines[i].lstrip()[2:] if lines[i].lstrip().startswith("> ") else "")
                i += 1
            out.append("<blockquote>" + "".join(f"<p>{inline(b, base_dir)}</p>" for b in buf if b.strip()) + "</blockquote>")
            continue
        m = re.match(r"^(\s*)[-*]\s+(.*)$", ln)
        if m:
            items = []
            while i < len(lines) and re.match(r"^\s*[-*]\s+", lines[i]):
                items.append(re.sub(r"^\s*[-*]\s+", "", lines[i]))
                i += 1
                while i < len(lines) and re.match(r"^\s{2,}\S", lines[i]) and not re.match(r"^\s*[-*]\s+", lines[i]):
                    items[-1] += " " + lines[i].strip()   # 목록 항목의 이어지는 줄
                    i += 1
            out.append("<ul>" + "".join(f"<li>{inline(x, base_dir)}</li>" for x in items) + "</ul>")
            continue
        m = re.match(r"^(\s*)\d+\.\s+(.*)$", ln)
        if m:
            items = []
            while i < len(lines) and re.match(r"^\s*\d+\.\s+", lines[i]):
                items.append(re.sub(r"^\s*\d+\.\s+", "", lines[i]))
                i += 1
            out.append("<ol>" + "".join(f"<li>{inline(x, base_dir)}</li>" for x in items) + "</ol>")
            continue
        buf = []
        while i < len(lines) and lines[i].strip() and not re.match(r"^(#{3,4}\s|\s*[-*]\s|\s*\d+\.\s|>)", lines[i]) \
                and not lines[i].lstrip().startswith("|"):
            buf.append(lines[i].strip())
            i += 1
        if buf:
            out.append("<p>" + "<br>".join(inline(b, base_dir) for b in buf) + "</p>")
    return "".join(out)


# ───────────── 출력물 ─────────────
def write_data(out, probs):
    out = Path(out)
    (out / "data").mkdir(parents=True, exist_ok=True)
    payload = {
        "about": "세부 항목별 자체 제작 연습·변형 문항. 문항 하나 = 파일 하나. 작성 규칙: problems/README.md",
        "n_items": len(probs),
        "items": [{"id": p["id"], "track": p["track"], "order": p["order"], "file": p["file"], "title": p["title"], "name": p["name"],
                   "difficulty": p["difficulty"], "type": p["type"], "answer": p["answer"],
                   "standards": p["standards"], "related": p["related"], "prerequisites": p["prereqs"],
                   "concepts": p["concepts"], "source": p["source"], "check": p["check"]}
                  for p in probs],
    }
    (out / "data/problems.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")


def _depth(track):
    return "../../"


def render(out, probs, subjects, std_by_key, tracks, videos, domain_name):
    """세부 항목별 README.md (자동 생성)"""
    out = Path(out)
    for tid, items in group_by_track(probs).items():
        t = tracks[tid]
        folder = out / DIR / tid
        folder.mkdir(parents=True, exist_ok=True)
        f = f"{DIR}/{tid}/README.md"
        up = _depth(tid)
        sub_std = {c: s for c, s in std_by_key.items() if tid in s["tracks"]}
        L = [f"# 연습 문제 · {t['name']} `{tid}`\n"]
        L.append("> [연습 문제 전체](" + up + "README.md) · "
                 f"[{domain_name[t['domain']]} › {t['gname']}]({up}curriculum/{_dom_folder(t['domain'])}/README.md"
                 f"#{tid.lower().replace('.', '-')})"
                 + (f" · [▶ 강의 영상]({videos[tid]['url']})" if tid in videos else "")
                 + " · [사이트에서 풀기](" + up + "site/연습문제.html#q-" + tid.lower().replace(".", "-") + ")\n")
        L.append(f"자체 제작 연습·변형 문항 **{len(items)}문항**입니다. 기출(`exams/`)과 달리 문제·정답·풀이를 모두 싣습니다. "
                 "작성 규칙은 [problems/README.md](" + up + "README.md), 문항 파일은 이 폴더의 마크다운입니다.\n")
        n_diff = collections.Counter(p["difficulty"] for p in items)
        L.append("- 구성: " + " · ".join(f"{k} {n_diff[k]}" for k in DIFF if n_diff[k]))
        L.append("- 정답 포함: 모든 문항에 단계별 풀이·오답 포인트·선수 성취기준 링크")
        L.append("- 이 폴더의 README.md 는 `scripts/build.py` 가 만듭니다. 손으로 고치지 마세요.\n")

        L.append("## 문항 목록\n")
        L.append("권장 순서(기초 → 표준 → 준킬러)입니다. 문항 ID를 누르면 문제·풀이로 이동합니다.\n")
        L.append("| # | 문항ID | 문항 | 난이도 | 유형 | 핵심 개념 | 성취기준 | 정답 |\n|---|---|---|---|---|---|---|---|")
        for i, p in enumerate(items, 1):
            L.append(f"| {i} | [`{p['id']}`](#q-{p['id'].lower()}) | [{p['name']}]({Path(p['file']).name}) "
                     f"| {p['difficulty']} | {p['type']} | {', '.join(p['concepts']) or '-'} "
                     f"| {' '.join('`' + c + '`' for c in p['standards'])} | **{p['answer']}** |")
        L.append("")

        L.append("## 성취기준별 문항 수\n")
        L.append("| 성취기준 | 내용 | 문항 |\n|---|---|---|")
        for c, s in sub_std.items():
            mine = [p for p in items if c.strip("[]") in p["standards"]]
            if mine:
                L.append(f"| `{c}` | {s['content']} | {len(mine)} |")
        L.append("")

        L.append("## 정답과 검산 기록\n")
        L.append("정답을 낼 때 쓴 검산 근거입니다. 풀이를 읽기 전에 자기 계산과 비교해 보세요.\n")
        L.append("| 문항ID | 정답 | 검산 |\n|---|---|---|")
        for p in items:
            L.append(f"| `{p['id']}` | **{p['answer']}** | {p['check'] or '-'} |")
        L.append("")

        L.append("## 학습 순서 제안\n")
        for p in items:
            L.append(f"- <a id=\"q-{p['id'].lower()}\"></a>**{p['id']}** {p['name']} — {p['difficulty']}, "
                     f"`{'` `'.join(p['standards'])}`"
                     + (f" · 막히면 선수 `{'` `'.join(p['prereqs'])}`" if p["prereqs"] else ""))
        L.append("")
        L.append("---\n<sub>문항과 풀이는 이 저장소가 새로 만든 것이며 평가원·교과서 문항을 옮기지 않았습니다. "
                 "같은 발상을 묻는 기출은 각 문항의 '막혔을 때 돌아갈 곳'에 링크했습니다.</sub>\n")
        (out / f).write_text("\n".join(L), encoding="utf-8")


DOMAIN_FOLDER = {"BASE": "00_기초_통합교과", "KOR": "01_국어", "MATH": "02_수학", "ENG": "03_영어",
                 "KHIS": "04_한국사", "SOC": "05_사회탐구", "SCI": "06_과학탐구", "VOC": "07_직업탐구",
                 "FL": "08_제2외국어_한문"}


def _dom_folder(dom):
    return DOMAIN_FOLDER.get(dom, dom)


SITE_CSS = """
:root{--bg:#fff;--panel:#f7f8fa;--ink:#1a1e23;--ink2:#55606c;--ink3:#8b949e;--rule:#e1e5ea;--c:#f47230}
@media (prefers-color-scheme:dark){:root{--bg:#14171b;--panel:#1d2228;--ink:#e9edf1;--ink2:#a6afb9;--ink3:#77818c;--rule:#2b3138}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.65 "IBM Plex Sans KR",system-ui,-apple-system,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;word-break:keep-all}
.page{max-width:960px;margin:0 auto;padding:28px 22px 96px}
a{color:inherit;text-underline-offset:3px}
.crumb{font-size:14px;color:var(--ink2)}
h1{font-size:32px;line-height:1.25;margin:8px 0 6px}
h2{font-size:21px;margin:44px 0 8px}
h3{font-size:16px;margin:18px 0 6px}
.lead{color:var(--ink2);max-width:72ch}
.facts{display:flex;flex-wrap:wrap;gap:6px 20px;color:var(--ink2);font-size:14px;margin:10px 0 0}
.facts b{color:var(--ink)}
.ctrl{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0 4px}
.ctrl button{font:inherit;font-size:13px;padding:5px 12px;border-radius:999px;border:1px solid var(--rule);background:var(--bg);color:var(--ink2);cursor:pointer}
.ctrl button[aria-pressed=true]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.set{border-top:1px solid var(--rule);margin:36px 0 0;padding-top:18px}
.set>h2{margin:0 0 6px;display:flex;flex-wrap:wrap;gap:10px;align-items:baseline}
.set .video{font-size:13px;font-weight:600;padding:1px 9px;border-radius:9px;color:#fff;background:var(--c);text-decoration:none}
.q{border:1px solid var(--rule);border-radius:12px;padding:16px 18px;margin:16px 0;background:var(--panel)}
.qhead{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:4px}
.qhead h3{margin:0;font-size:17px}
.badge{font-size:12px;font-weight:700;padding:1px 8px;border-radius:8px;border:1px solid var(--rule);color:var(--ink2)}
.badge.기초{border-color:#9bd3a6;color:#2f7d43}
.badge.표준{border-color:#9bbcf0;color:#2559a8}
.badge.준킬러{border-color:#e2b46a;color:#8a5a00}
.badge.킬러{border-color:#e08a8a;color:#a32727}
@media (prefers-color-scheme:dark){.badge.기초{color:#8ed3a1}.badge.표준{color:#9cc0f5}.badge.준킬러{color:#e8c483}.badge.킬러{color:#ee9a9a}}
.std{font-size:12px;color:var(--ink3)}
.body p{margin:0 0 9px}
.body code{font-size:13px;background:var(--bg);border:1px solid var(--rule);border-radius:5px;padding:0 4px}
.body ul,.body ol{margin:4px 0 10px;padding-left:22px}
.body li{margin:2px 0}
.body blockquote{margin:6px 0 12px;padding:8px 12px;border-left:3px solid var(--c);background:var(--bg);color:var(--ink2);font-size:13.5px}
.body blockquote p{margin:2px 0}
.body table{border-collapse:collapse;margin:8px 0 12px;font-size:14px}
.body th,.body td{border:1px solid var(--rule);padding:4px 9px;text-align:left}
.body th{background:var(--bg);font-weight:600}
details{margin:10px 0 0;border-top:1px dashed var(--rule);padding-top:8px}
summary{cursor:pointer;font-weight:600;font-size:14px;color:var(--ink2)}
.ans{font-size:22px;font-weight:700}
footer{margin-top:56px;border-top:1px solid var(--rule);padding-top:14px;font-size:13px;color:var(--ink3)}
""".strip()


def render_site(root, probs, subjects, std_by_key, tracks, videos, domain_name):
    """site/연습문제.html — 문제·정답·풀이를 눌러 보는 한 페이지"""
    root = Path(root)
    groups = group_by_track(probs)
    body = ['<main class="page">',
            '<p class="crumb"><a href="index.html">전체 노선도</a> · <a href="기출.html">기출 찾기</a></p>',
            "<h1>연습 문제</h1>",
            '<p class="lead">세부 항목마다 새로 만든 연습·변형 문항입니다. 문항을 누르면 정답과 단계별 풀이, 오답 포인트, '
            "막혔을 때 돌아갈 선수 성취기준이 열립니다. 기출은 원문 대신 분류만 두지만, 이 문항들은 직접 만든 것이라 문제와 풀이를 함께 싣습니다.</p>",
            '<div class="facts">'
            f'<span>세부 항목 <b>{len(groups)}</b>개</span><span>문항 <b>{len(probs)}</b>개</span>'
            f'<span>정답·풀이 <b>{len(probs)}</b>개</span></div>',
            ('<div class="ctrl" role="group" aria-label="난이도 고르기">'
             '<button type="button" data-d="all" aria-pressed="true">전체</button>'
             + "".join(f'<button type="button" data-d="{d}" aria-pressed="false">{d}</button>' for d in DIFF)
             + "</div>") if probs else '<p class="lead">아직 문항이 없습니다. <code>problems/&lt;세부항목ID&gt;/</code> 에 문항 파일을 넣고 <code>python3 scripts/build.py</code>를 실행하세요. 작성 규칙은 <a href="' + REPO_BLOB + 'problems/README.md">problems/README.md</a>에 있습니다.</p>']
    for tid, items in groups.items():
        t = tracks[tid]
        anchor = tid.lower().replace(".", "-")
        body.append(f'<section class="set" id="q-{anchor}">')
        body.append(f'<h2>{t["gname"]} › {t["name"]} <span class="std">{tid}</span>'
                    + (f'<a class="video" href="{html.escape(videos[tid]["url"], quote=True)}" target="_blank" rel="noopener">▶ 강의'
                       + (f' {html.escape(videos[tid]["length"])}' if videos[tid].get("length") else "") + "</a>" if tid in videos else "")
                    + "</h2>")
        body.append(f'<p class="lead">{html.escape(t["desc"])}</p>')
        n_diff = collections.Counter(p["difficulty"] for p in items)
        body.append('<p class="std">문항 ' + str(len(items)) + "개 · " + " · ".join(f"{k} {n_diff[k]}" for k in DIFF if n_diff[k])
                    + f' · <a href="{REPO_BLOB}problems/{tid}/README.md" target="_blank" rel="noopener">폴더에서 보기</a></p>')
        for p in items:
            base = str(Path(p["file"]).parent)
            body.append(f'<article class="q" id="q-{p["id"].lower()}" data-d="{p["difficulty"]}">')
            body.append('<div class="qhead">'
                        f'<h3>{html.escape(p["id"])} {html.escape(p["name"])}</h3>'
                        f'<span class="badge {p["difficulty"]}">{p["difficulty"]}</span>'
                        f'<span class="badge">{p["type"]}</span>'
                        + "".join(f'<span class="std"><code>{c}</code></span>' for c in p["standards"])
                        + f'<a class="std" href="{REPO_BLOB}{p["file"]}" target="_blank" rel="noopener">원문 파일</a>'
                        + "</div>")
            body.append('<div class="body">')
            body.append(md(p["sections"].get("문제", ""), base))
            body.append("<details>")
            body.append('<summary>정답과 풀이 보기</summary>')
            body.append(f'<p class="ans">{html.escape(p["answer"])}</p>')
            body.append(md(p["sections"].get("풀이", ""), base))
            if p["sections"].get("검산"):
                body.append("<h4>검산</h4>" + md(p["sections"]["검산"], base))
            if p["sections"].get("오답 포인트"):
                body.append("<h4>오답 포인트</h4>" + md(p["sections"]["오답 포인트"], base))
            if p["sections"].get("막혔을 때 돌아갈 곳"):
                body.append("<h4>막혔을 때 돌아갈 곳</h4>" + md(p["sections"]["막혔을 때 돌아갈 곳"], base))
            for name, text in p["sections"].items():   # 그 밖의 절(다음 문제 안내 등)도 그대로 보여 준다
                if name in ("문제", "정답", "풀이", "검산", "오답 포인트", "막혔을 때 돌아갈 곳") or not text:
                    continue
                body.append(f"<h4>{html.escape(name)}</h4>" + md(text, base))
            body.append("</details></div></article>")
        body.append("</section>")
    body.append('<footer>문항·풀이는 이 저장소가 새로 만든 것입니다. 성취기준 원문은 교육부 고시 제2022-33호 및 별책, '
                '구조화 데이터는 <a href="https://github.com/greatsong/k-curriculum-2022">greatsong/k-curriculum-2022</a>(CC BY 4.0)에서 가져왔습니다.</footer>')
    body.append("</main>")
    js = """
document.querySelectorAll('.ctrl button').forEach(b=>b.addEventListener('click',()=>{
  const d=b.dataset.d;
  document.querySelectorAll('.ctrl button').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));
  document.querySelectorAll('article.q').forEach(q=>{
    const show = d==='all' || q.dataset.d===d;
    q.hidden = !show;
    const set=q.closest('section.set');
    if(set){ const any=[...set.querySelectorAll('article.q')].some(x=>!x.hidden); set.hidden=!any; }
  });
}));
"""
    html_text = ("<!doctype html><html lang=\"ko\"><head><meta charset=\"utf-8\">"
                 "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
                 "<title>연습 문제 — 교육과정 지도</title>"
                 '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@fontsource/ibm-plex-sans-kr@5.3.1/400.css">'
                 '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@fontsource/ibm-plex-sans-kr@5.3.1/700.css">'
                 f"<style>{SITE_CSS}</style></head><body>" + "".join(body) + f"<script>{js}</script></body></html>")
    (root / "site" / "연습문제.html").write_text(html_text, encoding="utf-8")
