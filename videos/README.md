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

1. `videos/<세부항목ID>/강의.md` 를 씁니다. 형식은 [MATH.SEQ.PATTERN/강의.md](MATH.SEQ.PATTERN/강의.md) 머리 주석에 있습니다.
   - 번호 목록 한 줄이 한 단계이고, 화면에서 `data-s="n"` 인 부분이 n단계에 나타납니다.
   - 숫자·영문·기호는 `{표시|읽기}` 로 읽는 법을 적습니다. 예: `{aₙ|에이 엔}`. 빠뜨리면 검사에서 멈춥니다.
   - **수능 문제 원문(문장·그림·수식)은 싣지 않습니다.** 예시는 새로 만들고, 기출은 번호와 유형만 말합니다.
2. 검사와 정지 화면 확인

   ```bash
   python3 scripts/make_video.py MATH.SEQ.PATTERN --check
   python3 scripts/make_video.py MATH.SEQ.PATTERN --stills
   ```
3. 영상 만들기: `python3 scripts/make_video.py MATH.SEQ.PATTERN`
   → `_업로드/` 에 mp4·썸네일·발음검사, 이 폴더에 자막·업로드 정보, `videos.csv` 에 한 줄(상태 `제작`).
   영상 파일 이름은 `<세부항목ID> <세부 항목 이름>.mp4` 로 늘 같고, 다시 만들면 이전 영상을 지우고 바꿉니다.
   썸네일과 자막도 `… 썸네일.jpg`, `… 자막.srt` 처럼 세부 항목 이름이 붙어 있어 올릴 때 다른 영상의 파일과 헷갈리지 않습니다.
   이미 올린 영상이 있으면 `videos.csv` 의 주소·길이는 그대로 두고 상태만 `새로 만듦` 으로 바꿉니다.
4. YouTube Studio에서 올리고(`업로드정보.md` 를 그대로 복사), 영상 주소를 `videos.csv` 의 `유튜브URL` 칸에 넣고
   `상태` 를 `공개`, `올린날` 을 적은 뒤 `python3 scripts/build.py`.

### 음성

- 음성 합성: [Supertonic 3](https://github.com/supertone-inc/supertonic) (Supertone, MIT 라이선스, 한국어 지원, CPU에서 실행).
  sherpa-onnx 릴리스 `tts-models` 의 `sherpa-onnx-supertonic-3-tts-int8-2026-05-11` 을 씁니다.
- 목소리: `강의.md` 머리말 `목소리: 여성1` (여성1~5, 남성1~5). `--voices` 로 10가지를 미리 들어 볼 수 있습니다.
- 발음 검사: 영상을 만들 때 음성을 한국어 음성 인식(`sherpa-onnx-zipformer-korean-2024-06-24`, 릴리스 `asr-models`)으로
  다시 받아써서 원고와 다른 문장을 `_업로드/<ID>/발음검사.txt` 에 적습니다. 오류율이 높은 문장부터 들어 보고,
  어색하면 원고의 `{표시|읽기}` 나 문장을 고칩니다. (음성 인식도 틀리므로 0%가 되지는 않습니다.)
- 건너뜀 방지: 음성 합성은 가끔 수식 읽기 같은 낱말을 건너뜁니다. 문장마다 바로 받아써 보고, 받아쓴 글이 원고의
  85%보다 짧으면 다른 시드로 다시 만들어 가장 온전한 것을 씁니다. 그래도 짧으면 발음검사에 `※ 건너뜀 의심` 으로
  표시되니 문장을 바꿔 쓰세요(예: 문장 끝의 '곱셈정리입니다' → '곱셈정리로 부르고, …').
- 내레이션에는 따옴표를 쓰지 않습니다(검사에서 멈춤). 화면 글자에는 써도 됩니다.
- 그래프: 화면 html 에 `<div class="plot" data-plot='{…}'>` 로 함수식을 적으면 그려집니다. 쓰는 법은
  `scripts/video/slide.html` 의 drawPlots 설명을 보세요.

필요한 도구: ffmpeg, node(`puppeteer-core`, `@sparticuz/chromium`, `katex`), python `sherpa-onnx`(1.12.40 이상).
모델 경로는 `scripts/make_video.py` 맨 위의 환경변수(`TTS_MODEL`, `ASR_MODEL`)로 바꿉니다.

## videos.csv

`세부항목,제목,유튜브URL,길이,상태,만든날,올린날`

- `유튜브URL` 은 `https://youtu.be/<ID>` 또는 `https://www.youtube.com/watch?v=<ID>`. 비어 있으면 링크를 달지 않습니다.
- 없는 세부 항목 ID나 잘못된 주소는 빌드에서 오류로 멈춥니다.

## 영상과 함께 보는 연습 문제

같은 세부 항목의 연습·변형 문항은 `problems/<세부항목ID>/`에 있습니다(직접 관리, 목록은 빌드가 생성).
영상 주소가 있는 세부 항목은 노선도·기출 찾기·영역 README에 `▶ 강의` 링크가, 영역 README와 연습 문제 페이지에는 `✏️ 연습문제` 링크가 나란히 붙습니다.
예) [problems/MATH.SEQ.PATTERN](../problems/MATH.SEQ.PATTERN/README.md) · [site/연습문제.html](../site/연습문제.html)
문항 작성 규칙은 [problems/README.md](../problems/README.md)에 있습니다.
