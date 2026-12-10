"""
에디토리얼 일러스트 생성 (Imagen 4.0 Fast) — 두번째스물하나 벤치마킹(2026-07-06).

지루한 정보성 글에 주제 맞춤 플랫 벡터 일러스트를 넣어 엔게이지먼트↑.
gov/info가 'Pexels 스톡사진이 주제와 무관'해서 본문 사진을 버렸던 문제를,
'항상 주제에 맞는' AI 일러스트로 정면 해결(§7 이미지 정책과 정합).

핵심 리스크=일관성: 약한 프롬프트면 포토리얼·깨진 텍스트로 드리프트함(실측).
→ STYLE을 앞·지배적으로 두고 텍스트/사진/차트를 강하게 금지(3연속 검증 통과).
"""
import io
import logging
import os
import tempfile

logger = logging.getLogger(__name__)

# 실측으로 확정한 안정 스타일(플랫 벡터 강제 + 텍스트/사진/차트 금지)
_STYLE = (
    "Flat 2D vector illustration, clean minimal editorial style, soft pastel color palette, "
    "simple rounded shapes, thick smooth outlines, gentle shadows, cheerful trustworthy mood. "
    "STRICTLY NOT a photograph, NOT realistic, NOT 3D render. "
    "Absolutely NO text, NO letters, NO numbers, NO words, NO signage, "
    "NO charts with labels, NO documents with writing."
)

_CAT_LABEL = {
    "금융재테크": "금융·재테크", "세금절세": "세금·절세", "보험": "보험",
    "부동산주거": "부동산·주거", "정부지원혜택": "정부지원", "gov": "정부지원",
    "tech": "IT·테크",
}


def _scene_for(keyword: str, category: str, api_key: str) -> str:
    """주제를 상징하는 영어 장면 한 문장(글자·문서·차트 금지). 실패 시 템플릿 폴백."""
    fallback = (
        f"Scene: one or two friendly cheerful Korean people with simple symbolic objects "
        f"representing the topic, warm and helpful mood."
    )
    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        # 미등록 카테고리는 한글 라벨 그대로 통과(WP 허브명 '연금·절세' 등, 2026-07-17)
        cat = _CAT_LABEL.get(category, category or "생활정보")
        prompt = (
            f"한국 생활정보 블로그 글의 삽화 장면을 짓는다. 주제: '{keyword}' (카테고리: {cat}).\n"
            "이 주제를 상징하는 '플랫 벡터 일러스트' 장면을 영어 한 문장으로 묘사하라.\n"
            "규칙: 친근한 사람 1~2명 + 주제를 '직접' 상징하는 간단한 사물만. "
            "주제와 무관한 소품·배경·직업·장소는 절대 넣지 말 것(주제 어긋남 금지). "
            "글자·문서·차트·표·간판은 절대 넣지 말 것. 밝고 안전한 분위기.\n"
            "'Scene:'으로 시작하는 영어 한 문장만 출력(설명 금지)."
        )
        resp = client.models.generate_content(
            model="gemini-2.5-flash-lite", contents=prompt
        )
        txt = (getattr(resp, "text", "") or "").strip().splitlines()
        line = next((l.strip() for l in txt if l.strip()), "")
        if line and "scene" in line.lower() and len(line) < 400:
            return line
    except Exception as e:
        logger.warning(f"일러스트 장면 생성 실패 — 템플릿 폴백: {e}")
    return fallback


_IMAGE_MODELS = (
    "gemini-3.1-flash-image",
    "gemini-2.5-flash-image",
    "gemini-3.1-flash-lite-image",
)

_CAT_PALETTE = {
    "금융재테크": ("#EEF6FF", "#2563EB", "#DBEAFE", "💰"),
    "세금절세": ("#F0FDF4", "#15803D", "#DCFCE7", "🧾"),
    "보험": ("#FEF3C7", "#B45309", "#FDE68A", "🛡️"),
    "부동산주거": ("#F5F3FF", "#6D28D9", "#EDE9FE", "🏠"),
    "정부지원혜택": ("#ECFEFF", "#0E7490", "#CFFAFE", "🏛️"),
    "gov": ("#ECFEFF", "#0E7490", "#CFFAFE", "🏛️"),
    "tech": ("#F1F5F9", "#0F172A", "#E2E8F0", "💻"),
}


