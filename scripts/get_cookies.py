"""
1회 실행 - 네이버 로그인 후 쿠키 저장
로컬에서: python scripts/get_cookies.py
"""
import asyncio
import datetime
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, ROOT)

from config import NAVER_ID, NAVER_PW, DATA_DIR
from playwright.async_api import async_playwright

COOKIE_PATH = os.path.join(DATA_DIR, "naver_cookies.json")


async def _wait_for_auth_cookie(page, ctx, timeout_sec: int = 300) -> bool:
    """NID_AUT 쿠키가 생기고 nid.naver.com(기기등록/2FA 등)을 벗어날 때까지 대기"""
    seen_aut = False
    for elapsed in range(timeout_sec):
        cookies = await ctx.cookies()
        names = {c["name"] for c in cookies}
        url = page.url or ""
        on_nid = "nid.naver.com" in url

        if "NID_AUT" in names and "NID_SES" in names:
            if not on_nid:
                return True
            if not seen_aut:
                seen_aut = True
                print("    [안내] 로그인 확인됨 — 브라우저의 '기기 등록 / 추가 인증' 화면을 완료해 주세요...", flush=True)

        if elapsed > 0 and elapsed % 10 == 0:
            remaining = timeout_sec - elapsed
            if seen_aut and on_nid:
                print(f"    ...기기 등록/확인 화면 완료 대기 중 ({remaining}초 남음)", flush=True)
            else:
                print(f"    ...로그인 대기 중 ({remaining}초 남음) - 브라우저 창에서 로그인을 완료해 주세요.", flush=True)
        await asyncio.sleep(1)
    return False


