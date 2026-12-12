"""Writes the English documentary narration as a list of beats, each tied to a visual.

Every number in the narration comes from the verified fact sheet; descriptive sentences come
from Wikipedia (cited in the description) after passing the fact-check. An optional local LLM
(Ollama) may polish wording, but its output is rejected if it introduces any new number or name.
"""

import itertools
import json
import re
import urllib.request

from . import config
from .factcheck import check_sentence
from .research import candidate_sentences
from .util import log, spoken_number, bearing_word

GEO_WORDS = [
    "river",
    "desert",
    "valley",
    "delta",
    "coast",
    "mountain",
    "sea",
    "ocean",
    "climate",
    "rain",
    "water",
    "border",
    "plateau",
    "oasis",
    "basin",
    "lake",
    "island",
    "peninsula",
    "fertile",
    "population",
    "settle",
    "irrigat",
    "flood",
    "dam",
    "land",
]

REFERENCE_COUNTRIES = [
    "France",
    "Germany",
    "Spain",
    "Italy",
    "United Kingdom",
    "Japan",
    "Texas",
    "Poland",
    "Portugal",
    "Greece",
    "Norway",
    "Sweden",
    "Turkey",
    "Egypt",
    "Mexico",
    "Brazil",
    "India",
    "Australia",
    "South Korea",
    "Netherlands",
    "Belgium",
    "Switzerland",
    "Ireland",
    "Morocco",
    "Nigeria",
    "Argentina",
    "Canada",
    "China",
    "United States of America",
    "Russia",
    "Saudi Arabia",
    "Iran",
]


def beat(text, visual, section, **kw):
    d = {"text": text.strip(), "visual": visual, "section": section}
    d.update(kw)
    return d


def _join(names):
    names = list(names)
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def display_name(c):
    n = c.name
    return {
        "United States of America": "the United States",
        "United Kingdom": "the United Kingdom",
        "Democratic Republic of the Congo": "the Democratic Republic of the Congo",
        "Republic of the Congo": "the Republic of the Congo",
        "Netherlands": "the Netherlands",
        "Philippines": "the Philippines",
        "Central African Republic": "the Central African Republic",
        "United Arab Emirates": "the United Arab Emirates",
        "Czechia": "Czechia",
        "Gambia": "the Gambia",
        "Bahamas": "the Bahamas",
    }.get(n, n)


def area_comparison(world, target, exclude=()):
    """Find 2-3 familiar countries whose combined area is close to (and below) the target's."""
    area = target.area_km2
    refs = [world.find_country(n) for n in REFERENCE_COUNTRIES]
    refs = [r for r in refs if r and r.a3 != target.a3 and r.a3 not in exclude and r.area_km2 < area]
    best = None
    for k in (1, 2, 3):
        for combo in itertools.combinations(refs, k):
            s = sum(r.area_km2 for r in combo)
            if s <= area * 1.0 and s >= area * 0.72:
                score = (area - s) / area + 0.04 * k
                if best is None or score < best[0]:
                    best = (score, combo)
    if best:
        return list(best[1])
    bigger = sorted([r for r in (world.find_country(n) for n in REFERENCE_COUNTRIES) if r and r.area_km2 > area], key=lambda r: r.area_km2)
    return bigger[:1]


def sentence_case(text, world=None):
    keep = set()
    if world is not None:
        for c in world.countries_in_text(text):
            for n in c.names:
                keep.update(w.lower() for w in n.split())
        for k, _ in world.features_in_text(text):
            keep.update(k.split())
    out = []
    for i, w in enumerate(text.split()):
        base = re.sub(r"[^A-Za-z]", "", w.split("'")[0]).lower()
        if i == 0 or base in keep or w.isupper() and len(w) > 1:
            out.append(w)
        else:
            out.append(w[0].lower() + w[1:] if w[:1].isupper() else w)
    return " ".join(out)


