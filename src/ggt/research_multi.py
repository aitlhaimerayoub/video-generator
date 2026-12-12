"""Multi-source, multilingual research for ANY topic (not only places). Never aborts the production:
each source is tried independently, failures are recorded in `notes`, and the result says how much was
found ("ok" / "thin" / "none") so the caller can decide (write the script, or offer a clearly labelled
fiction / own-script mode).

Sources (free, keyless): Wikipedia in the chosen language -> English Wikipedia -> keyword searches ->
Wikidata entity search (sitelinks) -> Wikimedia Commons images (freely licensed only).
"""

import html
import re

from .util import http_get, log, OfflineError
from .topic import strip_accents

COMMONS_API = "https://commons.wikimedia.org/w/api.php"
WD_API = "https://www.wikidata.org/w/api.php"
SKIP_TITLES = re.compile(
    r"\((film|album|song|single|novel|band|chanson|roman|groupe|jeu vidéo|video game|série|tv series|téléfilm|manga|anime|play|pièce|فيلم|مسلسل|مسرحية|رواية|لعبة)[^)]*\)|"
    r"\blist of\b|\bliste des?\b|قائمة|disambiguation|homonymie|توضيح|\(film\)|\(album\)|\(song\)|\(chanson\)|"
    r"\(novel\)|\(roman\)|\(band\)|\(groupe\)|video game|jeu vidéo|\bTV series\b|série télévisée|in popular culture|controvers|polémique|جدل",
    re.I,
)
FREE_LICENSE = re.compile(r"^(cc0|public domain|pd|cc[- ]by(-sa)?[- ]?\d|cc by(-sa)? \d|attribution|gfdl|no restrictions)", re.I)


def wiki_api(lang):
    return f"https://{lang}.wikipedia.org/w/api.php"


def _get(url, params, notes, what):
    try:
        return http_get(url, params, retries=2, timeout=20)
    except (OfflineError, Exception) as e:  # noqa: BLE001 - one failing source must never stop research
        notes.append(f"{what}: {str(e)[:160]}")
        log.warning("research source failed (%s): %s", what, e)
        return None


def search(lang, query, notes, limit=8):
    d = _get(
        wiki_api(lang),
        {"action": "query", "list": "search", "srsearch": query, "srlimit": limit, "format": "json", "srprop": "snippet"},
        notes,
        f"Wikipedia {lang} search '{query[:40]}'",
    )
    return [h["title"] for h in (d or {}).get("query", {}).get("search", [])]


def parse_sections(text):
    out, cur, buf = {"_lead": ""}, "_lead", []
    for line in text.splitlines():
        m = re.match(r"^(=+)\s*(.*?)\s*=+\s*$", line)
        if m:
            out[cur] = "\n".join(buf).strip()
            cur = m.group(2) if len(m.group(1)) == 2 else (cur.split(" / ")[0] + " / " + m.group(2))
            buf = []
        else:
            buf.append(line)
    out[cur] = "\n".join(buf).strip()
    return {k: v for k, v in out.items() if v}


def page(lang, title, notes):
    d = _get(
        wiki_api(lang),
        {
            "action": "query",
            "prop": "extracts|pageprops|info",
            "explaintext": 1,
            "exsectionformat": "wiki",
            "redirects": 1,
            "titles": title,
            "inprop": "url",
            "format": "json",
            "formatversion": 2,
        },
        notes,
        f"Wikipedia {lang} page '{title[:40]}'",
    )
    pages = (d or {}).get("query", {}).get("pages", [])
    if not pages or pages[0].get("missing"):
        return None
    p = pages[0]
    text = p.get("extract") or ""
    if len(text) < 200:
        return None
    pp = p.get("pageprops") or {}
    secs = parse_sections(text)
    return {
        "title": p["title"],
        "lang": lang,
        "url": p.get("fullurl", f"https://{lang}.wikipedia.org/wiki/{p['title'].replace(' ', '_')}"),
        "wikidata": pp.get("wikibase_item"),
        "disambiguation": "disambiguation" in pp,
        "lead": secs.get("_lead", ""),
        "sections": secs,
        "length": len(text),
    }


