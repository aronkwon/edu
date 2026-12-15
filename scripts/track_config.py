"""
세부 분류 체계: 영역 > 세부 분류 > 세부 항목  (사람이 직접 관리하는 부분)

- TAXONOMY : 세부 분류·세부 항목 목록. 세부 항목 ID(예: KOR.READ.INFER)는 교육과정이 바뀌어도 그대로 둔다.
             이름과 설명은 고쳐도 되지만, ID를 바꾸거나 지우면 기출 문항 연결이 끊긴다.
             ID 세 마디(영역.세부 분류.세부 항목)는 서로 달라야 한다(예: MATH.SEQ.SEQ 처럼 겹치면 빌드 오류).
             어쩔 수 없이 ID를 바꿨으면 RENAMED 에 '옛 ID: 새 ID' 를 남긴다(옛 ID를 쓰면 새 ID를 알려 줌).
             없어진 내용은 지우지 말고 '| 2022 개정에 없음'처럼 설명에 남긴다.
- MAPS     : 교육과정 판마다 '성취기준 → 세부 항목' 대응 규칙. 새 교육과정이 나오면 판을 하나 더 만든다.
             규칙은 (단원 범위, 정하는 법) 목록이고 위에서부터 처음 맞는 범위를 쓴다.
               단원 범위   : '과목ID::단원이름'에 대한 정규식
               정하는 법   : 세부 항목 ID(들) / {단원이름: ID} / [(성취기준 내용 정규식, ID(들)), ..., (None, 기본 ID)]
             OVERRIDES[판]는 성취기준 코드별로 직접 정한 값(규칙보다 우선).
결과 대응표: data/track_map_<판>.csv (빌드할 때 생성)
"""
import re

# 바뀐 세부 항목 ID (옛 ID → 새 ID)
RENAMED = {
    "MATH.SEQ.SEQ": "MATH.SEQ.PATTERN",  # 2026-12-15: 세부 분류 코드와 겹쳐 구분이 어려움
}

