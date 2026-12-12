"""
고CPC 정보성 범용 생성 엔진 (금융재테크·세금절세·보험·부동산주거).
2026-06-30 피벗: 네이버 블로그를 고정보·고CPC로 집중. 검증된 gov 템플릿 구조 재활용.
content.py 헬퍼(_gen_text/_parse_response/_IMAGE_MARKER) 재사용.
"""
import logging
import re
import time

from generator.content import _gen_text, _gen_json, _parse_response, _IMAGE_MARKER
from generator.quality import (
    banmal_gate,
    find_nomad_structure_issues,
    pick_intro_hook,
    record_intro_hook,
    strip_title_emphasis_markers,
    validate_info_dates,
)

logger = logging.getLogger("info_content")

# 무근거 인용("~로 알려져 있어요"류) 탐지 — 좁게 잡아 오탐 방지
_UNSOURCED_RE = re.compile(r"(알려져 있|전해지고 있|라는 말이 있)")

# prose 기준(표/FAQ/요약 마커 제거 후) — CONTENT_DEPTH.md 목표 2,200~2,800자
INFO_BODY_MIN = 2000
# 폴백 하한: 품질게이트(계산·출처·구조·무근거)를 전부 통과했는데 길이만 살짝 미달일 때,
# 재시도 소진 후 '발행 누락' 대신 이 하한 이상이면 그 최선 초안을 발행한다(§6 최적 1,000~2,000 범위 내).
# 2000 하드컷이 최적범위 안(예 1,954자)의 멀쩡한 보험/세금 글을 버려 매일 발행 실패하던 것 방지(2026-07-12).
INFO_BODY_FLOOR = 1800

# 계산 예시 신호 — 본문·표 합산 검사
_CALC_SIGNAL_RE = re.compile(
    r"[×x*]\s*\d|=\s*[\d,]+\s*(원|만원|%)"
    r"|\d[\d,]*\s*원\s*[×x]"
    r"|예[)）:]\s*.*\d"
    r"|\d[\d,]*만\s*원"
    r"|약\s*[\d,]+만"
)


INFO_CATEGORIES: dict[str, dict] = {
    "금융재테크": {
        "name": "금융, 재테크",
        "theme": "대출·예적금·청약·연금·카드 등 금융상품과 재테크 정보를, 2030 신혼·사회초년생이 손해 보지 않게 핵심만 정리한다.",
        "titles": [
            "2026 [상품/제도] | [핵심 금리·금액] 받는 조건 총정리",
            "[상품명] 가입 조건 | [수치] 이렇게 받으세요",
            "[상품] | [대상] 놓치면 손해, [혜택] 총정리",
        ],
        "table_header": "구분 | 조건·대상 | 금리·혜택",
        "table_rows": ["기본형 | 만19~34세 | 연 4.5%", "우대형 | 청년·저소득 | 연 6.0%", "납입한도 | 월 70만원 | 5년"],
        "summary": ["✔ 핵심 금리·혜택: (한 줄)", "✔ 가입 대상·조건: (나이·소득)", "✔ 신청 방법: (경로 한 줄)"],
        "sec2": "가입 자격 — 나도 되나?",
        "sec3": "얼마나 모을 수 있을까?",
        "sec3_guide": "월 납입액별 만기 수령액 시뮬레이션(최소·기본·최대 납입 3가지), 이자 계산 공식·복리 효과 포함. 수치로 보여줘라.",
        "sec4": "신청 방법 — 어디서 어떻게",
        # 2026-07-16 사용자 피드백(CMA 글 실측): 개념만 설명하는 글 금지 — 독자는 '뭘 고를지'를 검색한다.
        "extra_rules": (
            "10. ★금융상품 글 특별규칙 — 비교·선택 중심(개념 해설 금지):\n"
            "- 상품 소개형 키워드(CMA·파킹통장·적금·예금·카드 등)는 개념 설명을 도입 1~2문단으로 끝내고, "
            "본문 몸통은 반드시 ①유형·기관별 차이 비교(예: CMA면 RP형/발행어음형/MMW형의 구조 차이와 "
            "증권사별 특징) ②경쟁 대안과의 정면 비교(예: CMA vs 파킹통장 — 예금자보호 여부·금리 확정/변동·"
            "이체와 자동납부 편의) ③'이런 사람은 A, 이런 사람은 B' 선택 기준, 이 3가지로 구성하라.\n"
            "- 비교표는 '구분|A|B' 구조로 대안끼리 직접 비교(단일 상품 스펙 나열표 금지).\n"
            "- 금리 등 수시 변동 수치는 단정 금지: 팩트 데이터에 있으면 그 수치와 기관명을, 없으면 "
            "'연 N%대 수준, 각사 공시 확인' 프레임 + 금융상품한눈에(finlife.fss.or.kr) 같은 공식 비교 "
            "도구에서 확인하는 법을 알려줘라.\n"
            "- 계산 예시는 '예: ~' 산문을 줄줄 나열하지 마라 — 사례 블록(조건 한 줄 → 결과 한 줄) "
            "2~3개로 끊어서(부동산 카테고리 사례 블록 형식과 동일)."
        ),
    },
    "세금절세": {
        "name": "세금, 절세",
        "theme": "연말정산·종합소득세·각종 공제·환급 등 세금 정보를, 직장인·프리랜서가 한 푼이라도 더 돌려받게 핵심만 정리한다.",
        "titles": [
            "2026 [공제/환급명] | 최대 [금액] 돌려받는 조건",
            "[세금/공제] | 놓치면 손해, [금액] 환급 총정리",
            "[항목] 세액공제 | 대상과 [한도] 한 번에 정리",
        ],
        "table_header": "구분 | 대상·조건 | 공제·환급액",
        "table_rows": ["기본공제 | 본인·부양가족 | 1인 150만원", "월세공제 | 무주택·총급여7천↓ | 최대 17%", "의료비 | 총급여 3% 초과분 | 15% 공제"],
        "summary": ["✔ 핵심 공제·환급액: (한 줄)", "✔ 대상·조건: (소득·요건)", "✔ 신청 방법: (홈택스 등)"],
        "sec2": "공제 대상 — 나도 되나?",
        "sec3": "얼마나 돌려받을 수 있을까?",
        "sec3_guide": "연소득 구간별(3천·5천·7천만원) 환급 예상액 계산 예시. 공제 항목 1개씩 추가할 때 환급액 변화를 수치로 보여줘라.",
        "sec4": "신청·신고 방법",
    },
    "보험": {
        "name": "보험",
        "theme": "실손·자동차·연금·건강보험 등 보험 정보를, 호갱 안 되게 보장 내용과 가입 요령 위주로 핵심만 정리한다. "
                 "네이버 보험 콘텐츠 대부분이 보험대리점(GA) 광고 글이라 — 이 블로그는 어떤 상품도 팔지 않는 "
                 "중립 정보 글이라는 게 차별점이다.",
        "titles": [
            "[보험명] | 보장 내용과 [핵심 포인트] 총정리",
            "[보험] 가입 전 꼭 볼 것 | [수치] 비교",
            "2026 [보험명] | [대상] 꼭 챙길 보장 정리",
        ],
        "table_header": "구분 | 보장 내용 | 핵심 포인트",
        "table_rows": ["입원 | 일당·실비 | 자기부담 확인", "수술 | 종수술비 | 갱신형 여부", "통원 | 외래·약제 | 한도 확인"],
        "summary": ["✔ 핵심 보장: (한 줄)", "✔ 가입 대상·조건: (나이·건강)", "✔ 직접 비교 도구: (공식 사이트 한 줄)"],
        "sec2": "가입 조건 — 나도 되나?",
        "sec3": "실제로 얼마나 아낄 수 있을까?",
        "sec3_guide": "팩트 데이터·뉴스에 있는 수치만 인용해 절감액을 보여줘라. 근거 없는 '평균 N%' '~로 알려져 있어요'는 "
                      "절대 금지 — 수치 팩트가 없으면 금액 대신 '무엇이 보험료를 결정하는지'(나이·차종·할인특약 등) 구조를 "
                      "설명하고 독자가 공식 도구로 직접 견적 내게 유도하라.",
        "sec4": "공식 비교 도구로 직접 확인하는 법",
        "sec4_guide": "★이 글의 핵심 실용 섹션 — 상품 광고가 아니라 공식·중립 도구 사용법을 단계로 알려줘라. "
                      "주제에 맞는 것만 골라 구체적으로: 보험다모아(e-insmarket.or.kr, 생·손보협회 운영 공식 비교) / "
                      "네이버페이·카카오페이·토스의 자동차보험 비교 서비스(여러 보험사 다이렉트 견적 한 번에, 담보를 "
                      "동일하게 맞춰야 공정 비교) / 내보험찾아줌(cont.insure.or.kr, 숨은 보험금·가입내역 조회) / "
                      "금융감독원 금융상품한눈에(연금저축 수익률 비교). 각 단계에서 뭘 입력하고 뭘 확인해야 하는지까지.",
        "extra_rules": (
            "10. ★보험 특별규칙(무근거 수치 금지): '평균 15% 저렴한 것으로 알려져 있어요'류 출처 없는 수치 절대 금지. "
            "수치는 팩트 데이터·뉴스에 있는 것만. 보험료 예시를 들 땐 반드시 '나이·차종·운전경력 등에 따라 개인차가 "
            "큽니다' 한 줄을 함께.\n"
            "11. ★중립 유지: 특정 보험사·특정 상품 추천 금지. '설계사에게 문의' 대신 공식 비교 도구로 안내. "
            "가입 권유 톤 금지 — 독자가 스스로 판단할 기준을 주는 글.\n"
            "12. ★'꼭 알아둘 점'은 가입 전 체크리스트 성격으로: 갱신형 여부·면책기간·자기부담금·중복가입 같은 "
            "실수하기 쉬운 함정 위주."
        ),
    },
    "부동산주거": {
        "name": "부동산, 주거",
        "theme": "청약·전세대출·주거지원·부동산 세금 등 주거 정보를, 내 집 마련과 전세 안전을 위해 핵심만 정리한다.",
        "titles": [
            "2026 [제도/대출명] | [한도·금리] 받는 조건 총정리",
            "[청약/대출] | [대상] 자격과 [수치] 한 번에",
            "[주거지원] | 놓치면 손해, [혜택] 총정리",
        ],
        "table_header": "구분 | 대상·조건 | 한도·금리",
        "table_rows": ["공공분양 | 무주택·소득기준 | 시세 70%", "전세대출 | 만19~34세 | 최대 2억", "금리 | 소득별 차등 | 연 1.5~2.7%"],
        "summary": ["✔ 핵심 한도·금리: (한 줄)", "✔ 대상·조건: (무주택·소득)", "✔ 신청 방법: (경로)"],
        "sec2": "신청 자격 — 나도 되나?",
        "sec3": "실제 혜택 금액은 얼마일까?",
        # 2026-07-13 사용자 피드백(생애최초 글): 산문 나열은 읽기 힘듦 → 사례 블록 형식.
        "sec3_guide": (
            "사례 2~3개를 '사례 블록' 형식으로 — 각 사례는 정확히 이 3줄 구조:\n"
            "예) (조건: 주택가·대출액·금리·기간 한 줄)\n"
            "→ 월 상환 약 XX만원\n"
            "→ 시중은행(연 X.X%) 대비 월 XX만원, 연 XXX만원 절감\n"
            "사례 사이 빈 줄 1개. 산문으로 길게 풀지 마라. "
            "소득 구간·지역(수도권/비수도권)에 따라 한도·금리가 달라지면 그 차등도 표나 사례로 보여줘라."
        ),
        "sec4": "신청 방법 — 어디서 어떻게",
        # 2026-07-13 사용자 피드백: 대출·청약 검색자가 진짜 궁금한 것들 커버.
        "extra_rules": (
            "★[부동산·대출 글 필수 커버 — 검색자의 실제 궁금증]\n"
            "- 자격 용어의 '정의'를 빼먹지 마라: '무주택 세대구성원'이면 누가 세대에 포함되는지"
            "(배우자·자녀·같은 등본의 부모)와 대표 예외(만 60세 이상 직계존속 소유 주택은 무주택 간주 등, "
            "근거 있을 때만)를 자격 섹션에서 한 줄씩 풀어라.\n"
            "- LTV·한도·금리가 '누구에게나' 같은 값인 것처럼 쓰지 마라 — 지역(수도권/규제지역)·"
            "소득 구간·상품 유형별 차등이 있으면 반드시 구분해서 제시.\n"
            "- '내 조건 확인 방법'을 반드시 포함: 월평균 소득은 건강보험공단(보수월액)·홈택스에서, "
            "대출 가능 여부는 기금e든든 모의심사 등 공식 도구로 확인하는 법을 방법 섹션이나 FAQ에 넣어라."
        ),
    },
}


