"""SEO package: titles, description with chapters and source credits, tags."""

import re


def _ts(t):
    t = int(t)
    h, r = divmod(t, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"


def chapters(plan):
    out, seen = [], set()
    for sc in plan["scenes"]:
        ch = sc.get("chapter")
        if ch and ch not in seen:
            seen.add(ch)
            out.append((sc["start"], "Intro" if ch == "Intro" else ch))
    if out and out[0][0] > 0:
        out[0] = (0.0, out[0][1])
    # YouTube needs >= 3 chapters, first at 0:00, each >= 10 s
    clean = []
    for t, name in out:
        if clean and t - clean[-1][0] < 10:
            continue
        clean.append((t, name))
    return clean if len(clean) >= 3 else []


def build(topic, script, plan, research, verified, world, voice_desc, music_desc):
    main = world.by_a3[script["main"]]
    name = main.short
    t = topic.strip().rstrip(".")
    title_case = re.sub(r"(^|\s)(\w)", lambda m: m.group(1) + m.group(2).upper(), t)
    titles = [title_case[:100]]
    mv = verified.get(main.a3, {})
    if not t.lower().startswith(("why", "how")):
        titles.append(f"Why {name}'s Geography Is So Unique"[:100])
    titles.append(f"{name} Explained: Maps, Borders & History"[:100])
    if mv.get("rivers"):
        titles.append(f"How the {mv['rivers'][0]} Shaped {name}"[:100])
    hook = script["beats"][0]["text"]
    summary_bits = [b["text"] for b in script["beats"][1:4]]
    chs = chapters(plan)
    desc = [hook, "", " ".join(summary_bits), ""]
    if chs:
        desc.append("CHAPTERS")
        desc += [f"{_ts(s)} {n}" for s, n in chs]
        desc.append("")
    desc.append("SOURCES")
    for s in research["sources"]:
        desc.append(f"- {s['title']} ({s['license']}): {s['url']}")
    desc += [
        "",
        "CREDITS",
        "- Maps: Natural Earth (public domain) - naturalearthdata.com",
        "- Text adapted in part from Wikipedia, licensed CC BY-SA 4.0",
        "- Facts cross-checked with Wikidata (CC0) and World Bank Open Data (CC BY 4.0)",
        f"- Narration: {voice_desc}",
        f"- Music & sound effects: {music_desc}",
        "",
        "#geography #maps #documentary #" + re.sub(r"\W", "", name),
    ]
    tags = [
        "geography",
        "maps",
        "documentary",
        "geography documentary",
        "map animation",
        name,
        f"{name} geography",
        f"{name} map",
        f"{name} history",
        main.continent or "",
        main.subregion or "",
    ]
    tags += [world.by_a3[a].short for a in mv.get("neighbors", [])[:5]]
    tags += mv.get("rivers", [])[:2]
    tags += [f for f in research.get("features", [])]
    seen, clean = set(), []
    total = 0
    for tg in tags:
        tg = tg.strip()
        if tg and tg.lower() not in seen and total + len(tg) < 480:
            seen.add(tg.lower())
            clean.append(tg)
            total += len(tg) + 1
    return {
        "titles": titles,
        "title": titles[0],
        "description": "\n".join(desc),
        "tags": clean,
        "chapters": [{"time": _ts(s), "title": n} for s, n in chs],
    }