TAXONOMY = """
BASE 초1-2 통합교과
  LIFE 바른 생활 | 생활 습관, 관계, 공동체 실천
    HABIT 나와 생활 습관
    REL 관계와 공동체
    ECO 생태와 지속가능한 삶
  EXPL 슬기로운 생활 | 사람·사회·자연 탐색
    SOC 사람과 사회 탐색
    NAT 자연과 계절 탐색
    INQ 탐구와 표현
KOR 국어
  TALK 화법 | 듣기·말하기 → 화법과 언어
    CONV 대화·공감·갈등 조정
    LISTEN 듣기: 내용 파악·추론·평가
    PRES 발표·연설
    DISC 토의·토론
    NEGO 면담·협상
    ATT 화법의 원리·태도·담화 관습
  READ 독서 | 읽기 → 독서와 작문
    BASIC 읽기 기초·유창성
    LIT 사실적 읽기·요약
    INFER 추론적 읽기
    CRIT 비판적 읽기·평가
    SYN 주제 통합적 읽기
    FIELD 분야별 글 읽기 | 인문·예술, 사회·문화, 과학·기술
    ATT 독서 태도·독서 문화
  WRITE 작문 | 쓰기 → 독서와 작문
    BASIC 쓰기 기초 | 글자·문장·문단
    INFO 정보 전달 글 | 설명·소개·보고
    ARG 설득·논증 글 | 의견·주장·논증
    EXPR 정서 표현·성찰 글 | 겪은 일·감상·성찰
    PROC 쓰기 과정·고쳐쓰기·쓰기 윤리
  GRAM 문법 | 언어 → 화법과 언어
    PHON 음운·발음·문자
    WORD 단어·어휘 | 짜임·품사·의미 관계
    SENT 문장·문법 요소 | 문장 성분·짜임·높임·시간·피동·인용
    DISC 담화
    NORM 국어 규범 | 맞춤법·표준어·띄어쓰기
    HIST 국어의 변화
    LIFE 언어와 국어생활
  LIT 문학 | 문학
    POEM 시·노래 | 운율·비유·상징
    NARR 이야기·소설·극 | 인물·사건·배경·갈등
    INTERP 작품 감상과 해석 | 맥락·관점·비평
    GENRE 갈래와 한국 문학사
    CREATE 창작
    VALUE 문학의 가치와 태도
  MEDIA 매체 | 매체 → 언어와 매체(2015), 매체 의사소통
    READ 매체 자료 수용·비평
    MAKE 매체 자료 제작
    CULT 매체 환경·문화·윤리
MATH 수학
  NUM 수와 식 | 수 체계와 식의 계산
    SYS 수 체계와 계산 | 자연수 → 분수·소수 → 정수·유리수 → 실수 → 복소수
    POLY 문자와 식·다항식 | 문자와 식 → 다항식 연산 → 인수분해·나머지정리
    MAT 행렬
  EQ 방정식과 부등식
    EQN 방정식 | □가 있는 식 → 일차·연립 → 이차·고차방정식
    INEQ 부등식 | 일차부등식 → 이차·연립부등식
  FUNC 함수
    GRAPH 함수와 그래프 | 대응·비례 → 일차·이차함수 → 합성·역·유리·무리함수
    EXPLOG 지수함수와 로그함수 | 지수법칙 → 지수·로그 → 지수·로그함수
    TRIG 삼각함수 | 삼각비 → 삼각함수 → 사인·코사인법칙
  SEQ 수열
    PATTERN 규칙과 수열 | 배열의 규칙 → 등차·등비수열 → 수열의 합·귀납법
  CALC 미적분
    LIM 극한과 연속 | 함수의 극한·연속, 수열의 극한·급수
    DIFF 미분 | 미분계수·도함수 → 여러 가지 미분법·활용
    INT 적분 | 부정적분·정적분 → 여러 가지 적분법·활용
  LOGIC 집합과 명제
    SET 집합과 명제
  GEO 도형과 측정
    PLANE 평면도형 | 모양 → 선·각·다각형·원 → 합동·닮음·피타고라스 정리
    SOLID 입체도형과 공간도형 | 직육면체·각기둥 → 다면체·회전체 → 공간도형
    MEAS 측정 | 길이·시각·들이·무게 → 각도·둘레·넓이·부피
    COORD 좌표와 도형의 방정식 | 위치 → 좌표평면 → 도형의 방정식·이차곡선·공간좌표
    VEC 벡터
  STAT 확률과 통계
    COUNT 경우의 수 | 경우의 수 → 순열·조합·이항정리
    PROB 확률 | 가능성 → 확률 → 조건부확률
    DATA 자료와 통계 | 표·그래프 → 대푯값·산포도 → 확률분포·통계적 추정
ENG 영어
  COMP 이해 | 듣기·읽기
    BASIC 소리·철자·낱말 이해
    DETAIL 세부 정보 파악
    MAIN 중심 내용 파악 | 주제·요지
    INFER 심정·의도·함축 추론
    LOGIC 논리적 관계·글의 구조
    ATT 이해 전략·태도
  PROD 표현 | 말하기·쓰기
    BASIC 소리·철자 표현
    DESC 묘사·설명·정보 전달
    OPIN 의견·감정·설득
    SUM 요약
    FORM 실용 글·서식·고쳐 쓰기
    ATT 표현 전략·태도
KHIS 한국사
  INQ 역사 탐구 | 시간 개념, 역사 자료, 문화유산
    METHOD 역사의 의미와 탐구 방법
    HERITAGE 문화유산과 생활사
  PRE 전근대 한국사
    ANC 선사·고대 | 선사 → 고조선·삼국 → 통일신라·발해
    GORYEO 고려
    JOSEON 조선 | 조선 전기 → 조선 후기
    THEME 전근대 주제사 | 대외 관계·경제·사회·사상과 문화
  MOD 근대 한국사
    OPEN 개항과 근대 국가 수립 운동
    DEFEND 국권 침탈과 국권 수호 운동
  COL 일제 강점기
    RULE 식민 통치와 사회·경제 변화
    MOVE 민족 운동과 독립 국가 건설 운동
  CON 현대 한국사
    FOUND 광복·정부 수립·6·25 전쟁
    DEV 민주화와 산업화
    NOW 오늘날의 대한민국·평화 통일
SOC 사회탐구
  GEO 지리 | 지도 → 국토·세계 지리 → 환경과 지속가능성
    MAP 지도와 공간 정보
    NAT 자연환경과 인간 생활 | 기후·지형
    POP 인구·도시·생활공간
    KOR 국토와 지역
    WORLD 세계의 지역과 문화
    ENV 환경 문제와 지속가능성
  POL 정치와 법
    DEM 민주주의와 정치 참여
    CONST 헌법·인권·국가 기관
    LAW 생활과 법
    INTL 국제 정치와 평화
  ECON 경제
    MARKET 경제 활동과 시장
    MACRO 국민 경제
    TRADE 국제 경제와 무역
    FIN 금융과 경제생활
  SOCU 사회·문화
    METHOD 사회 탐구 방법
    STRUCT 개인과 사회 구조
    CULT 문화와 다양성
    INEQ 사회 불평등과 복지
    CHANGE 사회 변동과 세계화
  ETH 윤리 | 도덕 → 통합사회 → 윤리 선택 과목
    SELF 자신과의 관계 | 도덕적 삶, 자아, 행복
    OTHER 타인과의 관계
    COMM 사회·공동체와의 관계 | 인권, 정의, 통일, 세계 시민
    NATURE 자연과의 관계
    JUST 정의와 공정
    APPLIED 현대 사회의 윤리 문제 | 생명·과학·민주시민·문화·평화 윤리
    EAST 동양·한국 윤리 사상
    WEST 서양 윤리 사상과 사회사상
  HIST 역사 | 세계사·동아시아사
    WORLD 세계사
    EAST 동아시아사
  INT 통합적 관점 | 통합사회
    VIEW 통합적 관점
    HAPPY 행복한 삶
SCI 과학탐구
  PHY 물리
    MOTION 힘과 운동
    ENERGY 열과 에너지
    ELEC 전기와 자기
    WAVE 파동·빛·소리
    MODERN 현대 물리 | 상대성·양자·반도체
  CHEM 화학
    MATTER 물질의 성질과 상태 | 상태 변화·기체·용액·혼합물
    ATOM 원자와 화학 결합
    REACT 화학 반응 | 양적 관계·반응 속도·평형·에너지
    ACID 산·염기와 산화·환원
  BIO 생명과학
    CELL 세포와 물질대사
    BODY 몸의 기능과 항상성
    GENE 생식과 유전
    EVOL 생물의 다양성과 진화
    ECO 생태계와 환경
  EARTH 지구과학
    SOLID 지구의 구조와 지각 변동 | 암석·지층·화석·판구조
    ATMOS 대기와 해양
    SPACE 천체와 우주
    CLIM 기후변화와 지구 시스템
  INQ 과학 탐구와 사회
    METHOD 과학 탐구와 측정
    SOC 과학기술과 사회·진로
VOC 직업탐구
  WORK 직업 생활 | 성공적인 직업 생활
    JOB 일과 직업·진로 설계
    SKILL 직업 기초 능력
    EMP 취업과 창업
    ETHIC 직업 윤리와 근로 관계
    CAREER 경력 관리와 평생 학습
FL 제2외국어/한문
  DE 독일어 | 생활 독일어(중) → 독일어
  FR 프랑스어 | 생활 프랑스어(중) → 프랑스어
  ES 스페인어 | 생활 스페인어(중) → 스페인어
  ZH 중국어 | 생활 중국어(중) → 중국어
  JA 일본어 | 생활 일본어(중) → 일본어
  RU 러시아어 | 생활 러시아어(중) → 러시아어
  AR 아랍어 | 생활 아랍어(중) → 아랍어
  VI 베트남어 | 생활 베트남어(중) → 베트남어
  HAN 한문 | 한문(중) → 한문
    CHAR 한자와 어휘
    SENT 한문 문장과 독해
"""
FL_SKILLS = [("LIS", "듣기"), ("SPK", "말하기"), ("READ", "읽기"), ("WRT", "쓰기"), ("CULT", "문화")]
FL_LANGS = {"DE": "독일어", "FR": "프랑스어", "ES": "스페인어", "ZH": "중국어", "JA": "일본어",
            "RU": "러시아어", "AR": "아랍어", "VI": "베트남어"}


