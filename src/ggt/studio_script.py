"""Scriptwriting for the Studio (any category, EN / FR / AR).

Factual scripts are EXTRACTIVE: every factual sentence is taken (cleaned) from a cited source in the output
language, so nothing is invented. The only words the app adds itself are neutral connectors (a closing
question, a call to action, a fiction label) - never facts, numbers, quotes or sources.
"""
import re

from .research_multi import candidate_sentences, split_sentences_ml, relevance

WPS = {"en": 2.55, "fr": 2.45, "ar": 1.95}          # spoken words per second (Piper, documentary pace)

TXT = {
    "cta": {"en": "Follow for more stories like this.", "fr": "Abonne-toi pour d'autres histoires comme celle-ci.",
            "ar": "تابعنا لمزيد من القصص المشابهة."},
    "question": {"en": "What do you think really happened?", "fr": "Et vous, qu'en pensez-vous ?", "ar": "وأنت، ما رأيك؟"},
    "fiction": {"en": "FICTION", "fr": "FICTION", "ar": "قصة خيالية"},
    "fiction_line": {"en": "This is a work of fiction.", "fr": "Ceci est une histoire de fiction.", "ar": "هذه قصة من وحي الخيال."},
}
_INTRIGUE = re.compile(r"\b(first|only|largest|biggest|oldest|longest|deepest|highest|mysterious|never|secret|disappeared|"
                       r"premier|première|seul|seule|plus grand|plus vieux|plus ancien|plus long|mystérieu|jamais|secret|disparu|"
                       r"أول|الوحيد|أكبر|أقدم|أطول|أعمق|أعلى|غامض|لم يُ|سر|اختفى|اختفت)", re.I)


_PRONOUN = re.compile(r"^(it|its|this|these|they|he|she|his|her|their|there|il|elle|ils|elles|ce|cette|ces|celui|celle|son|sa|ses|leur|"
                      r"هو|هي|هم|هذا|هذه|ذلك|تلك|كما|وقد|لكن)\b", re.I)


def _similar(a, b):
    wa, wb = set(re.findall(r"\w{4,}", a.lower())), set(re.findall(r"\w{4,}", b.lower()))
    return len(wa & wb) / max(1, min(len(wa), len(wb))) > 0.6


def budget_words(duration, lang, fill=None):
    fill = fill or (0.80 if duration <= 90 else 0.86)
    return int(duration * WPS.get(lang, 2.5) * fill)


