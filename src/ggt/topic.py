"""Topic analysis: language, category, search keywords - for any topic, not only places.

Works offline with simple multilingual keyword rules (EN / FR / AR); the result drives research,
scriptwriting, visuals, music and voice choice.
"""

import re
import unicodedata

CATEGORIES = ["geography", "history", "mystery", "documentary", "science", "storytelling"]
LANGS = {"en": "English", "fr": "Français", "ar": "العربية"}

# keyword stems (lower-case, accents removed for FR) -> category weight
_KW = {
    "geography": [
        "country",
        "countries",
        "river",
        "mountain",
        "ocean",
        "sea",
        "island",
        "desert",
        "lake",
        "continent",
        "border",
        "city",
        "capital",
        "map",
        "volcano",
        "canyon",
        "waterfall",
        "forest",
        "region",
        "strait",
        "peninsula",
        "why is",
        "abandoned",
        "pays",
        "fleuve",
        "riviere",
        "montagne",
        "ocean",
        "mer",
        "ile",
        "desert",
        "lac",
        "continent",
        "frontiere",
        "ville",
        "capitale",
        "carte",
        "volcan",
        "cascade",
        "foret",
        "region",
        "detroit",
        "peninsule",
        "abandonne",
        "دولة",
        "بلد",
        "نهر",
        "جبل",
        "محيط",
        "بحر",
        "جزيرة",
        "صحراء",
        "بحيرة",
        "قارة",
        "حدود",
        "مدينة",
        "عاصمة",
        "خريطة",
        "بركان",
        "مضيق",
    ],
    "history": [
        "empire",
        "king",
        "queen",
        "war",
        "battle",
        "dynasty",
        "ancient",
        "civilization",
        "civilisation",
        "pharaoh",
        "sultan",
        "caliph",
        "revolution",
        "medieval",
        "century",
        "kingdom",
        "conquest",
        "emperor",
        "archaeolog",
        "pyramid",
        "roman",
        "ottoman",
        "empire",
        "roi",
        "reine",
        "guerre",
        "bataille",
        "dynastie",
        "antique",
        "civilisation",
        "pharaon",
        "sultan",
        "calife",
        "revolution",
        "moyen age",
        "siecle",
        "royaume",
        "conquete",
        "empereur",
        "archeolog",
        "إمبراطورية",
        "امبراطورية",
        "ملك",
        "ملكة",
        "حرب",
        "معركة",
        "سلالة",
        "دولة",
        "حضارة",
        "فرعون",
        "سلطان",
        "خليفة",
        "خلافة",
        "ثورة",
        "قرن",
        "مملكة",
        "فتح",
        "إمبراطور",
        "تاريخ",
        "المرابط",
        "الموحد",
        "الأندلس",
        "الأموي",
        "العباسي",
        "العثماني",
        "بن ",
    ],
    "mystery": [
        "mystery",
        "mysterious",
        "unsolved",
        "unexplained",
        "disappear",
        "vanish",
        "ghost",
        "haunted",
        "strange",
        "secret",
        "lost",
        "curse",
        "bermuda",
        "paranormal",
        "enigma",
        "cold case",
        "mystere",
        "mysterieux",
        "non resolu",
        "inexplique",
        "disparu",
        "disparition",
        "fantome",
        "hante",
        "etrange",
        "secret",
        "perdu",
        "malediction",
        "enigme",
        "au-dela",
        "au dela",
        "لغز",
        "غامض",
        "غموض",
        "اختفاء",
        "اختفى",
        "شبح",
        "مسكون",
        "غريب",
        "سر",
        "أسرار",
        "مفقود",
        "لعنة",
    ],
    "science": [
        "space",
        "planet",
        "star",
        "galaxy",
        "black hole",
        "nasa",
        "rocket",
        "moon",
        "mars",
        "atom",
        "physics",
        "chemistry",
        "biology",
        "dna",
        "invention",
        "technology",
        "scientist",
        "discovery",
        "telescope",
        "quantum",
        "earthquake",
        "climate",
        "espace",
        "planete",
        "etoile",
        "galaxie",
        "trou noir",
        "fusee",
        "lune",
        "atome",
        "physique",
        "chimie",
        "biologie",
        "adn",
        "invention",
        "technologie",
        "scientifique",
        "decouverte",
        "telescope",
        "seisme",
        "climat",
        "فضاء",
        "كوكب",
        "نجم",
        "مجرة",
        "ثقب أسود",
        "صاروخ",
        "قمر",
        "المريخ",
        "ذرة",
        "فيزياء",
        "كيمياء",
        "علم",
        "اختراع",
        "تكنولوجيا",
        "عالم",
        "اكتشاف",
        "تلسكوب",
        "زلزال",
        "مناخ",
    ],
    "documentary": [
        "story of",
        "true story",
        "biography",
        "life of",
        "journey",
        "expedition",
        "disaster",
        "survivor",
        "how did",
        "histoire vraie",
        "biographie",
        "vie de",
        "voyage",
        "expedition",
        "catastrophe",
        "survivant",
        "قصة حقيقية",
        "سيرة",
        "حياة",
        "رحلة",
        "كارثة",
        "ناجي",
    ],
    "storytelling": [
        "fiction",
        "tale",
        "legend",
        "short story",
        "horror story",
        "once upon",
        "conte",
        "legende",
        "nouvelle",
        "histoire d'horreur",
        "il etait une fois",
        "recit",
        "حكاية",
        "أسطورة",
        "قصة خيالية",
        "قصة رعب",
        "كان يا ما كان",
    ],
}