def parse_taxonomy(text=TAXONOMY):
    """[{id, name, groups:[{id, name, desc, items:[{id, name, desc}]}]}]"""
    doms = []
    for raw in text.strip("\n").splitlines():
        if not raw.strip():
            continue
        ind = len(raw) - len(raw.lstrip(" "))
        body, _, desc = raw.strip().partition("|")
        code, _, name = body.strip().partition(" ")
        node = {"code": code, "name": name.strip(), "desc": desc.strip()}
        if ind == 0:
            doms.append({"id": code, "name": node["name"], "groups": []})
        elif ind == 2:
            d = doms[-1]
            d["groups"].append({"id": f"{d['id']}.{code}", "name": node["name"], "desc": node["desc"], "items": []})
        else:
            g = doms[-1]["groups"][-1]
            g["items"].append({"id": f"{g['id']}.{code}", "name": node["name"], "desc": node["desc"]})
    for d in doms:  # ID 세 마디가 겹치면 구분이 어려우므로 막는다
        for g in d["groups"]:
            for it in g["items"]:
                parts = it["id"].split(".")
                if len(set(parts)) != len(parts):
                    raise ValueError(f"세부 항목 ID '{it['id']}' 안에 같은 코드가 겹칩니다. 다른 코드를 쓰세요(track_config.py).")
    for d in doms:  # 외국어는 언어마다 같은 다섯 항목
        for g in d["groups"]:
            if not g["items"] and g["id"].split(".")[1] in FL_LANGS:
                g["items"] = [{"id": f"{g['id']}.{c}", "name": n, "desc": ""} for c, n in FL_SKILLS]
    return doms


# ---------------------------------------------------------------------------
# 2022 개정 교육과정: 성취기준 → 세부 항목
# ---------------------------------------------------------------------------
K = "KOR."
TALK = [(r"면담|협상", K + "TALK.NEGO"), (r"토의|토론", K + "TALK.DISC"), (r"발표|연설", K + "TALK.PRES"),
        (r"대화|공감|갈등|감정|말차례|언어폭력|존중하는 표현|바르고 고운", K + "TALK.CONV"),
        (r"듣는다|고려하며 듣고|요약한다|예측하며 듣|질문하며", K + "TALK.LISTEN"), (None, K + "TALK.ATT")]
READ = [(r"주제 통합|다양한 관점의 글|여러 글", K + "READ.SYN"), (r"평가|타당|신뢰|사실과 의견|출처", K + "READ.CRIT"),
        (r"추론|짐작|예측하며", K + "READ.INFER"), (r"소리 내어|띄어 읽|유창하게", K + "READ.BASIC"),
        (r"중심 내용|중심 생각|간추|요약|내용을 파악|구조", K + "READ.LIT"), (None, K + "READ.ATT")]
WRITE = [(r"글자|단어를 바르게|문장으로 표현|문단을 쓰", K + "WRITE.BASIC"), (r"주장|의견|논증|견해", K + "WRITE.ARG"),
         (r"설명|소개|보고|정보를 전달", K + "WRITE.INFO"), (r"겪은 일|감상|마음을 전하|정서|개성|생각과 느낌", K + "WRITE.EXPR"),
         (None, K + "WRITE.PROC")]
GRAM = [(r"국어의 변화|변화하는 양상", K + "GRAM.HIST"), (r"맞춤법|표준어|방언|띄어쓰기", K + "GRAM.NORM"),
        (r"자모|소릿값|발음|음운|문자 체계|소리와 표기", K + "GRAM.PHON"), (r"담화의 구조|응집성", K + "GRAM.DISC"),
        (r"품사와 문장", [K + "GRAM.WORD", K + "GRAM.SENT"]),
        (r"문장|높임|시간 표현|피동|인용|문법 요소|호응", K + "GRAM.SENT"),
        (r"단어|품사|어휘|고유어|관용 표현|국어사전|새말", K + "GRAM.WORD"), (None, K + "GRAM.LIFE")]
LIT = [(r"창작|형상화|재구성|갈래로 표현|상상하여 .*표현", K + "LIT.CREATE"),
       (r"갈래|문학사|한국 문학|외국 작품|시대 상황", K + "LIT.GENRE"),
       (r"흥미|즐겨|즐기|태도를 지닌|내면화|가치|삶의 의미|고양|성찰|타자를 이해|공동체", K + "LIT.VALUE"),
       (r"운율|비유|상징|감각적 표현|말놀이|낭송|시나 노래", K + "LIT.POEM"),
       (r"인물|사건|배경|갈등|이야기|소설|극", K + "LIT.NARR"), (None, K + "LIT.INTERP")]
MEDIA = [(r"윤리|권리와 책임|이용 양상|흥미|영향|변화 과정|소통 문화|규범과 규제|청소년 문화", K + "MEDIA.CULT"),
         (r"제작|만든다|표현한다", K + "MEDIA.MAKE"), (None, K + "MEDIA.READ")]
HWAEON = TALK[:4] + [(r"담화 관습|의사소통 문화", K + "TALK.ATT")] + GRAM