def from_research(res, analysis, duration, shorts=True):
    lang, kws = analysis["lang"], analysis["keywords"]
    pages = [p for p in res["pages"] if p["lang"] == lang]
    if not pages:
        return None                                                   # caller decides (translate / other language / own script)
    pages.sort(key=lambda p: -(relevance(p["title"], kws) * 3 + relevance(p["lead"][:600], kws)))
    budget = budget_words(duration, lang)
    end_line = TXT["question" if analysis["category"] == "mystery" else "cta"][lang]
    budget -= len(end_line.split())
    main = pages[0]
    lead = [s for s in (candidate_sentences({**main, "sections": {"_lead": main["lead"]}}, kws, lang, 12)) ]
    lead.sort(key=lambda c: main["lead"].find(c["text"][:30]))
    # rarer topic words matter more ("Nile" beats "Egypt" in an Egypt article): inverse-frequency weights
    import math
    from .research_multi import _norm
    alltext = _norm(" ".join(" ".join(p["sections"].values()) for p in pages))
    weights = {k: 1.0 / math.log(2 + alltext.count(_norm(k)[:max(4, int(len(k) * 0.8))] if len(k) > 5 else _norm(k)) / 20.0) for k in kws}
    top_kw = max(weights, key=weights.get) if weights else None

    def wscore(text):
        t = _norm(text)
        return sum(w for k, w in weights.items() if (_norm(k)[:max(4, int(len(k) * 0.8))] if len(k) > 5 else _norm(k)) in t)
    # sentences must mention the topic (or the page subject)
    pool = []
    for rank, p in enumerate(pages):
        subj = [w for w in re.findall(r"\w{3,}", p["title"])]
        for c in candidate_sentences(p, kws, lang, 50):
            r = relevance(c["text"], kws + subj)
            if r == 0 and c["section"] != "_lead":
                continue                                   # off-topic sentence (e.g. sport in a geography page)
            c["score"] += r + 2.0 * wscore(c["text"]) - 0.6 * rank
            pool.append(c)
    pool.sort(key=lambda c: -c["score"])
    hook_cands = [c for c in pool[:15] + lead[:4] if not _PRONOUN.search(c["text"])]   # a hook must stand on its own
    hook_cands.sort(key=lambda c: (-(1 if _INTRIGUE.search(c["text"]) else 0), len(c["text"].split()) > 24,
                                   -relevance(" ".join(c["text"].split()[:8]), kws), -c["score"]))
    pool = [c for c in pool if not (_PRONOUN.search(c["text"]) and c["section"] != "_lead")] + \
           [c for c in pool if _PRONOUN.search(c["text"]) and c["section"] == "_lead"]
    chosen = []

    def take(c, role):
        if any(_similar(c["text"], x["text"]) for x in chosen):
            return False
        chosen.append({"text": c["text"], "source": c["page"], "url": c["url"], "role": role})
        return True
    used = 0
    if hook_cands:
        take(hook_cands[0], "hook")
        used += len(chosen[-1]["text"].split())
    for c in lead[:2]:
        if used + len(c["text"].split()) <= budget and take(c, "intro"):
            used += len(c["text"].split())
    for c in pool:
        n = len(c["text"].split())
        if used + n > budget:
            continue
        if take(c, "body"):
            used += n
        if used >= budget * 0.95:
            break
    if not chosen:
        return None
    # body in reading order of the source (more natural narrative), hook + intro stay first
    order = {}
    for p in pages:
        full = " ".join(p["sections"].values())
        for c in chosen:
            if c["source"] == p["title"] and c["role"] == "body":
                order[c["text"]] = (pages.index(p), full.find(c["text"][:40]))
    head = [c for c in chosen if c["role"] != "body"]
    body = sorted([c for c in chosen if c["role"] == "body"], key=lambda c: order.get(c["text"], (9, 9)))
    lines = head + body + [{"text": end_line, "source": None, "url": None, "role": "outro"}]
    return {"lang": lang, "lines": lines, "mode": "research", "words": sum(len(l["text"].split()) for l in lines)}


def from_user_text(text, lang, fiction=False):
    sents = []
    for para in re.split(r"\n\s*\n|\n", text.strip()):
        sents += split_sentences_ml(para.strip(), lang)
    lines = [{"text": s.strip(), "source": "user", "url": None, "role": "user"} for s in sents if s.strip()]
    if lines:
        lines[0]["role"] = "hook"
    return {"lang": lang, "lines": lines, "mode": "user", "fiction": fiction, "words": sum(len(l["text"].split()) for l in lines)}


def fit_to_duration(script, duration):
    """Estimated speaking time must fit: drop body lines (from the end) until it does."""
    lang = script["lang"]
    est = lambda: sum(len(l["text"].split()) for l in script["lines"]) / WPS.get(lang, 2.5) + 0.35 * len(script["lines"])
    dropped = 0
    while est() > duration * 0.97 and any(l["role"] == "body" for l in script["lines"]):
        idx = max(i for i, l in enumerate(script["lines"]) if l["role"] == "body")
        script["lines"].pop(idx)
        dropped += 1
    script["estimated_s"] = round(est(), 1)
    script["dropped_lines"] = dropped
    return script


def script_markdown(script, analysis, title):
    L = ["# " + title, "", f"- Language: {analysis['lang']}  ", f"- Category: {analysis['category']}  ",
         f"- Mode: {script['mode']}" + ("  \n- **FICTION** (clearly labelled in the video)" if script.get("fiction") else ""), ""]
    for i, l in enumerate(script["lines"], 1):
        src = f"  \n  <sub>source: [{l['source']}]({l['url']})</sub>" if l.get("url") else ""
        L.append(f"{i}. ({l['role']}) {l['text']}{src}")
    return "\n".join(L)
