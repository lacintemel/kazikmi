#!/usr/bin/env python3
"""Render the self-playing promo to a deterministic, silent 1080p WebM."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = PROJECT_ROOT / "src" / "kazikmi" / "frontend"
PROMO_HTML = FRONTEND_DIR / "promo.html"
PROMO_CSS = FRONTEND_DIR / "css" / "promo.css"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Kazık mı? tanıtımını temiz, sessiz WebM olarak dışa aktar.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "exports" / "kazikmi-mvp-tanitim-1080p.webm",
        help="Oluşturulacak CapCut uyumlu WebM yolu.",
    )
    parser.add_argument("--fps", type=int, default=30, choices=(24, 25, 30))
    parser.add_argument("--duration", type=float, default=45.0)
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument(
        "--keep-frames",
        action="store_true",
        help="Hata ayıklamak için JPEG karelerini exports/frames altında tut.",
    )
    return parser.parse_args()


def build_standalone_html() -> str:
    html = PROMO_HTML.read_text(encoding="utf-8")
    css = PROMO_CSS.read_text(encoding="utf-8")
    html, stylesheet_count = re.subn(
        r'<link\s+rel="stylesheet"\s+href="/static/css/promo\.css[^\"]*">',
        f"<style>\n{css}\n</style>",
        html,
        count=1,
    )
    html, script_count = re.subn(
        r'<script\s+src="/static/js/promo\.js[^\"]*"></script>',
        "",
        html,
        count=1,
    )
    if stylesheet_count != 1 or script_count != 1:
        raise RuntimeError("Promo HTML içindeki CSS/JS bağlantıları bulunamadı.")
    html = html.replace('<body>', '<body class="clean-preview">', 1)
    return html


def render_frames(
    frames_dir: Path,
    *,
    fps: int,
    duration: float,
    width: int,
    height: int,
) -> int:
    total_frames = round(duration * fps)
    html = build_standalone_html()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True,
            args=["--hide-scrollbars", "--force-color-profile=srgb"],
        )
        page = browser.new_page(
            viewport={"width": width, "height": height},
            device_scale_factor=1,
            locale="tr-TR",
        )
        page.set_content(html, wait_until="load", timeout=60_000)
        try:
            page.wait_for_function(
                """
                () => [...document.images].every(
                    image => image.complete && image.naturalWidth > 0
                )
                """,
                timeout=120_000,
            )
        except PlaywrightTimeoutError as exc:
            broken_images = page.eval_on_selector_all(
                "img",
                "images => images.filter(i => !i.complete || !i.naturalWidth).map(i => i.src)",
            )
            raise RuntimeError(
                "Araç fotoğrafları yüklenemedi. İnternet bağlantısını kontrol edin: "
                + ", ".join(broken_images)
            ) from exc

        dimensions = page.locator("#promoStage").bounding_box()
        if not dimensions or round(dimensions["width"]) != width or round(dimensions["height"]) != height:
            raise RuntimeError(f"Beklenmeyen sahne ölçüsü: {dimensions}")

        page.evaluate(
            """
            () => document.getAnimations().forEach(animation => animation.pause())
            """
        )
        print(f"Render başlıyor: {width}×{height}, {fps} FPS, {total_frames} kare")
        for frame_index in range(total_frames):
            current_time = frame_index * 1000 / fps
            page.evaluate(
                """
                time => document.getAnimations().forEach(animation => {
                    animation.pause();
                    animation.currentTime = time;
                })
                """,
                current_time,
            )
            page.screenshot(
                path=str(frames_dir / f"frame-{frame_index:05d}.jpg"),
                type="jpeg",
                quality=94,
                full_page=False,
            )
            if frame_index % fps == 0 or frame_index == total_frames - 1:
                second = min(duration, frame_index / fps)
                print(f"  Kareler: {second:05.1f}/{duration:.1f} sn", flush=True)
        browser.close()
    return total_frames


def find_playwright_ffmpeg() -> Path:
    cache_root = Path.home() / "Library" / "Caches" / "ms-playwright"
    candidates = sorted(cache_root.glob("ffmpeg-*/ffmpeg-mac"), reverse=True)
    if not candidates:
        raise RuntimeError("Playwright video kodlayıcısı bulunamadı.")
    return candidates[0]


def encode_webm(
    frames_dir: Path,
    output: Path,
    *,
    fps: int,
    width: int,
    height: int,
) -> None:
    ffmpeg = find_playwright_ffmpeg()
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        str(ffmpeg),
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "image2pipe",
        "-framerate",
        str(fps),
        "-vcodec",
        "mjpeg",
        "-i",
        "pipe:0",
        "-c:v",
        "libvpx",
        "-b:v",
        "12M",
        "-deadline",
        "good",
        "-cpu-used",
        "2",
        "-pix_fmt",
        "yuv420p",
        "-an",
        str(output),
    ]
    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
    )
    if process.stdin is None:
        raise RuntimeError("Video kodlayıcısının girişi açılamadı.")
    try:
        for frame_path in sorted(frames_dir.glob("frame-*.jpg")):
            process.stdin.write(frame_path.read_bytes())
    except BrokenPipeError as exc:
        raise RuntimeError("Video kodlayıcısı kareleri işlerken durdu.") from exc
    finally:
        process.stdin.close()
    return_code = process.wait()
    if return_code != 0:
        raise subprocess.CalledProcessError(
            return_code,
            command,
        )


def main() -> int:
    args = parse_args()
    if args.duration <= 0:
        raise ValueError("Süre sıfırdan büyük olmalı.")
    output = args.output.expanduser().resolve()
    if output.suffix.lower() != ".webm":
        raise ValueError("Çıkış dosyası .webm uzantılı olmalı.")
    retained_frames = PROJECT_ROOT / "exports" / "frames"

    print("Kazık mı? video dışa aktarımı")
    print(f"Çıkış: {output}")
    with tempfile.TemporaryDirectory(prefix="kazikmi-promo-") as temporary_directory:
        frames_dir = Path(temporary_directory) / "frames"
        frames_dir.mkdir()
        total_frames = render_frames(
            frames_dir,
            fps=args.fps,
            duration=args.duration,
            width=args.width,
            height=args.height,
        )
        print(f"{total_frames} kare hazır. CapCut uyumlu WebM kodlanıyor…")
        encode_webm(
            frames_dir,
            output,
            fps=args.fps,
            width=args.width,
            height=args.height,
        )
        if args.keep_frames:
            if retained_frames.exists():
                shutil.rmtree(retained_frames)
            shutil.copytree(frames_dir, retained_frames)
            print(f"Kareler korundu: {retained_frames}")

    size_mb = output.stat().st_size / (1024 * 1024)
    print(f"\nHazır: {output}")
    print(f"Dosya boyutu: {size_mb:.1f} MB · 1080p · {args.fps} FPS · sessiz WebM")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nDışa aktarma iptal edildi.", file=sys.stderr)
        raise SystemExit(130) from None
    except Exception as exc:
        print(f"\nDışa aktarma başarısız: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
