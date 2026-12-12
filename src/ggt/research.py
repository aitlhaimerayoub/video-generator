"""Topic research from free, keyless, trustworthy sources.

Sources used (all free, no API key):
  * Wikipedia (MediaWiki API)              - narrative text, sections, page URLs  (CC BY-SA 4.0)
  * Wikidata (wbgetentities API)           - structured facts: area, population, capital, languages...  (CC0)
  * World Bank Open Data API               - independent population / surface-area figures  (CC BY 4.0)
  * Natural Earth                          - geometry, neighbours, cities, rivers  (public domain)
"""

import re

from .util import http_get, log, clean_wiki_sentence, split_sentences, OfflineError

WP_API = "https://en.wikipedia.org/w/api.php"
# article types that make poor narration sources for a geography explainer
SKIP_TITLES = re.compile(
    r"controvers|\blist of\b|in popular culture|disambiguation|\(film\)|\(album\)|\(song\)|\(novel\)|\(band\)|video game|\bTV series\b|conspiracy",
    re.I,
)
WD_API = "https://www.wikidata.org/w/api.php"
WB_API = "https://api.worldbank.org/v2/country/{iso}/indicator/{ind}"


# ------------------------------------------------------------------ Wikipedia
def wp_search(query, limit=8):
    d = http_get(
        WP_API, {"action": "query", "list": "search", "srsearch": query, "srlimit": limit, "format": "json", "srprop": "snippet|wordcount"}
    )
    return [h["title"] for h in d.get("query", {}).get("search", [])]


def wp_page(title):
    d = http_get(
        WP_API,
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
    )
    pages = d.get("query", {}).get("pages", [])
    if not pages or pages[0].get("missing"):
        return None
    p = pages[0]
    text = p.get("extract") or ""
    if len(text) < 200:
        return None
    sections = parse_sections(text)
    return {
        "title": p["title"],
        "url": p.get("fullurl", f"https://en.wikipedia.org/wiki/{p['title'].replace(' ', '_')}"),
        "wikidata": (p.get("pageprops") or {}).get("wikibase_item"),
        "disambiguation": "disambiguation" in (p.get("pageprops") or {}),
        "lead": sections.get("_lead", ""),
        "sections": sections,
        "length": len(text),
    }


def parse_sections(text):
    out = {"_lead": ""}
    cur = "_lead"
    buf = []
    for line in text.splitlines():
        m = re.match(r"^(=+)\s*(.*?)\s*=+\s*$", line)
        if m:
            out[cur] = "\n".join(buf).strip()
            level = len(m.group(1))
            cur = m.group(2) if level == 2 else (cur.split(" / ")[0] + " / " + m.group(2))
            buf = []
        else:
            buf.append(line)
    out[cur] = "\n".join(buf).strip()
    return {k: v for k, v in out.items() if v}


# ------------------------------------------------------------------ Wikidata
UNIT_KM2 = "Q712226"
UNIT_M = "Q11573"


def _claim_values(claims, prop):
    vals = []
    for c in claims.get(prop, []):
        if c.get("rank") == "deprecated":
            continue
        snak = c.get("mainsnak", {})
        if snak.get("snaktype") != "value":
            continue
        vals.append((c.get("rank"), snak["datavalue"]["value"], c.get("qualifiers", {})))
    vals.sort(key=lambda v: 0 if v[0] == "preferred" else 1)
    return vals


def _qual_time(quals, prop="P585"):
    for q in quals.get(prop, []):
        try:
            return q["datavalue"]["value"]["time"][1:5]
        except Exception:
            pass
    return None