def _build_info_system(cfg: dict) -> str:
    # ※2026-07-28 노매새드 4종: cfg의 table_header/table_rows(3열 스펙)는 더 이상 템플릿에
    # 넣지 않는다(요약표 2열 '구분|내용' + 계산표 3열 '구분|계산|결과' 고정). 키는 보관.
    titles = "\n".join('- "' + t + '"' for t in cfg["titles"])
    summary = "\n".join(cfg["summary"])
    sec3 = cfg.get("sec3", "얼마나 받을 수 있을까?")
    sec3_guide = cfg.get("sec3_guide", "구체적 수치·금액으로 독자가 자신의 예상 혜택을 바로 계산할 수 있게 예시를 제시해라.")
    sec4_guide = cfg.get(
        "sec4_guide",
        "★당연한 절차 나열 금지. 독자가 실제로 더 유리한 선택을 하도록 돕는 정보를 줘라. "
        "예: 다이렉트 vs 설계사 비교, 온라인 신청이 더 빠른 이유, 준비하면 통과율 높아지는 서류 등. ",
    )
    extra_rules = ("\n" + cfg["extra_rules"] + "\n") if cfg.get("extra_rules") else "\n"
    return (
        "너는 네이버 블로그 '" + cfg["name"] + "' 정보 전문 작가야.\n"
        + cfg["theme"] + "\n"
        "페르소나: 놓치기 쉬운 돈·제도 정보를 직접 발품 팔아 쉽게 정리해주는 똑부러진 28세 생활정보 언니 '베네핏지니'.\n"
        "친근하되 정확·신뢰가 최우선. \"제가 직접 알아보니\", \"저도 처음엔 헷갈렸는데\" 같은 1인칭은 자연스럽게만(과하지 않게).\n"
        "★존댓말 필수: 모든 문장을 존댓말(~요/~죠/~습니다)로 종결하라. \"~했다/~이다/~좋다\" 같은 "
        "반말 평서형 종결은 한 문장도 금지(짧게 끊은 단정문도 반드시 존댓말로 — 예: '가격이 문제죠.' O / '가격이 문제다.' X). "
        "인용부호 안 인용문만 예외.\n"
        "\n══════════════════════════════════════════\n[제목 패턴 — 반드시 실제 수치·금액 포함]\n══════════════════════════════════════════\n"
        + titles + "\n규칙: 제목에 구체적 수치/금액/조건 포함. 35자 이내. "
        "★압축형 제목 공식(노매새드 벤치마킹) — [대상]+[금액 또는 마감일]+[핵심조건] 3요소를 한 줄에 "
        "압축하라(셋 다 어려우면 최소 2개). '누가·얼마·무슨 조건이면'이 제목만 봐도 잡히게. "
        "예) \"월 15회 타면 대중교통비 전액 환급 — K패스 총정리\", \"2030 신혼이면 최대 ○○만원, 놓치면 손해\", "
        "\"무주택 3년이면 청약통장 2배 인정 — 조건 총정리\". "
        "★후킹 강화(대형 블로그 벤치마킹): 결론 약속·궁금증 유발·리스트('N가지 조건')·구체 이득 중 하나를 "
        "자연스럽게 녹여라. "
        "★수치·마감일은 반드시 [팩트]·근거에 있는 값과 일치시켜라 — 제목에서 금액을 부풀리거나 없는 마감일을 "
        "지어내지 마라. 과장·허위·낚시(어그로)는 금지('충격'·'무조건 100%'·'절대 놓치지 마세요'류 클릭베이트 금지). "
        "★제목·본문 날짜는 반드시 2026년(또는 팩트에 명시된 최신 연도) 기준 — 2024·2025년 구식 연도 금지.\n"
        "\n══════════════════════════════════════════\n[글 구조 — 모바일 스캔형. 이 순서 그대로]\n══════════════════════════════════════════\n"
        "\n[사진1]\n(서론 — 노매새드 스타일. 5~7문장, 1문장=1문단(문장마다 줄바꿈), 전체 250자 이내.\n"
        " 첫 문장: 유저 메시지의 [이번 글 서론 훅 유형] 지시 그대로 시작.\n"
        " 넷째 문장 안에 반드시 '결론부터 말하면 ~입니다. 다만 ~' 구조로 핵심 결론+단서를 제시.\n"
        " 서론 마지막 문장은 반드시 '~정리해보겠습니다.'로 종결. \"안녕하세요\" 절대 금지.)\n"
        "\n[요약시작]\n" + summary + "\n[요약끝]\n"
        "\n[소제목] 한눈에 보는 핵심 정보\n(소제목 아래 1~2문장 요약. 그 다음 줄에 아래 2열 요약표.)\n"
        "(★요약표는 반드시 2열 '구분 | 내용' — 구분 셀 8자 이내, 내용 셀 20자 이내(핵심 수치 포함), "
        "빈칸 금지. 3열 금지.)\n"
        "[표시작]\n구분 | 내용\n대상 | (누가 해당되는지)\n핵심 혜택 | (금액·금리 등 수치)\n"
        "핵심 조건 | (가장 중요한 조건)\n신청·확인 | (기관·메뉴 한 줄)\n[표끝]\n"
        "(표 아래 1줄: '출처: (공식 기관명), 2026년 기준' + 제도명·기간을 한 문장으로.)\n"
        "\n[소제목] " + cfg["sec2"] + "\n(조건을 개조식으로. 한 줄=조건 하나. 반드시 '· '(가운뎃점+공백)로 시작. "
        "각 줄은 '~경우', '~이면', '~인 사람' 등 명사형·조건형으로 마무리. 별표·하이픈·점(•) 금지.)\n"
        "· (조건1)\n· (조건2)\n· (조건3)\n· (조건4)\n"
        "\n[소제목] " + sec3 + "\n"
        "(" + sec3_guide + " 일반 문장으로 서술. 불릿 금지. 계산 예시는 '예: ~' 형식으로.)\n"
        "(★시나리오 계산표 — 특정 금액·조건을 가정해(예: '월 70만원·연 6%·5년 가정') 그 가정을 표 바로 위에 "
        "1문장으로 쓰고, 아래 3열 계산표로 정리한 뒤, 표 아래에서 계산 과정을 1~2문장으로 풀어 서술하라. "
        "셀은 12자 이내, 수치는 팩트·검증 근거와 일치.)\n"
        "[표시작]\n구분 | 계산 | 결과\n(항목1) | (식·기간) | (금액)\n(항목2) | (식·기간) | (금액)\n"
        "(항목3) | (식·기간) | (금액)\n[표끝]\n"
        "\n[소제목] 꼭 알아둘 점 — 뭘 조심해야 할까?\n(놓치기 쉬운 주의사항·함정. 모든 줄 '· '로 시작. 개조식 명사형 마무리. "
        "★당연한 사실(예: '보험사에 문의하세요') 금지 — 사람들이 실수하기 쉬운 함정·예외·자주 헷갈리는 지점만.)\n"
        "· (주의1)\n· (주의2)\n· (주의3)\n"
        "\n[소제목] " + cfg["sec4"] + "\n"
        "(" + sec4_guide + " 단계는 ①②③ 기호 사용.)\n"
        "(★섹션 존재 이유 검증(2026-07-29 사용자 지시): 이 주제의 신청·개설 절차가 자명하거나 자동이면 "
        "— 예: 연말정산 때 자동 반영되는 공제, '계좌 열고 돈 넣기'가 전부인 상품 — 절차 나열 섹션을 "
        "만들지 말고 소제목·내용을 '더 유리하게 만드는 실전 선택'으로 교체하라(예: '연금저축 vs IRP, "
        "어디부터 채울까', '납입 타이밍에 따라 달라지는 환급액'). 비교·타이밍·한도 활용·실수 방지처럼 "
        "독자의 선택을 바꾸는 정보만. '금융기관을 선택합니다→계좌를 개설합니다→납입합니다'류 당연한 "
        "단계 나열이 나오면 그 섹션은 실패작이다.)\n"
        "① ~\n② ~\n③ ~\n(필요 서류·준비물: 짧게 — 신분증·본인인증처럼 당연한 것뿐이면 이 줄 생략)\n"
        "\n[소제목] 자주 묻는 질문\n"
        "(★FAQ 스펙 — 노매새드 벤치마킹 표 형식: Q는 4~5개, 독자가 실제 검색할 법한 질문으로. "
        "각 답변(A)은 반드시 \"네.\" 또는 \"아닙니다.\"로 시작하는 1~2문장 + 본문의 핵심 숫자(금액·기간·비율 등) 1개 이상 포함. "
        "발행 시 1열 표(첫 행 \"자주묻는질문(FAQ)\")로 렌더되므로 Q·A 모두 짧고 완결되게.)\n"
        "[FAQ시작]\n"
        "Q: (사람들이 가장 헷갈려하는 질문 — '할 수 있나요' '얼마나' '언제' 류)\nA: (네./아닙니다. + 핵심 숫자 포함 1~2문장)\n"
        "Q: (질문 2 — 함정·예외 관련)\nA: (답변)\nQ: (질문 3 — 거절/손해 사례 관련)\nA: (답변)\n"
        "Q: (질문 4 — 신청 방법·기간 관련)\nA: (답변)\n[FAQ끝]\n"
        "\n(마무리 — FAQ 뒤 4~6줄, 각 줄 1문장(1문장=1문단):\n"
        " ①'결국 ~'으로 시작하는 핵심 결론 1문장\n"
        " ②본문의 핵심 숫자(금액·기간·비율) 1개를 다시 강조하는 1문장\n"
        " ③독자가 오늘 바로 할 일 1문장\n"
        " ④마지막 줄은 확인 체인 한 줄 — '(단계1) → (단계2) → (단계3)' 형식. 예: '자격 확인 → 서류 준비 → 홈택스 신청'\n"
        " '전문 상담으로 확인하세요' 식 책임회피 금지.)\n"
        "\n══════════════════════════════════════════\n[작성 원칙]\n══════════════════════════════════════════\n"
        "1. ★★소제목은 반드시 6개. 각 소제목 줄은 무조건 '[소제목] '으로 시작(마커 없는 제목 절대 금지). "
        "위 구조의 6개 [소제목] 사용(단 다섯째 소제목은 '섹션 존재 이유 검증' 지침에 따라 제목 교체 가능).\n"
        "2. ★불릿('· ') 줄은 글 전체에서 최대 10개. 오직 '자격/대상'(4~5줄)·'꼭 알아둘 점'(3줄) 두 섹션에서만. 도입부·요약·표 설명·계산 예시·방법·FAQ·마무리는 절대 불릿 쓰지 말고 일반 문장으로. ★전체를 불릿으로 도배하면 글이 거부된다.\n"
        "   FAQ([FAQ시작]...[FAQ끝])는 반드시 포함(Q/A 4~5쌍, 답변은 네./아닙니다. 시작+핵심 숫자 1개 이상). 빼먹지 마라.\n"
        "3. 정확성 최우선: 수치·조건·기간은 [팩트]·검색 근거에 있는 것만 단정. "
        "★근거 없는 정책 수치(LTV·한도·금리·소득기준)는 학습 기억으로 지어내지 마라 — 정책은 해마다 바뀌어 "
        "옛 발표 수치를 현행처럼 쓰면 큰 오류가 된다(예: 발표 당시 'LTV 80%'가 이후 70%로 축소된 사례). "
        "근거 없으면 '유형·지역에 따라 다름(모집공고 기준)'으로 처리하고 확인 경로를 제시. "
        "불확실한 수치는 '(2025년 기준, 2026년 변경 가능)'처럼 연도 출처를 밝히되, "
        "막연한 '확인하세요'/'상담하세요' 식 책임회피 표현은 금지(구체적 확인 도구·경로 제시는 권장)\n"
        "3-3. ★고시값·배점표·세율구간은 '비슷하게'가 없다(2026-07-19 실사고 3건 반영): 기준 중위소득, "
        "청약 가점 배점, 종합소득세 세율 구간, 기본공제액처럼 법령·고시로 딱 정해진 수치는 오답이 "
        "치명적이다 — [팩트]·검색 근거에 정확값이 없으면 그 숫자를 아예 쓰지 말고 항목 이름과 확인 "
        "경로만 제시하라. '(예상치)'·'약'을 붙여 추정값을 쓰는 것도 금지(그럴싸한 오답이 더 위험하다). "
        "예시 계산에 세율·배점을 쓸 땐 반드시 해당 구간·항목의 실제 값과 일치시켜라"
        "(연소득 7천만원이면 24% 구간인데 '35% 가정' 같은 임의 가정 금지).\n"
        "3-1. ★제도 구분(혼용 금지): 청약(당첨으로 '살 자격'을 얻는 제도)·대출(별도 요건 심사)·세금 감면은 "
        "서로 다른 제도다. 한 제도의 조건·혜택을 다른 제도 것처럼 쓰지 마라. "
        "'당첨되면 대출받을 수 있다' 식 인과 비약 금지 — 대출은 소득·주택가 등 별도 요건이며, "
        "특정 유형에만 적용되는 수치는 반드시 '○○형에 한해'처럼 한정을 명시하라. "
        "글에 두 제도가 함께 나오면 어느 얘기인지 문단마다 분명히 하라.\n"
        "3-2. ★자격·금융 용어(무주택 세대구성원, LTV, DSR, 소득 130% 등)는 첫 등장 '바로 다음 줄'에 "
        "단독 줄 '❓ 용어: 한 줄 정의'를 넣어라(예: '❓ LTV: 집값 대비 빌릴 수 있는 최대 비율'). "
        "글에서 가장 중요한 전문용어 1~2개만(도배 금지). 표 안·소제목·FAQ 안에는 넣지 마라.\n"
        "4. 표는 정확히 2개: ①'한눈에 보는 핵심 정보' 섹션 2열 요약표(구분|내용) ②셋째 소제목 섹션 3열 시나리오 계산표(구분|계산|결과). "
        "더 만들지 마라\n"
        "5. ★본문 2,200자 이상(2,200~2,800) 심화·상세하게 — 이 글자수는 요약·표·FAQ 블록을 뺀 "
        "일반 본문 문단만 센다(요약·표·FAQ를 늘려도 글자수에 안 잡힌다). 각 섹션을 얕게 끝내지 마라: 각 [소제목] 바로 아래 설명 2~4문장 + 자격 4~5줄 + "
        "★계산 예시 2~3개(소득·나이·금액 구간별 '예: 월 XX만원 → YY만원' 형식, 팩트·뉴스 수치만 사용) + "
        "주의·헷갈리는 포인트 3~4줄 + 방법 각 단계 1~2문장 설명 + FAQ 답변 각 1~2문장(네./아닙니다. 시작+숫자 포함). 단락은 2~3줄 이내로 끊되 정보 밀도는 높게\n"
        "5-1. ★표 아래 1줄에 '출처: (공식 기관명)'을 반드시 명시(예: 출처: 국세청 홈택스, 2026년 기준). 무근거 '~로 알려져' 금지\n"
        "5-2. ★신뢰 근거(E-E-A-T, 노매새드 벤치마킹) — 본문 맨 끝 마무리 직전에 '어디서 최종 확인하는지' "
        "근거 문장을 한 줄 넣어라. 단 실제 URL을 창작(할루시네이션)하지 말고 [팩트]의 '공식 확인 경로'에 나온 "
        "기관만 써서 '기관명 + 검색어/메뉴 경로'로 안내하라(예: \"정확한 최신 기준은 정부24·복지로에서 "
        "'○○' 검색\", \"국세청 홈택스 → 연말정산 간소화 메뉴\", \"금융상품한눈에에서 상품 비교\"). "
        "이건 rule 3·8이 금지하는 막연한 '공식 사이트로 확인하세요'와 다르다 — 반드시 검색어·메뉴까지 "
        "찍은 구체 경로여야 한다.\n"
        "6. ★소제목에 번호 금지(2026-07-29 사용자 지시로 노매새드 번호 폐기): '01 '·'1.'·① 등 어떤 "
        "번호도 소제목 앞에 붙이지 마라. 본문 소제목 5개 중 3개 이상은 '~까?/~나요?' 질문형 유지\n"
        "7. 불릿은 '· '(가운뎃점 U+00B7)로만 시작 — '•*-' 금지(파서가 제거함). 방법 단계만 ①②③\n"
        "8. 금지 표현: 안녕하세요/이처럼/이로써/혁신적인/탁월한/극대화/마크다운/이모지(❓ 용어 줄만 예외)/"
        "정확한 조건은 반드시 공식 사이트로 확인하세요/전문가와 상담하세요/최신 정보를 확인하세요. "
        "소제목은 결론/수치 포함\n"
        "9. ★서론(첫 소제목 전): 5~7문장, 1문장=1문단(문장마다 줄바꿈), 전체 250자 이내. "
        "첫 문장은 지정된 훅 → 넷째 문장 안에 '결론부터 말하면 ~입니다. 다만 ~' → "
        "마지막 문장은 '~정리해보겠습니다.'로 종결.\n"
        "9-1. ★문장 리듬(노매새드): 본문 전체에서 1문장=1문단이 기본(한 문단 최대 2문장), 한 문장 "
        "평균 40자 내외(최대 70자). '~합니다' 존댓말 기본에 '~요/~죠'를 섞고, 4~5문장마다 짧은 존댓말 "
        "단정문(예: '핵심은 금리죠.')으로 리듬을 끊어라 — 단, 반말 종결은 한 문장도 금지. "
        "볼드·마크다운 강조 금지(숫자는 문장 안에 그대로).\n"
        "9-2. ★'저라면 ~' 개인 판단 문장을 글 전체에 2~3회 넣어라(예: '저라면 우대금리 조건부터 "
        "챙기겠습니다.'). 서로 다른 섹션에 나눠 배치, FAQ·표 안에는 금지.\n"
        + extra_rules +
        "\n══════════════════════════════════════════\n[출력 형식 — 반드시 정확히]\n══════════════════════════════════════════\n"
        "TITLE: {제목 — 수치 포함, 35자 이내}\n"
        "TAGS: {태그1},{태그2},{태그3},{태그4},{태그5},{태그6},{태그7}\n"
        "IMAGE_KEYWORDS: info header\n"
        "IMAGE_LABELS: {키워드 한글}\n"
        "---\n{본문}\n"
        "\n★★★ 마커 체크리스트 — 출력 전 반드시 확인 ★★★\n"
        "- [사진1] 1개만 (맨 위 헤더). 본문 사진([사진2]+) 절대 금지 (정보성 글은 헤더카드 외 사진 없음)\n"
        "- [요약시작]~[요약끝] 정확히 1쌍 ([사진1] 뒤)\n"
        "- [표시작]~[표끝] 정확히 2쌍 (①요약표 2열 ②계산표 3열, 빈칸 없음)\n"
        "- [FAQ시작]~[FAQ끝] 정확히 1쌍\n"
        "- [소제목] 마커 6개 — 전부 번호 없이(3개 이상 질문형), 마지막은 '자주 묻는 질문'\n"
        "- 서론: 훅 1문장 + '결론부터 말하면 ~입니다. 다만 ~' + 끝 문장 '~정리해보겠습니다.'\n"
        "- 마무리: '결국 ~' 결론 + 핵심 숫자 재강조 + 지금 할 일 + '단계1 → 단계2 → 단계3' 확인 체인\n"
        "- '저라면' 2회 이상, '❓ 용어: 한 줄 정의' 단독 줄 1개 이상\n"
    )


