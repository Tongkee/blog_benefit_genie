"""
HTML → 고화질 PNG 표 이미지 생성기 (cd000242-sudo/naver tableImageGenerator 패턴)

- 가로폭 640px(모바일 최적화) + device_scale_factor=2 (1280px 레티나 선명도)
- 긴 텍스트 자름(...) 없이 자동 줄바꿈(word-break: keep-all)
- 카테고리별 헤더 그라데이션 + 짝수행 줄무늬 + 카드 그림자
- 네이버 SE ONE 표(3열 고정)의 한계를 넘는 4열+ 비교표, SE 표 삽입 실패 폴백,
  또는 TABLE_AS_IMAGE=true 모드에서 사용.
"""
import html as _html
import logging
import os
import re
import tempfile

logger = logging.getLogger(__name__)

_CAT_COLORS = {
    "금융·재테크": ("#1D4ED8", "#2563EB", "#EFF6FF"),
    "금융재테크": ("#1D4ED8", "#2563EB", "#EFF6FF"),
    "세금·절세": ("#15803D", "#16A34A", "#F0FDF4"),
    "세금절세": ("#15803D", "#16A34A", "#F0FDF4"),
    "보험": ("#B45309", "#D97706", "#FFFBEB"),
    "부동산·주거": ("#6D28D9", "#7C3AED", "#F5F3FF"),
    "부동산주거": ("#6D28D9", "#7C3AED", "#F5F3FF"),
    "정부지원·혜택": ("#0E7490", "#0891B2", "#ECFEFF"),
    "정부지원혜택": ("#0E7490", "#0891B2", "#ECFEFF"),
}


def parse_pipe_table(table_str: str) -> list[list[str]]:
    """파이프(|) 구분 표 문자열 → 2차원 셀 리스트 (구분선 행 '---|---' 자동 제외)."""
    rows: list[list[str]] = []
    for raw in (table_str or "").strip().splitlines():
        line = raw.strip().strip("|").strip()
        if not line or "|" not in raw:
            continue
        cells = [c.strip() for c in line.split("|")]
        # 마크다운 구분선 행 (--- | ---) 스킵
        if all(re.fullmatch(r"[-:\s]+", c) for c in cells if c):
            continue
        if any(cells):
            rows.append(cells)
    if not rows:
        return []
    col_n = max(len(r) for r in rows)
    return [r + [""] * (col_n - len(r)) for r in rows]


def _build_table_html(
    rows: list[list[str]],
    title: str = "",
    category: str = "",
    width: int = 640,
) -> str:
    c1, c2, stripe = _CAT_COLORS.get(category, ("#1E40AF", "#2563EB", "#F8FAFC"))
    headers = rows[0]
    body_rows = rows[1:] if len(rows) > 1 else []

    th_html = "".join(f"<th>{_html.escape(h)}</th>" for h in headers)
    tr_html_parts: list[str] = []
    for r in body_rows:
        tds = []
        for idx, val in enumerate(r):
            cls = ' class="col-key"' if idx == 0 else ""
            tds.append(f"<td{cls}>{_html.escape(val)}</td>")
        tr_html_parts.append(f"<tr>{''.join(tds)}</tr>")
    tr_html = "\n".join(tr_html_parts)

    title_block = (
        f'<div class="tbl-title">{_html.escape(title)}</div>'
        if title
        else ""
    )

    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: {width}px;
    background: #FFFFFF;
    padding: 16px;
    font-family: 'Malgun Gothic', 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif;
  }}
  .wrap {{
    border-radius: 16px;
    overflow: hidden;
    border: 1px solid #E2E8F0;
    box-shadow: 0 8px 24px rgba(15, 23, 42, 0.08);
    background: #FFFFFF;
  }}
  .tbl-title {{
    background: #F8FAFC;
    color: #0F172A;
    font-size: 17px;
    font-weight: 800;
    padding: 14px 18px;
    border-bottom: 1px solid #E2E8F0;
    letter-spacing: -0.3px;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    table-layout: fixed;
  }}
  thead th {{
    background: linear-gradient(135deg, {c1} 0%, {c2} 100%);
    color: #FFFFFF;
    font-size: 14px;
    font-weight: 700;
    padding: 13px 12px;
    text-align: left;
    word-break: keep-all;
    overflow-wrap: anywhere;
  }}
  tbody td {{
    font-size: 13.5px;
    line-height: 1.55;
    color: #1E293B;
    padding: 12px 12px;
    border-top: 1px solid #E2E8F0;
    vertical-align: top;
    word-break: keep-all;
    overflow-wrap: anywhere;
  }}
  tbody tr:nth-child(even) td {{
    background: {stripe};
  }}
  tbody td.col-key {{
    font-weight: 700;
    color: #0F172A;
    width: 26%;
  }}
</style></head>
<body>
  <div class="wrap">
    {title_block}
    <table>
      <thead><tr>{th_html}</tr></thead>
      <tbody>
        {tr_html}
      </tbody>
    </table>
  </div>
</body></html>"""


async def render_table_png_async(
    browser,
    table_str: str,
    title: str = "",
    category: str = "",
    width: int = 640,
) -> str | None:
    """이미 실행 중인 async Playwright browser 인스턴스로 표 PNG 렌더링."""
    rows = parse_pipe_table(table_str)
    if len(rows) < 2:
        return None
    doc = _build_table_html(rows, title=title, category=category, width=width)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
    tmp.close()
    ctx = None
    try:
        ctx = await browser.new_context(
            viewport={"width": width, "height": 400},
            device_scale_factor=2,
        )
        pg = await ctx.new_page()
        await pg.set_content(doc, wait_until="load")
        h = await pg.evaluate("() => Math.ceil(document.body.scrollHeight)")
        await pg.set_viewport_size({"width": width, "height": max(h, 120)})
        await pg.screenshot(path=tmp.name, full_page=True)
        logger.info(f"표 PNG 렌더링 완료 ({len(rows)}행×{len(rows[0])}열, {width}×{h}px) → {tmp.name}")
        return tmp.name
    except Exception as e:
        logger.warning(f"표 PNG async 렌더링 실패: {e}")
        try:
            os.remove(tmp.name)
        except OSError:
            pass
        return None
    finally:
        if ctx:
            try:
                await ctx.close()
            except Exception:
                pass


def render_table_png(
    table_str: str,
    title: str = "",
    category: str = "",
    width: int = 640,
) -> str | None:
    """동기 환경(단독 실행/테스트)용 표 PNG 렌더링."""
    from playwright.sync_api import sync_playwright

    rows = parse_pipe_table(table_str)
    if len(rows) < 2:
        return None
    doc = _build_table_html(rows, title=title, category=category, width=width)
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
    tmp.close()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(
                viewport={"width": width, "height": 400},
                device_scale_factor=2,
            )
            pg = ctx.new_page()
            pg.set_content(doc, wait_until="load")
            h = pg.evaluate("() => Math.ceil(document.body.scrollHeight)")
            pg.set_viewport_size({"width": width, "height": max(h, 120)})
            pg.screenshot(path=tmp.name, full_page=True)
            browser.close()
        logger.info(f"표 PNG 렌더링 완료 ({len(rows)}행×{len(rows[0])}열, {width}×{h}px) → {tmp.name}")
        return tmp.name
    except Exception as e:
        logger.warning(f"표 PNG 렌더링 실패: {e}")
        try:
            os.remove(tmp.name)
        except OSError:
            pass
        return None
