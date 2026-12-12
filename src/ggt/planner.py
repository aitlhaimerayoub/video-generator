"""Turns script beats + voice timings into a detailed scene-by-scene production plan."""

import math
import re

from . import config
from .geo import bbox_to_view
from .render import style as S
from .render.overlays import chunk_subtitles
from .util import log

LEAD_IN = 0.35  # seconds of picture before the narrator starts in each scene
TAIL = 0.45  # seconds after the narrator ends


def view_for(world, a3s, aspect, pad=0.28, zoom_out=1.0):
    boxes = [world.by_a3[a].framing_bbox() for a in a3s if a in world.by_a3]
    if not boxes:
        return None
    bb = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))
    cx, cy, w = bbox_to_view(bb, aspect, pad)
    return cx, cy, min(1.5, w * zoom_out)


def _mentions(world, text, main_a3):
    """Countries and cities named in a sentence (for automatic highlighting)."""
    cs = [c for c in world.countries_in_text(text) if c.a3 != main_a3][:4]
    cities = []
    low = text.lower()
    main = world.by_a3.get(main_a3)
    pool = world.cities_of(main, 40) if main else []
    for c in pool:
        if c["name"] and re.search(r"\b" + re.escape(c["name"].lower()) + r"\b", low):
            cities.append(c)
    return cs, cities[:5]