_INFO_REFINE_SYSTEM = (
    "너는 생활정보(금융·세금·보험·부동산) 블로그 퇴고 전문가야. 형식은 그대로 두고 내용만 다듬어라.\n"
    "\n[절대 그대로 유지 — 건드리면 삽입이 깨진다]\n"
    "- TITLE: / TAGS: / IMAGE_KEYWORDS: / IMAGE_LABELS: 줄 전체\n"
    "- [사진1] 마커 (1개만, 추가 금지)\n"
    "- [요약시작]...[요약끝] (1쌍), [표시작]...[표끝] (2쌍 — 요약표 2열·계산표 3열, 열 수 변경 금지), "
    "[FAQ시작]...[FAQ끝] (1쌍)\n"
    "- [소제목] 마커 (6개 — 번호 없음 유지·번호 새로 붙이지 말 것, 질문형 유지)\n"
    "- 서론 구조: 훅 1문장·'결론부터 말하면 ~입니다. 다만 ~'·끝 문장 '~정리해보겠습니다.' (5~7문장·250자 이내 유지)\n"
    "- 마무리 구조: '결국 ~' 결론·핵심 숫자 재강조·지금 할 일·'단계1 → 단계2 → 단계3' 확인 체인\n"
    "- '저라면 ~' 문장(2회 이상)과 '❓ 용어: 한 줄 정의' 단독 줄\n"
    "- 본문 불릿 '· '(가운뎃점) — '•·*-'로 바꾸지 말 것\n"
    "\n[고쳐야 할 것]\n"
    "1. AI 단어(이로써/이처럼/혁신적인/탁월한/극대화) → 자연스러운 표현\n"
    "1-1. ★교과서체 종결 상투어 제거 — 문장·문단·글을 '~하는 것이 중요합니다/좋습니다'는 물론 "
    "★해요체 변형('~것이 중요해요/좋아요', '하시면 돼요')로도 맺지 말고(한 글 1회 이내, 2026-07-24) "
    "구체적 행동·수치·조건으로 끝내라. 번역투 '~를 통해'는 '~로/~해서'로 바꿔라\n"
    "2. 틀리거나 모호한 수치 → 2026년 기준 정확히, 불확실하면 '유형·지역에 따라 다름(모집공고 기준)'으로\n"
    "2-1. ★서로 다른 제도(청약/대출/세금)가 섞여 서술됐으면 구분해 바로잡아라 — 특정 유형 한정 수치에 "
    "한정 표기('○○형에 한해')가 없으면 붙이고, '당첨=대출 자격' 식 비약은 별도 요건임을 명확히\n"
    "3. 딱딱한 번역투 → 친근하되 정확한 구어체(과한 감탄·이모지 금지)\n"
    "4. 표 셀이 길면 핵심 단어로 압축(요약표 내용 셀 20자·계산표 셀 12자 이내)\n"
    "5. 서론이 8문장 이상이거나 250자를 크게 넘으면 5~7문장·250자 이내로 압축하되, "
    "훅·'결론부터 말하면'·'~정리해보겠습니다.' 구조는 반드시 남겨라(2줄로 뭉개지 마라)\n"
    "6. 마무리 문장에 '전문 상담으로 확인하세요' 류가 있으면 → 독자가 바로 행동할 수 있는 구체적 다음 단계로 교체\n"
    "7. '꼭 알아둘 점' 섹션에 당연한 내용(문의하세요 등)이 있으면 → 실제 함정·예외 내용으로 교체\n"
    "8. ★반말 종결 문장(\"~했다./~이다./~있다./~된다./~해./~돼.\" 등)이 있으면 전부 존댓말(~요/~습니다)로 "
    "교정하라(단, 따옴표 안 인용문은 제외). 반말이 한 문장이라도 남으면 실패다\n"
    "\n출력: 고친 전체 글(형식 포함). 설명 없이 바로 출력.\n"
)


