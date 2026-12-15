#!/usr/bin/env python3
"""세부 항목 강의 영상 만들기.

    python3 scripts/make_video.py MATH.SEQ.SEQ            # 영상·자막·썸네일·업로드 정보
    python3 scripts/make_video.py MATH.SEQ.SEQ --check    # 원고 검사와 예상 길이만
    python3 scripts/make_video.py MATH.SEQ.SEQ --stills   # 장면마다 마지막 단계 정지 화면만

입력  videos/<ID>/강의.md      (원고: 장면별 화면 html + 단계별 내레이션)
출력  videos/<ID>/자막.srt, videos/<ID>/업로드정보.md, videos/videos.csv 한 줄   ← 저장소에 올림
      videos/_업로드/<ID>/<ID> <제목>.mp4, 썸네일.jpg                         ← 올리지 않음(.gitignore)

필요한 것(환경변수로 바꿀 수 있음)
  ffmpeg, node
  VIDEO_NODE_MODULES  puppeteer-core, @sparticuz/chromium(또는 CHROME_PATH), katex 가 든 node_modules
  TTS_MODEL           sherpa-onnx 한국어 VITS 모델 폴더(vits-mimic3-ko_KO-kss_low), pip sherpa-onnx==1.12.40
  VIDEO_WORK          중간 파일 폴더(기본 ~/.cache/edu-video)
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
SPEED = 0.88   # 음성 빠르기(1이 기본). 낮을수록 천천히
HOME = Path.home()
NODE_MODULES = Path(os.environ.get("VIDEO_NODE_MODULES", HOME / "shot/node_modules"))
TTS_MODEL = Path(os.environ.get("TTS_MODEL", HOME / "tts/vits-mimic3-ko_KO-kss_low"))
WORK = Path(os.environ.get("VIDEO_WORK", HOME / ".cache/edu-video"))
CSV_HEAD = ["세부항목", "제목", "유튜브URL", "길이", "상태", "만든날", "올린날"]

PAIR = re.compile(r"\{([^{}|]*)\|([^{}]*)\}")
NEEDS_READING = re.compile(r"[A-Za-z0-9ₙ₀-₉₊∑Σ=+×÷/^−√]")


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
        top = max([int(x) for x in re.findall(r'data-s="(\d+)"', sc["html"])] or [1])
        if top > len(sc["steps"]):
            errs.append(f"[{sc['title']}] 화면 단계 data-s={top} 인데 내레이션은 {len(sc['steps'])}단계")
        for j, t in enumerate(sc["steps"], 1):
            rest = PAIR.sub("", t)
            if "{" in rest or "}" in rest or "|" in rest:
                errs.append(f"[{sc['title']}] {j}: {{표시|읽기}} 짝이 맞지 않음")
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


def synth(text, cache):
    global _tts
    h = hashlib.sha1(f"{TTS_MODEL.name}|{SPEED}|{text}".encode()).hexdigest()[:16]
    f = cache / f"{h}.wav"
    if not f.exists():
        if _tts is None:
            import sherpa_onnx
            d = TTS_MODEL
            onnx = next(d.glob("*.onnx"))
            cfg = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
                vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=str(onnx), lexicon="", tokens=str(d / "tokens.txt"),
                                                           data_dir=str(d / "espeak-ng-data")), num_threads=4))
            _tts = sherpa_onnx.OfflineTts(cfg)
        a = _tts.generate(text, sid=0, speed=SPEED)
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


def plan(scenes, cache):
    """단계마다 문장 음성, 화면 길이(프레임 수), 자막 시각을 정한다."""
    t = 0.0
    sr = None
    steps = []
    for si, sc in enumerate(scenes):
        for st, line in enumerate(sc["steps"], 1):
            cur = LEAD
            sents = []
            for k, sent in enumerate(sentences(line)):
                x, sr = synth(spoken(sent), cache)
                if k:
                    cur += GAP
                sents.append({"shown": shown(sent), "start": cur, "dur": len(x) / sr, "pcm": x})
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
             "내레이션은 AI 음성으로 만들었습니다.", "",
             "#수능수학 #" + item["name"].replace(" ", "")]
    tags = [x.strip() for x in meta.get("태그", "").split(",") if x.strip()]
    title = meta.get("유튜브제목") or meta.get("제목") or item["name"]
    md = [f"# 업로드 정보 · {item['name']} `{tid}`", "",
          "`python3 scripts/make_video.py " + tid + "` 가 만든 파일입니다. 고칠 것은 `강의.md` 에서 고친 뒤 다시 만드세요.", "",
          f"- 영상 파일: `videos/_업로드/{tid}/{mp4.name}` (저장소에 올리지 않음)",
          f"- 썸네일: `videos/_업로드/{tid}/썸네일.jpg` (1280×720)",
          f"- 자막: `videos/{tid}/자막.srt` (한국어)",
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
          "| 자막 | 자막 › 추가 › 파일 업로드 › 타이밍 포함 › 자막.srt |",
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
    row["제목"], row["길이"], row["만든날"] = title, ts(total), made
    if not row.get("유튜브URL"):
        row["상태"] = "제작"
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

    steps, sr, total = plan(scenes, wd / "tts")
    print(f"길이 {ts(total)} ({total:.1f}초)")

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
    ff(["-i", wd / "video.tmp.mp4", "-i", wd / "audio.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy",
        "-af", "aresample=48000", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-shortest", "-movflags", "+faststart", tmp])
    tmp.replace(mp4)
    ff(["-i", frames / "thumb_1_00.jpg", "-vf", "scale=1280:720:flags=lanczos", "-q:v", "2", outdir / "썸네일.jpg"])

    write_srt(steps, VID / tid / "자막.srt")
    write_upload(meta, scenes, steps, total, tid, dom, grp, item, mp4, VID / tid / "업로드정보.md")
    update_csv(tid, meta.get("유튜브제목") or item["name"], total, datetime.date.today().isoformat())
    print("완료:", mp4)


if __name__ == "__main__":
    main()