def topic_hook(topic, main_name, world=None):
    t = sentence_case(topic.strip().rstrip(".?!"), world)
    subj = t
    if ":" in t:
        a, subj = [x.strip() for x in t.split(":", 1)]
    m = re.match(r"^(why|how|where)\s+(.+?)\s+(is|are|was|were|has|have|can|does|do)\s+(.+)$", subj, re.I)
    if m:
        q = f"{m.group(1).capitalize()} {m.group(3).lower()} {m.group(2)} {m.group(4)}?"
        return q
    if re.match(r"^(is|are|can|did|does|do|was|were)\b", subj, re.I):
        return subj[0].upper() + subj[1:] + "?"
    if re.match(r"^(why|how|what|where|when)\b", subj, re.I):
        lead = f"This is {a}, and this is the story of " if ":" in t else "This is the story of "
        return lead + subj[0].lower() + subj[1:] + "."
    if ":" in t:
        return f"This is the story of {a}: {subj[0].lower() + subj[1:]}."
    return f"This is the story of {t}."


def write_script(topic, research, verified, world, target_seconds, rng_seed=7):
    wpm = config.WORDS_PER_MINUTE
    target_words = int(target_seconds / 60 * wpm * 0.92)
    a3s = [a for a in research["countries"] if a in verified] or research["countries"]
    if not a3s:
        raise RuntimeError("Could not tie the topic to a place on the map. Please include a country, region or landmark name.")
    main = world.by_a3[a3s[0]]
    mv = verified.get(main.a3, {"name": main.name})
    others = [world.by_a3[a] for a in a3s[1:3]]
    name = display_name(main)
    Name = name[0].upper() + name[1:]
    keywords = (
        [main.name, main.short]
        + [o.name for o in others]
        + research.get("features", [])
        + [w for w in re.findall(r"[A-Za-z]{5,}", topic) if w.lower() not in ("story", "nation", "country", "world", "about")]
    )
    beats = []
    used_sentences = set()
    lon, lat = main.label

    def take_sentences(page_filter, sections_re, n, kw=None, max_words=None, min_score=-99):
        out = []
        for p in research["pages"]:
            if not page_filter(p):
                continue
            secs = [k for k in p["sections"] if re.search(sections_re, k, re.I)] if sections_re else None
            for c in candidate_sentences(p, kw or keywords, secs, max_n=80):
                if c["score"] < min_score:
                    continue
                t = c["text"]
                key = t[:60]
                if key in used_sentences:
                    continue
                if re.match(r"^(It|This|These|They|He|She|Its|Their|Such|However|But|Also|Thus|Therefore)\b", t):
                    continue  # avoid dangling references out of context
                ok, why = check_sentence(t, verified)
                if not ok:
                    log.info("dropped sentence (%s): %s", why, t)
                    continue
                used_sentences.add(key)
                out.append(c)
                if len(out) >= n:
                    return out
        return out

    # ------------------------------------------------ 1. HOOK
    hook = topic_hook(topic, name, world)
    loc = f"{main.subregion}" if main.subregion else main.continent
    beats.append(beat(hook, {"type": "globe", "target": [lon, lat], "title": topic}, "Intro"))
    facts_line = []
    if mv.get("population"):
        facts_line.append(
            f"is home to {'roughly' if mv.get('population_hedged') else 'about'} {spoken_number(mv['population'], approx=False)} people"
        )
    if mv.get("area_km2"):
        facts_line.append(f"covers {spoken_number(mv['area_km2'], 'square kilometres')}")
    intro2 = f"To find the answer, we travel to {name}, in {loc}." if hook.endswith("?") else f"Our journey begins in {name}, in {loc}."
    beats.append(beat(intro2, {"type": "map", "focus": main.a3, "highlight": [main.a3], "label": [main.a3]}, "Intro"))
    if facts_line:
        beats.append(
            beat(
                f"Today, {name} " + " and ".join(facts_line) + ".",
                {
                    "type": "map",
                    "focus": main.a3,
                    "highlight": [main.a3],
                    "stats": [s for s in (("Population", mv.get("population")), ("Area km²", mv.get("area_km2"))) if s[1]],
                },
                "Intro",
            )
        )

    # ------------------------------------------------ 2. LOCATION & NEIGHBOURS
    nb = [world.by_a3[a] for a in mv.get("neighbors", []) if a in world.by_a3][:7]
    if nb:
        parts = []
        for n in nb:
            d = bearing_word(lon, lat, *n.label)
            parts.append(f"{display_name(n)} to the {d}")
        txt = (
            f"{Name} shares land borders with {len(nb) if len(nb) > 1 else 'one country'}{' countries' if len(nb) > 1 else ''}: {_join(parts)}."
            if len(nb) > 1
            else f"{Name} shares a land border with just one country: {parts[0]}."
        )
        beats.append(
            beat(
                txt,
                {
                    "type": "map",
                    "focus": main.a3,
                    "zoom_out": 1.9,
                    "highlight": [main.a3],
                    "sequence": [n.a3 for n in nb],
                    "label": [main.a3],
                },
                "Where in the world",
            )
        )
    # coastline / seas from lead sentences mentioning sea/ocean
    sea = take_sentences(
        lambda p: p.get("role") in ("country", "geography"),
        r"_lead|geograph|location|border",
        1,
        kw=["sea", "ocean", "coast", "gulf", "border", "strait", main.short],
    )
    for s in sea:
        beats.append(
            beat(
                s["text"],
                {"type": "map", "focus": main.a3, "highlight": [main.a3], "mentions": True},
                "Where in the world",
                source=s["url"],
            )
        )

    # ------------------------------------------------ 3. SIZE
    if mv.get("area_km2"):
        combo = area_comparison(world, main, exclude=[n.a3 for n in nb])
        if combo:
            if all(c.area_km2 < main.area_km2 for c in combo):
                if len(combo) == 1:
                    cmp = f"larger than {display_name(combo[0])}"
                else:
                    cmp = f"larger than {_join(display_name(c) for c in combo)} combined"
            else:
                cmp = f"a little smaller than {display_name(combo[0])}"
            beats.append(
                beat(
                    f"And it is big. At {spoken_number(mv['area_km2'], 'square kilometres')}, {name} is {cmp}.",
                    {"type": "true_size", "country": main.a3, "compare": [c.a3 for c in combo]},
                    "How big is it?",
                )
            )
            if mv.get("density"):
                dens = mv["density"]
                beats.append(
                    beat(
                        f"That works out to an average of {spoken_number(dens, approx=False)} people per square kilometre, "
                        f"but averages hide the real story: people are not spread evenly across the land.",
                        {"type": "stat", "focus": main.a3, "value": dens, "stat_label": "people per km² (average)", "decimals": 0},
                        "How big is it?",
                    )
                )

    # ------------------------------------------------ 4. CITIES
    cities = world.cities_of(main, 6)
    cap = mv.get("capital")
    if cities:
        big = [c["name"] for c in sorted(cities, key=lambda c: -c["pop"])[:3]]
        txt = (
            (f"The capital is {cap}" + (f", and the largest cities include {_join(big)}." if big else "."))
            if cap
            else f"Its largest cities include {_join(big)}."
        )
        beats.append(beat(txt, {"type": "map", "focus": main.a3, "highlight": [main.a3], "cities": [c["name"] for c in cities]}, "Cities"))

    # ------------------------------------------------ 5. RIVERS / PHYSICAL GEOGRAPHY
    for rv in (mv.get("rivers") or [])[:1]:
        rs = take_sentences(lambda p: True, None, 2, kw=[rv, "river", "valley", "delta", "water"])
        txt = rs[0]["text"] if rs else f"The {rv} is the most important river flowing through {name}."
        beats.append(
            beat(
                txt, {"type": "map", "focus": main.a3, "highlight": [main.a3], "river": rv}, "The land", source=rs[0]["url"] if rs else None
            )
        )
        for s in rs[1:]:
            beats.append(beat(s["text"], {"type": "map", "focus": main.a3, "river": rv, "mentions": True}, "The land", source=s["url"]))
    if mv.get("highest_point"):
        hp = mv["highest_point"]
        h = f", rising to {spoken_number(mv['highest_point_m'], 'metres')}" if mv.get("highest_point_m") else ""
        beats.append(
            beat(
                f"The highest point in the country is {hp}{h}.",
                {"type": "map", "focus": main.a3, "highlight": [main.a3], "mentions": True, "callout": hp},
                "The land",
            )
        )
    geo_kw = (
        GEO_WORDS
        + research.get("features", [])
        + [w for w in re.findall(r"[A-Za-z]{5,}", topic) if w.lower() not in ("story", "nation", "shaped")]
    )
    geo = take_sentences(
        lambda p: p.get("role") in ("geography", "country", "feature", "search"),
        r"geograph|climate|landscape|terrain|_lead|desert|region|topograph",
        6,
        kw=geo_kw,
        min_score=2,
    )
    words_now = sum(len(b["text"].split()) for b in beats)
    for s in geo:
        if words_now > target_words * 0.62:
            break
        beats.append(
            beat(s["text"], {"type": "map", "focus": main.a3, "highlight": [main.a3], "mentions": True}, "The land", source=s["url"])
        )
        words_now += len(s["text"].split())

    # ------------------------------------------------ 6. HISTORY
    hist = take_sentences(
        lambda p: p.get("role") in ("country", "search", "feature"),
        r"histor|ancient|empire|period|dynast|colonial|independence|modern",
        8,
        kw=keywords + ["century", "empire", "kingdom", "independence", "founded", "BC", "dynasty"],
    )
    hist = [h for h in hist if re.search(r"\b(1\d{3}|20\d{2}|\d{1,4}\s?BC|\d{1,2}(st|nd|rd|th) century)\b", h["text"])]

    def year_key(h):
        m = re.search(r"(\d{1,4})\s?BC", h["text"])
        if m:
            return -int(m.group(1))
        m = re.search(r"(\d{1,2})(st|nd|rd|th) century", h["text"])
        if m:
            return int(m.group(1)) * 100 - 50
        m = re.search(r"\b(1\d{3}|20\d{2})\b", h["text"])
        return int(m.group(1)) if m else 0

    hist.sort(key=year_key)
    for h in hist:
        if words_now > target_words * 0.86:
            break
        beats.append(beat(h["text"], {"type": "timeline", "focus": main.a3, "year": _year_label(h["text"])}, "History", source=h["url"]))
        words_now += len(h["text"].split())

    # ------------------------------------------------ 7. COMPARISON
    comp = [main] + (others or nb[:4])
    comp = [c for c in comp if verified.get(c.a3, {}).get("population") or c.pop_est]
    if len(comp) >= 2:

        def popv(c):
            return verified.get(c.a3, {}).get("population") or c.pop_est

        ranked = sorted(comp, key=lambda c: -popv(c))
        pos = ranked.index(main) + 1
        txt = (
            f"Compared with its neighbours, {name} is the most populous country in this group."
            if pos == 1
            else f"Among these countries, {name} ranks number {pos} by population."
        )
        beats.append(
            beat(
                txt,
                {"type": "bars", "items": [[display_name(c), popv(c)] for c in ranked], "title": "Population", "focus": main.a3},
                "In comparison",
            )
        )
    if others:
        o = others[0]
        ov = verified.get(o.a3, {})
        if ov.get("area_km2") and mv.get("area_km2"):
            ratio = mv["area_km2"] / ov["area_km2"]
            rel = (
                f"about {ratio:.1f} times larger than"
                if ratio > 1.15
                else (f"about {1 / ratio:.1f} times smaller than" if ratio < 0.87 else "roughly the same size as")
            )
            beats.append(
                beat(
                    f"By area, {name} is {rel} {display_name(o)}.",
                    {"type": "map", "focus_multi": [main.a3, o.a3], "highlight": [main.a3, o.a3], "label": [main.a3, o.a3]},
                    "In comparison",
                )
            )

    # ------------------------------------------------ 8. FILL to length with more sourced sentences
    extra = take_sentences(lambda p: True, None, 30, kw=geo_kw, min_score=2)
    for s in extra:
        if words_now >= target_words * 0.96:
            break
        beats.insert(
            len(beats),
            beat(
                s["text"], {"type": "map", "focus": main.a3, "highlight": [main.a3], "mentions": True}, "More to explore", source=s["url"]
            ),
        )
        words_now += len(s["text"].split())

    # ------------------------------------------------ 9. OUTRO
    closing = (
        f"From its borders to its rivers, the geography of {name} explains much of its story. "
        f"Maps are more than lines; they are the stage on which history is written."
    )
    beats.append(beat(closing, {"type": "map", "focus": main.a3, "zoom_out": 3.0, "highlight": [main.a3]}, "Outro"))
    beats.append(beat("Thanks for watching. Subscribe for more stories about our world.", {"type": "outro", "target": [lon, lat]}, "Outro"))
    _merge_short_beats(beats)
    for i, b in enumerate(beats):
        b["id"] = i
    log.info("Script: %d beats, %d words (target %d)", len(beats), sum(len(b["text"].split()) for b in beats), target_words)
    return {"title": topic, "main": main.a3, "others": [o.a3 for o in others], "beats": beats}