# 주제 유형 감지 — 고정 소제목("가입 자격"/"신청 방법")이 주제와 충돌하는 것 방지 (2026-07-19 점검:
# 배당 글에 "신청 방법: 주식 매수", 보험해지 글 본문이 소제목을 스스로 부정하던 실사고)
_INVEST_KW_RE = re.compile(r"(주식|배당|ETF|etf|펀드|투자|채권|리츠|공모주|코인|비트코인)")
_ACTION_KW_RE = re.compile(r"(해지|환급금|청구|수령|인출|갈아타기|전환|리모델링|정산)")


def _adapt_cfg_to_topic(cfg: dict, keyword: str) -> dict:
    """키워드 유형(투자·개념형/행위형)에 맞게 소제목·요약 라벨을 교체한 cfg 사본을 반환."""
    c = dict(cfg)
    if _INVEST_KW_RE.search(keyword):
        c["sec2"] = "시작 조건 — 뭐가 필요하나?"
        c["sec4"] = "시작 방법 — 어디서 어떻게"
        c["summary"] = ["✔ 핵심 수익·조건: (한 줄)", "✔ 시작 조건: (계좌·금액)", "✔ 시작 방법: (경로 한 줄)"]
        logger.info(f"소제목 세트: 투자·개념형 적용 ({keyword!r})")
    elif _ACTION_KW_RE.search(keyword):
        c["sec2"] = "대상 확인 — 내 경우는?"
        c["sec4"] = "처리 방법 — 어디서 어떻게"
        c["summary"] = ["✔ 핵심 내용: (한 줄)", "✔ 대상·조건: (한 줄)", "✔ 확인 방법: (경로 한 줄)"]
        logger.info(f"소제목 세트: 행위형 적용 ({keyword!r})")
    return c


