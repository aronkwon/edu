#!/usr/bin/env python3
"""세부 항목 강의 영상 만들기.

    python3 scripts/make_video.py MATH.SEQ.PATTERN            # 영상·자막·썸네일·업로드 정보
    python3 scripts/make_video.py MATH.SEQ.PATTERN --check    # 원고 검사와 예상 길이만
    python3 scripts/make_video.py MATH.SEQ.PATTERN --stills   # 장면마다 마지막 단계 정지 화면만
    python3 scripts/make_video.py MATH.SEQ.PATTERN --voices   # 목소리 10가지 들어 보기(videos/_업로드/음성샘플/)

입력  videos/<ID>/강의.md      (원고: 장면별 화면 html + 단계별 내레이션)
출력  videos/<ID>/자막.srt, videos/<ID>/업로드정보.md, videos/videos.csv 한 줄   ← 저장소에 올림
      videos/_업로드/<ID>/<ID> <제목>.mp4, 썸네일.jpg                         ← 올리지 않음(.gitignore)

필요한 것(환경변수로 바꿀 수 있음)
  ffmpeg, node, pip sherpa-onnx(1.12.40 이상)
  VIDEO_NODE_MODULES  puppeteer-core, @sparticuz/chromium(또는 CHROME_PATH), katex 가 든 node_modules
  TTS_MODEL           음성 합성 모델 폴더: Supertonic 3 (Supertone, MIT 라이선스)
                      sherpa-onnx-supertonic-3-tts-int8-2026-05-11 (github.com/k2-fsa/sherpa-onnx 릴리스 tts-models)
  ASR_MODEL           (있으면) 발음 검사용 한국어 음성 인식 모델 sherpa-onnx-zipformer-korean-2024-06-24 (릴리스 asr-models)
  VIDEO_WORK          중간 파일 폴더(기본 ~/.cache/edu-video)

목소리는 강의.md 머리말의 `목소리: 여성1` 처럼 고릅니다(여성1~5, 남성1~5).
"""
import argparse, csv, datetime, hashlib, json, os, re, shutil, subprocess, sys, wave
from pathlib import Path
from urllib.parse import quote

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
VID = ROOT / "videos"
REPO_URL = "https://github.com/aronkwon/edu/blob/main/"
W, H, FPS, FADE = 1920, 1080, 30, 12
LEAD, GAP, TAIL, SCENE_TAIL = 0.35, 0.3, 0.7, 1.3   # 초: 단계 시작 뒤 말하기 전, 문장 사이, 단계 끝, 장면 끝
SPEED = 1.0      # 음성 빠르기(1이 기본). 낮을수록 천천히
STEPS = 10       # 음성 합성 단계 수(많을수록 깨끗하고 느림)
SEED = 7         # 같은 문장은 늘 같은 소리로
VOICES = {**{f"여성{i + 1}": i for i in range(5)}, **{f"남성{i + 1}": 5 + i for i in range(5)}}
DEFAULT_VOICE = "여성1"
HOME = Path.home()
NODE_MODULES = Path(os.environ.get("VIDEO_NODE_MODULES", HOME / "shot/node_modules"))
TTS_MODEL = Path(os.environ.get("TTS_MODEL", HOME / "tts2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11"))
ASR_MODEL = Path(os.environ.get("ASR_MODEL", HOME / "asr/sherpa-onnx-zipformer-korean-2024-06-24"))
WORK = Path(os.environ.get("VIDEO_WORK", HOME / ".cache/edu-video"))
CSV_HEAD = ["세부항목", "제목", "유튜브URL", "길이", "상태", "만든날", "올린날"]

PAIR = re.compile(r"\{([^{}|]*)\|([^{}]*)\}")
NEEDS_READING = re.compile(r"[ⅠⅡA-Za-z0-9ₙ₀-₉₊∑Σ=+×÷/^−√²³⁴⁵⁶⁷⁸⁹⁰¹ⁿˣ⁻⁺πθσ∫∞≤≥≠<>%!′]")