M = "MATH."
M_RELATION = [(r"함수|그래프|좌표|정비례|반비례|대응|비례|비율|비의 개념", M + "FUNC.GRAPH"), (r"부등식", M + "EQ.INEQ"),
              (r"방정식|등식|등호", M + "EQ.EQN"), (r"지수법칙", [M + "NUM.POLY", M + "FUNC.EXPLOG"]),
              (r"규칙", M + "SEQ.PATTERN"), (r"식|다항식|인수분해", M + "NUM.POLY"), (None, M + "FUNC.GRAPH")]
M_GEO = [(r"삼각비", M + "FUNC.TRIG"),
         (r"길이 단위|길이를|길이의 덧셈|들이|무게|시각|시간|넓이|부피|둘레|각도기|원주|겉넓이", M + "GEO.MEAS"),
         (r"직육면체|정육면체|원기둥|원뿔|구의|구를|쌓기나무|입체|각기둥|각뿔|다면체|회전체|전개도", M + "GEO.SOLID"),
         (r"위치와 방향|점의 이동", M + "GEO.COORD"), (None, M + "GEO.PLANE")]
M_DATA = [(r"경우의 수", M + "STAT.COUNT"), (r"확률|가능성", M + "STAT.PROB"), (None, M + "STAT.DATA")]

E = "ENG."
E_COMP = [(r"전략|매체|흥미|태도|관점|문화|공감|관심사|비판적으로", E + "COMP.ATT"),
          (r"알파벳|소리|강세|리듬|억양|연음|축약|철자|단어, 어구, 문장의 의미", E + "COMP.BASIC"),
          (r"세부 정보|주요 정보", E + "COMP.DETAIL"), (r"중심 내용|주제나 요지|요지", E + "COMP.MAIN"),
          (r"감정|기분|심정|의도|목적|함축|분위기", E + "COMP.INFER"), (r"순서|논리적 관계|전개 방식|구조", E + "COMP.LOGIC"),
          (None, E + "COMP.BASIC")]
E_PROD = [(r"전략|매체|흥미|자신감|협력|배려|예절|존중|윤리|능동적", E + "PROD.ATT"),
          (r"따라 말|강세|리듬|억양|연음|알파벳|철자|문장 부호|실물, 그림, 동작", E + "PROD.BASIC"),
          (r"요약", E + "PROD.SUM"), (r"서식|예시문|일기|편지|이메일|고쳐 쓴다|점검", E + "PROD.FORM"),
          (r"의견|주장|감정|감상|느낌|설득", E + "PROD.OPIN"), (None, E + "PROD.DESC")]

H, S, C = "KHIS.", "SOC.", "SCI."
KOR_S = r"^(국어|공통국어\d)@.*"