_STOP = {
    "en": set(
        "the a an of in on at to and or for with from by is are was were be how why what who when where which that this these those "
        "did does do its it his her their story shaped made really true about into over under than nation nations world "
        "history histories people life secret secrets truth facts things".split()
    ),
    "fr": set(
        "le la les l un une des du de d et ou pour avec par sur sous dans est sont etait comment pourquoi quoi qui quand ou "
        "que qu ce cette ces son sa ses leur leurs histoire vraie a au aux plus nation monde peuple vie secret secrets".split()
    ),
    "ar": set("في من على إلى الى عن مع و أو ثم هل كيف لماذا ماذا من متى أين التي الذي الذين هذا هذه ذلك تلك كان كانت قصة".split()),
}


def strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def detect_language(text):
    if re.search(r"[؀-ۿ]", text):
        return "ar"
    t = " " + strip_accents(text.lower()) + " "
    fr_hits = sum(t.count(w) for w in (" le ", " la ", " les ", " des ", " du ", " une ", " est ", " pourquoi ", " comment ", " l'", " d'"))
    if re.search(r"[éèêàçùûôîœ]", text.lower()) or fr_hits >= 2:
        return "fr"
    return "en"


def keywords(text, lang):
    """Content words of the topic (any script), longest first, de-duplicated."""
    raw = re.findall(r"[\w'’-]+", text, flags=re.UNICODE)
    out = []
    for w in raw:
        w0 = w.strip("'’-")
        lw = strip_accents(w0.lower()) if lang != "ar" else w0
        if lang == "ar":
            lw = re.sub(r"^(وال|بال|فال|كال|لل)", "ال", lw)
            if lw.startswith("و") and len(lw) > 4:
                lw = lw[1:]
            w0 = lw
        if len(lw) < 3 or lw in _STOP.get(lang, set()) or lw.isdigit() and len(lw) < 3:
            continue
        if lw not in [strip_accents(o.lower()) for o in out]:
            out.append(w0)
    return out


def detect_category(text):
    t = " " + strip_accents(text.lower()) + " "
    scores = {c: 0.0 for c in CATEGORIES}
    tw = re.sub(r"[^\w\s]", " ", t)
    tw = " " + re.sub(r"\s+", " ", tw) + " "
    for cat, kws in _KW.items():
        for k in kws:
            kk = strip_accents(k.lower()).strip()
            # whole words only for Latin script ("ile" must not match "Nile"); Arabic words may carry prefixes
            hit = (
                (kk in t)
                if re.search(r"[\u0600-\u06FF]", kk)
                else (re.search(r"(?<!\w)" + re.escape(kk) + r"\w{0,3}(?!\w)", tw) is not None)
            )
            if kk and hit:
                scores[cat] += (1.0 + 0.2 * len(kk.split())) * (0.6 if cat == "documentary" else 1.0)
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        return "documentary", scores
    return best, scores


STYLE_FOR_CATEGORY = {
    "geography": "Geographic Exploration",
    "history": "Historical Documentary",
    "mystery": "Mystery & Suspense",
    "documentary": "Cinematic Documentary",
    "science": "Educational Explainer",
    "storytelling": "Dark Cinematic Storytelling",
}
MUSIC_FOR_STYLE = {
    "Mystery & Suspense": "suspense",
    "Dark Cinematic Storytelling": "suspense",
    "Investigative Documentary": "suspense",
    "Historical Documentary": "orchestral",
    "Realistic Storytelling": "emotional",
    "Geographic Exploration": "adventure",
    "Animated Map Documentary": "adventure",
    "Educational Explainer": "modern",
    "Motion Graphics": "modern",
    "Cinematic Documentary": "orchestral",
}


def analyze(topic, category="auto", lang="auto", style="auto"):
    topic = (topic or "").strip()
    if not topic:
        raise ValueError("Please enter a video topic.")
    lang = detect_language(topic) if lang in (None, "", "auto") else lang
    if category in (None, "", "auto", "Auto Detect"):
        cat, scores = detect_category(topic)
        auto = True
    else:
        cat, scores, auto = category.lower(), {}, False
        if cat == "custom":
            cat = detect_category(topic)[0]
    style = STYLE_FOR_CATEGORY.get(cat, "Cinematic Documentary") if style in (None, "", "auto") else style
    kws = keywords(topic, detect_language(topic))  # stop-words of the language the topic is written in
    clean = re.sub(r"^(why|how|what|who|pourquoi|comment|qui|quel|quelle|لماذا|كيف|من هو|ما هي|ما هو)\s+", "", topic, flags=re.I).strip(
        " ?؟!."
    )
    queries = [topic, clean] + ([" ".join(kws[:4])] if len(kws) >= 2 else []) + kws[:3]
    seen, q2 = set(), []
    for q in queries:
        k = q.lower()
        if q and k not in seen:
            seen.add(k)
            q2.append(q)
    return {
        "topic": topic,
        "lang": lang,
        "category": cat,
        "category_auto": auto,
        "scores": scores,
        "style": style,
        "music": MUSIC_FOR_STYLE.get(style, "orchestral"),
        "keywords": kws,
        "queries": q2,
        "is_fiction": cat == "storytelling" and not re.search(r"true|vraie|حقيقية", topic, re.I),
    }
