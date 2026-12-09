"""
네이버 블로그 자동화 정기 헬스체크 (NAVER_REFRESH 패턴)
- 1) 네이버 로그인 페이지 핵심 셀렉터(#loginStay, #switchIP) 생존 점검
- 2) NAVER_COOKIES JSON 유효성 · NID_AUT 만료일 · 헤드리스 에디터 진입 검증
- 3) Gemini API(v1beta) 3단계 폴백 모델 응답 점검

실행:
  python scripts/health_check.py
종료 코드:
  0 = 정상(또는 WARN만 있음), 1 = 치명적 장애(쿠키 만료/에디터 진입 불가/전 모델 실패)
"""
import asyncio
import datetime
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, ROOT)

from dotenv import load_dotenv

load_dotenv(os.path.join(ROOT, ".env"))


def _load_cookies() -> tuple[list[dict] | None, str]:
    raw = os.getenv("NAVER_COOKIES", "").strip()
    if raw:
        try:
            data = json.loads(raw)
            if isinstance(data, list) and data:
                return data, "env(NAVER_COOKIES)"
            return None, "env(NAVER_COOKIES) 비어있음"
        except Exception as e:
            return None, f"env(NAVER_COOKIES) JSON 파싱 실패: {e}"
    path = os.path.join(ROOT, "data", "naver_cookies.json")
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list) and data:
                return data, "file(data/naver_cookies.json)"
        except Exception as e:
            return None, f"file 파싱 실패: {e}"
    return None, "쿠키 없음"


async def check_naver(cookies: list[dict] | None) -> tuple[list[str], list[str]]:
    """returns (errors, warnings)"""
    from playwright.async_api import async_playwright

    errors: list[str] = []
    warnings: list[str] = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        try:
            # 1) 로그인 페이지 DOM 셀렉터 점검
            ctx_pub = await browser.new_context()
            pg_pub = await ctx_pub.new_page()
            await pg_pub.goto("https://nid.naver.com/nidlogin.login", wait_until="domcontentloaded", timeout=25000)
            await asyncio.sleep(1.5)
            has_stay = await pg_pub.locator("#loginStay, input[name='nvlong']").count()
            has_ip = await pg_pub.locator("#switchIP, input[name='ipcheck']").count()
            print(f"[1/3] 네이버 로그인 DOM: #loginStay={bool(has_stay)}, #switchIP={bool(has_ip)}")
            if not has_stay or not has_ip:
                warnings.append(f"네이버 로그인 DOM 변경 감지 (loginStay={bool(has_stay)}, switchIP={bool(has_ip)})")
            await ctx_pub.close()

            # 2) 쿠키 만료일 & 에디터 실제 진입 검증
            if not cookies:
                errors.append("네이버 쿠키를 불러올 수 없음")
                return errors, warnings

            now_ts = datetime.datetime.now().timestamp()
            nid_aut = next((c for c in cookies if c.get("name") == "NID_AUT"), None)
            nid_ses = next((c for c in cookies if c.get("name") == "NID_SES"), None)
            if not nid_aut or not nid_ses:
                errors.append(f"필수 인증 쿠키 누락 (NID_AUT={bool(nid_aut)}, NID_SES={bool(nid_ses)})")
                return errors, warnings

            exp = nid_aut.get("expires", -1)
            if exp and exp > 0:
                days_left = (exp - now_ts) / 86400
                exp_str = datetime.datetime.fromtimestamp(exp).strftime("%Y-%m-%d")
                print(f"[2/3] NID_AUT 만료 예정: {exp_str} (잔여 {days_left:.0f}일)")
                if days_left <= 0:
                    errors.append(f"NID_AUT 만료됨 ({exp_str})")
                elif days_left <= 7:
                    warnings.append(f"NID_AUT 만료 임박 ({exp_str}, 잔여 {days_left:.0f}일)")
            else:
                print("[2/3] NID_AUT 만료: session (expires=-1)")
                warnings.append("NID_AUT가 세션 쿠키로 저장됨 — 장기 쿠키 재발급 권장")

            ctx = await browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/125.0.0.0 Safari/537.36"
                )
            )
            clean = []
            for c in cookies:
                entry = {k: c[k] for k in ("name", "value", "domain", "path") if k in c}
                if "expires" in c and c["expires"] != -1:
                    entry["expires"] = c["expires"]
                for opt in ("httpOnly", "secure", "sameSite"):
                    if opt in c:
                        entry[opt] = c[opt]
                clean.append(entry)
            await ctx.add_cookies(clean)

            page = await ctx.new_page()
            blog_id = os.getenv("NAVER_BLOG_ID") or os.getenv("NAVER_ID") or ""
            target_url = (
                f"https://blog.naver.com/PostWriteForm.naver?blogId={blog_id}"
                if blog_id
                else "https://blog.naver.com/GoBlogWrite.naver"
            )
            await page.goto(target_url, wait_until="domcontentloaded", timeout=30000)
            await asyncio.sleep(3)
            cur_url = page.url or ""
            se_cnt = await page.locator(".se-content, .se-component, [class*='se-']").count()
            print(f"[2/3] 에디터 진입 테스트: URL={cur_url} | SE요소={se_cnt}개")
            if "nidlogin" in cur_url or "idSafetyRelease" in cur_url:
                errors.append(f"에디터 진입 실패(로그인/보호조치 리다이렉트): {cur_url}")
            elif se_cnt == 0:
                warnings.append(f"에디터 SE 요소 미감지 (URL={cur_url})")
            await ctx.close()
        finally:
            await browser.close()

    return errors, warnings


def check_gemini() -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key:
        errors.append("GOOGLE_API_KEY 미설정")
        return errors, warnings

    from google import genai
    from google.genai import types as gtypes
    from generator.content import _GEMINI_MODELS

    client = genai.Client(api_key=api_key, http_options={"api_version": "v1beta"})
    ok_models = []
    for model in _GEMINI_MODELS:
        try:
            r = client.models.generate_content(
                model=model,
                contents="OK 한 단어만 답해줘",
                config=gtypes.GenerateContentConfig(
                    system_instruction="간단히 답하세요.",
                    max_output_tokens=16,
                    thinking_config=gtypes.ThinkingConfig(thinking_budget=0),
                ),
            )
            txt = (r.text or "").strip()
            print(f"[3/3] Gemini {model:22} -> OK ({txt[:15]})")
            ok_models.append(model)
        except Exception as e:
            msg = str(e)[:110]
            print(f"[3/3] Gemini {model:22} -> WARN/ERR ({msg})")
            warnings.append(f"Gemini {model} 오류: {msg}")

    if not ok_models:
        errors.append("Gemini 폴백 체인의 모든 모델 응답 실패")
    return errors, warnings


async def main():
    print("=" * 60)
    print(f"블로그 자동화 헬스체크 시작: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 60)

    cookies, src = _load_cookies()
    print(f"쿠키 소스: {src} ({len(cookies) if cookies else 0}개)")

    nav_err, nav_warn = await check_naver(cookies)
    gem_err, gem_warn = check_gemini()

    errors = nav_err + gem_err
    warnings = nav_warn + gem_warn

    print("\n" + "=" * 60)
    print(f"요약: ERROR={len(errors)}건, WARN={len(warnings)}건")
    for w in warnings:
        print(f"  ⚠️ WARN: {w}")
    for e in errors:
        print(f"  ❌ ERROR: {e}")
    print("=" * 60)

    if errors:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