async def main():
    if not NAVER_ID or not NAVER_PW:
        print("[ERROR] .env에 NAVER_ID 와 NAVER_PW 를 입력하세요")
        sys.exit(1)

    async with async_playwright() as pw:
        # 사내 프록시/SSL검사로 playwright 번들 크로미움 다운로드가 막힌 환경 대비:
        # 시스템에 설치된 Chrome → Edge → 번들 크로미움 순으로 시도
        browser = None
        for ch in ("chrome", "msedge", None):
            try:
                browser = await pw.chromium.launch(
                    headless=False,
                    channel=ch,
                    args=["--disable-blink-features=AutomationControlled"],
                )
                print(f"[브라우저] {ch or 'bundled chromium'} 사용")
                break
            except Exception as e:
                print(f"[브라우저] {ch or 'chromium'} 실패: {str(e)[:70]}")
        if browser is None:
            print("[ERROR] 사용 가능한 브라우저가 없습니다 (Chrome/Edge 설치 필요)")
            sys.exit(1)
        ctx = await browser.new_context(viewport={"width": 1280, "height": 900})
        await ctx.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
        )
        page = await ctx.new_page()

        print("[1] 네이버 로그인 페이지 열기...")
        await page.goto("https://nid.naver.com/nidlogin.login")
        await page.wait_for_timeout(1000)

        # 1) '로그인 상태 유지' 체크박스 (#loginStay): 반드시 label 클릭으로 value='on' 전환
        try:
            keep_input = page.locator("#loginStay, #keep, input[name='nvlong']").first
            if await keep_input.count():
                keep_id = await keep_input.get_attribute("id") or "loginStay"
                if not await keep_input.is_checked() or (await keep_input.get_attribute("value")) == "off":
                    keep_label = page.locator(f"label[for='{keep_id}']").first
                    if await keep_label.count():
                        await keep_label.click()
                    else:
                        await keep_input.click(force=True)
                    await page.wait_for_timeout(300)
                val = await keep_input.get_attribute("value")
                chk = await keep_input.is_checked()
                print(f"    [설정] '로그인 상태 유지' 상태: checked={chk}, value={val}")
        except Exception as e:
            print(f"    [경고] '로그인 상태 유지' 자동 설정 실패: {e}")

        # 2) 'IP 보안' 스위치 (#switchIP): GitHub Actions(해외 IP) 세션 무효화 방지를 위해 OFF
        try:
            ip_input = page.locator("#switchIP, #switch, input[name='ipcheck'], input[name='ip_check']").first
            if await ip_input.count() and await ip_input.is_checked():
                ip_id = await ip_input.get_attribute("id") or "switchIP"
                ip_label = page.locator(f"label[for='{ip_id}']").first
                if await ip_label.count():
                    await ip_label.click()
                else:
                    await ip_input.click(force=True)
                await page.wait_for_timeout(300)
                print(f"    [설정] 'IP 보안' 스위치 OFF 완료 (checked={await ip_input.is_checked()})")
        except Exception as e:
            print(f"    [경고] 'IP 보안' 자동 OFF 실패: {e}")

        print("\n" + "=" * 60)
        print("★ [필수 확인] 열린 브라우저 창에서 로그인 전 아래 2가지를 꼭 확인하세요:")
        print("  1. '로그인 상태 유지' : ✅ ON  (체크되어 있어야 장기 쿠키 발급)")
        print("  2. 'IP 보안'          : ⬜ OFF (켜져 있으면 GitHub Actions 해외 IP에서 즉시 로그아웃됨)")
        print("  확인 후 아이디와 비밀번호를 직접 입력하여 로그인해 주세요.")
        print("=" * 60 + "\n")

        print("[2] 로그인 완료 대기 중... (최대 300초)")
        print("    ★ 브라우저 창에서 아이디와 비밀번호를 입력하고 로그인을 완료해 주세요.\n", flush=True)

        success = await _wait_for_auth_cookie(page, ctx, timeout_sec=300)

        if not success:
            print("\n[❌ 시간 초과] 5분 내에 로그인이 완료되지 않아 종료되었습니다.")
            print("다시 터미널에서 'python scripts/get_cookies.py'를 실행해 주세요.")
            await browser.close()
            sys.exit(1)

        await asyncio.sleep(2)
        pre_cookies = await ctx.cookies()
        pre_aut = next((c for c in pre_cookies if c["name"] == "NID_AUT"), None)
        pre_exp = pre_aut.get("expires", -1) if pre_aut else -1
        pre_exp_str = datetime.datetime.fromtimestamp(pre_exp).strftime("%Y-%m-%d %H:%M:%S") if pre_exp and pre_exp > 0 else "session"
        print(f"\n🎉 [3] 네이버 로그인 성공 확인! (NID_AUT={bool(pre_aut)}, 만료={pre_exp_str}, 현재URL={page.url})")
        print("👉 [4] 블로그 글쓰기 에디터 세션을 동기화하는 중입니다. 잠시만 기다려주세요...", flush=True)
        editor_ok = False
        try:
            await page.goto("https://section.blog.naver.com/BlogHome.naver", wait_until="domcontentloaded")
            await asyncio.sleep(2)
            await page.goto("https://blog.naver.com/GoBlogWrite.naver", wait_until="domcontentloaded")
            for _ in range(45):
                cur_url = page.url or ""
                if any(k in cur_url for k in ("PostWrite", "postwrite", "Redirect=Write")):
                    print(f"    [✅ OK] 블로그 에디터 진입 완료: {cur_url}", flush=True)
                    editor_ok = True
                    break
                if "nidlogin" in cur_url or "nid.naver.com" in cur_url:
                    print("    ★ 에디터 진입 중 추가 로그인/확인 화면이 떴습니다. 브라우저에서 완료해 주세요.", flush=True)
                    await asyncio.sleep(2)
                else:
                    await asyncio.sleep(1)
            await asyncio.sleep(2)
        except Exception as e:
            print(f"    (에디터 세션 동기화 중 예외: {e})", flush=True)

        # 쿠키 검증 후 저장 (NID_AUT / NID_SES 없으면 저장 중단)
        cookies = await ctx.cookies()
        nid_aut = next((c for c in cookies if c["name"] == "NID_AUT"), None)
        nid_ses = next((c for c in cookies if c["name"] == "NID_SES"), None)
        if not nid_aut or not nid_ses:
            print("\n" + "=" * 60)
            print(f"❌ [실패] 에디터 이동 후 인증 쿠키가 사라졌습니다! (NID_AUT={bool(nid_aut)}, NID_SES={bool(nid_ses)}, URL={page.url})")
            print(f"   (참고: 로그인 직후에는 NID_AUT={bool(pre_aut)}, 만료={pre_exp_str} 였습니다)")
            print("   기존 쿠키 파일은 덮어쓰지 않았습니다.")
            print("=" * 60 + "\n")
            await browser.close()
            sys.exit(1)

        os.makedirs(DATA_DIR, exist_ok=True)
        with open(COOKIE_PATH, "w", encoding="utf-8") as f:
            json.dump(cookies, f, ensure_ascii=False, indent=2)

        exp = nid_aut.get("expires", -1)
        print(f"\n============================================================")
        print(f"✅ [완료] 최신 쿠키 {len(cookies)}개가 정상 저장되었습니다! (에디터 확인: {'OK' if editor_ok else '미확인'})")
        print(f"   저장 위치: {COOKIE_PATH}")
        if exp and exp > 0:
            exp_dt = datetime.datetime.fromtimestamp(exp).strftime("%Y-%m-%d %H:%M:%S")
            print(f"   [장기 쿠키 확인] NID_AUT 만료 예정: {exp_dt}")
        else:
            print("   ⚠️ [참고] NID_AUT 가 세션 쿠키(expires=-1)입니다 (NID_AUT/NID_SES 자체는 포함됨).")
            print("      '로그인 상태 유지'가 켜져 있었다면 정상 동작할 수 있습니다.")
        print(f"============================================================\n")

        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