def shown(t): return PAIR.sub(r"\1", t)
def spoken(t): return PAIR.sub(r"\2", t)


def sentences(t):
    """{표시|읽기} 안은 자르지 않고 문장 끝(. ? !)에서 나눈다."""
    keep = []
    s = PAIR.sub(lambda m: keep.append(m.group(0)) or f"\x00{len(keep)-1}\x00", t)
    parts = [p for p in re.split(r"(?<=[.?!])\s+", s.strip()) if p]
    return [re.sub(r"\x00(\d+)\x00", lambda m: keep[int(m.group(1))], p) for p in parts]


# ---------------------------------------------------------------- 원고
def parse(path):
    s = path.read_text(encoding="utf-8")
    m = re.match(r"---\n(.*?)\n---\n", s, re.S)
    if not m:
        sys.exit(f"{path}: 머리말(---)이 없습니다")
    meta = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip().strip('"')
    body = re.sub(r"<!--.*?-->", "", s[m.end():], flags=re.S)
    scenes = []
    for part in re.split(r"^## ", body, flags=re.M)[1:]:
        title, _, rest = part.partition("\n")
        hm = re.search(r"```html\n(.*?)\n```", rest, re.S)
        html = hm.group(1) if hm else ""
        after = rest[hm.end():] if hm else rest
        steps = [x.group(1).strip() for x in re.finditer(r"^\d+\.\s+(.+)$", after, re.M)]
        scenes.append({"title": title.strip(), "html": html, "steps": steps})
    return meta, scenes


def check(scenes):
    errs = []
    for sc in scenes:
        if not sc["steps"]:
            errs.append(f"[{sc['title']}] 내레이션이 없습니다")
        for m in re.finditer(r"\\\((.*?)\\\)|\\\[(.*?)\\\]", sc["html"], re.S):
            if re.search(r"<[A-Za-z!/]", m.group(0)):
                errs.append(f"[{sc['title']}] 수식 안의 '<' 뒤에 글자가 오면 HTML 태그로 읽힘: \\lt 를 쓰세요 → {m.group(0)[:40]}")
        top = max([int(x) for x in re.findall(r'data-s="(\d+)"', sc["html"])] or [1])
        if top > len(sc["steps"]):
            errs.append(f"[{sc['title']}] 화면 단계 data-s={top} 인데 내레이션은 {len(sc['steps'])}단계")
        for j, t in enumerate(sc["steps"], 1):
            rest = PAIR.sub("", t)
            if "{" in rest or "}" in rest or "|" in rest:
                errs.append(f"[{sc['title']}] {j}: {{표시|읽기}} 짝이 맞지 않음")
            if re.search(r"['\"‘’“”]", spoken(t)):
                errs.append(f"[{sc['title']}] {j}: 내레이션의 따옴표는 빼세요(음성 합성이 낱말을 건너뛸 수 있음)")
            bad = sorted(set(NEEDS_READING.findall(spoken(t))))
            if bad:
                errs.append(f"[{sc['title']}] {j}: 읽는 법을 {{표시|읽기}}로 적어야 함 → {' '.join(bad)}")
    return errs


# ---------------------------------------------------------------- 정보
def track_info(tid):
    tr = json.loads((ROOT / "data/tracks.json").read_text(encoding="utf-8"))
    for d in tr["domains"]:
        for g in d["groups"]:
            for it in g["items"]:
                if it["id"] == tid:
                    return d, g, it
    sys.exit(f"{tid}: data/tracks.json 에 없는 세부 항목입니다")


def track_doc(tid):
    anchor = tid.lower().replace(".", "-")
    for f in sorted((ROOT / "curriculum").glob("*/README.md")):
        if f'<a id="{anchor}"></a>' in f.read_text(encoding="utf-8"):
            return f.relative_to(ROOT).as_posix() + "#" + anchor
    return ""