MAP_2022 = [
    # 통합교과
    (r"^바른 생활@", [(r"생태|계절|지속가능", "BASE.LIFE.ECO"),
                     (r"가족|주변 사람|공동체|나라|다양성|인물|생활환경|의견|협력", "BASE.LIFE.REL"), (None, "BASE.LIFE.HABIT")]),
    (r"^슬기로운 생활@", [(r"생태|계절|자연|지속가능", "BASE.EXPL.NAT"),
                       (r"학교|나를|가족|마을|나라|세계|하루|과거", "BASE.EXPL.SOC"), (None, "BASE.EXPL.INQ")]),
    # 국어
    (KOR_S + r"::듣기·말하기$", TALK), (KOR_S + r"::읽기$", READ), (KOR_S + r"::쓰기$", WRITE),
    (KOR_S + r"::문법$", GRAM), (KOR_S + r"::문학$|^문학@", LIT), (KOR_S + r"::매체$|^매체 의사소통@", MEDIA),
    (r"^화법과 언어@", HWAEON),
    # 수학
    (r"^수학@.*::수와 연산$", [(r"□", M + "EQ.EQN"), (None, M + "NUM.SYS")]),
    (r"^수학@.*::변화와 관계$", M_RELATION), (r"^수학@.*::도형과 측정$", M_GEO), (r"^수학@.*::자료와 가능성$", M_DATA),
    (r"::다항식$", M + "NUM.POLY"),
    (r"수학1@.*::방정식과 부등식$", [(r"복소수", M + "NUM.SYS"), (r"이차부등식", [M + "EQ.INEQ", M + "FUNC.GRAPH"]),
                                  (r"이차방정식과 이차함수|직선의 위치", [M + "EQ.EQN", M + "FUNC.GRAPH"]),
                                  (r"이차함수", M + "FUNC.GRAPH"), (r"부등식", M + "EQ.INEQ"), (None, M + "EQ.EQN")]),
    (r"::경우의 수$", M + "STAT.COUNT"), (r"::행렬$", M + "NUM.MAT"), (r"::도형의 방정식$|::이차곡선$", M + "GEO.COORD"),
    (r"::집합과 명제$", M + "LOGIC.SET"), (r"::함수와 그래프$", M + "FUNC.GRAPH"),
    (r"::지수함수와 로그함수$", M + "FUNC.EXPLOG"), (r"::삼각함수$", M + "FUNC.TRIG"), (r"^대수@.*::수열$", M + "SEQ.PATTERN"),
    (r"::함수의 극한과 연속$|::수열의 극한$", M + "CALC.LIM"), (r"::미분$|::미분법$", M + "CALC.DIFF"),
    (r"::적분$|::적분법$", M + "CALC.INT"), (r"^확률과 통계@.*::확률$", M + "STAT.PROB"),
    (r"^확률과 통계@.*::통계$", M + "STAT.DATA"),
    (r"::공간도형과 공간좌표$", [(r"좌표", M + "GEO.COORD"), (None, M + "GEO.SOLID")]), (r"::벡터$", M + "GEO.VEC"),
    # 영어
    (r"영어.*::이해$", E_COMP), (r"영어.*::표현$", E_PROD),
    # 한국사 (중학교 역사, 초등 사회 역사 단원 포함)
    (r"^역사@중::역사 학습의 기초$", H + "INQ.METHOD"),
    (r"^역사@중::(국가의 형성과 발전|통일신라와 발해)$", H + "PRE.ANC"),
    (r"^역사@중::고려", H + "PRE.GORYEO"), (r"^역사@중::조선", H + "PRE.JOSEON"),
    (r"^역사@중::근·현대 사회로의 전환$", [(r"개항", H + "MOD.OPEN"), (r"국권 피탈", H + "COL.MOVE"),
                                     (r"민주화", H + "CON.DEV"), (None, H + "CON.NOW")]),
    (r"^역사@중::", S + "HIST.WORLD"),
    (r"^한국사1@.*::근대 이전", [(r"고대", H + "PRE.ANC"), (r"고려", H + "PRE.GORYEO"), (r"조선", H + "PRE.JOSEON"),
                             (r"주제를 설정하여 탐구", H + "INQ.METHOD"), (None, H + "PRE.THEME")]),
    (r"^한국사1@.*::근대 국가 수립의 노력$", [(r"국권 침탈|국권 수호", H + "MOD.DEFEND"), (None, H + "MOD.OPEN")]),
    (r"^한국사2@.*::일제 식민 통치와 민족운동$", [(r"민족 운동|독립 국가 건설 운동|대중운동", H + "COL.MOVE"),
                                         (None, H + "COL.RULE")]),
    (r"^한국사2@.*::대한민국의 발전$", [(r"정부 수립|6⋅25|6·25", H + "CON.FOUND"), (None, H + "CON.DEV")]),
    (r"^한국사2@.*::오늘날의 대한민국$", H + "CON.NOW"),
    (r"^사회@초3-4::일상에서 만나는 과거$", H + "INQ.METHOD"),
    (r"^사회@초3-4::(옛날과 오늘날의 생활 모습|우리 지역의 문화유산)$", H + "INQ.HERITAGE"),
    (r"^사회@초5-6::유적과 유물로", [(r"고려", H + "PRE.GORYEO"), (None, H + "PRE.ANC")]),
    (r"^사회@초5-6::달라지는 시대", [(r"개항", [H + "PRE.JOSEON", H + "MOD.OPEN"]), (None, H + "PRE.JOSEON")]),
    (r"^사회@초5-6::식민 통치와 저항", [(r"광복|6⋅25|전쟁", H + "CON.FOUND"), (None, [H + "COL.RULE", H + "COL.MOVE"])]),
    (r"^사회@초5-6::평화 통일을 위한 노력", [(r"민주화|산업화", H + "CON.DEV"), (None, H + "CON.NOW")]),
    # 사회 (초·중)
    (r"^사회@초3-4::(우리가 사는 곳|지도로 만나는 우리 지역)$", S + "GEO.MAP"),
    (r"^사회@초3-4::사회 변화와 다양한 문화$", [(r"다양한 문화", S + "SOCU.CULT"), (None, S + "SOCU.CHANGE")]),
    (r"^사회@초3-4::경제활동과 지역 간 교류$", S + "ECON.MARKET"),
    (r"^사회@초3-4::민주주의와 자치$", S + "POL.DEM"),
    (r"^사회@초3-4::지역문제를 해결하고", [(r"문제", S + "POL.DEM"), (None, S + "GEO.KOR")]),
    (r"^사회@초3-4::다양한 환경과 삶의 모습$", S + "GEO.NAT"),
    (r"^사회@초5-6::우리나라 국토 여행$", S + "GEO.KOR"),
    (r"^사회@초5-6::우리나라 지리 탐구$", [(r"기후|지형|자연", S + "GEO.NAT"), (r"인구|도시|산업|교통", S + "GEO.POP"),
                                     (None, S + "GEO.KOR")]),
    (r"^사회@초5-6::법과 인권의 보장$", S + "POL.CONST"), (r"^사회@초5-6::민주주의와 시민 참여$", S + "POL.DEM"),
    (r"^사회@초5-6::지구, 대륙 그리고 국가들$", S + "GEO.WORLD"), (r"^사회@초5-6::세계의 자연환경$", S + "GEO.NAT"),
    (r"^사회@초5-6::시장경제와 국가 간 거래$", [(r"무역", S + "ECON.TRADE"), (r"경제성장", S + "ECON.MACRO"),
                                        (None, S + "ECON.MARKET")]),
    (r"^사회@초5-6::지구촌 사람들$", [(r"인구", S + "GEO.POP"), (None, S + "GEO.ENV")]),
    (r"^도덕@.*::자신과의 관계$", S + "ETH.SELF"), (r"^도덕@.*::타인과의 관계$", S + "ETH.OTHER"),
    (r"^도덕@.*::사회·공동체와의 관계$", S + "ETH.COMM"), (r"^도덕@.*::자연과의 관계$", S + "ETH.NATURE"),
    (r"^사회@중::인간과 사회생활$", S + "SOCU.STRUCT"), (r"^사회@중::다양한 문화의 이해$", S + "SOCU.CULT"),
    (r"^사회@중::(민주주의와 시민|정치과정과 시민 참여)$", S + "POL.DEM"), (r"^사회@중::일상생활과 법$", S + "POL.LAW"),
    (r"^사회@중::(인권과 기본권|헌법과 국가기관)$", S + "POL.CONST"),
    (r"^사회@중::(경제생활과 선택|시장과 가격)$", S + "ECON.MARKET"),
    (r"^사회@중::우리나라 경제와 세계화$", [(r"국제 거래|환율", S + "ECON.TRADE"), (None, S + "ECON.MACRO")]),
    (r"^사회@중::국제 사회와 한반도$", S + "POL.INTL"), (r"^사회@중::사회 변동과 사회문제$", S + "SOCU.CHANGE"),
    (r"^사회@중::(세계화 시대, 지리의 힘|아시아|유럽|아프리카|아메리카|오세아니아와 극지방)$", S + "GEO.WORLD"),
    (r"^사회@중::(대한민국, 우리가 살아가는 곳|중부 지역|남부 지역|북부 지역)$", S + "GEO.KOR"),
    (r"^사회@중::우리나라의 자연환경과 인간 생활$", S + "GEO.NAT"),
    (r"^사회@중::지속가능한 세계와 글로컬 시민$", S + "GEO.ENV"),
    # 통합사회
    (r"^통합사회1@.*::통합적 관점$", S + "INT.VIEW"), (r"^통합사회1@.*::인간, 사회, 환경과 행복$", S + "INT.HAPPY"),
    (r"^통합사회1@.*::자연환경과 인간$", [(r"환경 문제", S + "GEO.ENV"), (r"관점", S + "ETH.NATURE"), (None, S + "GEO.NAT")]),
    (r"^통합사회1@.*::문화와 다양성$", [(r"문화권", [S + "GEO.WORLD", S + "SOCU.CULT"]), (None, S + "SOCU.CULT")]),
    (r"^통합사회1@.*::생활공간과 사회$", S + "GEO.POP"),
    (r"^통합사회2@.*::인권보장과 헌법$", S + "POL.CONST"),
    (r"^통합사회2@.*::사회정의와 불평등$", [(r"불평등", S + "SOCU.INEQ"), (None, S + "ETH.JUST")]),
    (r"^통합사회2@.*::시장경제와 지속가능발전$", [(r"금융", S + "ECON.FIN"), (r"무역|국제 분업", S + "ECON.TRADE"),
                                         (None, S + "ECON.MARKET")]),
    (r"^통합사회2@.*::세계화와 평화$", [(r"동아시아", [S + "POL.INTL", S + "HIST.EAST"]), (r"평화", S + "POL.INTL"),
                                   (None, S + "SOCU.CHANGE")]),
    (r"^통합사회2@.*::미래와 지속가능한 삶$", [(r"인구", S + "GEO.POP"), (r"에너지|기후변화", S + "GEO.ENV"),
                                       (None, S + "SOCU.CHANGE")]),
    # 사회 선택 과목 (2015 개정 수능 출제 과목 대응)
    (r"^세계시민과 지리@.*::세계시민, 세계화와 지역 이해$", S + "GEO.WORLD"),
    (r"^세계시민과 지리@.*::모자이크 세계", [(r"기후|지형", S + "GEO.NAT"), (None, S + "GEO.WORLD")]),
    (r"^세계시민과 지리@.*::네트워크 세계", S + "GEO.POP"), (r"^세계시민과 지리@.*::지속가능한 세계", S + "GEO.ENV"),
    (r"^한국지리 탐구@.*::공간정보와 지리 탐구$", S + "GEO.MAP"), (r"^한국지리 탐구@.*::생활 속 지리 탐구$", S + "GEO.POP"),
    (r"^한국지리 탐구@.*::국토의 변화와 균형 발전 탐구$", S + "GEO.KOR"),
    (r"^한국지리 탐구@.*::환경과 지속가능성 탐구$", [(r"기후|지형|자연재해", S + "GEO.NAT"), (None, S + "GEO.ENV")]),
    (r"^한국지리 탐구@.*::동아시아 갈등과 공존 탐구$", [S + "GEO.KOR", S + "POL.INTL"]),
    (r"^사회와 문화@.*::사회현상의 이해와 탐구$", S + "SOCU.METHOD"),
    (r"^사회와 문화@.*::사회 구조와 사회 변동$", [(r"사회 변동", S + "SOCU.CHANGE"), (None, S + "SOCU.STRUCT")]),
    (r"^사회와 문화@.*::일상 문화와 문화 변동$", S + "SOCU.CULT"),
    (r"^사회와 문화@.*::사회 불평등과 사회 복지$", S + "SOCU.INEQ"),
    (r"^현대사회와 윤리@", S + "ETH.APPLIED"),
    (r"^정치@.*::(시민 생활과 정치|정치과정과 참여)$", S + "POL.DEM"), (r"^정치@.*::민주 국가의 정부 형태$", S + "POL.CONST"),
    (r"^정치@.*::국제 사회와 정치$", S + "POL.INTL"),
    (r"^법과 사회@.*::국가 생활과 법$", S + "POL.CONST"), (r"^법과 사회@", S + "POL.LAW"),
    (r"^경제@.*::(경제학과 경제 문제|미시 경제)$", S + "ECON.MARKET"), (r"^경제@.*::거시 경제$", S + "ECON.MACRO"),
    (r"^경제@.*::국제 경제$", S + "ECON.TRADE"), (r"^금융과 경제생활@", S + "ECON.FIN"),
    (r"^윤리와 사상@.*::(동양|한국) 윤리사상$", S + "ETH.EAST"), (r"^윤리와 사상@", S + "ETH.WEST"),
    (r"^세계사@", S + "HIST.WORLD"), (r"^동아시아 역사 기행@", S + "HIST.EAST"),
    # 과학 (초·중)
    (r"^과학@.*::(힘과 우리 생활|물체의 운동|힘의 작용|운동과 에너지)$", C + "PHY.MOTION"),
    (r"^과학@.*::(열과 우리 생활|자원과 에너지|열)$", C + "PHY.ENERGY"),
    (r"^과학@.*::(자석의 이용|전기의 이용|전기와 자기)$", C + "PHY.ELEC"),
    (r"^과학@.*::(소리의 성질|빛의 성질|빛과 파동)$", C + "PHY.WAVE"),
    (r"^과학@.*::(물체와 물질|물의 상태 변화|여러 가지 기체|용해와 용액|혼합물의 분리|물질의 상태 변화|기체의 성질|물질의 특성)$",
     C + "CHEM.MATTER"),
    (r"^과학@.*::물질의 구성$", C + "CHEM.ATOM"), (r"^과학@.*::(물질의 연소|화학 반응의 규칙성)$", C + "CHEM.REACT"),
    (r"^과학@.*::산과 염기$", C + "CHEM.ACID"),
    (r"^과학@.*::(식물의 구조와 기능|식물과 에너지)$", C + "BIO.CELL"),
    (r"^과학@.*::(감염병과 건강한 생활|우리 몸의 구조와 기능|동물과 에너지|자극과 반응)$", C + "BIO.BODY"),
    (r"^과학@.*::(생물의 한살이|생식과 유전)$", C + "BIO.GENE"),
    (r"^과학@.*::(동물의 생활|식물의 생활|다양한 생물과 우리 생활)$", C + "BIO.EVOL"),
    (r"^과학@.*::생물의 구성과 다양성$", [(r"세포|구성 단계", C + "BIO.CELL"), (None, C + "BIO.EVOL")]),
    (r"^과학@.*::생물과 환경$", C + "BIO.ECO"),
    (r"^과학@.*::(땅의 변화|지층과 화석|지권의 변화)$", C + "EARTH.SOLID"),
    (r"^과학@.*::(지구와 바다|날씨와 우리 생활|수권과 해수의 순환)$", C + "EARTH.ATMOS"),
    (r"^과학@.*::날씨와 기후변화$", [(r"온실효과|지구온난화", [C + "EARTH.ATMOS", C + "EARTH.CLIM"]),
                                 (None, C + "EARTH.ATMOS")]),
    (r"^과학@.*::(밤하늘 관찰|지구의 운동|계절의 변화|태양계|별과 우주)$", C + "EARTH.SPACE"),
    (r"^과학@.*::(기후변화와 우리 생활|재해·재난과 안전)$", C + "EARTH.CLIM"),
    (r"^과학@.*::(과학과 나의 진로|과학과 인류의 지속가능한 삶|과학과 나의 미래)$", C + "INQ.SOC"),
    # 과학 선택 과목 (2015 개정 수능 출제 과목 대응)
    (r"^물리학@.*::힘과 에너지$", [(r"열", C + "PHY.ENERGY"), (None, C + "PHY.MOTION")]),
    (r"^물리학@.*::전기와 자기$", C + "PHY.ELEC"),
    (r"^물리학@.*::빛과 물질$", [(r"굴절|간섭|중첩|파동성", C + "PHY.WAVE"), (None, C + "PHY.MODERN")]),
    (r"^역학과 에너지@.*::시공간과 운동$", [(r"상대론|시공간의 휘어짐", C + "PHY.MODERN"), (None, C + "PHY.MOTION")]),
    (r"^역학과 에너지@.*::열과 에너지$", C + "PHY.ENERGY"), (r"^역학과 에너지@.*::탄성파와 소리$", C + "PHY.WAVE"),
    (r"^전자기와 양자@.*::전자기적 상호작용$", C + "PHY.ELEC"), (r"^전자기와 양자@.*::빛과 정보 통신$", C + "PHY.WAVE"),
    (r"^전자기와 양자@.*::양자와 미시세계$", C + "PHY.MODERN"),
    (r"^화학@.*::(화학의 언어|화학 평형)$", C + "CHEM.REACT"), (r"^화학@.*::물질의 구조와 성질$", C + "CHEM.ATOM"),
    (r"^화학@.*::역동적인 화학 반응$", [(r"pH|이온화|중화", C + "CHEM.ACID"), (r"몰 농도", C + "CHEM.MATTER"),
                                   (None, C + "CHEM.REACT")]),
    (r"^물질과 에너지@.*::(물질의 세 가지 상태|용액의 성질)$", C + "CHEM.MATTER"),
    (r"^물질과 에너지@", C + "CHEM.REACT"),
    (r"^화학 반응의 세계@.*::(산 염기 평형|산화·환원 반응)$", C + "CHEM.ACID"), (r"^화학 반응의 세계@", C + "CHEM.REACT"),
    (r"^생명과학@.*::생명 시스템의 구성$", [(r"생태계|개체군|군집", C + "BIO.ECO"),
                                     (r"소화|순환|호흡|배설|질병|질환", C + "BIO.BODY"), (None, C + "BIO.CELL")]),
    (r"^생명과학@.*::항상성과 몸의 조절$", C + "BIO.BODY"),
    (r"^생명과학@.*::생명의 연속성과 다양성$", [(r"진화|분류|계통", C + "BIO.EVOL"), (None, C + "BIO.GENE")]),
    (r"^세포와 물질대사@", C + "BIO.CELL"), (r"^생물의 유전@", C + "BIO.GENE"),
    (r"^지구과학@.*::대기와 해양의 상호작용$", C + "EARTH.ATMOS"),
    (r"^지구과학@.*::지구의 역사와 한반도의 암석$", C + "EARTH.SOLID"),
    (r"^지구과학@.*::태양계 천체와 별과 우주의 진화$", C + "EARTH.SPACE"),
    (r"^지구시스템과학@.*::지구 탄생과 생동하는 지구$", C + "EARTH.SOLID"), (r"^지구시스템과학@", C + "EARTH.ATMOS"),
    (r"^행성우주과학@", C + "EARTH.SPACE"),
    # 직업탐구
    (r"^성공적인 직업 생활@", {"일과 직업": "VOC.WORK.JOB", "진로 직업 설계와 직업 기초 능력": "VOC.WORK.SKILL",
                             "취업과 창업": "VOC.WORK.EMP", "직업 생활과 직업 윤리": "VOC.WORK.ETHIC",
                             "근로 관계와 산업 안전": "VOC.WORK.ETHIC", "경력 관리와 평생 학습": "VOC.WORK.CAREER"}),
    # 한문
    (r"^한문@", {"한자와 어휘": "FL.HAN.CHAR", "문장": "FL.HAN.SENT"}),
] + [
    # 제2외국어: 언어마다 같은 다섯 항목
    (rf"^(생활 )?{lang}@", {n: f"FL.{code}.{c}" for c, n in FL_SKILLS}) for code, lang in FL_LANGS.items()
]

