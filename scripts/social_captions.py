"""Captions for the social pictures: facts from the page or article that the pictures do not show.

The sentences are the site's own, so every figure in them was written by the site's code from the data.
write() looks first in the section the chart belongs to, then in the introduction. It leaves out
sentences whose numbers are all on the pictures, and keeps the page's own order.
"""
from __future__ import annotations

import re

ENOUGH = 160         # stop looking in further sections after this many
LITTLE = 60          # below this, take facts on other topics too
LIMIT = 420          # characters of text, before the hashtags and the link
SKIP_PART = re.compile(r"source|method|measure|why we use|counts as|how we|about the|reuse|correction|note|read the|definition|cover", re.I)
SKIP_LINE = re.compile(r"\b(listed|list runs|this page|our .* page|bar length|the chart|the charts|the table|the map|see|shown here|column|"
                       r"parties with seats|each is compared|fixed rate|usual home|counts as|full-year figures|^change in|^share of|scroll|click|tap|download|retrieved|dataset|we |our |below\.|above\.|these figures|Novinite reported)\b", re.I)
# A sentence that starts like this makes no sense without the one before it.
LEANS = re.compile(r"^(?!Bulgaria (?!.*\b(?:they|them)\b))(?:(By \d{4} the figure|At that price|By that measure|Leaving those|In \d{4}, the year before|Across the EU the ratio|It|That|This|They|These|Those|Its|Their|Both|The (share|rate|figure|same|number|gap|two|increase|drop|rest|average|actual|latter)|"
                   r"Ten|Then|But|And|So|Only|Another|One|Since|There|Most|After that|Before that|By then|Over the same|Over those|Without)\b"
                   r"|.*\b(it|they|them|that (?:month|year|age|time))\b|In \w+ (?:\d{4} )?(the average|the share|the rate)\b)", re.I)
HARD = re.compile(r"^(By \d{4} the figure|In \d{4}, the year before|Each|It|That|This|They|These|Those|Its|Their|Both|Then|But|And|So|Only|Another|One|Since|There|Most|After|Before|By then|Over th|Without|"
                  r"The (same|gap|two|increase|drop|rest|actual|latter))\b|\b(it|its|they|them|their|that|those|the same|the two|both|also)\b", re.I)
RANK_ONLY = re.compile(r"\b(highest|lowest|largest|biggest|youngest|oldest|smallest)\b.* (EU|euro area) countries", re.I)
YEAR = re.compile(r"^(19|20)\d\d$")


def numbers(text: str) -> set[str]:
    """The figures in a text, without years, dates, age groups and 'the 27 EU countries'."""
    text = re.sub(r"\bQ[1-4]\b|\b\d+ (EU|euro area) countries|\baged? \d+( to \d+| and over)?|\b(per|a|every) (1,000|100,000|100)\b", " ", text)
    text = re.sub(r"\b(January|February|March|April|May|June|July|August|September|October|November|December) \d{1,2}\b", " ", text)
    found = (n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text))
    return {re.sub(r"\.0+$", "", n) for n in found if not YEAR.match(n)}


def news(text: str) -> set[str]:
    """What a text can tell: its figures and its ranks, such as 'fifth highest'."""
    low = re.sub(r"\b(largest|biggest)\b", "highest", text.lower())
    ranks = re.findall(r"\b(second|third|fourth|fifth|sixth|seventh|eighth|ninth|1\dth) (highest|lowest)\b", low)
    shares = re.findall(r"\b(half|(?:a|two|three) (?:third|quarter)s?) of\b", low)
    return numbers(text) | set(shares) | {" ".join(r) for r in ranks}


def topic(slug: str) -> set[str]:
    """The words in a chart's name that say what it is about."""
    return {w.rstrip("s") for w in re.findall(r"[a-z]{4,}", slug)} - {"analysi", "headline", "bulgaria", "article", "since", "then"}


def about(text: str, words: set[str]) -> float:
    return sum(w in text.lower() for w in words) / (len(words) or 1)


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z€0-9“\"])", text) if s.strip()]


