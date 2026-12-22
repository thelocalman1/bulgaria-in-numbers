"""Chart blocks with PNG download and embed code, plus the embeddable chart pages.

Each indicator page calls block() where it shows a chart. block() returns the legend, the
chart and a small tools row (PNG download, embed code), and remembers the chart so that
build_site.py can write a standalone page for it at /embed/<slug>/. That page is what the
embed code loads in an iframe, and scripts/chart_png.py photographs it for the PNG.

Everything else a reader can look at (country rankings, split bars, heat maps, tile maps, the
headline figure with its small trend line) gets the same tools from visual() and headline().
tests/test_embed.py fails if a page shows a visual without them.

The credit line (source, Bulgaria in Numbers, CC BY 4.0) is part of the embedded page and
of the PNG, so it travels with the chart wherever it is reused.
"""
from __future__ import annotations

import html
from urllib.parse import quote

SITE_URL = "https://bulgariainnumbers.eu"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
EMBED_HEIGHT = 500  # px; the embedded page fits the chart to whatever height it gets

# slug -> chart entry, filled while pages are built.
CHARTS: dict[str, dict] = {}


def png_path(slug: str) -> str:
    return f"/charts/{slug}.png"


def embed_height(inner: str, headline: bool = False) -> int:
    """Height for the embed code. Line charts fit any height; lists and maps have their own."""
    if headline:
        return 510
    if 'class="heatmap"' in inner:
        return 170 + 42 * inner.count('class="hm-y"')
    if 'class="pmap"' in inner:
        return 640
    if 'class="multiples"' in inner:
        return 1030  # stacks in one column on phones
    rows = inner.count("<li")
    if not rows:
        return EMBED_HEIGHT
    extra = 270 if " seats</span>" in inner else 20  # long party names wrap
    return max(320, 150 + extra + (32 if 'class="diverging"' in inner else 25) * rows)


def embed_code(slug: str, title: str, height: int = EMBED_HEIGHT) -> str:
    return (f'<iframe src="{SITE_URL}/embed/{slug}/" title="{html.escape(title)}" width="100%" '
            f'height="{height}" style="border:0;max-width:800px" loading="lazy"></iframe>')


X_HANDLE = "BGinNumbers"
# Charts are shared with the title of the page they sit on (it names the latest figure);
# build_site.page() puts that title in place of this marker.
PAGE_TITLE = "__PAGE_TITLE__"
SHARE_ICON = ('<svg viewBox="0 0 16 16" width="15" height="15" fill="none" stroke="currentColor" '
              'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" '
              'focusable="false"><path d="M8 10.5V1.5M4.5 5 8 1.5 11.5 5M3 8.5v6h10v-6"/></svg>')


def share(page_path: str, title: str = PAGE_TITLE, png: str = "", label: str = "Share") -> str:
    """A Share control for one chart or article. Plain links (X, Facebook) and Copy link work on
    every device; on phones chart.js opens the phone's own share menu instead, with the chart
    image attached when the phone allows it. No outside scripts: the links only open X or
    Facebook when the reader clicks them.
    """
    e = html.escape
    url = SITE_URL + page_path
    x = f"https://x.com/intent/post?text={quote(title)}&url={quote(url, safe='')}&via={X_HANDLE}"
    fb = f"https://www.facebook.com/sharer/sharer.php?u={quote(url, safe='')}"
    png_attr = f' data-png="{e(png)}"' if png else ""
    return f"""<details class="share-box" data-url="{e(url)}" data-title="{e(title)}"{png_attr}>
        <summary>{SHARE_ICON}<span>{e(label)}</span></summary>
        <span class="share-links">
          <a href="{e(x)}" target="_blank" rel="noopener">X</a>
          <a href="{e(fb)}" target="_blank" rel="noopener">Facebook</a>
          <button type="button" class="copy-link" hidden>Copy link</button>
        </span>
      </details>"""


def tools(slug: str, page_path: str, title: str, share_title: str = PAGE_TITLE, noun: str = "chart",
          height: int = EMBED_HEIGHT) -> str:
    """The row under a visual: Share, PNG download and embed code."""
    e = html.escape
    return f"""<div class="chart-tools">
      {share(page_path, share_title, png_path(slug))}
      <!--png:{slug}--><a class="png-link" href="{png_path(slug)}" download="bulgaria-in-numbers-{slug}.png">Download {noun} as PNG</a><!--/png:{slug}-->
      <details class="embed-box">
        <summary>Embed this {noun}</summary>
        <p>Paste this code into your web page. The {noun} stays up to date and carries its source
        and our credit. It is free to reuse under <a href="{LICENSE_URL}">CC BY 4.0</a>.</p>
        <textarea readonly rows="4" aria-label="Embed code for this {noun}" spellcheck="false">{e(embed_code(slug, title, height))}</textarea>
        <button type="button" class="copy" hidden>Copy code</button>
      </details>
    </div>"""