def langlink(src_lang, title, dst_lang, notes):
    """Title of the same article in another language (interlanguage link), or None."""
    d = _get(
        wiki_api(src_lang),
        {"action": "query", "prop": "langlinks", "titles": title, "lllang": dst_lang, "redirects": 1, "format": "json", "formatversion": 2},
        notes,
        f"langlinks {src_lang}->{dst_lang} '{title[:30]}'",
    )
    for p in (d or {}).get("query", {}).get("pages", []):
        for ll in p.get("langlinks", []) or []:
            return ll.get("title")
    return None


def wikidata_titles(query, lang, notes, limit=4):
    """Entity search -> Wikipedia titles (in `lang`, else English) via sitelinks."""
    d = _get(
        WD_API,
        {"action": "wbsearchentities", "search": query, "language": lang, "uselang": lang, "limit": limit, "format": "json"},
        notes,
        f"Wikidata search '{query[:40]}'",
    )
    ids = [e["id"] for e in (d or {}).get("search", [])]
    if not ids:
        return []
    e = _get(WD_API, {"action": "wbgetentities", "ids": "|".join(ids), "props": "sitelinks", "format": "json"}, notes, "Wikidata sitelinks")
    out = []
    for qid in ids:
        sl = ((e or {}).get("entities", {}).get(qid, {}) or {}).get("sitelinks", {})
        for L in (lang, "en"):
            if f"{L}wiki" in sl:
                out.append((L, sl[f"{L}wiki"]["title"]))
                break
    return out


def _norm(w):
    return strip_accents(w.lower()).replace("’", "'")


def relevance(text, kws):
    t = _norm(text)
    score = 0
    for k in kws:
        k0 = _norm(k)
        stem = k0[: max(4, int(len(k0) * 0.8))] if len(k0) > 5 else k0
        if stem and stem in t:
            score += 1
    return score


