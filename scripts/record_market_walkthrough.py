#!/usr/bin/env python3
"""Record a real, interactive walkthrough of the local Araç Piyasası page."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import Locator, Page, sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = (
    PROJECT_ROOT / "exports" / "kazikmi-arac-piyasasi-profesyonel-1080p.webm"
)
WIDTH = 1920
HEIGHT = 1080


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Local Araç Piyasası sayfasını gerçek etkileşimlerle kaydet.",
    )
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000",
        help="Çalışan Kazık mı? uygulamasının adresi.",
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--pace",
        type=float,
        default=1.0,
        help="Bekleme sürelerinin çarpanı; 1.0 nihai kayıt içindir.",
    )
    return parser.parse_args()


def wait(page: Page, seconds: float, pace: float) -> None:
    page.wait_for_timeout(max(50, round(seconds * pace * 1000)))


def install_visible_cursor(page: Page) -> None:
    page.evaluate(
        """
        () => {
            const style = document.createElement('style');
            style.textContent = `
                #demoRecorderCursor {
                    position: fixed;
                    z-index: 2147483647;
                    top: 0;
                    left: 0;
                    width: 24px;
                    height: 32px;
                    pointer-events: none;
                    opacity: 0;
                    transform: translate(-80px, -80px);
                    filter: drop-shadow(0 2px 2px rgba(0,0,0,.34));
                    transition: transform .48s cubic-bezier(.22,.75,.2,1), opacity .15s;
                }
                html.demo-camera-moving #demoRecorderCursor {
                    opacity: 0 !important;
                }
                #demoSceneCurtain {
                    position: fixed;
                    z-index: 2147483646;
                    inset: 0;
                    visibility: hidden;
                    pointer-events: none;
                    background-color: #172127;
                    background-image:
                        linear-gradient(rgba(255,255,255,.045) 1px, transparent 1px),
                        linear-gradient(90deg, rgba(255,255,255,.045) 1px, transparent 1px);
                    background-size: 42px 42px;
                    opacity: 0;
                    will-change: opacity;
                }
                #demoSceneCurtain::before {
                    content: '';
                    position: absolute;
                    left: calc(50% - 72px);
                    top: calc(50% + 28px);
                    width: 144px;
                    height: 3px;
                    background: linear-gradient(90deg, #f25f3a, #ff9a68);
                }
                #demoSceneCurtain::after {
                    content: 'KAZIK MI?  /  PİYASA';
                    position: absolute;
                    left: 50%;
                    top: 50%;
                    color: rgba(255,255,255,.68);
                    font: 850 11px ui-monospace, SFMono-Regular, Menlo, monospace;
                    letter-spacing: .24em;
                    transform: translate(-50%, -50%);
                }
                .demo-section-focus {
                    position: relative;
                    z-index: 8;
                    animation: demoSectionGrow 760ms cubic-bezier(.16,.82,.2,1) both;
                    transform-origin: 50% 42%;
                }
                .demo-section-focus.demo-section-leaving {
                    animation: demoSectionLeave 420ms cubic-bezier(.4,0,.6,1) both;
                }
                @keyframes demoSectionGrow {
                    0% { transform: scale(.96); filter: brightness(.97); }
                    62% { transform: scale(1.095); filter: brightness(1.025); }
                    100% { transform: scale(1.075); filter: brightness(1); }
                }
                @keyframes demoSectionLeave {
                    from { transform: scale(1.075); }
                    to { transform: scale(1); }
                }
                #demoRecorderCursor::before {
                    content: '';
                    position: absolute;
                    inset: 0;
                    background: #10171b;
                    clip-path: polygon(0 0, 100% 72%, 61% 74%, 46% 100%);
                }
                #demoRecorderCursor::after {
                    content: '';
                    position: absolute;
                    left: 13px;
                    top: 19px;
                    width: 9px;
                    height: 9px;
                    border: 2px solid #f25f3a;
                    border-radius: 50%;
                    opacity: 0;
                }
                #demoRecorderCursor.clicking::after {
                    animation: demoCursorClick .42s ease-out;
                }
                @keyframes demoCursorClick {
                    0% { opacity: 0; transform: scale(.3); }
                    45% { opacity: 1; transform: scale(2.2); }
                    100% { opacity: 0; transform: scale(3.5); }
                }
            `;
            document.head.appendChild(style);
            const cursor = document.createElement('div');
            cursor.id = 'demoRecorderCursor';
            document.documentElement.appendChild(cursor);
            const curtain = document.createElement('div');
            curtain.id = 'demoSceneCurtain';
            document.documentElement.appendChild(curtain);
        }
        """
    )


def move_cursor(page: Page, locator: Locator, pace: float, duration: float = 0.48) -> tuple[float, float]:
    locator.wait_for(state="visible", timeout=15_000)
    box = locator.bounding_box()
    if not box:
        raise RuntimeError("İmlecin taşınacağı görünür öğe bulunamadı.")
    x = box["x"] + box["width"] / 2
    y = box["y"] + box["height"] / 2
    milliseconds = max(120, round(duration * pace * 1000))
    page.evaluate(
        """
        ([x, y, duration]) => {
            document.documentElement.classList.remove('demo-camera-moving');
            const cursor = document.getElementById('demoRecorderCursor');
            cursor.style.transitionDuration = `${duration}ms, 150ms`;
            cursor.style.opacity = '1';
            cursor.style.transform = `translate(${x}px, ${y}px)`;
        }
        """,
        [x, y, milliseconds],
    )
    page.mouse.move(x, y, steps=max(4, round(12 * pace)))
    page.wait_for_timeout(milliseconds + 80)
    return x, y


def click(page: Page, locator: Locator, pace: float, *, after: float = 0.55) -> None:
    x, y = move_cursor(page, locator, pace)
    page.evaluate(
        """
        () => {
            const cursor = document.getElementById('demoRecorderCursor');
            cursor.classList.remove('clicking');
            void cursor.offsetWidth;
            cursor.classList.add('clicking');
        }
        """
    )
    page.mouse.click(x, y)
    wait(page, after, pace)


def scene_transition_to(
    page: Page,
    locator: Locator,
    pace: float,
    *,
    top_offset: float = 90,
    duration: float = 0.95,
) -> None:
    """Reframe the real page behind a branded cinematic wipe; never show scrolling."""
    locator.wait_for(state="attached", timeout=15_000)
    page.evaluate(
        """
        async ({element, offset, duration}) => {
            const focused = document.querySelector('.demo-section-focus');
            if (focused) {
                focused.classList.add('demo-section-leaving');
                await new Promise(resolve => setTimeout(resolve, Math.min(420, duration * .2)));
                focused.classList.remove('demo-section-focus', 'demo-section-leaving');
            }
            document.documentElement.classList.add('demo-camera-moving');
            const curtain = document.querySelector('#demoSceneCurtain');
            curtain.style.visibility = 'visible';
            const cover = curtain.animate(
                [
                    {opacity: 0},
                    {opacity: 1},
                ],
                {
                    duration: duration * .38,
                    easing: 'cubic-bezier(.4,0,.2,1)',
                    fill: 'forwards',
                }
            );
            await cover.finished;
            cover.cancel();
            curtain.style.opacity = '1';

            const destination = Math.max(
                0,
                element.getBoundingClientRect().top + window.scrollY - offset
            );
            window.scrollTo({top: destination, left: 0, behavior: 'instant'});
            await new Promise(resolve => requestAnimationFrame(
                () => requestAnimationFrame(resolve)
            ));
            await new Promise(resolve => setTimeout(resolve, Math.max(120, duration * .16)));

            const reveal = curtain.animate(
                [
                    {opacity: 1},
                    {opacity: 0},
                ],
                {
                    duration: duration * .46,
                    easing: 'cubic-bezier(.22,.8,.2,1)',
                    fill: 'forwards',
                }
            );
            await reveal.finished;
            reveal.cancel();
            curtain.style.visibility = 'hidden';
            curtain.style.opacity = '0';
        }
        """,
        {
            "element": locator.element_handle(),
            "offset": top_offset,
            "duration": max(420, round(duration * pace * 1000)),
        },
    )
    wait(page, 0.3, pace)


def emphasize_section(page: Page, locator: Locator, pace: float) -> None:
    """Make the clicked real section settle slightly closer to the viewer."""
    locator.wait_for(state="visible", timeout=15_000)
    locator.evaluate(
        """
        element => {
            document.querySelectorAll('.demo-section-focus').forEach(node => {
                node.classList.remove('demo-section-focus', 'demo-section-leaving');
            });
            void element.offsetWidth;
            element.classList.add('demo-section-focus');
        }
        """
    )
    wait(page, 0.82, pace)


def type_value(page: Page, locator: Locator, value: str, pace: float) -> None:
    click(page, locator, pace, after=0.18)
    locator.press("Control+A")
    locator.press("Backspace")
    locator.press_sequentially(value, delay=max(15, round(70 * pace)))
    wait(page, 0.35, pace)


def record_walkthrough(page: Page, base_url: str, pace: float) -> None:
    print("  01 · Gerçek sayfa açılıyor", flush=True)
    page.goto(f"{base_url.rstrip('/')}/piyasa", wait_until="networkidle", timeout=60_000)
    page.wait_for_selector(".market-group", timeout=30_000)
    page.wait_for_function("document.querySelectorAll('.market-group').length === 10")
    page.wait_for_function("document.querySelectorAll('#budgetTransmission option').length > 1")
    install_visible_cursor(page)
    wait(page, 2.8, pace)

    print("  02 · Bütçe radarı sinematik geçişle açılıyor", flush=True)
    budget = page.locator(".budget-lab")
    scene_transition_to(page, budget, pace, top_offset=90, duration=0.95)
    wait(page, 0.8, pace)
    budget_input = page.locator("#budgetInput")
    click(page, budget_input, pace, after=0.2)
    emphasize_section(page, budget, pace)
    budget_input.fill("1500000")
    wait(page, 0.45, pace)
    type_value(page, page.locator("#budgetMinYear"), "2018", pace)
    type_value(page, page.locator("#budgetMaxKm"), "150000", pace)
    transmission = page.locator("#budgetTransmission")
    click(page, transmission, pace, after=0.2)
    transmission.select_option(label="Otomatik")
    wait(page, 0.7, pace)
    click(page, page.locator(".budget-submit"), pace, after=0.4)
    try:
        page.wait_for_selector("#budgetResults:not([hidden])", timeout=30_000)
    except Exception:
        state = page.evaluate(
            """
            () => ({
                budget: document.querySelector('#budgetInput').value,
                year: document.querySelector('#budgetMinYear').value,
                km: document.querySelector('#budgetMaxKm').value,
                transmission: document.querySelector('#budgetTransmission').value,
                status: document.querySelector('#budgetFinderStatus').textContent,
            })
            """
        )
        print(f"  Bütçe radarı durumu: {state}", flush=True)
        raise
    wait(page, 1.4, pace)
    results = page.locator("#budgetResults")
    scene_transition_to(page, results, pace, top_offset=205, duration=0.88)
    wait(page, 1.2, pace)

    print("  03 · Gerçek alternatifler tıklanıp öne çıkarılıyor", flush=True)
    peugeot = page.locator(".budget-lane.cheaper .budget-option").nth(0)
    honda = page.locator(".budget-lane.best_fit .budget-option").nth(0)
    citroen = page.locator(".budget-lane.stretch .budget-option").nth(0)
    click(page, peugeot.get_by_role("button", name="Kıyasla +"), pace, after=0.75)
    emphasize_section(page, results, pace)
    click(page, honda.get_by_role("button", name="Kıyasla +"), pace, after=0.85)
    wait(page, 0.7, pace)

    print("  04 · Citroën C4 X gerçek fiyat geçmişi açılıyor", flush=True)
    click(page, citroen.get_by_role("button", name="İncele"), pace, after=0.6)
    page.wait_for_selector("#instrumentSpotlight:not([hidden])", timeout=15_000)
    page.wait_for_function("document.querySelector('#historyPointCount').textContent.includes('gerçek dönem')")
    spotlight = page.locator("#instrumentSpotlight")
    scene_transition_to(page, spotlight, pace, top_offset=82, duration=0.9)
    click(page, page.locator(".spotlight-history"), pace, after=0.25)
    emphasize_section(page, spotlight, pace)
    wait(page, 1.2, pace)

    print("  05 · Araç karşılaştırmaya ve takip listesine ekleniyor", flush=True)
    click(page, page.locator("#spotlightCompare"), pace, after=0.9)
    click(page, page.locator("#spotlightWatch"), pace, after=1.0)
    wait(page, 1.1, pace)

    print("  06 · Kafa kafaya ve takip listesi açılıyor", flush=True)
    workspace = page.locator(".market-workspace")
    scene_transition_to(page, workspace, pace, top_offset=115, duration=0.92)
    wait(page, 0.8, pace)
    click(page, page.locator(".compare-card").nth(0), pace, after=0.25)
    emphasize_section(page, workspace, pace)
    wait(page, 1.2, pace)
    click(page, page.locator(".watch-row").nth(0), pace, after=0.5)
    wait(page, 1.3, pace)

    print("  07 · Piyasa tahtasında Renault modelleri açılıyor", flush=True)
    board = page.locator(".market-board")
    scene_transition_to(page, board, pace, top_offset=82, duration=0.98)
    wait(page, 0.9, pace)
    renault_row = page.locator('.market-group[data-brand="Renault"] > .market-row')
    click(page, renault_row, pace, after=0.45)
    emphasize_section(page, board, pace)
    wait(page, 2.0, pace)

    print("  08 · En sonda gerçek tüm-piyasa araması kullanılıyor", flush=True)
    search = page.locator(".market-search-shell")
    scene_transition_to(page, search, pace, top_offset=165, duration=1.0)
    wait(page, 0.9, pace)
    search_input = page.locator("#marketSearch")
    type_value(page, search_input, "BMW 3 Serisi", pace)
    emphasize_section(page, search, pace)
    page.wait_for_selector("#marketSearchResults:not([hidden])", timeout=15_000)
    wait(page, 2.0, pace)
    first_result = page.locator(".market-search-result").nth(0)
    click(page, first_result, pace, after=0.5)
    page.wait_for_selector("#instrumentSpotlight:not([hidden])", timeout=15_000)
    wait(page, 2.6, pace)


def main() -> int:
    args = parse_args()
    if args.pace <= 0:
        raise ValueError("Pace sıfırdan büyük olmalı.")
    output = args.output.expanduser().resolve()
    if output.suffix.lower() != ".webm":
        raise ValueError("Çıkış dosyası .webm uzantılı olmalı.")
    output.parent.mkdir(parents=True, exist_ok=True)

    print("Kazık mı? gerçek Araç Piyasası kaydı")
    print(f"Kaynak: {args.base_url.rstrip('/')}/piyasa")
    print(f"Çıkış: {output}")
    with (
        tempfile.TemporaryDirectory(prefix="kazikmi-real-market-") as temporary_directory,
        sync_playwright() as playwright,
    ):
        browser = playwright.chromium.launch(
            headless=True,
            args=["--hide-scrollbars", "--force-color-profile=srgb"],
        )
        context = browser.new_context(
            viewport={"width": WIDTH, "height": HEIGHT},
            locale="tr-TR",
            record_video_dir=temporary_directory,
            record_video_size={"width": WIDTH, "height": HEIGHT},
        )
        context.add_init_script(
            """
            try {
                localStorage.removeItem('kazikmi_market_compare_v1');
                localStorage.removeItem('kazikmi_market_watch_v1');
            } catch (_error) {}
            """
        )
        page = context.new_page()
        video = page.video
        if video is None:
            raise RuntimeError("Playwright video kaydı başlatılamadı.")
        record_walkthrough(page, args.base_url, args.pace)
        page.close()
        video.save_as(str(output))
        context.close()
        browser.close()

    size_mb = output.stat().st_size / (1024 * 1024)
    print(f"\nHazır: {output}")
    print(f"Dosya boyutu: {size_mb:.1f} MB · 1920×1080 · gerçek local site · sessiz WebM")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nKayıt iptal edildi.", file=sys.stderr)
        raise SystemExit(130) from None
    except Exception as exc:
        print(f"\nKayıt başarısız: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