def parts(root) -> list[dict]:
    """The page's sections in order: heading, plain paragraphs and the charts in them."""
    out = [{"head": "", "text": [], "charts": set()}]

    def named(n):
        for v in n.attrs.values():
            out[-1]["charts"] |= set(re.findall(r"/charts/([a-z0-9-]+)\.png", v or ""))
        for k in n.kids:
            if not isinstance(k, str):
                named(k)

    def walk(n):
        for k in n.kids:
            if isinstance(k, str):
                continue
            if k.tag == "details" or k.has("chart-tools"):  # share and download buttons: only the chart's name
                named(k)
                continue
            if k.tag == "h1":
                out[0]["head"] = k.text()
            elif k.tag in ("h2", "h3"):
                out.append({"head": k.text(), "text": [], "charts": set()})
            elif k.tag == "p":
                cls = k.attrs.get("class") or ""
                if cls in ("", "lead", "meaning"):
                    out[-1]["text"].append(k.text())
            elif k.tag not in ("table", "svg", "figure", "nav", "script", "style", "textarea", "pre", "code", "aside", "footer", "form"):
                walk(k)
    walk(root.one(tag="article") or root)
    return out


def thoughts(paragraph: str) -> list[list[str]]:
    """Sentences, each grouped with the ones after it that lean on it."""
    out: list[list[str]] = []
    for s in sentences(paragraph):
        if out and LEANS.search(s):
            out[-1].append(s)
        else:
            out.append([s])
    return [x for x in out if not LEANS.search(x[0])]


def alone(s: str) -> str:
    """The sentence as it can stand right under the picture, or '' if it needs the one before it."""
    s = re.sub(r"^((?:Ten years earlier|A year earlier|In)(?:,? ?(?:in )?\d{4})?,?) it (was|had been) ", r"\1 the figure \2 ", s)
    return "" if HARD.search(s) else s


def trim(group: list[str], known: set[str]) -> str:
    """The group without the sentences that only repeat the picture."""
    kept: list[str] = []
    gone = False
    for s in group:                                   # a sentence that leans on a dropped one goes with it
        gone = bool(SKIP_LINE.search(s)) or gone and not alone(s)
        kept += [] if gone else [s]
    group = kept
    group = [s for s in group if news(s) - known or not RANK_ONLY.search(s) or numbers(s)]
    while group and not news(group[-1]) - known:
        group = group[:-1]
    for i in range(len(group) - 2, -1, -1):
        if not news(group[i]) - known and alone(group[i + 1]):
            group[i:i + 2] = [alone(group[i + 1])]
    return " ".join(group)


def write(root, charts: list[str], shown: str, spare: list[str] = ()) -> str:
    """Up to LIMIT characters of facts that shown (all the words on the pictures) does not have.

    charts: the pictures' chart names. spare: ready sentences, used if the page has too little text."""
    known, ps, words = news(shown), parts(root), topic(charts[0])
    usable = [i for i, p in enumerate(ps) if p["text"] and (not i or not SKIP_PART.search(p["head"]))]
    own = [i for i, p in enumerate(ps) if p["charts"] & set(charts)]
    if charts[0].startswith("article-"):
        near, rest = usable, usable                   # an article: its story from the top, all-new facts first
    else:                                             # the chart's own section, then the ones on its topic
        match = {i: about(" ".join([ps[i]["head"], *ps[i]["text"]]), words) for i in usable}
        at = own[0] if own else 0
        near = own + sorted((i for i in usable if match[i] >= .6), key=lambda i: (-match[i], i and abs(at - i)))
        rest = usable
    picked, size, places = [], 0, {}
    whole = near is rest
    for order, enough, repeats in ((near, ENOUGH, not whole), (rest, ENOUGH if whole else LITTLE, True)):
        for i in dict.fromkeys(order):
            place = places.setdefault(i, len(places))
            if size > enough:
                break
            found = []
            for j, para in enumerate(ps[i]["text"]):
                for k, group in enumerate(thoughts(para)):
                    t = trim(group, known)
                    if news(t) - known and len(set(re.findall(r"\b(?:19|20)\d\d\b", t))) < 4:
                        found.append((len(numbers(t) & known - {"100"}), -about(t, words), (place, j, k), t))
            for old, _about, where, t in sorted(found):
                if not news(t) - known or (old and not repeats) or size + len(t) > LIMIT or (old and size > ENOUGH) \
                        or any(w == where or x.split()[:3] == t.split()[:3] for w, x in picked):
                    continue
                picked.append((where, t))
                known |= news(t)
                size += len(t) + 1
    for t in spare:
        if size < LITTLE and numbers(t) - known:
            picked.append(((99, len(picked), 0), t))
            known |= numbers(t)
            size += len(t) + 1
    picked.sort()                                     # each section is a paragraph of its own
    return "\n\n".join(" ".join(t for w, t in picked if w[0] == n) for n in dict.fromkeys(w[0] for w, _t in picked))