def exam_items(tid):
    rows = json.loads((ROOT / "data/exam_items.json").read_text(encoding="utf-8"))
    out = [r for r in rows if tid in r.get("tracks", [])]
    return sorted(out, key=lambda r: (-int(r["exam"][:4]) if r["exam"][:4].isdigit() else 0, r["subject"], r["no"]))


def url(rel):
    path, _, frag = rel.partition("#")
    return REPO_URL + quote(path) + (("#" + frag) if frag else "")


def ts(sec, srt=False):
    if srt:
        ms = int(round(sec * 1000))
        return f"{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}"
    s = int(sec)
    return f"{s//3600}:{s//60%60:02d}:{s%60:02d}" if s >= 3600 else f"{s//60}:{s%60:02d}"


# ---------------------------------------------------------------- 음성
_tts = None


def synth(text, cache, voice=DEFAULT_VOICE, seed=None):
    """Supertonic 3 으로 한국어 문장 하나를 읽는다. 같은 문장·목소리·설정은 cache 에서 다시 쓴다."""
    global _tts
    if voice not in VOICES:
        sys.exit(f"목소리 '{voice}' 는 없습니다. 고를 수 있는 것: {' '.join(VOICES)}")
    cache.mkdir(parents=True, exist_ok=True)
    seed = SEED if seed is None else seed
    h = hashlib.sha1(f"{TTS_MODEL.name}|{voice}|{STEPS}|{SPEED}|{seed}|{text}".encode()).hexdigest()[:16]
    f = cache / f"{h}.wav"
    if not f.exists():
        if _tts is None:
            import sherpa_onnx
            d = TTS_MODEL
            if not (d / "voice.bin").exists():
                sys.exit(f"음성 모델이 없습니다: {d}")
            m = lambda n: str(next(d.glob(n + "*.onnx")))
            cfg = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
                supertonic=sherpa_onnx.OfflineTtsSupertonicModelConfig(
                    duration_predictor=m("duration_predictor"), text_encoder=m("text_encoder"),
                    vector_estimator=m("vector_estimator"), vocoder=m("vocoder"), tts_json=str(d / "tts.json"),
                    unicode_indexer=str(d / "unicode_indexer.bin"), voice_style=str(d / "voice.bin")),
                num_threads=os.cpu_count() or 4))
            _tts = (sherpa_onnx, sherpa_onnx.OfflineTts(cfg))
        so, tts = _tts
        g = so.GenerationConfig()
        g.sid, g.speed, g.num_steps = VOICES[voice], SPEED, STEPS
        g.extra = {"lang": "ko", "seed": str(seed)}
        a = tts.generate(text, g)
        x = (np.clip(np.array(a.samples), -1, 1) * 32767).astype("<i2")
        tmp = f.with_suffix(".tmp")
        with wave.open(str(tmp), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(a.sample_rate); w.writeframes(x.tobytes())
        tmp.rename(f)
    with wave.open(str(f), "rb") as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
    # 앞뒤 무음 다듬기
    nz = np.nonzero(np.abs(x) > 300)[0]
    if len(nz):
        x = x[max(0, nz[0] - int(.03 * sr)): nz[-1] + int(.06 * sr)]
    return x, sr


# ---------------------------------------------------------------- 발음 검사
_asr = None


def asr_text(x, sr):
    """한국어 음성 인식으로 받아쓴 글. 모델이 없으면 None."""
    global _asr
    if _asr is None:
        if not (ASR_MODEL / "tokens.txt").exists():
            _asr = False
        else:
            import sherpa_onnx
            m = lambda n: str(next(ASR_MODEL.glob(n + "-*.int8.onnx")))
            _asr = sherpa_onnx.OfflineRecognizer.from_transducer(
                encoder=m("encoder"), decoder=m("decoder"), joiner=m("joiner"),
                tokens=str(ASR_MODEL / "tokens.txt"), num_threads=os.cpu_count() or 4)
    if _asr is False:
        return None
    st = _asr.create_stream()
    st.accept_waveform(sr, x.astype(np.float32) / 32768)
    _asr.decode_stream(st)
    return st.result.text.strip()


def synth_checked(text, cache, voice):
    """문장을 읽힌 뒤 받아써 보고, 빠진 글자가 많으면(받아쓴 길이가 원고의 85% 미만) 다른 시드로 다시 만들어
    가장 원고에 가까운 것을 쓴다. 음성 합성은 가끔 수식 읽기 같은 낱말을 건너뛴다."""
    ref = _norm_ko(text)
    best = None
    for seed in (SEED, 11, 23, 37):
        x, sr = synth(text, cache, voice, seed)
        hyp = asr_text(x, sr)
        if hyp is None:
            return x, sr, None
        h = _norm_ko(hyp)
        cand = (_cer(ref, h) / max(1, len(ref)), x, sr, hyp)
        if best is None or cand[0] < best[0]:
            best = cand
        if len(h) >= .85 * len(ref) or len(ref) < 8:
            break
    return best[1], best[2], best[3]


def _norm_ko(t):
    digits = "영일이삼사오육칠팔구"

    def sino(n):
        n = int(n)
        if n == 0:
            return "영"
        out = ""
        for v, u in ((10000, "만"), (1000, "천"), (100, "백"), (10, "십")):
            q, n = divmod(n, v)
            if q:
                out += (sino(q) if u == "만" else "" if q == 1 else digits[q]) + u
        return out + (digits[n] if n else "")
    letters = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "에이 비 씨 디 이 에프 지 에이치 아이 제이 케이 엘 엠 엔 오 피 큐 알 에스 티 유 브이 더블유 엑스 와이 지".split()))
    t = re.sub(r"\d+", lambda m: sino(m.group(0)), t)
    t = re.sub(r"[A-Za-z]", lambda m: letters[m.group(0).upper()], t)
    return re.sub(r"[^가-힣]", "", t)