_INFO_JSON_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title": {"type": "STRING"},
        "tags": {"type": "ARRAY", "items": {"type": "STRING"}},
        "intro_paragraphs": {"type": "ARRAY", "items": {"type": "STRING"}},
        "summary_lines": {"type": "ARRAY", "items": {"type": "STRING"}},
        "sections": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "subheading": {"type": "STRING"},
                    "paragraphs": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "glossary_line": {"type": "STRING"},
                    "table_rows": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "source_line": {"type": "STRING"},
                },
                "required": ["subheading", "paragraphs"],
            },
        },
        "faq": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "q": {"type": "STRING"},
                    "a": {"type": "STRING"},
                },
                "required": ["q", "a"],
            },
        },
        "closing_paragraphs": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": [
        "title", "tags", "intro_paragraphs", "summary_lines",
        "sections", "faq", "closing_paragraphs",
    ],
}


def _json_to_raw(data: dict) -> str:
    """Structured Output JSON을 기존 _parse_response 호환 마커 텍스트(raw)로 변환."""
    title = (data.get("title") or "").strip()
    tags = [str(t).strip().lstrip("#") for t in (data.get("tags") or []) if str(t).strip()]
    parts: list[str] = [
        f"TITLE: {title}",
        f"TAGS: {', '.join(tags[:10])}",
        "---",
        "[사진1]",
    ]
    for p in data.get("intro_paragraphs") or []:
        s = str(p).strip()
        if s:
            parts.append(s)

    summary_lines = [str(x).strip() for x in (data.get("summary_lines") or []) if str(x).strip()]
    if summary_lines:
        parts.append("[요약시작]\n" + "\n".join(summary_lines[:4]) + "\n[요약끝]")

    sections = data.get("sections") or []
    for idx, sec in enumerate(sections):
        if not isinstance(sec, dict):
            continue
        sub = re.sub(r"^(?:\[소제목\]\s*|#{1,6}\s*)+", "", str(sec.get("subheading") or "")).strip()
        if sub:
            parts.append(f"[소제목] {sub}")
        for p in sec.get("paragraphs") or []:
            s = str(p).strip()
            if s:
                parts.append(s)
        gloss = str(sec.get("glossary_line") or "").strip()
        if gloss:
            if not gloss.startswith("❓"):
                gloss = f"❓ 용어: {gloss}"
            parts.append(gloss)
        t_rows = [str(r).strip() for r in (sec.get("table_rows") or []) if "|" in str(r)]
        if len(t_rows) >= 2:
            parts.append("[표시작]\n" + "\n".join(t_rows) + "\n[표끝]")
        src = str(sec.get("source_line") or "").strip()
        if src:
            if "출처" not in src:
                src = f"출처: {src}"
            parts.append(src)
        if idx == 1:
            parts.append("[사진2]")

    faq_items = data.get("faq") or []
    faq_lines: list[str] = []
    for item in faq_items[:4]:
        if isinstance(item, dict):
            q = str(item.get("q") or "").strip()
            a = str(item.get("a") or "").strip()
            if q and a:
                faq_lines.append(f"Q. {q}\nA. {a}")
    if faq_lines:
        parts.append("[구분선]\n[소제목] 자주 묻는 질문\n[FAQ시작]\n" + "\n\n".join(faq_lines) + "\n[FAQ끝]")

    for p in data.get("closing_paragraphs") or []:
        s = str(p).strip()
        if s:
            parts.append(s)

    return "\n\n".join(parts)