def wikidata_facts(qid):
    d = http_get(
        WD_API, {"action": "wbgetentities", "ids": qid, "props": "claims|labels|descriptions", "languages": "en", "format": "json"}
    )
    ent = d.get("entities", {}).get(qid)
    if not ent:
        return {}
    cl = ent.get("claims", {})
    facts = {
        "qid": qid,
        "label": ent.get("labels", {}).get("en", {}).get("value"),
        "description": ent.get("descriptions", {}).get("en", {}).get("value"),
        "url": f"https://www.wikidata.org/wiki/{qid}",
    }
    for _, v, q in _claim_values(cl, "P2046"):
        if v.get("unit", "").endswith(UNIT_KM2):
            facts["area_km2"] = abs(float(v["amount"]))
            break
    pops = []
    for rank, v, q in _claim_values(cl, "P1082"):
        pops.append((rank == "preferred", _qual_time(q) or "0000", float(v["amount"])))
    if pops:
        pops.sort(key=lambda x: (x[0], x[1]), reverse=True)
        facts["population"], facts["population_year"] = pops[0][2], pops[0][1]
    refs = {}
    for key, prop in (
        ("capital", "P36"),
        ("languages", "P37"),
        ("currency", "P38"),
        ("highest_point", "P610"),
        ("continent", "P30"),
        ("borders", "P47"),
        ("government", "P122"),
        ("head_of_state_office", "P1906"),
    ):
        ids = [v["id"] for _, v, _ in _claim_values(cl, prop) if isinstance(v, dict) and "id" in v]
        if ids:
            refs[key] = ids
    for _, v, q in _claim_values(cl, "P571"):
        try:
            y = int(v["time"][:5].replace("+", ""))
            facts["inception_year"] = y
            break
        except Exception:
            pass
    for _, v, q in _claim_values(cl, "P2044"):
        facts["elevation_m"] = float(v["amount"])
        break
    for _, v, q in _claim_values(cl, "P2043"):
        facts["length_km"] = abs(float(v["amount"])) / (1000 if v.get("unit", "").endswith(UNIT_M) else 1)
        break
    for _, v, q in _claim_values(cl, "P625"):
        facts["coord"] = (v["longitude"], v["latitude"])
        break
    allids = sorted({i for ids in refs.values() for i in ids})[:45]
    labels = {}
    if allids:
        ld = http_get(
            WD_API, {"action": "wbgetentities", "ids": "|".join(allids), "props": "labels|claims", "languages": "en", "format": "json"}
        )
        for i, e in ld.get("entities", {}).items():
            labels[i] = e.get("labels", {}).get("en", {}).get("value")
            if i in refs.get("highest_point", []):
                for _, v, _ in _claim_values(e.get("claims", {}), "P2044"):
                    facts["highest_point_m"] = float(v["amount"])
                    break
    for key, ids in refs.items():
        names = [labels.get(i) for i in ids if labels.get(i)]
        if not names:
            continue
        facts[key] = names if key in ("languages", "borders", "currency") else names[0]
    return facts


# ------------------------------------------------------------------ World Bank
def worldbank(iso3, indicator):
    try:
        d = http_get(WB_API.format(iso=iso3, ind=indicator), {"format": "json", "mrnev": 1})
        if isinstance(d, list) and len(d) > 1 and d[1]:
            row = d[1][0]
            if row.get("value") is not None:
                return float(row["value"]), row.get("date")
    except Exception as e:
        log.warning("World Bank %s %s failed: %s", iso3, indicator, e)
    return None, None