def _cer(a, b):
    d = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        p, d[0] = d[0], i
        for j, cb in enumerate(b, 1):
            p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (ca != cb))
    return d[-1]


def check_audio(steps, sr, out):
    """만든 음성을 한국어 음성 인식으로 받아써서 원고와 다른 문장을 찾는다(동음이의어·숫자 표기 차이도 잡힘).
    받아쓴 글이 원고보다 크게 짧으면 낱말을 건너뛰었을 수 있으므로 '건너뜀 의심'으로 따로 표시한다."""
    rows, E, N = [], 0, 0
    for s_ in steps:
        for se in s_["sents"]:
            hyp = se.get("hyp")
            if hyp is None:
                hyp = asr_text(se["pcm"], sr)
            if hyp is None:
                print("발음 검사 건너뜀: 음성 인식 모델 없음", ASR_MODEL); return
            ref, h = _norm_ko(se["spoken"]), _norm_ko(hyp)
            e = _cer(ref, h); E += e; N += len(ref)
            skip = len(ref) >= 8 and len(h) < .8 * len(ref)
            rows.append((e / max(1, len(ref)), s_["t0"] + se["start"], se["spoken"], hyp, skip))
    rows.sort(key=lambda x: (not x[4], -x[0]))
    nskip = sum(r[4] for r in rows)
    lines = [f"전체 글자 오류율 {100 * E / max(1, N):.1f}% · 건너뜀 의심 {nskip}문장 "
             "(음성 인식도 틀리므로 0%가 되지는 않음. 건너뜀 의심과 오류율이 높은 문장부터 들어 보세요)", ""]
    for c, t, a, b, sk in rows:
        lines += [f"{100 * c:5.1f}%  {ts(t)}{'  ※ 건너뜀 의심' if sk else ''}", f"  원고: {a}", f"  인식: {b}", ""]
    out.write_text("\n".join(lines), encoding="utf-8")
    print(lines[0])
    for c, t, a, b, sk in rows[:5]:
        print(f"  {100 * c:4.0f}% {ts(t)}{' ※건너뜀' if sk else ''} 원고: {a}\n              인식: {b}")