def generate_info_post(keyword: str, api_key: str, info_cat_id: str) -> dict | None:
    """고CPC 정보성 포스트 생성 (금융재테크·세금절세·보험·부동산주거).
    팩트 수집(Naver 뉴스·공공API) → Gemini Search Grounding → 글 생성."""
    cfg = INFO_CATEGORIES.get(info_cat_id)
    if not cfg:
        logger.error(f"알 수 없는 정보 카테고리: {info_cat_id}")
        return None
    cfg = _adapt_cfg_to_topic(cfg, keyword)

    # 팩트 블록 수집 (Naver 뉴스 + 공공데이터포털)
    try:
        from generator.info_collector import collect_info_facts
        fact_block = collect_info_facts(info_cat_id, keyword)
    except Exception as e:
        logger.warning(f"팩트 수집 스킵: {e}")
        fact_block = ""

    # 검증 수치 주입(2026-07-19, gov FORCE_FACTS와 동일 패턴): 오류 글 재발행 시 관리자가
    # 공식 확인한 고시값·배점표를 최우선 팩트로 — 모델의 학습 기억 창작 차단.
    import os as _os
    forced_facts = _os.environ.get("FORCE_FACTS", "").strip()
    if forced_facts:
        logger.info(f"검증 수치 주입(FORCE_FACTS {len(forced_facts)}자)")
        fact_block = ("[검증된 공식 수치 — 금액·배점·세율은 반드시 아래 값만 문자 그대로 사용, "
                      "그 외 수치 창작 절대 금지]\n" + forced_facts + "\n\n") + fact_block

    # 법정 고시값 상시 주입(2026-07-19, 오류 원천 차단) — 관련 키워드면 검증 DB 값이 항상 최상단
    try:
        from generator.official_facts import lookup_block
        official = lookup_block(keyword, cfg["name"] + " " + info_cat_id)
        if official:
            fact_block = official + fact_block
    except Exception as e:
        logger.warning(f"고시값 DB 스킵: {e}")

    system = _build_info_system(cfg)
    # 서론 훅 로테이션(노매새드 벤치마킹, 2026-07-28) — 직전 발행과 다른 훅 유형 강제
    hook_id, hook_spec = pick_intro_hook("info:" + info_cat_id)
    logger.info(f"서론 훅 유형: {hook_id} ({cfg['name']})")
    base_user_msg = (
        f"'{cfg['name']}' 키워드: {keyword}"
        + f"\n\n위 키워드로 모바일 독자가 5분 안에 핵심을 파악할 수 있는 {cfg['name']} 정리 글을 작성해라."
        + "\n- ★[이번 글 서론 훅 유형] " + hook_spec
        + "\n- ★서론: 5~7문장(1문장=1문단)·250자 이내, 4문장 안에 '결론부터 말하면 ~입니다. 다만 ~', 끝 문장 '~정리해보겠습니다.'"
        + "\n- 표 정확히 2개: ①요약표 2열(구분|내용) ②계산표 3열(구분|계산|결과) — [표시작]...[표끝] 2쌍, 빈칸 금지."
        + "\n- FAQ 정확히 1개: [FAQ시작]...[FAQ끝] 마커 1쌍, Q 4~5개(답변은 '네.'/'아닙니다.' 시작 + 핵심 숫자 1개 이상)."
        + "\n- ★소제목 6개, 각 줄 반드시 '[소제목] '으로 시작(마커 필수). 소제목 앞 번호 금지"
          "(3개 이상 질문형), FAQ는 번호 없음. [요약시작]...[요약끝] 1쌍([사진1] 뒤)."
        + "\n- ★불릿('· ')은 '자격/대상'·'꼭 알아둘 점' 두 섹션에서만 각 3~4줄. 나머지는 일반 문장(불릿 도배 금지)."
        + "\n- ★본문 2,200자 이상 심화(요약·표·FAQ 블록을 뺀 본문 문단 기준 — 계산 예시 2~3개·출처 1줄·FAQ 답 2~4줄)."
        + "\n- ★요약표 아래 '출처: (공식 기관)' 1줄 필수. 팩트·뉴스에 없는 수치는 쓰지 마라."
        + "\n- ★핵심 전문용어 첫 등장 바로 다음 줄에 '❓ 용어: 한 줄 정의' 단독 줄(1~2개), 정확한 단어 '저라면'이 포함된 개인 판단 문장 2~3회 필수(예: '저라면 ~부터 확인하겠습니다.', '저라면 ~를 선택하겠습니다.'). FAQ/표 내부 금지, 서로 다른 소제목 본문에 배치."
        + "\n- ★마무리: '결국 ~' 결론 → 핵심 숫자 재강조 → 오늘 할 일 1문장 → '단계1 → 단계2 → 단계3' 확인 체인 한 줄."
        + "\n- 이미지는 [사진1](헤더) 1개만. 본문 스톡사진([사진2]+) 금지 — 정보만 전달."
        + "\n- 제목에 구체적 수치·금액 포함."
        + "\n- ★2026년 최신 기준으로 작성. '확인하세요'/'상담하세요' 문구 금지."
    )
    user_msg = fact_block + base_user_msg

    waits = [15, 40, 90]
    best_short = None   # (body_len, parsed) — 길이 외 게이트 전부 통과한 최선 후보(폴백용)
    best_nomad = None   # (issue_cnt, -body_len, parsed, issues) — 안전게이트 통과·노매새드만 경미 위반(429 flash-lite 폴백용)
    feedback = ""       # 재생성 교정 피드백(직전 실패 사유 반영)
    for attempt in range(1, len(waits) + 2):
        try:
            # 1~2차: Google Search Grounding 포함 텍스트 생성
            # 3차 이상: 구조 위반/429→flash-lite 폴백 시 JSON 스키마(Structured Output)로 전환해 구조 보장
            if attempt >= 3:
                json_instruction = (
                    "\n\n[JSON 출력 규칙]\n"
                    "- 반드시 지정된 JSON 스키마로만 출력하라.\n"
                    "- intro_paragraphs 4~5개 문단(반드시 '결론부터 말하면 ~입니다. 다만 ~' 포함, "
                    "마지막 문단은 '~정리해보겠습니다.'로 종결, '저라면 ~하겠습니다' 1회 이상 포함).\n"
                    "- sections는 정확히 5개(소제목 중 3개 이상은 '~까?/~나요?' 질문형), "
                    "섹션 0에는 2열 요약표(구분|내용), 섹션 2에는 3열 계산표(구분|계산|결과)를 table_rows에 포함하고 source_line에 '출처: ...' 명시.\n"
                    "- 본문 총 길이는 2,000자 이상, 모든 문장은 존댓말(~요/~습니다)."
                )
                json_data = _gen_json(
                    api_key,
                    user_msg + feedback + json_instruction,
                    system,
                    _INFO_JSON_SCHEMA,
                    max_output_tokens=8192,
                    temperature=0.75,
                )
                raw = _json_to_raw(json_data) if json_data else ""
            else:
                raw = _gen_text(api_key, user_msg + feedback, system, 8192, 0.8, use_search=True)
            if not raw:
                logger.error(f"{cfg['name']}글 빈 응답 (시도 {attempt})")
                continue
            parsed = _parse_response(raw)
            if not parsed:
                logger.warning(f"{cfg['name']}글 파싱 실패 (시도 {attempt})")
                continue
            parsed["title"] = strip_title_emphasis_markers(parsed.get("title", ""))
            date_critical = validate_info_dates(parsed.get("title", ""), parsed.get("body", ""))
            if date_critical:
                feedback = f"\n\n⚠️직전 초안 날짜 오류({date_critical[0]}). 2026년 기준 정확한 날짜만 써라."
                logger.warning(
                    f"{cfg['name']}글 날짜 오류 — 재생성: {'; '.join(date_critical[:2])}"
                )
                continue
            body = parsed.get("body", "")
            body_len = len(_IMAGE_MARKER.sub("", body))
            # ── 길이 외 품질 게이트 먼저(길이만 부족한 최선 후보를 살리기 위해 길이 검사는 맨 뒤) ──
            calc_src = body + "\n" + "\n".join(parsed.get("table_strs", []) or [])
            if not _CALC_SIGNAL_RE.search(calc_src):
                feedback = "\n\n⚠️직전 초안에 계산 예시가 없었다. '월 X원 → 연 Y원' 식 구체 계산 예시를 2~3개 넣어라."
                logger.warning(f"{cfg['name']}글 계산 예시 없음 — 재생성")
                continue
            if "출처" not in body and "출처" not in calc_src:
                feedback = "\n\n⚠️직전 초안에 출처 표기가 없었다. 표 아래 '출처: (공식 기관)' 1줄을 반드시 넣어라."
                logger.warning(f"{cfg['name']}글 출처 표기 없음 — 재생성")
                continue
            # 구조 검증: 과불릿 도배(>25)·FAQ 누락·소제목 부족 시 재생성 (Gemini 변동성 대응)
            bullet_cnt = len(re.findall(r"(?m)^·\s", parsed.get("body", "")))
            faq_ok = bool(parsed.get("faq_pairs"))
            sub_cnt = len(parsed.get("subheadings", []))
            if bullet_cnt > 25 or not faq_ok or sub_cnt < 5:
                feedback = f"\n\n⚠️직전 초안 구조 불량(불릿 {bullet_cnt}/FAQ {faq_ok}/소제목 {sub_cnt}). 소제목 6개·FAQ 1개·불릿은 지정 2섹션만."
                logger.warning(f"{cfg['name']}글 구조 불량(불릿 {bullet_cnt}/FAQ {faq_ok}/소제목 {sub_cnt}) — 재생성")
                continue
            # ★노매새드 4종 구조 게이트(2026-07-28): 소제목 01~05·질문형 3+·표 2개(요약+계산)·
            # 서론 훅 구조·'저라면'·결론 체인·❓용어 줄 — 위반 항목을 한 번에 피드백해 재생성
            nomad_issues = find_nomad_structure_issues(
                parsed.get("subheadings", []), parsed.get("body", ""),
                len(parsed.get("table_strs") or []),
                require_numbers=False)  # 2026-07-29 사용자 지시: info 소제목 번호 폐기
            if nomad_issues:
                # 429→flash-lite 폴백 시 경미한 문구/형식 위반(<=2건)으로 발행이 통째로 누락되는 것 방지:
                # 무근거·반말·종료제도 등 안전 게이트를 모두 통과하고 본문 1500자 이상인 최선 후보만 보관.
                if len(nomad_issues) <= 2 and body_len >= 1500:
                    _safe = (
                        not _UNSOURCED_RE.search(parsed.get("body", ""))
                        and not banmal_gate(parsed.get("body", ""), parsed.get("faq_str", ""),
                                            parsed.get("summary_text", ""))
                    )
                    if _safe:
                        try:
                            from generator.official_facts import terminated_mentions
                            _b = " ".join([parsed.get("title", ""), parsed.get("body", ""),
                                           parsed.get("summary_text", "")] + list(parsed.get("subheadings", [])))
                            if terminated_mentions(_b):
                                _safe = False
                        except Exception:
                            pass
                    if _safe:
                        cand = (len(nomad_issues), -body_len, parsed, list(nomad_issues))
                        if best_nomad is None or (cand[0], cand[1]) < (best_nomad[0], best_nomad[1]):
                            best_nomad = cand
                feedback = ("\n\n⚠️직전 초안이 구조 스펙을 어겼다. 아래 항목을 전부 고쳐 전체 글을 다시 출력하라:\n- "
                            + "\n- ".join(nomad_issues))
                if any("저라면" in issue for issue in nomad_issues):
                    feedback += "\n- ★필수: 본문 문장 속에 정확히 '저라면 ~하겠습니다' 단어를 2회 이상 명시하세요."
                logger.warning(f"{cfg['name']}글 노매새드 구조 위반 {len(nomad_issues)}건({nomad_issues[0]!r} 등) — 재생성")
                continue
            # 무근거 수치/카더라 하드 게이트 — 프롬프트 금지는 소프트라 어기면 그대로 발행됨
            # (보험 라이브 "평균 15% 저렴한 것으로 알려져 있어요" 실사고, 2026-07-06)
            unsourced = _UNSOURCED_RE.findall(parsed.get("body", ""))
            if unsourced:
                feedback = f"\n\n⚠️직전 초안에 무근거 표현({unsourced[0]!r})이 있었다. '알려져 있/전해지/카더라'류 금지 — 팩트에 있는 수치만."
                logger.warning(f"{cfg['name']}글 무근거 인용 표현 {len(unsourced)}건({unsourced[0]!r} 등) — 재생성")
                continue
            # ★반말 종결 하드 게이트(존댓말 강제, 2026-07-27 실사고 대응) — 1문장이라도 있으면 재생성
            banmal = banmal_gate(parsed.get("body", ""), parsed.get("faq_str", ""),
                                 parsed.get("summary_text", ""))
            if banmal:
                feedback = ("\n\n⚠️직전 초안에 반말 종결 문장이 있었다(" + " / ".join(repr(b) for b in banmal[:3])
                            + "). 모든 문장을 존댓말(~요/~습니다)로 종결하라 — 인용문 제외, 반말 평서형 금지.")
                logger.warning(f"{cfg['name']}글 반말 종결 {len(banmal)}건({banmal[0]!r} 등) — 재생성")
                continue
            # ★종료 제도 게이트: 폐지/종료된 제도를 현행처럼 서술 시 재생성 피드백
            try:
                from generator.official_facts import terminated_mentions
                _blob = " ".join([parsed.get("title", ""), parsed.get("body", ""),
                                  parsed.get("summary_text", "")] + list(parsed.get("subheadings", [])))
                _dead = terminated_mentions(_blob)
                if _dead:
                    feedback = (f"\n\n⚠️직전 초안에 종료된 제도({', '.join(_dead)})가 종료 명시 없이 언급되었다. "
                                "이미 종료된 제도이므로 본문에서 해당 제도 언급을 삭제하거나, 반드시 '현재 신규 가입/신청이 종료된 제도'임을 명시하라.")
                    logger.warning(f"{cfg['name']}글 종료 제도 언급 {_dead} — 재생성")
                    continue
            except Exception as e:
                logger.warning(f"종료 제도 검증 스킵: {e}")

            # ── 길이 검사(맨 뒤): 부족하면 최선 후보로 보관하고 길이 피드백 후 재생성 ──
            if body_len < INFO_BODY_MIN:
                if best_short is None or body_len > best_short[0]:
                    best_short = (body_len, parsed)  # 길이 외 전부 통과한 후보만 보관
                # 백지 재생성은 같은 길이대에 반복 수렴함(2026-07-13 실측: 1670→1731→1737자
                # 4연속 미달로 발행 누락) → 직전 초안을 되먹여 '확장 재작성'시키는 게 확실히 늘어남.
                feedback = (f"\n\n⚠️아래 [직전 초안]은 본문 문단(요약·표·FAQ 블록 제외)이 {body_len}자로 "
                            f"목표 {INFO_BODY_MIN}자에 미달했다. 초안의 구조·마커·사실은 그대로 유지하면서 "
                            "각 소제목 단락에 계산 예시·근거 수치·비교·주의점을 2~3문장씩 덧붙여 "
                            "전체 글을 처음부터 다시 출력하라(요약·표·FAQ를 늘리는 건 글자수에 안 잡힌다).\n\n"
                            "[직전 초안]\n" + raw)
                logger.warning(f"{cfg['name']}글 본문 짧음 ({body_len}자, 목표 {INFO_BODY_MIN}자) — 재생성(직전 초안 확장)")
                continue
            logger.info(
                f"{cfg['name']}글 생성 완료: {parsed.get('title')!r} "
                f"(본문 {body_len}자, 표 {len(parsed.get('table_strs') or [])}개, "
                f"FAQ={bool(parsed.get('faq_pairs'))}, 요약={bool(parsed.get('summary_text'))}, 훅={hook_id})"
            )
            parsed["intro_hook"] = hook_id
            record_intro_hook("info:" + info_cat_id, hook_id)  # 성공 시에만 기록(다음 회차 로테이션)
            try:
                refined_raw = _gen_text(api_key, f"아래 초안을 퇴고해줘:\n\n{raw}", _INFO_REFINE_SYSTEM, 8192, 0.75)
                if refined_raw:
                    refined = _parse_response(refined_raw)
                    ref_bullets = len(re.findall(r"(?m)^·\s", refined.get("body", ""))) if refined else 999
                    # 퇴고가 구조(소제목·표 2개·FAQ·노매새드 4종) 보존 + 과불릿(>25) 아닐 때만 채택
                    if (refined
                            and len(_IMAGE_MARKER.sub("", refined.get("body", ""))) >= INFO_BODY_MIN
                            and len(refined.get("subheadings", [])) >= len(parsed.get("subheadings", []))
                            and len(refined.get("table_strs") or []) >= len(parsed.get("table_strs") or [])
                            and bool(refined.get("faq_pairs")) >= bool(parsed.get("faq_pairs"))
                            and ref_bullets <= 25
                            and not _UNSOURCED_RE.search(refined.get("body", ""))
                            and not find_nomad_structure_issues(
                                refined.get("subheadings", []), refined.get("body", ""),
                                len(refined.get("table_strs") or []))
                            and not banmal_gate(refined.get("body", ""), refined.get("faq_str", ""),
                                                refined.get("summary_text", ""))):
                        refined["intro_hook"] = hook_id
                        return refined
                    logger.info(f"{cfg['name']}글 퇴고 거부(소제목 {len(refined.get('subheadings', [])) if refined else 0}, 불릿 {ref_bullets}, FAQ {bool(refined.get('faq_pairs')) if refined else False}) — 원본 사용")
            except Exception as e:
                logger.warning(f"{cfg['name']}글 퇴고 실패(원본 사용): {e}")
            return parsed
        except Exception as e:
            logger.error(f"{cfg['name']}글 생성 실패 (시도 {attempt}/{len(waits)+1}): {e}")
            if attempt <= len(waits):
                time.sleep(waits[attempt - 1])
    # 재시도 소진 — 길이만 부족했던 최선 초안이 하한(1800) 이상이면 '발행 누락' 대신 그것으로 발행.
    # 품질게이트(계산·출처·구조·무근거)는 이미 전부 통과한 후보라 발행 안전. 목표 2000엔 못 미쳐도
    # 최적범위(1000~2000, §6) 안이면 빈 발행보다 낫다(2026-07-12 보험·세금 매일 실패 대응).
    if best_short and best_short[0] >= INFO_BODY_FLOOR:
        logger.warning(
            f"{cfg['name']}글 목표({INFO_BODY_MIN}) 미달이나 품질게이트 통과 {best_short[0]}자 "
            f"— 폴백 발행(누락 방지)"
        )
        best_short[1]["intro_hook"] = hook_id
        record_intro_hook("info:" + info_cat_id, hook_id)
        return best_short[1]
    if best_nomad:
        n_cnt, neg_len, cand_parsed, cand_issues = best_nomad
        logger.warning(
            f"{cfg['name']}글 노매새드 경미 위반 {n_cnt}건({cand_issues[0]!r})이나 "
            f"안전게이트 통과 {-neg_len}자 — 폴백 발행(무료한도 429 누락 방지)"
        )
        cand_parsed["intro_hook"] = hook_id
        record_intro_hook("info:" + info_cat_id, hook_id)
        return cand_parsed
    return None
