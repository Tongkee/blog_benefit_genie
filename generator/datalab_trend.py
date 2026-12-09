"""
네이버 데이터랩 검색어트렌드 API — 실시간 키워드 트렌드 점수
타겟 독자층: 30대 여성 (gender=f, ages=["5"] = 30-34세)
12시간 캐시로 API 쿼터 절약 (1000/일 제한)
"""
import json
import logging
import os
import random
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

import requests

logger = logging.getLogger(__name__)
KST = timezone(timedelta(hours=9))

_DATALAB_URL = "https://openapi.naver.com/v1/datalab/search"
_DATALAB_HUB_URL = "https://naverapihub.apigw.ntruss.com/search-trend/v1/search"
_CACHE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "data", "datalab_cache.json"
)
_CACHE_TTL_HOURS = 12


def _load_cache() -> dict[str, float]:
    try:
        if not os.path.exists(_CACHE_PATH):
            return {}
        with open(_CACHE_PATH, encoding="utf-8") as f:
            data = json.load(f)
        cached_at_str = data.get("cached_at", "")
        if not cached_at_str:
            return {}
        cached_at = datetime.fromisoformat(cached_at_str)
        if cached_at.tzinfo is None:
            cached_at = cached_at.replace(tzinfo=KST)
        age_hours = (datetime.now(KST) - cached_at).total_seconds() / 3600
        if age_hours >= _CACHE_TTL_HOURS:
            logger.info(f"데이터랩 캐시 만료 ({age_hours:.1f}h 경과) — 재수집")
            return {}
        return data.get("scores", {})
    except Exception as e:
        logger.warning(f"데이터랩 캐시 로드 실패: {e}")
        return {}


def _save_cache(scores: dict[str, float]):
    try:
        os.makedirs(os.path.dirname(_CACHE_PATH), exist_ok=True)
        existing_path = _CACHE_PATH
        existing_scores: dict = {}
        if os.path.exists(existing_path):
            try:
                with open(existing_path, encoding="utf-8") as f:
                    existing_scores = json.load(f).get("scores", {})
            except Exception:
                pass
        existing_scores.update(scores)
        data = {
            "cached_at": datetime.now(KST).isoformat(),
            "scores": existing_scores,
        }
        with open(_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"데이터랩 캐시 저장 실패: {e}")


def _query_batch(
    keywords: list[str],
    client_id: str,
    client_secret: str,
) -> dict[str, float]:
    """최대 5개 키워드 배치 조회 → {keyword: 7일평균점수}"""
    now = datetime.now(KST)
    end_date = now.strftime("%Y-%m-%d")
    start_date = (now - timedelta(days=7)).strftime("%Y-%m-%d")

    keyword_groups = [
        {"groupName": kw, "keywords": [kw]}
        for kw in keywords[:5]
    ]

    body = {
        "startDate": start_date,
        "endDate": end_date,
        "timeUnit": "date",
        "keywordGroups": keyword_groups,
        "device": "mo",
        "gender": "f",
        "ages": ["5"],  # 30-34세
    }

    try:
        # 2026-07-31 이후 신규 발급 키는 NAVER API HUB(NCP, secret 40자) 사용
        is_hub = len(client_secret.strip()) >= 20
        url = _DATALAB_HUB_URL if is_hub else _DATALAB_URL
        headers = (
            {
                "X-NCP-APIGW-API-KEY-ID": client_id.strip(),
                "X-NCP-APIGW-API-KEY": client_secret.strip(),
                "Content-Type": "application/json",
            }
            if is_hub
            else {
                "X-Naver-Client-Id": client_id.strip(),
                "X-Naver-Client-Secret": client_secret.strip(),
                "Content-Type": "application/json",
            }
        )
        resp = requests.post(
            url,
            json=body,
            headers=headers,
            timeout=10,
        )
        resp.raise_for_status()
        result = resp.json()

        scores: dict[str, float] = {}
        for group_result in result.get("results", []):
            group_name = group_result.get("title", "")
            data_points = group_result.get("data", [])
            if data_points:
                avg = sum(d.get("ratio", 0) for d in data_points) / len(data_points)
                scores[group_name] = round(avg, 2)
            else:
                scores[group_name] = 0.0
        return scores
    except Exception as e:
        logger.warning(f"데이터랩 API 배치 오류 ({keywords}): {e}")
        return {}


_PUBLIC_TREND_URLS = [
    "https://trends.google.co.kr/trending/rss?geo=KR",
    "https://news.google.com/rss/headlines/section/topic/BUSINESS?hl=ko&gl=KR&ceid=KR:ko",
]
_STOP_TOKENS = {
    "신청", "방법", "조건", "기준", "정리", "추천", "비교", "가입", "해지",
    "조회", "환급", "계산", "총정리", "혜택", "지원", "제도", "가이드", "2026", "2025",
}


