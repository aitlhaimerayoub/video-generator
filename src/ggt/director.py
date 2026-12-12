"""AI Creative Director: decides, scene by scene, HOW each sentence is shown.

It reads the narration (and what research found: photos, a location, the years and numbers in the sourced
sentences) and picks a technique per visual beat - map zoom, animated counter, timeline, chart, photo
callout, parallax, split-screen comparison, archival treatment, kinetic typography, particles or a Ken Burns
photo - according to the production style and creative intensity, never repeating the same look twice in a
row. Every number, year and label shown on screen is copied from the sentence or the image's own title:
nothing is invented. It also writes the scene-by-scene Creative Direction Plan.
"""

import re
import zlib

PROD_STYLES = ["Hybrid Automatic", "VOX-inspired Documentary", "Creative Motion Graphics", "Cinematic Documentary", "Animated Explainer"]
INTENSITIES = ["Minimal", "Professional", "Highly Dynamic", "Cinematic Premium"]

# preference weights per production style (higher = chosen more often when it fits)
WEIGHTS = {
    "Hybrid Automatic": {
        "map": 5,
        "counter": 5,
        "timeline": 4,
        "chart": 5,
        "callout": 3,
        "parallax": 3,
        "split": 4,
        "archive": 3,
        "kinetic": 2,
        "particles": 1,
        "photo": 3,
    },
    "VOX-inspired Documentary": {
        "map": 7,
        "counter": 5,
        "timeline": 6,
        "chart": 6,
        "callout": 5,
        "parallax": 2,
        "split": 4,
        "archive": 5,
        "kinetic": 3,
        "particles": 0,
        "photo": 2,
    },
    "Creative Motion Graphics": {
        "map": 3,
        "counter": 7,
        "timeline": 5,
        "chart": 6,
        "callout": 1,
        "parallax": 3,
        "split": 3,
        "archive": 1,
        "kinetic": 6,
        "particles": 5,
        "photo": 1,
    },
    "Cinematic Documentary": {
        "map": 3,
        "counter": 2,
        "timeline": 2,
        "chart": 1,
        "callout": 2,
        "parallax": 5,
        "split": 2,
        "archive": 3,
        "kinetic": 2,
        "particles": 1,
        "photo": 7,
    },
    "Animated Explainer": {
        "map": 4,
        "counter": 7,
        "timeline": 5,
        "chart": 7,
        "callout": 3,
        "parallax": 1,
        "split": 4,
        "archive": 1,
        "kinetic": 5,
        "particles": 3,
        "photo": 1,
    },
}
INTENSITY = {  # beat length (s) before a scene is split into two looks, intro transitions, grain
    "Minimal": {"beat": 99, "intros": ["punch"], "grain": 0.08},
    "Professional": {"beat": 7.0, "intros": ["punch", "leak", "flash"], "grain": 0.14},
    "Highly Dynamic": {"beat": 3.6, "intros": ["flash", "punch", "glitch", "blur", "leak"], "grain": 0.16},
    "Cinematic Premium": {"beat": 6.0, "intros": ["blur", "leak", "punch"], "grain": 0.24},
}
DESCR = {
    "map": ("Animated map zoom to the location", "MapZoomTransition", "fly from wide view to the place, pulse highlight"),
    "counter": ("The key figure counts up on screen", "AnimatedCounter", "static frame, ring fills while the number counts"),
    "timeline": ("The story's years on an animated timeline", "TimelineReveal", "line draws in, current year pulses"),
    "chart": ("Values from the sentence as growing bars", "DataChartReveal", "bars grow one after another"),
    "callout": ("Photo with an animated circle, arrow and label", "AnimatedCallout", "slow push-in, circle draws, arrow slides"),
    "parallax": ("Photo split into depth layers", "ImageParallax", "background and foreground drift at different speeds"),
    "split": ("Two photos compared side by side", "SplitScreenComparison", "wipe reveal of each half, VS badge"),
    "archive": ("Photo as an archival print on aged paper", "ArchivalPaper", "print drops in and settles"),
    "kinetic": ("Words of the line animate in, one emphasised", "KineticTitle", "words snap in one by one"),
    "particles": ("Keyword over a living particle background", "ParticleBackground", "particles drift, light rays rotate"),
    "photo": ("Full-frame photo with Ken Burns movement", "KenBurnsPhoto", "slow zoom and pan"),
}
UNITS = (
    r"(km|kilom[eè]tres?|kilometers?|kilometres?|miles?|m\b|mètres?|meters?|metres?|%|percent|pour cent|million|millions|billion|billions|"
    r"milliards?|people|personnes|habitants|inhabitants|years|ans|ans\b|tonnes?|tons|kg|°C|degrees|degrés|"
    r"كيلومتر|كم|مليون|مليار|متر|نسمة|سنة|عاما|درجة|في المئة|٪)"
)
COMPARE = re.compile(
    r"\b(while|whereas|compared|versus|vs|unlike|tandis que|alors que|contrairement|par rapport|بينما|مقارنة|بخلاف)\b", re.I
)


