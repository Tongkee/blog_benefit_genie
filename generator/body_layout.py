"""
본문 이미지 마커([사진N]) 배치 — info/gov 공용(중복 제거).

순서(=images 리스트 순서와 일치): 헤더[사진1] · 일러스트[사진2] · 개념카드[사진3].
poster는 img_idx=마커번호-1로 매핑([naver_blog])하므로 마커 번호는 실제
images 리스트 인덱스와 정확히 일치해야 한다(누락 시 헤더 고아화).

★2026-12-10 개선(표·소제목 회피 분산 배치):
- 기존 [구분선] 기준은 첫 소제목('한눈에 보는 핵심 정보' + 표 1) 앞에 일러스트·개념카드 2장이
  연달아 겹쳐 들어가는 문제가 있었다.
- 이제 실제 소제목 목록(subheadings)과 [표삽입] 위치를 분석해:
  1) 헤더 카드([사진1]): 글 최상단 고정
  2) 일러스트([사진2]): 첫 소제목(요약/표1)을 피해 2번째 이후 중 [표삽입]이 없는 소제목 앞
  3) 개념카드([사진3]): 일러스트와 다른 중후반 소제목(3번째 이후 중 [표삽입] 없는 섹션 우선) 앞
  4) 두 이미지가 같은 소제목에 겹치지 않도록 보장(후보 부족 시 중복 삽입 대신 스킵)
"""
import re


def _subheading_after(b: str, div_pos: int) -> str:
    """[구분선] 위치(div_pos) 바로 다음의 소제목 텍스트 한 줄을 반환."""
    tail = b[div_pos:].split("\n")
    for ln in tail[1:]:  # tail[0] == "[구분선]"
        s = ln.strip()
        if s and not s.startswith("["):
            return s
    return ""


def _find_subheading_positions(b: str, subheadings: list[str] | None) -> list[tuple[int, str]]:
    """본문 내 소제목의 (삽입기준 오프셋, 소제목 텍스트) 목록을 순서대로 반환.
    FAQ/자주 묻는 질문 소제목과 중복 소제목은 제외한다."""
    results: list[tuple[int, str]] = []
    seen_texts: set[str] = set()

    if subheadings:
        search_from = 0
        for sub in subheadings:
            s = (sub or "").strip()
            if not s or s in seen_texts:
                continue
            if "자주 묻는 질문" in s or s.upper().startswith("FAQ"):
                continue
            # 줄 단위로 소제목 위치 탐색 (앞에 [구분선]이 바로 붙어 있으면 [구분선] 앞 오프셋 사용)
            pat = re.compile(rf"^[ \t]*(?:\[소제목\][ \t]*)?{re.escape(s)}[ \t]*$", re.MULTILINE)
            m = pat.search(b, search_from)
            if not m:
                m = pat.search(b)
            if m:
                pos = m.start()
                # 바로 앞 비어있지 않은 줄이 [구분선]이면 그 앞에 마커 배치
                prefix = b[:pos].rstrip("\n")
                last_nl = prefix.rfind("\n")
                prev_line = prefix[last_nl + 1:].strip() if last_nl >= 0 else prefix.strip()
                if prev_line == "[구분선]":
                    pos = last_nl + 1 if last_nl >= 0 else 0
                results.append((pos, s))
                seen_texts.add(s)
                search_from = m.end()

    # subheadings가 없거나 매칭이 부족하면 [구분선] 기준으로 폴백 수집
    if len(results) < 2:
        divs = [m.start() for m in re.finditer(r"^\[구분선\]", b, flags=re.MULTILINE)]
        for dpos in divs:
            s = _subheading_after(b, dpos)
            if not s or s in seen_texts:
                continue
            if "자주 묻는 질문" in s or s.upper().startswith("FAQ"):
                continue
            results.append((dpos, s))
            seen_texts.add(s)
        results.sort(key=lambda x: x[0])

    return results


def _section_has_table(b: str, positions: list[tuple[int, str]], idx: int) -> bool:
    """idx번째 소제목 섹션 구간 안에 [표삽입] 마커가 포함되어 있는지 여부."""
    start = positions[idx][0]
    end = positions[idx + 1][0] if idx + 1 < len(positions) else len(b)
    return "[표삽입]" in b[start:end]


def arrange_body_image_markers(
    body: str,
    has_illust: bool,
    has_concept: bool,
    subheadings: list[str] | None = None,
):
    """반환 (new_body, placed_illust, placed_concept, illust_sub, concept_sub).
    헤더[사진1]은 항상 최상단. 나머지는 표가 없는 서로 다른 소제목 앞에 분산 배치한다."""
    b = re.sub(r"^[ \t]*\[사진\d+\]\s*$\n?", "", body, flags=re.MULTILINE)
    b = re.sub(r"\[사진\d+\]", "", b)

    sub_positions = _find_subheading_positions(b, subheadings)
    total = len(sub_positions)
    has_tbl = [_section_has_table(b, sub_positions, i) for i in range(total)]

    illust_idx: int | None = None
    concept_idx: int | None = None

    # 1) 일러스트([사진2]): 첫 소제목(보통 요약+표1) 피하고, 표 없는 소제목 우선
    if has_illust and total >= 1:
        cands = (
            [i for i in range(1, total) if not has_tbl[i]]
            or [i for i in range(1, total)]
            or [0]
        )
        illust_idx = cands[0]

    # 2) 개념카드([사진3]): 일러스트와 다른 소제목 중 중후반(i>=2) + 표 없는 섹션 우선
    if has_concept and total >= 1:
        used = {illust_idx} if illust_idx is not None else set()
        cands = (
            [i for i in range(2, total) if i not in used and not has_tbl[i]]
            or [i for i in range(1, total) if i not in used and not has_tbl[i]]
            or [i for i in range(total - 1, 0, -1) if i not in used]
            or [i for i in range(total) if i not in used]
        )
        if cands:
            concept_idx = cands[0]

    # 문서 순서대로 [사진2], [사진3] 번호 부여 (poster img_idx 매핑 일관성 유지)
    # 단, 호출측은 images 리스트에 항상 [헤더, 일러스트, 개념카드] 순으로 넣으므로
    # illust_idx < concept_idx가 되도록 순서 정규화 (역전 시 인덱스 교환)
    if illust_idx is not None and concept_idx is not None and illust_idx > concept_idx:
        illust_idx, concept_idx = concept_idx, illust_idx

    place_illust = illust_idx is not None
    place_concept = concept_idx is not None

    n = 2  # 헤더=1
    illust_sub = concept_sub = ""
    inserts: list[tuple[int, str]] = []

    if place_illust:
        pos, sub_txt = sub_positions[illust_idx]
        illust_sub = sub_txt
        inserts.append((pos, f"[사진{n}]\n\n"))
        n += 1

    if place_concept:
        pos, sub_txt = sub_positions[concept_idx]
        concept_sub = sub_txt
        inserts.append((pos, f"[사진{n}]\n\n"))
        n += 1

    for pos, text in sorted(inserts, key=lambda x: -x[0]):
        b = b[:pos] + text + b[pos:]

    return "[사진1]\n" + b.lstrip("\n"), place_illust, place_concept, illust_sub, concept_sub