OVERRIDES_2022 = {
    # 국어
    "[9국05-01]": [K + "LIT.POEM", K + "LIT.CREATE"], "[9국05-04]": [K + "LIT.POEM", K + "LIT.NARR"],
    "[10공국1-05-02]": [K + "LIT.GENRE"], "[10공국2-05-02]": [K + "LIT.INTERP", K + "LIT.VALUE"],
    "[12문학01-09]": [K + "LIT.INTERP"], "[10공국2-06-01]": [K + "MEDIA.READ", K + "MEDIA.MAKE"],
    "[12독작01-01]": [K + "READ.ATT", K + "WRITE.PROC"], "[12독작01-02]": [K + "READ.ATT"],
    "[12독작01-03]": [K + "READ.LIT", K + "READ.INFER"], "[12독작01-04]": [K + "READ.CRIT"],
    "[12독작01-05]": [K + "WRITE.PROC"], "[12독작01-06]": [K + "WRITE.PROC"],
    "[12독작01-07]": [K + "READ.FIELD", K + "WRITE.EXPR"], "[12독작01-08]": [K + "READ.FIELD", K + "WRITE.ARG"],
    "[12독작01-09]": [K + "READ.FIELD", K + "WRITE.INFO"], "[12독작01-10]": [K + "WRITE.INFO"],
    "[12독작01-11]": [K + "WRITE.ARG"], "[12독작01-12]": [K + "WRITE.EXPR"],
    "[12독작01-13]": [K + "READ.SYN", K + "WRITE.INFO"], "[12독작01-14]": [K + "MEDIA.READ"],
    "[12독작01-15]": [K + "READ.ATT"],
    # 수학
    "[9수02-05]": [M + "FUNC.GRAPH", M + "GEO.COORD"],
    "[9수02-17]": [M + "FUNC.GRAPH", M + "EQ.EQN"], "[9수02-18]": [M + "FUNC.GRAPH", M + "EQ.EQN"],
    # 영어
    "[12영Ⅰ-02-03]": [E + "PROD.OPIN"], "[12영Ⅱ-02-03]": [E + "PROD.OPIN"], "[12영Ⅱ-02-05]": [E + "PROD.OPIN"],
    "[12영Ⅰ-02-06]": [E + "PROD.FORM"], "[12영Ⅱ-02-07]": [E + "PROD.FORM"],
    # 사회
    "[6사03-01]": [S + "POL.LAW", S + "POL.CONST"],
    # 통합과학
    "[10통과1-01-01]": [C + "INQ.METHOD"], "[10통과1-01-02]": [C + "INQ.METHOD"], "[10통과1-01-03]": [C + "INQ.METHOD"],
    "[10통과1-01-04]": [C + "INQ.SOC"],
    "[10통과1-02-01]": [C + "EARTH.SPACE", C + "CHEM.ATOM"], "[10통과1-02-02]": [C + "EARTH.SPACE"],
    "[10통과1-02-03]": [C + "CHEM.ATOM"], "[10통과1-02-04]": [C + "CHEM.ATOM"],
    "[10통과1-02-05]": [C + "CHEM.ATOM", C + "BIO.CELL"], "[10통과1-02-06]": [C + "PHY.ELEC"],
    "[10통과1-03-01]": [C + "EARTH.CLIM"], "[10통과1-03-02]": [C + "EARTH.SOLID"], "[10통과1-03-03]": [C + "PHY.MOTION"],
    "[10통과1-03-04]": [C + "PHY.MOTION"], "[10통과1-03-05]": [C + "BIO.CELL"], "[10통과1-03-06]": [C + "BIO.GENE"],
    "[10통과2-01-01]": [C + "EARTH.SOLID", C + "BIO.EVOL"], "[10통과2-01-02]": [C + "BIO.EVOL"],
    "[10통과2-01-03]": [C + "CHEM.ACID"], "[10통과2-01-04]": [C + "CHEM.ACID"], "[10통과2-01-05]": [C + "CHEM.REACT"],
    "[10통과2-02-01]": [C + "BIO.ECO"], "[10통과2-02-02]": [C + "BIO.ECO"], "[10통과2-02-03]": [C + "EARTH.CLIM"],
    "[10통과2-02-04]": [C + "PHY.ENERGY"], "[10통과2-02-05]": [C + "PHY.ELEC", C + "PHY.ENERGY"],
    "[10통과2-02-06]": [C + "PHY.ENERGY"], "[10통과2-03-01]": [C + "INQ.SOC"], "[10통과2-03-02]": [C + "INQ.SOC"],
    "[10통과2-03-03]": [C + "INQ.SOC"], "[10통과2-03-04]": [C + "INQ.SOC"],
    # 과학 선택
    "[12생과01-02]": [C + "BIO.CELL"], "[12지구01-06]": [C + "EARTH.CLIM"],
}

MAPS = {"2022 개정": (MAP_2022, OVERRIDES_2022)}
CURRENT = "2022 개정"


def _ids(v):
    return [v] if isinstance(v, str) else list(v)


def assign(code, unit_id, content, version=CURRENT):
    """성취기준 하나 → (세부 항목 ID 목록, 근거)"""
    rules, over = MAPS[version]
    if code in over:
        return _ids(over[code]), "직접 지정"
    unit_name = unit_id.split("::", 1)[1]
    for scope, how in rules:
        if not re.search(scope, unit_id):
            continue
        if isinstance(how, dict):
            if unit_name in how:
                return _ids(how[unit_name]), f"단원 '{unit_name}'"
            return [], f"규칙 '{scope}'에 단원 '{unit_name}' 없음"
        if isinstance(how, (str, tuple)) or (isinstance(how, list) and how and isinstance(how[0], str)):
            return _ids(how), f"단원 범위 {scope}"
        for pat, ids in how:
            if pat is None or re.search(pat, content):
                return _ids(ids), f"내용 '{pat}'" if pat else "범위 기본값"
        return [], f"규칙 '{scope}'에 기본값 없음"
    return [], "맞는 규칙 없음"