def plan(scenes, cache, voice=DEFAULT_VOICE):
    """단계마다 문장 음성, 화면 길이(프레임 수), 자막 시각을 정한다."""
    t = 0.0
    sr = None
    steps = []
    for si, sc in enumerate(scenes):
        for st, line in enumerate(sc["steps"], 1):
            cur = LEAD
            sents = []
            for k, sent in enumerate(sentences(line)):
                x, sr, hyp = synth_checked(spoken(sent), cache, voice)
                if k:
                    cur += GAP
                sents.append({"shown": shown(sent), "spoken": spoken(sent), "hyp": hyp, "start": cur, "dur": len(x) / sr, "pcm": x})
                cur += len(x) / sr
            cur += SCENE_TAIL if st == len(sc["steps"]) else TAIL
            n = max(FADE + 1, round(cur * FPS))
            steps.append({"si": si, "st": st, "frames": n, "t0": t, "sents": sents})
            t += n / FPS
    return steps, sr, t


# ---------------------------------------------------------------- 화면
def render(job, wd):
    jf = wd / "job.json"
    jf.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
    env = dict(os.environ, NODE_PATH=str(NODE_MODULES))
    r = subprocess.run(["node", str(ROOT / "scripts/video/render_frames.js"), str(jf)], env=env)
    if r.returncode:
        sys.exit("화면 그리기 실패")


def page(wd):
    katex = NODE_MODULES / "katex/dist"
    if not katex.exists():
        sys.exit(f"katex 가 없습니다: {katex} (npm i katex)")
    t = (ROOT / "scripts/video/slide.html").read_text(encoding="utf-8")
    t = t.replace("{{KATEX}}", katex.as_uri()).replace("{{W}}", str(W)).replace("{{H}}", str(H))
    p = wd / "slide.html"
    p.write_text(t, encoding="utf-8")
    return str(p)


def scene_jobs(meta, scenes, crumb, tid):
    out = []
    for si, sc in enumerate(scenes):
        out.append({"crumb": crumb, "id": tid, "title": sc["title"], "html": sc["html"],
                    "cover": "titlecard" in sc["html"], "steps": len(sc["steps"]),
                    "foot": f"{si + 1} / {len(scenes)}", "right": meta.get("바닥글", "2022 개정 교육과정 · 수능 기출 연결")})
    return out


def thumb_job(meta, dom, grp):
    html = (f'<div class="thumbcard"><p class="kicker">{dom["name"]} › {grp["name"]}</p>'
            f'<h1>{meta.get("썸네일", "")}</h1><p class="sub">{meta.get("썸네일부제", "")}</p>'
            + (f'<p class="badge">{meta["썸네일배지"]}</p>' if meta.get("썸네일배지") else "") + "</div>")
    return {"crumb": "", "id": "", "title": "", "html": html, "cover": True, "steps": 1, "fade": 0,
            "name": "thumb", "foot": "", "right": ""}


def ff(args):
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)])
    if r.returncode:
        sys.exit("ffmpeg 실패: " + " ".join(map(str, args))[:300])