def _fetch_public_trend_corpus() -> list[str]:
    """API 키 없이 무료 RSS(Google Trends KR + Google News 경제)에서 실시간 제목 목록 수집."""
    titles: list[str] = []
    headers = {"User-Agent": "Mozilla/5.0 (compatible; BenefitGenieBot/1.0)"}
    for url in _PUBLIC_TREND_URLS:
        try:
            r = requests.get(url, headers=headers, timeout=8)
            if r.status_code != 200 or not r.content:
                continue
            root = ET.fromstring(r.content)
            for item in root.findall(".//item"):
                t = (item.findtext("title") or "").strip()
                if t:
                    titles.append(t)
                # Google Trends RSS 의 관련 뉴스 제목도 함께 포함
                for news_t in item.findall(".//{https://trends.google.com/trending/rss}news_item_title"):
                    if news_t.text and news_t.text.strip():
                        titles.append(news_t.text.strip())
        except Exception as e:
            logger.debug(f"공개 트렌드 RSS 수집 실패({url}): {e}")
    return titles


def _score_keywords_with_public_trends(keywords: list[str]) -> dict[str, float]:
    """후보 키워드의 핵심 토큰이 실시간 트렌드/경제 뉴스 제목에 등장하는 빈도로 0~100 점수화."""
    corpus = _fetch_public_trend_corpus()
    if not corpus:
        return {}
    blob = "\n".join(corpus).lower()
    raw_hits: dict[str, float] = {}
    for kw in keywords:
        tokens = [
            tok for tok in re.findall(r"[가-힣a-zA-Z0-9]{2,}", kw.lower())
            if tok not in _STOP_TOKENS
        ]
        if not tokens:
            raw_hits[kw] = 0.0
            continue
        score = 0.0
        for tok in tokens:
            cnt = blob.count(tok)
            if cnt > 0:
                # 긴 고유 명사(3글자 이상)일수록 가중치↑
                weight = 1.5 if len(tok) >= 3 else 1.0
                score += min(cnt, 10) * weight
        raw_hits[kw] = score
    max_val = max(raw_hits.values(), default=0.0)
    if max_val <= 0:
        return {}
    return {kw: round((v / max_val) * 100.0, 2) for kw, v in raw_hits.items()}


def get_keyword_trends(keywords: list[str]) -> dict[str, float]:
    """
    키워드 목록의 트렌드 점수 반환.
    1순위: 네이버 데이터랩 API (NAVER_CLIENT_ID/SECRET 설정 시)
    2순위: 무료 공개 트렌드 RSS (Google Trends KR + Google News 경제) 폴백
    Returns: {keyword: score} — score 높을수록 검색/관심도 높음 (0~100)
    """
    if not keywords:
        return {}

    # 환경 변수 직접 로드 (순환 import 방지)
    client_id = os.getenv("NAVER_CLIENT_ID", "")
    client_secret = os.getenv("NAVER_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        cache = _load_cache()
        uncached = [kw for kw in keywords if kw not in cache]
        if uncached:
            pub_scores = _score_keywords_with_public_trends(keywords)
            if pub_scores:
                _save_cache(pub_scores)
                cache.update(pub_scores)
                top3 = sorted(pub_scores.items(), key=lambda x: -x[1])[:3]
                logger.info(f"[공개 트렌드 RSS] 가중치 산출 완료 (TOP3: {top3})")
        return {kw: cache.get(kw, 0.0) for kw in keywords}

    cache = _load_cache()
    uncached = [kw for kw in keywords if kw not in cache]

    if uncached:
        logger.info(f"데이터랩 API 조회: {len(uncached)}개 키워드 (30대 여성)")
        new_scores: dict[str, float] = {}
        for i in range(0, len(uncached), 5):
            batch = uncached[i : i + 5]
            batch_scores = _query_batch(batch, client_id, client_secret)
            new_scores.update(batch_scores)
            if i + 5 < len(uncached):
                time.sleep(0.3)  # rate limit 방지

        if new_scores:
            _save_cache(new_scores)
            cache.update(new_scores)
            logger.info(
                f"데이터랩 신규 점수: "
                + ", ".join(f"{k}={v}" for k, v in sorted(new_scores.items(), key=lambda x: -x[1])[:5])
            )

    return {kw: cache.get(kw, 0.0) for kw in keywords}


def pick_trending_keyword(keywords: list[str], top_n: int = 3) -> str | None:
    """
    키워드 목록에서 트렌딩 상위 top_n 중 랜덤 1개 반환.
    API 불가 또는 모든 점수가 0이면 None 반환 (caller가 random fallback 처리).
    """
    if not keywords:
        return None

    scores = get_keyword_trends(keywords[:20])  # 쿼터 절약: 최대 20개만 조회
    if not scores or all(v == 0.0 for v in scores.values()):
        logger.debug("데이터랩 점수 없음 — 랜덤 fallback")
        return None

    sorted_kws = sorted(scores.keys(), key=lambda k: scores[k], reverse=True)
    top = sorted_kws[:top_n]
    chosen = random.choice(top)
    logger.info(
        f"[DataLab 트렌딩] 선택: {chosen!r} (점수 {scores.get(chosen, 0):.1f}) "
        f"| TOP{top_n}: {[(k, scores.get(k, 0)) for k in top]}"
    )
    return chosen