def commons_images(query, notes, limit=12, min_side=900):
    d = _get(
        COMMONS_API,
        {
            "action": "query",
            "generator": "search",
            "gsrsearch": f"filetype:bitmap {query}",
            "gsrnamespace": 6,
            "gsrlimit": limit,
            "prop": "imageinfo",
            "iiprop": "url|size|extmetadata|mime",
            "iiurlwidth": 1600,
            "format": "json",
        },
        notes,
        f"Wikimedia Commons '{query[:40]}'",
    )
    out = []
    for p in ((d or {}).get("query", {}).get("pages", {}) or {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        lic = html.unescape(re.sub(r"<[^>]+>", "", (meta.get("LicenseShortName") or {}).get("value", ""))).strip()
        artist = html.unescape(re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value", ""))).strip()
        if not FREE_LICENSE.search(lic or "") or "fair use" in lic.lower() or "non-free" in lic.lower():
            continue
        if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp") or min(ii.get("width", 0), ii.get("height", 0)) < min_side:
            continue
        out.append(
            {
                "title": p.get("title", ""),
                "url": ii.get("thumburl") or ii.get("url"),
                "page": ii.get("descriptionurl"),
                "width": ii.get("width"),
                "height": ii.get("height"),
                "license": lic,
                "artist": artist[:120] or "unknown",
                "index": p.get("index", 99),
            }
        )
    out.sort(key=lambda x: x["index"])
    return out


def research_any(analysis, world=None, status=lambda m: None, max_pages=5, want_images=True):
    lang, kws, queries = analysis["lang"], analysis["keywords"], analysis["queries"]
    notes, pages, sources, seen = [], [], [], set()

    def add(L, title, role):
        key = (L, title.lower())
        if key in seen or len(pages) >= max_pages or SKIP_TITLES.search(title):
            return False
        seen.add(key)
        p = page(L, title, notes)
        if not p or p["disambiguation"] or (L, p["title"].lower()) in {(q["lang"], q["title"].lower()) for q in pages}:
            return False
        need = 1 if len(kws) <= 2 else 2  # "Egypt Nile" page must mention both, not just "nation"
        if relevance(p["title"] + " " + p["lead"][:1200], kws) < min(need, len(kws)) and role != "langlink":
            log.info("research: off-topic page skipped: %s (%s)", p["title"], L)
            return False
        p["role"] = role
        pages.append(p)
        sources.append({"title": f"Wikipedia ({L}) - {p['title']}", "url": p["url"], "license": "CC BY-SA 4.0", "type": "encyclopedia"})
        status(f"Read Wikipedia ({L}): {p['title']}")
        return True

    # topic typed in another language than the video (e.g. English topic, French video): find the articles in the
    # topic's language, then follow their interlanguage links to the video's language
    from .topic import detect_language

    tlang = detect_language(analysis["topic"])
    if tlang != lang:
        status(f"Topic is in '{tlang}': searching Wikipedia ({tlang}) and following links to '{lang}'")
        found = []
        for q in queries:
            for h in sorted(dict.fromkeys(search(tlang, q, notes)), key=lambda t: -relevance(t, kws))[:4]:
                if h not in found and not SKIP_TITLES.search(h):
                    found.append(h)
            if len(found) >= 4:
                break
        for h in found:
            tp = page(tlang, h, notes)
            if not tp or relevance(tp["title"] + " " + tp["lead"][:1200], kws) < min(1 if len(kws) <= 2 else 2, len(kws)):
                continue
            t2 = langlink(tlang, tp["title"], lang, notes)
            if t2 and add(lang, t2, "langlink"):
                # the article's name in the video language becomes a keyword too ("Nile" -> "Nil")
                for w in re.findall(r"\w{3,}", t2):
                    if w.lower() not in [k.lower() for k in kws]:
                        kws.append(w)
            if len(pages) >= max_pages:
                break
        # the topic-language pages are kept too (images, translation fallback)
        for h in found[:2]:
            add(tlang, h, "search")
    langs = [lang] + (["en"] if lang not in ("en", "ar") else [])  # Arabic words make no sense to English search
    for L in langs:
        if sum(1 for p in pages if p["lang"] == lang) >= 3:
            break
        status(f"Searching Wikipedia ({L})")
        for q in queries:
            hits = search(L, q, notes)
            for h in sorted(dict.fromkeys(hits), key=lambda t: -relevance(t, kws))[:4]:
                add(L, h, "search")
            if sum(1 for p in pages if p["lang"] == L) >= 3 or len(pages) >= max_pages:
                break
        if sum(1 for p in pages if p["lang"] == lang) >= 2:
            break
    # the English version of the main articles (via interlanguage links): better image search on Commons,
    # more material, and a translation source if needed
    if lang != "en" and not any(p["lang"] == "en" for p in pages):
        for p0 in [p for p in pages if p["lang"] == lang][:2]:
            t_en = langlink(lang, p0["title"], "en", notes)
            if t_en and add("en", t_en, "langlink"):
                for w in re.findall(r"[A-Za-z]{3,}", t_en):
                    if w.lower() not in [k.lower() for k in kws]:
                        kws.append(w)
    if len(pages) < 2:
        status("Searching Wikidata for related articles")
        for q in queries[:3]:
            for L, title in wikidata_titles(q, lang, notes):
                add(L, title, "wikidata")
    # geography: locate the subject for maps (optional; uses the existing geo engine)
    countries, coord = [], None
    if world is not None and pages:
        try:
            from .research import wikidata_facts
            from .geo import country_at

            first = next((p for p in pages if p.get("wikidata")), None)
            if first:
                wd = wikidata_facts(first["wikidata"])
                coord = wd.get("coord")
                sources.append(
                    {"title": f"Wikidata - {wd.get('label')}", "url": wd.get("url"), "license": "CC0", "type": "structured data"}
                )
                if coord:
                    c = country_at(world, *coord)
                    if c:
                        countries = [c.a3]
            if not countries:
                en_text = " ".join(p["title"] + " " + p["lead"][:800] for p in pages if p["lang"] == "en") or analysis["topic"]
                countries = [c.a3 for c in world.countries_in_text(en_text)[:2]]
        except Exception as e:  # noqa: BLE001
            notes.append(f"geo lookup: {e}")
    images = []
    if want_images:
        status("Searching Wikimedia Commons for freely licensed images")
        ranked = sorted(pages, key=lambda p: -(relevance(p["title"], kws) * 3 + relevance(p["lead"][:800], kws)))
        en_titles = [p["title"] for p in ranked if p["lang"] == "en"]
        img_queries = en_titles[:2] + [p["title"] for p in ranked[:2] if p["lang"] != "en"] + [" ".join(kws[:3]) or analysis["topic"]]
        img_kws = list(kws) + [w for p in ranked[:3] for w in re.findall(r"\w{4,}", p["title"])]
        seen_img = set()
        for q in dict.fromkeys(img_queries):
            for im in commons_images(q, notes):
                if im["url"] in seen_img:
                    continue
                # keep only images whose file name or description page relates to the topic
                if relevance(im["title"], img_kws) == 0:
                    log.info("image skipped as off-topic: %s", im["title"])
                    continue
                seen_img.add(im["url"])
                images.append(im)
            if len(images) >= 24:
                break
        for im in images:
            sources.append(
                {
                    "title": f"Wikimedia Commons - {im['title']}",
                    "url": im["page"],
                    "license": im["license"],
                    "type": f"image by {im['artist']}",
                }
            )
    text_chars = sum(p["length"] for p in pages if p["lang"] == lang)
    any_chars = sum(p["length"] for p in pages)
    st = "ok" if text_chars >= 4000 and len(pages) >= 2 else ("thin" if any_chars >= 600 else "none")
    if st == "none":
        notes.append("No reliable encyclopedic source was found for this topic.")
    log.info(
        "research_any: %d pages (%s), %d images, status %s, %d notes",
        len(pages),
        ",".join(sorted({p["lang"] for p in pages})),
        len(images),
        st,
        len(notes),
    )
    return {
        "topic": analysis["topic"],
        "lang": lang,
        "category": analysis["category"],
        "status": st,
        "pages": pages,
        "sources": sources,
        "images": images,
        "countries": countries,
        "subject_coord": coord,
        "notes": notes,
        "same_language_chars": text_chars,
    }


# ------------------------------------------------------------------ sentences
_ABBR = {
    "en": r"St|Mt|Dr|Mr|Mrs|U\.S|e\.g|i\.e|c|ca|approx|vs|Jr|Sr|No",
    "fr": r"M|Mme|Mlle|Dr|St|Ste|av|J\.-C|apr|env|cf|p\.ex|etc|n°",
    "ar": r"م|هـ|ق\.م|د",
}


def split_sentences_ml(text, lang):
    text = re.sub(r"\s+", " ", text)
    prot = re.sub(rf"\b({_ABBR.get(lang, _ABBR['en'])})\.", lambda m: m.group(0).replace(".", "§"), text)
    parts = re.split(r"(?<=[.!?؟…])\s+", prot)
    return [p.replace("§", ".").strip() for p in parts if p.strip()]


def clean_sentence(s):
    s = re.sub(r"\[[^\]]*\]", "", s)
    for _ in range(2):
        s = re.sub(r"\s*\([^()]*\)", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s.replace(" ,", ",").replace(" .", ".").replace(" ،", "،")


def candidate_sentences(page, kws, lang, max_n=60):
    out = []
    for k, txt in page["sections"].items():
        if re.search(
            r"see also|references|external links|further reading|notes|bibliography|gallery|voir aussi|références|"
            r"liens externes|bibliographie|notes et|انظر أيضا|المراجع|مراجع|وصلات خارجية|مصادر",
            k,
            re.I,
        ):
            continue
        for i, raw in enumerate(split_sentences_ml(txt, lang)):
            s = clean_sentence(raw)
            n = len(s.split())
            if not (7 <= n <= 34) or re.search(r"[{}=|]|ISBN|http", s) or not re.search(r"[.!?؟]$", s):
                continue
            score = 2.0 * relevance(s, kws) + (1.5 if k == "_lead" else 0) - 0.02 * i
            if len(re.findall(r"\d", s)) > 10:
                score -= 1
            out.append({"text": s, "section": k, "score": score, "page": page["title"], "url": page["url"], "lang": page["lang"]})
    out.sort(key=lambda x: -x["score"])
    return out[:max_n]