_RENDERED_HTML_FALLBACKS: set[tuple[str, str]] = set()


def _render_svg_editorial_card(keyword: str, category: str, width: int = 1080) -> str | None:
    """무료 티어 429 등 AI 이미지 생성 불가 시 Playwright로 깔끔한 16:9 에디토리얼 일러스트 카드 렌더링.
    동일 (keyword, category) 중복 호출 시 같은 카드 2장 삽입을 막기 위해 1회만 생성한다."""
    key = ((keyword or "").strip(), (category or "").strip())
    if key in _RENDERED_HTML_FALLBACKS:
        logger.info(f"에디토리얼 일러스트(HTML 폴백) 중복 스킵: {keyword!r} [{category}]")
        return None
    import html as _html
    from playwright.sync_api import sync_playwright

    bg, accent, badge_bg, icon = _CAT_PALETTE.get(category, ("#F8FAFC", "#2563EB", "#E0F2FE", "📌"))
    cat_label = _CAT_LABEL.get(category, category or "생활정보")
    kw_esc = _html.escape((keyword or "핵심 가이드").strip())
    cat_esc = _html.escape(cat_label)
    height = round(width * 9 / 16)

    doc = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: {width}px; height: {height}px;
    background: linear-gradient(135deg, {bg} 0%, #FFFFFF 100%);
    font-family: 'Malgun Gothic', 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif;
    display: flex; align-items: center; justify-content: center;
    overflow: hidden; position: relative;
  }}
  .deco1 {{
    position: absolute; width: 380px; height: 380px; border-radius: 50%;
    background: {badge_bg}; opacity: 0.55; top: -110px; right: -90px;
  }}
  .deco2 {{
    position: absolute; width: 260px; height: 260px; border-radius: 50%;
    background: {badge_bg}; opacity: 0.4; bottom: -80px; left: -60px;
  }}
  .card {{
    position: relative; z-index: 2;
    width: 84%; background: rgba(255,255,255,0.92);
    border: 2px solid {badge_bg}; border-radius: 28px;
    padding: 52px 58px; box-shadow: 0 18px 42px rgba(15,23,42,0.08);
    display: flex; align-items: center; gap: 40px;
  }}
  .icon-box {{
    flex: 0 0 148px; height: 148px; border-radius: 32px;
    background: {badge_bg}; display: flex; align-items: center; justify-content: center;
    font-size: 74px;
  }}
  .text-box {{ flex: 1; }}
  .badge {{
    display: inline-block; background: {accent}; color: #fff;
    font-size: 20px; font-weight: 700; padding: 8px 18px;
    border-radius: 999px; margin-bottom: 18px; letter-spacing: -0.3px;
  }}
  .title {{
    font-size: 42px; font-weight: 800; color: #0F172A;
    line-height: 1.32; word-break: keep-all; letter-spacing: -1px;
  }}
  .sub {{
    margin-top: 16px; font-size: 22px; color: #475569; font-weight: 500;
  }}
</style></head>
<body>
  <div class="deco1"></div><div class="deco2"></div>
  <div class="card">
    <div class="icon-box">{icon}</div>
    <div class="text-box">
      <div class="badge">{cat_esc} 핵심 가이드</div>
      <div class="title">{kw_esc}</div>
      <div class="sub">2026년 최신 기준 · 핵심 조건과 신청 포인트 한눈에 정리</div>
    </div>
  </div>
