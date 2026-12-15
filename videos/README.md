# 강의 영상

세부 항목마다 강의 영상을 하나씩 만들어 YouTube에 올리고, 이 저장소에는 **영상 주소만** 둡니다.
주소가 들어간 세부 항목에는 노선도(전체·영역)와 기출 찾기, 영역 README에 `▶ 강의` 링크가 자동으로 붙습니다.

## 폴더

| 경로 | 내용 | 저장소 |
|---|---|---|
| `videos.csv` | 세부 항목 ID ↔ 제목·유튜브 주소·길이·상태 | 올림 (직접 관리) |
| `<세부항목ID>/강의.md` | 원고: 장면별 화면(html)과 단계별 내레이션 | 올림 (직접 관리) |
| `<세부항목ID>/자막.srt` | 한국어 자막 | 올림 (자동 생성) |
| `<세부항목ID>/업로드정보.md` | YouTube 제목·설명(차례·링크)·태그·설정 | 올림 (자동 생성) |
| `_업로드/<세부항목ID>/` | 영상 mp4, 썸네일 jpg | **올리지 않음** |

## 만들기

1. `videos/<세부항목ID>/강의.md` 를 씁니다. 형식은 [MATH.SEQ.SEQ/강의.md](MATH.SEQ.SEQ/강의.md) 머리 주석에 있습니다.
   - 번호 목록 한 줄이 한 단계이고, 화면에서 `data-s="n"` 인 부분이 n단계에 나타납니다.
   - 숫자·영문·기호는 `{표시|읽기}` 로 읽는 법을 적습니다. 예: `{aₙ|에이 엔}`. 빠뜨리면 검사에서 멈춥니다.
   - **수능 문제 원문(문장·그림·수식)은 싣지 않습니다.** 예시는 새로 만들고, 기출은 번호와 유형만 말합니다.
2. 검사와 정지 화면 확인

   ```bash
   python3 scripts/make_video.py MATH.SEQ.SEQ --check
   python3 scripts/make_video.py MATH.SEQ.SEQ --stills
   ```
3. 영상 만들기: `python3 scripts/make_video.py MATH.SEQ.SEQ`
   → `_업로드/` 에 mp4·썸네일, 이 폴더에 자막·업로드 정보, `videos.csv` 에 한 줄(상태 `제작`).
4. YouTube Studio에서 올리고(`업로드정보.md` 를 그대로 복사), 영상 주소를 `videos.csv` 의 `유튜브URL` 칸에 넣고
   `상태` 를 `공개`, `올린날` 을 적은 뒤 `python3 scripts/build.py`.

필요한 도구: ffmpeg, node(`puppeteer-core`, `@sparticuz/chromium`, `katex`), python `sherpa-onnx==1.12.40` 과
한국어 음성 모델 [vits-mimic3-ko_KO-kss_low](https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models).
경로는 `scripts/make_video.py` 맨 위의 환경변수로 바꿉니다.

## videos.csv

`세부항목,제목,유튜브URL,길이,상태,만든날,올린날`

- `유튜브URL` 은 `https://youtu.be/<ID>` 또는 `https://www.youtube.com/watch?v=<ID>`. 비어 있으면 링크를 달지 않습니다.
- 없는 세부 항목 ID나 잘못된 주소는 빌드에서 오류로 멈춥니다.