def block(slug: str, page_path: str, title: str, legend: str, chart: str, source: str,
          source_url: str = "") -> str:
    """Legend, interactive chart and tools for one chart.

    title: full chart title (also the SVG label and the embed heading).
    legend: inner HTML of the legend line shown above the chart.
    source: plain-text source credit, e.g. 'Eurostat, dataset prc_hicp_minr, retrieved ...'.
    """
    # A rebuild (tests build pages more than once) simply replaces the entry.
    CHARTS[slug] = {"slug": slug, "page": page_path, "title": title, "legend": legend,
                    "chart": chart, "source": source, "source_url": source_url}
    return f"""<p class="legend">{legend}</p>
    <div class="chart-wrap">{chart}<div class="tip" role="status" hidden></div></div>
    {tools(slug, page_path, title, height=embed_height(chart))}"""


def _register(slug: str, page_path: str, title: str, inner: str, legend: str, like: str,
              source: str, source_url: str, headline: bool = False) -> None:
    if bool(like) == bool(source):
        raise ValueError(f"{slug}: give either like= or source=")
    CHARTS[slug] = {"slug": slug, "page": page_path, "title": title, "legend": legend, "chart": inner,
                    "like": like, "source": source, "source_url": source_url, "static": True,
                    "headline": headline}


def visual(slug: str, page_path: str, title: str, inner: str, *, legend: str = "", like: str = "",
           source: str = "", source_url: str = "", noun: str = "chart") -> str:
    """A ranking, split bars, heat map or map, followed by the same tools as a chart.

    title and legend (plain text: unit, period) are shown on the embed page and the PNG, where
    the text around the visual is missing, so the title must make sense on its own.
    like: slug of a chart whose source also covers this visual; otherwise give source.
    """
    _register(slug, page_path, title, inner, html.escape(legend), like, source, source_url)
    return (f'<div class="visual">{inner}</div>\n    '
            + tools(slug, page_path, title, title, noun, embed_height(inner)))


def headline(slug: str, page_path: str, title: str, inner: str, *, after: str = "", like: str = "",
             source: str = "", source_url: str = "") -> str:
    """The big figure at the top of a page with its small trend line, and the tools under it."""
    inner = inner.strip()
    _register(slug, page_path, title, f'<div class="figure">{inner}</div>', "", like, source, source_url, True)
    return f"""<div class="figure">
      {inner}
      {tools(slug, page_path, title, PAGE_TITLE, "figure", embed_height(inner, True))}{after}
    </div>"""


def credit_html(c: dict) -> str:
    e = html.escape
    if c.get("like"):
        c = {**c, **{k: CHARTS[c["like"]][k] for k in ("source", "source_url")}}
    src = (f'<a href="{e(c["source_url"])}" target="_blank" rel="noopener">{e(c["source"])}</a>'
           if c["source_url"] else e(c["source"]))
    page = SITE_URL + c["page"]
    return (f'<span class="credit">Source: {src}. Chart: <a href="{page}" target="_blank" rel="noopener">'
            f'Bulgaria in Numbers</a>, <a href="{LICENSE_URL}" target="_blank" rel="noopener">CC&nbsp;BY&nbsp;4.0</a>.</span> '
            f'<span class="embed-url">{page.replace("https://", "").rstrip("/")}</span>')


def embed_page(c: dict, head: str, scripts: str) -> str:
    """Standalone page for the iframe. head/scripts come from build_site (fonts, CSS, JS)."""
    e = html.escape
    kind = " embed-headline" if c.get("headline") else " embed-static" if c.get("static") else ""
    legend = f'\n  <p class="legend">{c["legend"]}</p>' if c["legend"] else ""
    tip = "" if c.get("static") else '<div class="tip" role="status" hidden></div>'
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(c['title'])} | Bulgaria in Numbers</title>
<meta name="robots" content="noindex">
<link rel="canonical" href="{SITE_URL}{c['page']}">
{head}
</head>
<body class="embed">
<div class="embed-card{kind}">
  <h1 class="embed-title"><a href="{SITE_URL}{c['page']}" target="_blank" rel="noopener">{e(c['title'])}</a></h1>{legend}
  <div class="chart-wrap">{c['chart']}{tip}</div>
  <p class="embed-foot">{credit_html(c)}</p>
</div>
{scripts}
</body>
</html>
"""


def pages(head: str, scripts: str) -> dict[str, str]:
    """site-relative path -> HTML for every chart registered so far."""
    return {f"embed/{c['slug']}/index.html": embed_page(c, head, scripts) for c in CHARTS.values()}


def fill_share_title(body: str, page_title: str) -> str:
    """Put the page's title (without the site name) into its chart Share controls."""
    t = page_title.removesuffix(" | Bulgaria in Numbers")
    return (body.replace(f'data-title="{PAGE_TITLE}"', f'data-title="{html.escape(t)}"')
                .replace(f"text={PAGE_TITLE}&", f"text={quote(t)}&"))