def _num(raw, lang):
    r = raw.strip().replace(" ", " ").replace("\xa0", " ")
    if lang == "fr" and re.fullmatch(r"\d+,\d{1,2}", r):
        return float(r.replace(",", ".")), 1
    r = r.replace(" ", "").replace(",", "")
    try:
        v = float(r)
    except ValueError:
        return None, 0
    return v, (len(r.split(".")[1]) if "." in r else 0)


def numbers_in(text, lang):
    """[(value, decimals, unit, start, end, raw)] - unit may be '' ; years flagged with unit 'year'."""
    out = []
    for m in re.finditer(r"(?<![\w.])(\d{1,3}(?:[ , \xa0]\d{3})+|\d+(?:[.,]\d+)?)(\s*" + UNITS + r")?", text, re.I):
        v, dec = _num(m.group(1), lang)
        if v is None:
            continue
        unit = (m.group(3) or "").strip()
        if not unit and dec == 0 and 1000 <= v <= 2100 and len(m.group(1).strip()) == 4:
            unit = "year"
        out.append((v, dec, unit, m.start(), m.end(), m.group(0).strip()))
    return out


def clean_title(t):
    t = re.sub(r"^File:", "", t or "")
    t = re.sub(r"\.(jpe?g|png|webp|tiff?)$", "", t, flags=re.I)
    t = re.sub(r"[_]+", " ", t)
    t = re.sub(r"\(\d{6,}\)|\b\d{6,}\b|\b(cropped|edit|DSC\w*|IMG\w*)\b", "", t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip(" -,")[:48]


def _label_after(text, end, n=5):
    words = re.findall(r"[\w'’\-]+", text[end:])
    return " ".join(words[:n])


def _label_before(text, start, n=2):
    words = re.findall(r"[\w'’\-]+", text[:start])
    return " ".join(words[-n:])


def plan(lines, bounds, an, res, imgs, opts, W, H, world_ok, title_text):
    """Returns (scene specs for the story renderer, plan rows)."""
    lang, cat = an["lang"], an["category"]
    style = opts.get("prod_style") or "Hybrid Automatic"
    if style not in WEIGHTS:
        style = "Hybrid Automatic"
    inten = INTENSITY.get(opts.get("intensity") or "Professional", INTENSITY["Professional"])
    wts = WEIGHTS[style]
    vertical = H > W
    theme_name = cat if cat in ("mystery", "history", "science", "geography", "documentary", "storytelling") else "documentary"
    grade = {"mystery": "night", "history": "warm", "storytelling": "night", "science": "cold", "geography": "neutral"}.get(cat, "neutral")
    all_years = sorted({int(v) for l in lines for v, _, u, *_ in numbers_in(l["text"], lang) if u == "year"})
    img_use = {}
    scenes, rows = [], []
    last_kind, beat_i = None, 0
    used_kinds = {}
    has_map = bool(res.get("subject_coord")) and world_ok and cat in ("geography", "history", "mystery", "documentary")

    def next_image(avoid=()):
        if not imgs:
            return None
        k = min(range(len(imgs)), key=lambda j: (img_use.get(j, 0), j in avoid, (j - beat_i) % len(imgs)))
        if img_use.get(k, 0) >= 2:
            return None
        img_use[k] = img_use.get(k, 0) + 1
        return k

    for li in range(len(bounds) - 1):
        a, b = bounds[li], bounds[li + 1]
        if b - a < 0.4:
            continue
        line = lines[li] if li < len(lines) else {"text": "", "role": "outro"}
        text = line["text"]
        nums = numbers_in(text, lang)
        stats = [n for n in nums if n[2] not in ("year",) and (n[2] or n[0] >= 100)]
        years = [int(n[0]) for n in nums if n[2] == "year"]
        # one or two visual beats for this line
        n_beats = 2 if (b - a) > inten["beat"] and (b - a) >= 2.4 and line.get("role") != "outro" else 1
        edges = [a + (b - a) * k / n_beats for k in range(n_beats + 1)]
        for bi in range(n_beats):
            s0, s1 = round(edges[bi] * 30) / 30, round(edges[bi + 1] * 30) / 30
            cands = {}
            if li == 0 and bi == 0:
                cands["kinetic"] = 100  # the hook: the question / title, big
            if has_map:
                cands["map"] = wts["map"] * (2 if li in (1, 2) else 1)
            if stats:
                cands["counter"] = wts["counter"] * 2
                same_unit = [n for n in stats if n[2] and n[2] == stats[0][2]]
                if len(same_unit) >= 2:
                    cands["chart"] = wts["chart"] * 3
            if years and len(all_years) >= 2:
                cands["timeline"] = wts["timeline"] * 2
            if imgs:
                cands["photo"] = wts["photo"]
                cands["parallax"] = wts["parallax"]
                cands["callout"] = wts["callout"]
                if cat in ("history", "documentary") or style == "VOX-inspired Documentary":
                    cands["archive"] = wts["archive"]
                if COMPARE.search(text) and len(imgs) >= 2:
                    cands["split"] = wts["split"] * 2
            cands["kinetic"] = max(cands.get("kinetic", 0), wts["kinetic"] * (0.5 if imgs else 1.5))
            cands["particles"] = wts["particles"] * (0.3 if imgs else 1.5) + 0.1
            if line.get("role") == "outro" and _short_phrase(text, an):
                cands = {"kinetic": 50, "particles": 49}
            dur_total = bounds[-1] or 60
            for kk, cap in (("callout", 2), ("archive", 3), ("split", 2), ("parallax", 4), ("particles", 2)):
                if kk in cands and used_kinds.get(kk, 0) >= max(1, round(cap * dur_total / 60)):
                    cands[kk] *= 0.02  # spread the looks over the whole video
            if last_kind in cands and len(cands) > 1:
                cands[last_kind] *= 0.05  # never the same look twice in a row
            # used each beat at most once per line: second beat prefers a photo/other look
            kind = max(cands, key=lambda k: cands[k] * (0.97 ** (zlib.crc32(f"{k}{li}{bi}".encode()) % 7)))
            sc, desc = _make(
                kind,
                line,
                text,
                nums,
                stats,
                years,
                all_years,
                an,
                res,
                imgs,
                next_image,
                theme_name,
                grade,
                title_text if (li == 0 and bi == 0) else None,
                vertical,
                lang,
            )
            if sc is None:
                kind = "particles"
                sc, desc = _make(
                    "particles",
                    line,
                    text,
                    nums,
                    stats,
                    years,
                    all_years,
                    an,
                    res,
                    imgs,
                    next_image,
                    theme_name,
                    grade,
                    None,
                    vertical,
                    lang,
                )
            intro = None if (li == 0 and bi == 0) else inten["intros"][beat_i % len(inten["intros"])]
            if sc["type"] == "noir":
                sc["noir"].setdefault("grain", inten["grain"])
                if sc["shot"].startswith("mg_"):
                    # graphics keep breathing after their build-in: slow push + gentle drift
                    sc["noir"]["handheld"] = 0.8
                    sc["noir"]["zoom"] = (
                        [[0, 1.0], [max(1.0, s1 - s0), 1.07 if bi % 2 == 0 else 1.0]]
                        if bi % 2 == 0
                        else [[0, 1.07], [max(1.0, s1 - s0), 1.0]]
                    )
                sc["noir"]["intro"] = intro
            sc.update({"start": s0, "end": s1})
            scenes.append(sc)
            name, comp, cam = DESCR[kind]
            rows.append(
                {
                    "scene": len(scenes),
                    "title": f"{line.get('role', 'body').title()} · {desc}"[:70],
                    "start": s0,
                    "end": s1,
                    "narration": text,
                    "visual": name,
                    "art": f"theme {theme_name}, grade {grade}, style {style}",
                    "technique": comp,
                    "camera": cam,
                    "transition": intro or "hard cut (opening)",
                    "sound": "impact hit" if li == 0 and bi == 0 else ("whoosh" if bi == 0 else "soft riser"),
                    "subtitle": "large lower-third, karaoke word highlight",
                    "instructions": _instr(sc),
                }
            )
            last_kind = kind
            used_kinds[kind] = used_kinds.get(kind, 0) + 1
            beat_i += 1
    for k in range(1, len(scenes)):
        scenes[k]["start"] = scenes[k - 1]["end"]
    return scenes, rows


def _instr(sc):
    if sc["type"] == "map":
        return f"map view lon/lat/width {sc['view']}, highlight {sc.get('highlights')}"
    P = {k: v for k, v in sc["noir"].items() if k not in ("texts",)}
    for k in ("image", "images"):
        if k in P:
            P[k] = [str(x).split("/")[-1].split("\\")[-1] for x in (P[k] if isinstance(P[k], list) else [P[k]])]
    return f"{sc['shot']} {P}"[:300]


def _make(kind, line, text, nums, stats, years, all_years, an, res, imgs, next_image, theme_name, grade, title_text, vertical, lang):
    noir = {"theme": theme_name, "lang": lang, "vignette": 0.55, "handheld": 0.0}
    if kind == "kinetic":
        txt = title_text or _short_phrase(text, an)
        if not txt:
            return None, ""
        emph = max(an["keywords"], key=len) if an["keywords"] else ""
        return {"type": "noir", "shot": "mg_kinetic", "noir": {**noir, "text": txt, "emphasis": emph}}, f"kinetic “{txt[:30]}”"
    if kind == "map":
        lat, lon = res["subject_coord"]
        sc = {"type": "map", "view": [lon, lat, 14 if vertical else 22], "from_view": [lon, lat, 60]}
        if res.get("countries"):
            sc["highlights"] = [{"a3": [res["countries"][0]], "pulse": True}]
        return sc, "map zoom"
    if kind == "counter" and stats:
        v, dec, unit, st, en, raw = stats[0]
        suffix = f" {unit}" if unit and unit not in ("%", "٪") else (unit or "")
        label = _label_after(text, en, 5)
        from .render.motion import pick_icon

        return {
            "type": "noir",
            "shot": "mg_counter",
            "noir": {**noir, "value": v, "decimals": dec, "suffix": suffix, "label": label, "icon": pick_icon(text)},
        }, f"counter {raw}"
    if kind == "chart":
        same = [n for n in stats if n[2] and n[2] == stats[0][2]][:4]
        vals = [(_label_before(text, n[3], 2) or n[5], n[0]) for n in same]
        return {"type": "noir", "shot": "mg_chart", "noir": {**noir, "values": vals, "title": stats[0][2]}}, f"chart {len(vals)} values"
    if kind == "timeline":
        ys = all_years[:7]
        cur = years[0]
        if cur not in ys:
            ys = sorted(set(ys[:6] + [cur]))
        return {"type": "noir", "shot": "mg_timeline", "noir": {**noir, "years": ys, "current": cur}}, f"timeline {cur}"
    if kind in ("photo", "parallax", "callout", "archive"):
        k = next_image()
        if k is None:
            return None, ""
        im = imgs[k]
        lab = clean_title(im.get("title"))
        if kind == "photo":
            pats = [
                {"z0": 1.0, "z1": 1.2, "x0": 0.42, "x1": 0.58},
                {"z0": 1.22, "z1": 1.04, "y0": 0.4, "y1": 0.58},
                {"z0": 1.06, "z1": 1.24, "x0": 0.62, "x1": 0.4},
            ]
            return {
                "type": "noir",
                "shot": "photo",
                "noir": {**noir, "image": im["path"], "kb": pats[k % 3], "grade": grade, "saturation": 0.88, "handheld": 0.35},
            }, f"photo {lab[:24]}"
        if kind == "parallax":
            return {
                "type": "noir",
                "shot": "mg_parallax",
                "noir": {**noir, "image": im["path"], "grade": grade, "dir": 1 if k % 2 else -1},
            }, f"parallax {lab[:24]}"
        if kind == "callout":
            return {
                "type": "noir",
                "shot": "mg_callout",
                "noir": {**noir, "image": im["path"], "grade": grade, "label": lab},
            }, f"callout {lab[:24]}"
        return {
            "type": "noir",
            "shot": "mg_archive",
            "noir": {**noir, "image": im["path"], "caption": lab, "rot": -2.5 if k % 2 else 2.0, "vignette": 0.35},
        }, f"archive {lab[:24]}"
    if kind == "split":
        k1 = next_image()
        k2 = next_image(avoid=(k1,))
        if k1 is None or k2 is None or k1 == k2:
            return None, ""
        return {
            "type": "noir",
            "shot": "mg_split",
            "noir": {
                **noir,
                "images": [imgs[k1]["path"], imgs[k2]["path"]],
                "labels": [clean_title(imgs[k1]["title"])[:28], clean_title(imgs[k2]["title"])[:28]],
            },
        }, "split comparison"
    if kind == "particles":
        txt = text if line.get("role") == "outro" and _short_phrase(text, an) else _keyword(text, an)
        return {"type": "noir", "shot": "mg_particles", "noir": {**noir, "text": txt}}, "particles"
    return None, ""


def _keyword(text, an):
    m = re.search(r"\b\d{3,4}\b", text)
    if m:
        return m.group(0)
    cands = [k for k in an["keywords"] if k.lower() in text.lower() and len(k) > 2]
    return max(cands, key=len) if cands else ""


def _short_phrase(text, an):
    words = text.split()
    if len(words) <= 9:
        return text
    return ""


def plan_markdown(rows, title, style, intensity):
    L = [
        f"# Creative Direction Plan – {title}",
        "",
        f"Production style: **{style}** · Creative intensity: **{intensity}**",
        "",
        "Every figure, year and label on screen comes from the sourced narration or the image's own title.",
        "",
    ]
    for r in rows:
        L += [
            f"## Scene {r['scene']} – {r['title']}",
            f"- Time: {r['start']:.1f}–{r['end']:.1f} s ({r['end'] - r['start']:.1f} s)",
            f"- Narration: {r['narration']}",
            f"- Visual concept: {r['visual']}",
            f"- Art direction: {r['art']}",
            f"- Animation technique: {r['technique']}",
            f"- Camera: {r['camera']}",
            f"- Transition: {r['transition']}",
            f"- Sound design: {r['sound']}",
            f"- Subtitles: {r['subtitle']}",
            f"- Render instructions: `{r['instructions']}`",
            "",
        ]
    return "\n".join(L)
