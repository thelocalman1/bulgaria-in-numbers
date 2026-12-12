"""Photograph every embeddable chart as a PNG for the "Download chart as PNG" links.

Run after build_site.py. Each /embed/<slug>/ page that build_site wrote is loaded in
headless Chrome (installed on GitHub's runners) in light mode, with the wide chart, the
fonts from social/fonts and the source and credit line, and saved to site/charts/<slug>.png
at twice the screen resolution.

If a chart cannot be photographed, its download link is taken off the pages, so the site
never links to a missing file. The script then exits with an error so the run is flagged.
"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, SITE_DIR  # noqa: E402
from social_cards import find_chrome, png_size  # noqa: E402

OUT_DIR = SITE_DIR / "charts"
FONTS = ROOT / "social" / "fonts"
WIDTH = 960      # CSS pixels, matches .png .embed-card in style.css
SCALE = 2


def font_faces() -> str:
    base = FONTS.as_uri()
    return "\n".join(
        f"@font-face{{font-family:'{fam}';font-weight:{wt};src:url('{base}/{f}-latin-{wt}-normal.woff2') format('woff2')}}"
        for fam, f, weights in (("Merriweather", "merriweather", (400, 700, 900)),
                                ("IBM Plex Sans", "ibm-plex-sans", (400, 500, 600)))
        for wt in weights)


MEASURE = """<script>addEventListener('load',function(){document.fonts.ready.then(function(){
document.body.setAttribute('data-h',Math.ceil(document.querySelector('.embed-card').getBoundingClientRect().height))})})</script>"""


def still_html(page: str, measure: bool) -> str:
    """The embed page as a static, light-mode, offline picture."""
    s = re.sub(r"<script\b.*?</script>", "", page, flags=re.S)
    s = re.sub(r'<link rel="(preconnect|stylesheet)" href="https://fonts[^>]*>\n?', "", s)
    s = re.sub(r'href="/assets/style\.css[^"]*"', f'href="{(SITE_DIR / "assets" / "style.css").as_uri()}"', s)
    s = s.replace('<html lang="en">', '<html lang="en" data-theme="light">', 1)
    s = s.replace('<body class="embed">', '<body class="embed png">', 1)
    s = s.replace("</head>", f"<style>{font_faces()}</style>\n</head>", 1)
    if measure:
        s = s.replace("</body>", MEASURE + "</body>", 1)
    return s


def chrome_cmd(chrome: str, profile: str, h: int) -> list[str]:
    return [chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
            "--allow-file-access-from-files", f"--user-data-dir={profile}",
            f"--force-device-scale-factor={SCALE}", f"--window-size={WIDTH},{h}",
            "--virtual-time-budget=4000", "--default-background-color=FAFAF7FF"]


def render(chrome: str, page: str, out: Path, tmp: Path) -> None:
    src = tmp / "measure.html"
    src.write_text(still_html(page, True))
    with tempfile.TemporaryDirectory() as profile:
        dom = subprocess.run(chrome_cmd(chrome, profile, 1200) + ["--dump-dom", src.as_uri()],
                             check=True, capture_output=True, text=True, timeout=120).stdout
    m = re.search(r'data-h="(\d+)"', dom)
    if not m:
        raise RuntimeError("could not measure the chart height")
    h = int(m.group(1))
    if not 300 <= h <= 1400:
        raise RuntimeError(f"unexpected chart height {h}px")
    src = tmp / "still.html"
    src.write_text(still_html(page, False))
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run(chrome_cmd(chrome, profile, h) + [f"--screenshot={out}", src.as_uri()],
                       check=True, capture_output=True, timeout=120)
    if png_size(out) != (WIDTH * SCALE, h * SCALE):
        raise RuntimeError(f"{out.name} came out {png_size(out)}, expected {(WIDTH * SCALE, h * SCALE)}")


def drop_links(slugs: list[str]) -> None:
    """Take the PNG link for these charts off every page."""
    pats = [re.compile(rf"<!--png:{re.escape(s)}-->.*?<!--/png:{re.escape(s)}-->", re.S) for s in slugs]
    for f in SITE_DIR.rglob("*.html"):
        text = f.read_text()
        new = text
        for p in pats:
            new = p.sub("", new)
        if new != text:
            f.write_text(new)


def main(argv: list[str]) -> int:
    only = set(argv[1:])
    pages = sorted((SITE_DIR / "embed").glob("*/index.html"))
    slugs = [p.parent.name for p in pages if not only or p.parent.name in only]
    try:
        chrome = find_chrome()
    except SystemExit as exc:
        drop_links(slugs)
        print(f"FAILED {exc}")
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    failed = []
    with tempfile.TemporaryDirectory() as tmp:
        for slug in slugs:
            out = OUT_DIR / f"{slug}.png"
            try:
                render(chrome, (SITE_DIR / "embed" / slug / "index.html").read_text(), out, Path(tmp))
            except (subprocess.SubprocessError, RuntimeError, SystemExit) as exc:
                failed.append(slug)
                out.unlink(missing_ok=True)
                print(f"FAILED {slug}: {exc}")
                continue
            w, h = png_size(out)
            print(f"chart: {slug}.png  {w}x{h}  {out.stat().st_size // 1024} KB")
    drop_links(failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