# ---------------------------------------------------------------- 자막·업로드 정보
def chunks(text, n=34):
    """자막 한 줄이 n자를 넘으면 비슷한 길이로 나눈다(쉼표 뒤를 먼저)."""
    if len(text) <= n:
        return [text]
    k = -(-len(text) // n)
    target = len(text) / k
    words, out, cur = text.split(" "), [], ""
    for w in words:
        fits_comma = w.endswith(",") and len(cur) + 1 + len(w) <= n
        if cur and len(out) < k - 1 and not fits_comma and (len(cur) + 1 + len(w) > n or
                                         (len(cur) >= target * .8 and cur.endswith(",")) or
                                         len(cur) + 1 + len(w) / 2 > target * 1.1):
            out.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    out.append(cur)
    return out


def write_srt(steps, path):
    lines, k = [], 0
    for s in steps:
        for se in s["sents"]:
            parts = chunks(se["shown"])
            total = sum(len(p) for p in parts)
            t = s["t0"] + se["start"]
            for p in parts:
                d = se["dur"] * len(p) / total
                k += 1
                lines += [str(k), f"{ts(t, True)} --> {ts(t + d, True)}", p, ""]
                t += d
    path.write_text("\n".join(lines), encoding="utf-8")


def write_upload(meta, scenes, steps, total, tid, dom, grp, item, mp4, out):
    starts = {}
    for s in steps:
        starts.setdefault(s["si"], s["t0"])
    chapters = [f"{ts(starts[i])} {sc['title']}" for i, sc in enumerate(scenes)]
    ex = exam_items(tid)
    doc = track_doc(tid)
    papers = sorted({e["paper"] for e in ex if e.get("paper")})
    desc = [meta.get("제목", item["name"]), "",
            f"{dom['name']} › {grp['name']} › {item['name']}. {item.get('desc') or ''}".strip(), "",
            "■ 차례"] + chapters + [""]
    if doc:
        desc += ["■ 이 세부 항목의 학년별 흐름과 성취기준", url(doc), ""]
    if ex:
        desc += ["■ 연결된 수능 문항(분류 정보)"]
        for e in ex:
            desc.append(f"{e['exam'][:4]} 수능 {e['area']} {e['subject']} {e['no']}번 · {e['desc']}: {url(e['doc'])}")
        desc.append("")
    if papers:
        desc += ["■ 문제지 원문(한국교육과정평가원)"] + papers + [""]
    desc += ["이 영상의 예시는 모두 새로 만든 것이며 수능 문제 원문을 싣지 않았습니다.",
             "내레이션은 AI 음성(Supertone의 공개 모델 Supertonic 3)으로 만들었습니다.", "",
             "#수능수학 #" + item["name"].replace(" ", "")]
    tags = [x.strip() for x in meta.get("태그", "").split(",") if x.strip()]
    title = meta.get("유튜브제목") or meta.get("제목") or item["name"]
    md = [f"# 업로드 정보 · {item['name']} `{tid}`", "",
          "`python3 scripts/make_video.py " + tid + "` 가 만든 파일입니다. 고칠 것은 `강의.md` 에서 고친 뒤 다시 만드세요.", "",
          f"- 영상 파일: `videos/_업로드/{tid}/{mp4.name}` (저장소에 올리지 않음)",
          f"- 썸네일: `videos/_업로드/{tid}/{mp4.stem} 썸네일.jpg` (1280×720)",
          f"- 자막: `videos/_업로드/{tid}/{mp4.stem} 자막.srt` (한국어, `videos/{tid}/자막.srt` 와 같음)",
          f"- 길이: {ts(total)}", "",
          f"## 제목 ({len(title)}자 / 최대 100자)", "", "```", title, "```", "",
          "## 설명", "", "```", *desc, "```", "",
          f"## 태그 ({sum(len(t) for t in tags) + 2 * len(tags)}자 / 최대 500자)", "", "```", ", ".join(tags), "```", "",
          "## YouTube Studio 설정", "",
          "| 항목 | 값 |", "|---|---|",
          "| 공개 범위 | 처음에는 일부 공개 → 확인 후 공개 |",
          "| 시청자층 | 아니요, 아동용이 아닙니다 |",
          "| 재생목록 | " + dom["name"] + " |",
          "| 카테고리 | 교육 |",
          "| 동영상 언어 · 자막 언어 | 한국어 |",
          f"| 자막 | 자막 › 추가 › 파일 업로드 › 타이밍 포함 › `{mp4.stem} 자막.srt` |",
          "| 변경되거나 합성된 콘텐츠 | 아니요 (실제 인물·사건처럼 보이는 합성이 아님. AI 음성은 설명란에 밝힘) |",
          "| 라이선스 | 표준 YouTube 라이선스 |",
          "| 퍼가기 허용 | 예 |", "",
          "올린 뒤 영상 주소를 `videos/videos.csv` 의 `유튜브URL` 칸에 넣고 빌드하면 세부 항목마다 강의 영상 링크가 붙습니다.", ""]
    out.write_text("\n".join(md), encoding="utf-8")


def update_csv(tid, title, total, made):
    f = VID / "videos.csv"
    rows = []
    if f.exists():
        with f.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
    row = next((r for r in rows if r["세부항목"] == tid), None)
    if row is None:
        row = {k: "" for k in CSV_HEAD}; row["세부항목"] = tid; rows.append(row)
    if row.get("유튜브URL"):
        row["상태"] = f"새로 만듦 {made} {ts(total)} (다시 올리면 주소·길이·올린날 바꾸기)"
    else:
        row["제목"], row["길이"], row["만든날"], row["상태"] = title, ts(total), made, "제작"
    rows.sort(key=lambda r: r["세부항목"])
    with f.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_HEAD, lineterminator="\n")
        w.writeheader(); w.writerows({k: r.get(k, "") for k in CSV_HEAD} for r in rows)


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("track")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--voices", action="store_true")
    a = ap.parse_args()
    tid = a.track
    src = VID / tid / "강의.md"
    meta, scenes = parse(src)
    if meta.get("세부항목") != tid:
        sys.exit(f"{src}: 머리말 세부항목이 {tid} 가 아닙니다")
    errs = check(scenes)
    if errs:
        print("\n".join(errs)); sys.exit(1)
    dom, grp, item = track_info(tid)
    crumb = f"{dom['name']} › {grp['name']} › {item['name']}"
    n_chars = sum(len(spoken(t)) for sc in scenes for t in sc["steps"])
    print(f"{tid} {item['name']}: 장면 {len(scenes)} · 단계 {sum(len(s['steps']) for s in scenes)} · 읽기 {n_chars}자")
    if a.check:
        return
    voice = meta.get("목소리", DEFAULT_VOICE)

    if a.voices:
        out = VID / "_업로드" / "음성샘플"; out.mkdir(parents=True, exist_ok=True)
        demo = [spoken(x) for x in sentences(scenes[min(3, len(scenes) - 1)]["steps"][0])][:2]
        for v in VOICES:
            pcm = []
            for t in demo:
                x, sr = synth(t, WORK / "voices", v); pcm += [x, np.zeros(int(.4 * sr), np.int16)]
            tmpw = WORK / "voices" / "tmp.wav"
            with wave.open(str(tmpw), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(np.concatenate(pcm).tobytes())
            ff(["-i", tmpw, "-c:a", "libmp3lame", "-q:a", "3", out / f"{v}.mp3"])
        print("목소리 샘플:", out); return

    wd = WORK / tid
    (wd / "tts").mkdir(parents=True, exist_ok=True)
    job = {"page": page(wd), "width": W, "height": H, "fade": FADE}

    if a.stills:
        out = wd / "stills"; shutil.rmtree(out, ignore_errors=True); out.mkdir()
        job.update(out=str(out), scenes=scene_jobs(meta, scenes, crumb, tid) + [thumb_job(meta, dom, grp)],
                   only=[[i, len(sc["steps"])] for i, sc in enumerate(scenes)] + [[len(scenes), 1]])
        for s in job["scenes"]:
            s["fade"] = 0
        render(job, wd)
        print("정지 화면:", out); return

    steps, sr, total = plan(scenes, wd / "tts", voice)
    print(f"목소리 {voice} · 길이 {ts(total)} ({total:.1f}초)")

    frames = wd / "frames"; shutil.rmtree(frames, ignore_errors=True); frames.mkdir()
    job.update(out=str(frames), scenes=scene_jobs(meta, scenes, crumb, tid) + [thumb_job(meta, dom, grp)])
    render(job, wd)

    parts = wd / "parts"; shutil.rmtree(parts, ignore_errors=True); parts.mkdir()
    lst = []
    for k, s in enumerate(steps):
        p = parts / f"{k:03d}.mp4"
        tmp = parts / f"{k:03d}.tmp.mp4"
        ff(["-framerate", FPS, "-i", frames / f"{s['si']}_{s['st']}_%02d.jpg",
            "-vf", "tpad=stop_mode=clone:stop_duration=600,format=yuv420p", "-frames:v", s["frames"],
            "-r", FPS, "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p", tmp])
        tmp.rename(p); lst.append(f"file '{p.as_posix()}'")
        print(f"\r장면 파일 {k + 1}/{len(steps)}", end="", flush=True)
    print()
    (wd / "list.txt").write_text("\n".join(lst) + "\n", encoding="utf-8")
    ff(["-f", "concat", "-safe", "0", "-i", wd / "list.txt", "-c", "copy", wd / "video.tmp.mp4"])

    audio = np.zeros(int(round(total * sr)) + sr, dtype=np.int16)
    for s in steps:
        for se in s["sents"]:
            i = int(round((s["t0"] + se["start"]) * sr))
            audio[i:i + len(se["pcm"])] = se["pcm"]
    audio = audio[:int(round(total * sr))]
    with wave.open(str(wd / "audio.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(audio.tobytes())

    outdir = VID / "_업로드" / tid; outdir.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^\w .\-]", "", f"{tid} {item['name']}").strip() + ".mp4"
    mp4 = outdir / name
    tmp = outdir / (name[:-4] + ".tmp.mp4")
    # 말소리 크기를 -16 LUFS(유튜브는 큰 소리만 줄이고 작은 소리는 키우지 않음)로 맞춘다
    ff(["-i", wd / "audio.wav", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", wd / "audio48.wav"])
    ff(["-i", wd / "video.tmp.mp4", "-i", wd / "audio48.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy",
        "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", tmp])
    # 이전 영상은 지우고 늘 같은 이름으로 둔다(버전 표시 없음). 열려 있어 지울 수 없으면 멈춘다.
    for old in list(outdir.glob("*.mp4")):
        if old == tmp:
            continue
        try:
            old.unlink()
        except PermissionError:
            tmp.unlink(missing_ok=True)
            sys.exit(f"이전 영상 '{old.name}' 이(가) 다른 프로그램에 열려 있어 지울 수 없습니다. 닫고 다시 실행하세요.")
    tmp.replace(mp4)
    # 올릴 때 다른 영상의 파일을 고르지 않도록 썸네일·자막 이름에 세부 항목을 넣는다
    base = name[:-4]
    (outdir / "썸네일.jpg").unlink(missing_ok=True)
    ff(["-i", frames / "thumb_1_00.jpg", "-vf", "scale=1280:720:flags=lanczos", "-q:v", "2", outdir / f"{base} 썸네일.jpg"])

    check_audio(steps, sr, outdir / "발음검사.txt")
    write_srt(steps, VID / tid / "자막.srt")
    shutil.copyfile(VID / tid / "자막.srt", outdir / f"{base} 자막.srt")
    write_upload(meta, scenes, steps, total, tid, dom, grp, item, mp4, VID / tid / "업로드정보.md")
    update_csv(tid, meta.get("유튜브제목") or item["name"], total, datetime.date.today().isoformat())
    print("완료:", mp4)


if __name__ == "__main__":
    main()