# ------------------------------------------------------------------ orchestration
def research(topic, world, status=lambda m: None, max_pages=5):
    """Collect pages + structured facts for the topic."""
    status("Identifying places in the topic")
    countries = world.countries_in_text(topic)
    features = world.features_in_text(topic)
    sources = []
    pages = []
    seen = set()

    def add_page(title, role):
        if not title or title.lower() in seen or len(pages) >= max_pages:
            return None
        try:
            p = wp_page(title)
        except OfflineError as e:
            log.warning("page %s: %s", title, e)
            return None
        if not p or p["disambiguation"] or p["title"].lower() in seen:
            return None
        seen.add(title.lower())
        seen.add(p["title"].lower())
        p["role"] = role
        pages.append(p)
        sources.append({"title": f"Wikipedia - {p['title']}", "url": p["url"], "license": "CC BY-SA 4.0", "type": "encyclopedia"})
        status(f"Read Wikipedia: {p['title']}")
        return p

    status("Searching Wikipedia")
    hits = wp_search(topic)
    clean_topic = re.sub(r"^(why|how|what|the)\s+", "", topic, flags=re.I)
    if clean_topic != topic:
        hits = hits + wp_search(clean_topic, 5)
    for c in countries[:3]:
        add_page(c.name if c.name != "United States of America" else "United States", "country")
    for name, _ in features[:2]:
        add_page(name.title() if name != "nile" else "Nile", "feature")
    for c in countries[:2]:
        add_page(f"Geography of {c.name if c.name != 'United States of America' else 'the United States'}", "geography")
    topic_words = {w.lower() for w in re.findall(r"[A-Za-z]{4,}", topic)} - {
        "what",
        "why",
        "how",
        "shaped",
        "story",
        "made",
        "with",
        "from",
        "that",
        "this",
    }

    def relevance(title):
        tw = {w.lower() for w in re.findall(r"[A-Za-z]{4,}", title)}
        return len(tw & topic_words)

    for h in sorted(dict.fromkeys(hits), key=lambda t: -relevance(t)):
        if len(pages) >= max_pages:
            break
        if SKIP_TITLES.search(h) or relevance(h) == 0:
            log.info("Search result skipped as off-topic or unsuitable: %s", h)
            continue
        add_page(h, "search")

    if not pages:
        raise RuntimeError("No usable Wikipedia articles were found for this topic. Try naming a country, region, river or landmark.")

    # If no country was named, locate the subject via the first page's Wikidata coordinates
    subject_coord = None
    wd_main = None
    if pages[0].get("wikidata"):
        try:
            wd_main = wikidata_facts(pages[0]["wikidata"])
            subject_coord = wd_main.get("coord")
            sources.append(
                {"title": f"Wikidata - {wd_main.get('label')}", "url": wd_main["url"], "license": "CC0", "type": "structured data"}
            )
        except OfflineError as e:
            log.warning("wikidata: %s", e)
    if not countries:
        from .geo import country_at

        if subject_coord:
            c = country_at(world, *subject_coord)
            if c:
                countries = [c]
        if not countries:
            for p in pages:
                cs = world.countries_in_text(p["lead"][:1500])
                if cs:
                    countries = cs[:2]
                    break

    status("Collecting structured facts (Wikidata, World Bank)")
    cfacts = {}
    for c in countries[:4]:
        f = {"name": c.name, "a3": c.a3, "iso3": c.iso3, "ne_area_km2": c.area_km2, "ne_pop_est": c.pop_est}
        qid = c.wikidata
        if qid:
            try:
                wd = wd_main if (wd_main and wd_main.get("qid") == qid) else wikidata_facts(qid)
                f["wikidata"] = wd
                if not any(s["url"] == wd.get("url") for s in sources):
                    sources.append(
                        {"title": f"Wikidata - {wd.get('label')}", "url": wd.get("url"), "license": "CC0", "type": "structured data"}
                    )
            except OfflineError as e:
                log.warning("wikidata %s: %s", qid, e)
        if c.iso3 and len(c.iso3) == 3 and c.iso3 != "-99":
            pop, py = worldbank(c.iso3, "SP.POP.TOTL")
            area, ay = worldbank(c.iso3, "AG.SRF.TOTL.K2")
            f["worldbank"] = {"population": pop, "population_year": py, "area_km2": area, "area_year": ay}
            if pop or area:
                sources.append(
                    {
                        "title": f"World Bank Open Data - {c.name}",
                        "url": f"https://data.worldbank.org/country/{c.iso3}",
                        "license": "CC BY 4.0",
                        "type": "statistics",
                    }
                )
        cfacts[c.a3] = f
        status(f"Facts collected: {c.name}")

    sources.append(
        {
            "title": "Natural Earth - borders, cities, rivers",
            "url": "https://www.naturalearthdata.com/",
            "license": "Public domain",
            "type": "map data",
        }
    )
    return {
        "topic": topic,
        "countries": [c.a3 for c in countries],
        "features": [f[0] for f in features],
        "subject_coord": subject_coord,
        "subject": wd_main,
        "pages": pages,
        "facts": cfacts,
        "sources": sources,
    }


def candidate_sentences(page, keywords, sections=None, max_n=40):
    """Spoken-friendly sentences from a page, scored by topical keywords."""
    secs = page["sections"]
    keys = sections or list(secs.keys())
    out = []
    for k in keys:
        if k not in secs:
            continue
        if re.search(r"see also|references|external links|further reading|notes|bibliography|gallery|citations", k, re.I):
            continue
        for i, raw in enumerate(split_sentences(secs[k])):
            s = clean_wiki_sentence(raw)
            words = s.split()
            if not (9 <= len(words) <= 38):
                continue
            if re.search(r"[;:{}=|]|\bISBN\b|http|\bcensus tract\b|\bpictured\b", s):
                continue
            if not s.endswith("."):
                continue
            score = sum(2 for kw in keywords if kw and kw.lower() in s.lower())
            score += 1.5 if k == "_lead" else 0
            score -= 0.03 * i
            score -= 0.6 * len(re.findall(r"\d[\d,.]*", s)) if len(re.findall(r"\d", s)) > 8 else 0
            out.append({"text": s, "section": k, "score": score, "page": page["title"], "url": page["url"]})
    out.sort(key=lambda x: -x["score"])
    return out[:max_n]