def plan(script, beat_audio, world, W, H, fps=config.FPS):
    """beat_audio: list (per beat) of [(sentence_text, duration_s, wav_path)]"""
    aspect = W / H
    main = script["main"]
    main_c = world.by_a3[main]
    scenes = []
    prev_view = None
    prev_type = None
    section_no = 0
    last_section = None
    t_global = 0.0
    voice_clips = []
    sfx = []
    srt = []
    home = view_for(world, [main], aspect)
    for b, sents in zip(script["beats"], beat_audio):
        v = b["visual"]
        speech = sum(d for _, d, _ in sents) + 0.18 * max(0, len(sents) - 1)
        dur = LEAD_IN + speech + TAIL
        typ = v["type"]
        spec = {
            "id": b["id"],
            "type": "map",
            "section": b["section"],
            "text": b["text"],
            "highlights": [],
            "labels": [],
            "cities": [],
            "lines": [],
            "cards": [],
            "subs": [],
        }
        # ---------------- camera target
        target = home
        if v.get("focus_multi"):
            target = view_for(world, v["focus_multi"], aspect, 0.22)
        elif v.get("focus"):
            target = view_for(world, [v["focus"]], aspect, 0.28, v.get("zoom_out", 1.0))
        if typ == "map" and v.get("sequence"):
            target = view_for(world, [v["focus"]] + v["sequence"], aspect, 0.12)
        if typ == "true_size":
            target = view_for(world, [v["country"]] + v["compare"], aspect, 0.18)
        mentions_c, mentions_city = ([], [])
        if v.get("mentions"):
            mentions_c, mentions_city = _mentions(world, b["text"], main)
            if mentions_c:
                target = view_for(world, [main] + [c.a3 for c in mentions_c], aspect, 0.18)
        # ---------------- type specific
        if typ in ("globe", "outro"):
            spec["type"] = typ
            lon, lat = v["target"]
            spec["globe"] = {"lon": lon, "lat": lat, "highlight": [main], "zoom": 3.0}
            if typ == "globe":
                dur = max(dur, 6.5)
                spec["cards"].append(
                    {
                        "kind": "title",
                        "text": v.get("title", script["title"]),
                        "t_in": 0.6,
                        "t_out": max(4.0, dur * 0.45),
                        "kicker": "A geography story",
                    }
                )
                spec["title_out"] = max(4.0, dur * 0.45)
                sfx += [(t_global + 0.0, "riser"), (t_global + 2.3, "hit")]
            else:
                dur = max(dur, 6.0)
                spec["cards"].append({"kind": "subscribe", "text": "Thanks for watching", "t_in": 0.8})
                spec["fade_out_black"] = int(1.2 * fps)
        else:
            if prev_view is None:
                prev_view = target
            move = 0.0 if _close(prev_view, target) else min(2.4, max(1.2, dur * 0.35))
            spec["cam"] = {"from": prev_view, "to": target, "move": move, "drift": 0.045 if dur > 4 else 0.02}
            if move > 0:
                sfx.append((t_global + 0.05, "whoosh"))
            hl_main = v.get("highlight", [])
            if hl_main:
                spec["highlights"].append(
                    {"a3": [main] if main in hl_main else hl_main[:1], "color": S.ACCENT, "t_in": 0.0 if prev_type == "map" else 0.4}
                )
                for k, a in enumerate([a for a in hl_main if a != main]):
                    spec["highlights"].append({"a3": [a], "color": S.SEQ[k % len(S.SEQ)], "t_in": 0.5})
            if v.get("label"):
                for a in v["label"]:
                    c = world.by_a3[a]
                    spec["labels"].append({"text": c.short, "lonlat": c.label, "size": "big", "t_in": 0.6})
            if v.get("sequence"):
                seq = v["sequence"]
                step = max(0.6, (speech * 0.85) / max(1, len(seq)))
                for k, a in enumerate(seq):
                    c = world.by_a3[a]
                    t_in = LEAD_IN + 1.2 + k * step
                    spec["highlights"].append({"a3": [a], "color": S.SEQ[k % len(S.SEQ)], "t_in": t_in, "fill": 0.38})
                    spec["labels"].append(
                        {"text": c.short, "lonlat": c.label, "size": "small", "t_in": t_in + 0.1, "color": S.SEQ[k % len(S.SEQ)]}
                    )
                    sfx.append((t_global + t_in, "tick"))
            if v.get("stats"):
                for k, (lab, val) in enumerate(v["stats"]):
                    spec["cards"].append({"kind": "stat", "label": lab, "value": float(val), "t_in": 0.8 + k * 0.5, "slot": k})
            if v.get("cities"):
                cs = [c for c in world.cities_of(main_c, 8) if c["name"] in v["cities"]]
                for k, c in enumerate(cs[:6]):
                    t_in = LEAD_IN + 0.8 + k * 0.45
                    spec["cities"].append(
                        {
                            "name": c["name"],
                            "lonlat": (c["lon"], c["lat"]),
                            "capital": c["capital"],
                            "t_in": t_in,
                            "side": -1 if c["lon"] > main_c.label[0] + 0.25 * (main_c.bbox[2] - main_c.bbox[0]) else 1,
                        }
                    )
                    sfx.append((t_global + t_in, "tick"))
            if v.get("river"):
                r = world.river_named(v["river"])
                if r:
                    spec["lines"].append(
                        {
                            "lines": [l.tolist() for l in r["lines"]],
                            "color": S.RIVER,
                            "t0": LEAD_IN + 0.5,
                            "t1": LEAD_IN + min(5.0, speech * 0.8),
                            "width": 3.2,
                        }
                    )
                    rx = [p for l in r["lines"] for p in l]
                    if rx:
                        mid = sorted(rx, key=lambda p: p[1])[len(rx) // 2]
                        spec["labels"].append(
                            {
                                "text": r["name"],
                                "lonlat": (mid[0] + 0.6, mid[1]),
                                "size": "small",
                                "t_in": LEAD_IN + 2.0,
                                "color": (150, 205, 245),
                                "upper": False,
                            }
                        )
            if v.get("callout"):
                spec["cards"].append({"kind": "callout", "text": v["callout"], "t_in": 0.9})
            for k, c in enumerate(mentions_c):
                spec["highlights"].append({"a3": [c.a3], "color": S.SEQ[k % len(S.SEQ)], "t_in": 0.8 + 0.3 * k, "fill": 0.35})
                spec["labels"].append(
                    {"text": c.short, "lonlat": c.label, "size": "small", "t_in": 1.0 + 0.3 * k, "color": S.SEQ[k % len(S.SEQ)]}
                )
            for k, c in enumerate(mentions_city):
                spec["cities"].append({"name": c["name"], "lonlat": (c["lon"], c["lat"]), "capital": c["capital"], "t_in": 0.8 + 0.3 * k})
            if typ == "true_size":
                comp = v["compare"]
                for k, a in enumerate(comp):
                    spec["highlights"].append({"a3": [a], "color": S.SEQ[k % len(S.SEQ)], "t_in": 0.4, "fill": 0.45})
                    c = world.by_a3[a]
                    spec["labels"].append(
                        {
                            "text": c.short,
                            "lonlat": c.label,
                            "size": "small",
                            "t_in": 0.6,
                            "color": S.SEQ[k % len(S.SEQ)],
                            "t_out": LEAD_IN + speech * 0.45,
                        }
                    )
                lons = [world.by_a3[a].label[0] for a in comp]
                lats = [world.by_a3[a].label[1] for a in comp]
                spec["true_size"] = {
                    "a3": main,
                    "to": (sum(lons) / len(lons), sum(lats) / len(lats)),
                    "t0": LEAD_IN + 0.8,
                    "t1": LEAD_IN + min(4.5, speech * 0.7),
                }
                spec["highlights"].insert(0, {"a3": [main], "color": S.ACCENT, "t_in": 0.0, "fill": 0.25})
                sfx.append((t_global + LEAD_IN + 0.8, "whoosh"))
            if typ == "stat":
                spec["cards"].append(
                    {"kind": "stat", "label": v["stat_label"], "value": float(v["value"]), "t_in": 0.6, "decimals": v.get("decimals", 0)}
                )
                spec["highlights"].append({"a3": [main], "color": S.ACCENT, "t_in": 0.0})
            if typ == "bars":
                spec["darken"] = 0.55
                spec["cards"].append(
                    {
                        "kind": "bars",
                        "title": v.get("title", ""),
                        "items": v["items"],
                        "t_in": 0.5,
                        "highlight": v["items"][0][0] if False else _display(main_c),
                    }
                )
            if typ == "timeline":
                spec["darken"] = 0.30
                spec["highlights"].append({"a3": [main], "color": S.ACCENT, "t_in": 0.0, "fill": 0.30})
                if v.get("year"):
                    spec["cards"].append({"kind": "year", "text": v["year"], "t_in": 0.4})
            spec["fade_in"] = (
                int(0.5 * fps) if prev_type in ("globe", "outro", None) or (spec["cam"]["move"] == 0 and prev_type != "map") else 0
            )
            prev_view = target
        # chapter titles when a new section starts (not for intro/outro)
        if b["section"] != last_section:
            last_section = b["section"]
            if b["section"] not in ("Intro", "Outro"):
                section_no += 1
                spec["cards"].append(
                    {"kind": "chapter", "text": b["section"], "number": section_no, "t_in": 0.3, "t_out": min(dur - 0.3, 3.6)}
                )
                spec["chapter"] = b["section"]
                sfx.append((t_global + 0.3, "hit"))
        if typ == "globe":
            spec["chapter"] = "Intro"
        # ---------------- voice + subtitles
        t = 2.4 if typ == "globe" else LEAD_IN
        if typ == "globe":
            dur = max(dur, t + speech + TAIL)
        for txt, d, wav in sents:
            voice_clips.append((t_global + t, wav))
            for s0, s1, chunk in chunk_subtitles(txt, t, t + d, W, H):
                spec["subs"].append((s0, s1, chunk))
                srt.append((t_global + s0, t_global + s1, chunk))
            t += d + 0.18
        frames = int(round(dur * fps))
        spec["frames"] = frames
        spec["duration"] = frames / fps
        spec["start"] = t_global
        t_global += frames / fps
        scenes.append(spec)
        prev_type = spec["type"]
    log.info("Plan: %d scenes, %.1f s", len(scenes), t_global)
    return {"scenes": scenes, "duration": t_global, "voice": voice_clips, "sfx": sfx, "srt": srt, "W": W, "H": H, "fps": fps}


def _display(c):
    from .scriptwriter import display_name

    return display_name(c)


def _close(a, b):
    return (
        a is not None
        and b is not None
        and math.hypot(a[0] - b[0], a[1] - b[1]) < 0.06 * max(a[2], b[2])
        and abs(math.log(a[2] / b[2])) < 0.12
    )