def _year_label(text):
    m = re.search(r"(\d{1,4})\s?BC", text)
    if m:
        return f"{m.group(1)} BC"
    m = re.search(r"(\d{1,2})(st|nd|rd|th) century", text)
    if m:
        return f"{m.group(1)}{m.group(2)} century"
    m = re.search(r"\b(1\d{3}|20\d{2})\b", text)
    return m.group(1) if m else ""


def _merge_short_beats(beats):
    i = 0
    while i < len(beats) - 1:
        b = beats[i]
        if len(b["text"].split()) < 6 and b["visual"]["type"] == "map" and beats[i + 1]["visual"]["type"] == "map":
            beats[i + 1]["text"] = b["text"] + " " + beats[i + 1]["text"]
            beats.pop(i)
        else:
            i += 1


# ------------------------------------------------------------------ optional local LLM polish (Ollama)
def ollama_available(model=None):
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2) as r:
            tags = json.loads(r.read().decode())
        models = [m["name"] for m in tags.get("models", [])]
        if not models:
            return None
        if model and model in models:
            return model
        small = [m for m in models if re.search(r"(1b|2b|3b|mini|small|phi|gemma)", m)]
        return (small or models)[0]
    except Exception:
        return None


def polish_with_ollama(script, model):
    """Rewrite each beat for flow. Rejects any rewrite that adds numbers or capitalised names."""

    def tokens(s):
        return set(re.findall(r"\d[\d,.]*", s)), set(re.findall(r"\b[A-Z][a-z]{2,}\b", s))

    changed = 0
    for b in script["beats"]:
        if b["visual"]["type"] in ("outro",) or len(b["text"].split()) < 8:
            continue
        prompt = (
            "Rewrite this documentary narration line so it sounds natural when read aloud by a calm narrator. "
            "Keep every fact, number and name exactly. Do not add any new facts. One or two sentences. "
            "Reply with the rewritten text only.\n\nLine: " + b["text"]
        )
        try:
            req = urllib.request.Request(
                "http://127.0.0.1:11434/api/generate",
                data=json.dumps(
                    {"model": model, "prompt": prompt, "stream": False, "options": {"temperature": 0.3, "num_ctx": 1024}}
                ).encode(),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=60) as r:
                out = json.loads(r.read().decode()).get("response", "").strip().strip('"')
        except Exception as e:
            log.warning("Ollama polish skipped: %s", e)
            return script
        n0, c0 = tokens(b["text"])
        n1, c1 = tokens(out)
        if (
            out
            and n1 <= n0
            and c1 <= c0 | {"The", "This", "Its", "In", "From", "Today", "Here", "And"}
            and 0.6 < len(out) / len(b["text"]) < 1.6
        ):
            b["text_original"] = b["text"]
            b["text"] = out
            changed += 1
    log.info("Ollama polished %d beats", changed)
    return script