</body></html>"""
    try:
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
        tmp.close()
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": width, "height": height})
            page.set_content(doc, wait_until="load")
            page.screenshot(path=tmp.name)
            browser.close()
        _RENDERED_HTML_FALLBACKS.add(key)
        logger.info(f"에디토리얼 일러스트(HTML 폴백) 생성: {keyword!r} [{category}] → {tmp.name}")
        return tmp.name
    except Exception as e:
        logger.warning(f"에디토리얼 일러스트 HTML 폴백 실패(무시): {e}")
        return None


def _generate_cloudflare_flux(prompt: str, width: int = 1080) -> str | None:
    """Cloudflare Workers AI (@cf/black-forest-labs/flux-1-schnell, 무료 일 10,000 Neurons)로 일러스트 PNG 생성."""
    acc = os.getenv("CF_ACCOUNT_ID", "").strip()
    tok = os.getenv("CF_API_TOKEN", "").strip()
    if not acc or not tok:
        return None
    try:
        import base64
        import requests
        from PIL import Image as PILImage, ImageOps

        url = f"https://api.cloudflare.com/client/v4/accounts/{acc}/ai/run/@cf/black-forest-labs/flux-1-schnell"
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
            json={"prompt": prompt, "steps": 4},
            timeout=45,
        )
        if resp.status_code != 200:
            logger.warning(f"Cloudflare Flux 실패 (HTTP {resp.status_code}): {resp.text[:120]}")
            return None
        b64 = (resp.json().get("result") or {}).get("image")
        if not b64:
            logger.warning("Cloudflare Flux 응답에 image 필드 없음")
            return None
        img = PILImage.open(io.BytesIO(base64.b64decode(b64))).convert("RGB")
        h = round(width * 9 / 16)
        # 원본 비율(1:1 등) 찌그러짐 없이 16:9 센터 크롭 + 고품질 리사이즈
        img = ImageOps.fit(img, (width, h), method=PILImage.LANCZOS)
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
        img.save(tmp.name, "PNG")
        tmp.close()
        logger.info(f"에디토리얼 AI 일러스트 생성(Cloudflare Flux) → {tmp.name}")
        return tmp.name
    except Exception as e:
        logger.warning(f"Cloudflare Flux 일러스트 실패: {e}")
        return None


def generate_editorial_illustration(
    keyword: str, category: str = "금융재테크", api_key: str = "",
    width: int = 1080,
) -> str | None:
    """주제 맞춤 플랫 벡터 일러스트 PNG 생성 → 임시파일 경로.
    1순위: Cloudflare Workers AI (flux-1-schnell, 무료)
    2순위: Gemini 최신 이미지 모델(generate_content + IMAGE 모달리티)
    3순위: Playwright HTML+SVG 에디토리얼 카드 폴백."""
    api_key = api_key or os.getenv("GOOGLE_API_KEY", "")
    scene = _scene_for(keyword, category, api_key) if api_key else (
        "Scene: friendly Korean young adult with simple symbolic objects representing the topic, warm mood."
    )
    full_prompt = f"{_STYLE} {scene}"

    # 1순위: Cloudflare Workers AI (무료 Flux)
    cf_path = _generate_cloudflare_flux(full_prompt, width=width)
    if cf_path:
        return cf_path

    # 2순위: Gemini 최신 이미지 모델
    if api_key:
        try:
            from google import genai
            from google.genai import types as gtypes
            from PIL import Image as PILImage, ImageOps

            client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
            img_bytes = None
            for model in _IMAGE_MODELS:
                try:
                    resp = client.models.generate_content(
                        model=model,
                        contents=full_prompt,
                        config=gtypes.GenerateContentConfig(response_modalities=["IMAGE"]),
                    )
                    for cand in (getattr(resp, "candidates", None) or []):
                        content = getattr(cand, "content", None)
                        for part in (getattr(content, "parts", None) or []):
                            inline = getattr(part, "inline_data", None)
                            if inline and getattr(inline, "data", None):
                                img_bytes = inline.data
                                break
                        if img_bytes:
                            break
                    if img_bytes:
                        logger.info(f"에디토리얼 AI 일러스트 생성({model}): {keyword!r} [{category}]")
                        break
                except Exception as me:
                    logger.warning(f"AI 일러스트 {model} 실패 → 다음 모델: {str(me)[:90]}")
            if img_bytes:
                img = PILImage.open(io.BytesIO(img_bytes)).convert("RGB")
                h = round(width * 9 / 16)
                img = ImageOps.fit(img, (width, h), method=PILImage.LANCZOS)
                tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
                img.save(tmp.name, "PNG")
                tmp.close()
                return tmp.name
        except Exception as e:
            logger.warning(f"에디토리얼 AI 일러스트 생성 실패 — HTML 폴백 전환: {e}")

    return _render_svg_editorial_card(keyword, category, width=width)
