"""15-second visual prototype of the illustrated style (Morocco + al-Andalus, Yusuf ibn Tashfin)."""

import json
from pathlib import Path

INK = [78, 50, 30]
SEA_TXT = [232, 246, 240]
SEA_HALO = [22, 84, 92]
TERRA = [196, 84, 58]
P = {
    "مراكش": (-7.99, 31.63),
    "فاس": (-4.98, 34.03),
    "سبتة": (-5.32, 35.89),
    "الجزيرة الخضراء": (-5.45, 36.13),
    "إشبيلية": (-5.98, 37.39),
    "الزلاقة": (-6.88, 38.95),
}
REGION_B = [
    (-17, 21),
    (-13, 27),
    (-9.9, 29.6),
    (-9.9, 31.5),
    (-9.3, 32.7),
    (-8.6, 33.5),
    (-6.9, 34.3),
    (-6.3, 35.4),
    (-5.95, 35.85),
    (-5.3, 36.0),
    (-4.4, 35.3),
    (-2.9, 35.45),
    (-1.3, 35.45),
    (-0.6, 35.95),
    (1.0, 36.6),
    (3.2, 36.95),
    (3.4, 35.6),
    (1.0, 34.3),
    (-1.0, 32.4),
    (-3.0, 30.5),
    (-5.5, 26),
    (-8, 22),
    (-12, 19.2),
    (-16.5, 19.2),
]
REGION_C = [
    (-9.6, 38.2),
    (-8.6, 38.9),
    (-7.0, 39.25),
    (-5.5, 39.1),
    (-4.3, 39.35),
    (-3.0, 39.55),
    (-2.0, 39.95),
    (-0.9, 40.25),
    (0.4, 40.05),
    (0.6, 38.0),
    (-0.5, 36.9),
    (-2.0, 36.4),
    (-4.5, 36.2),
    (-5.7, 35.9),
    (-6.6, 36.5),
    (-7.6, 36.9),
    (-9.1, 36.9),
]


def city(name, t, size=36, pos="above"):
    lo, la = P[name]
    return {"text": name, "lonlat": [lo, la], "size": size, "t_in": t, "marker": True, "pos": pos}


def route_cam_keys(points, t0, t1, width, lead_lat=0.7):
    """Camera keys that follow the route tip (same easing as the route animation)."""
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from ggt.geo import merc, inv_merc
    import numpy as np

    xy = np.array([merc(lo, la) for lo, la in points], dtype=float)
    seg = np.hypot(*np.diff(xy, axis=0).T)
    cum = np.concatenate([[0], np.cumsum(seg)])
    keys = []
    for i in range(int((t1 - t0) / 1.0) + 1):
        t = t0 + i * 1.0
        k = (t - t0) / (t1 - t0)
        k = 4 * k**3 if k < 0.5 else 1 - (-2 * k + 2) ** 3 / 2
        L = cum[-1] * k
        x = np.interp(L, cum, xy[:, 0])
        y = np.interp(L, cum, xy[:, 1])
        lo, la = inv_merc(x, y)
        keys.append([t, float(lo), float(la) + lead_lat, width])
    return keys


scene = {
    "start": 0.0,
    "end": 15.0,
    "type": "map",
    "theme": "illustrated",
    "sub_style": "parchment",
    "view": [-6.6, 38.0, 10.0],
    "cam_keys": [[0.0, -5.4, 34.9, 23.0], [1.6, -6.8, 33.2, 15.0]]
    + route_cam_keys([P["مراكش"], P["فاس"], P["سبتة"], P["الجزيرة الخضراء"], P["إشبيلية"], [-7.05, 38.72]], 2.0, 12.0, 12.5)[1:]
    + [[13.6, -6.7, 38.35, 9.5], [15.0, -6.7, 38.4, 9.0]],
    "regions": [
        {"polys": [REGION_B], "color": TERRA, "t_in": 0.6, "fill": 0.5, "fade": 1.4},
        {"polys": [REGION_C], "color": TERRA, "t_in": 9.6, "fill": 0.5, "fade": 1.6},
    ],
    "routes": [
        {
            "points": [P["مراكش"], P["فاس"], P["سبتة"], P["الجزيرة الخضراء"], P["إشبيلية"], [-7.05, 38.72]],
            "t0": 2.0,
            "t1": 12.0,
            "curve": 0.05,
            "width": 6,
        }
    ],
    "ink_labels": [
        {"text": "المغرب الأقصى", "lonlat": [-5.6, 31.0], "size": 54, "t_in": 1.0},
        {"text": "الأندلس", "lonlat": [-4.4, 38.55], "size": 58, "t_in": 9.0},
        {"text": "المحيط الأطلسي", "lonlat": [-11.2, 34.2], "size": 42, "t_in": 1.4, "color": SEA_TXT, "halo": SEA_HALO},
        {"text": "البحر الأبيض المتوسط", "lonlat": [-1.6, 36.6], "size": 34, "t_in": 2.2, "color": SEA_TXT, "halo": SEA_HALO},
        city("مراكش", 1.8, pos="below"),
        city("فاس", 4.6, pos="right"),
        city("سبتة", 6.8, pos="right"),
        city("الجزيرة الخضراء", 7.9, pos="left"),
        city("إشبيلية", 9.4, pos="right"),
        city("الزلاقة", 11.6, 40, pos="right"),
    ],
    "characters": [
        {"design": "yusuf", "height": 190, "t_in": 1.4, "follow_route": 0, "arrive": {"action": "point", "point_deg": -20, "facing": 1}},
        {"design": "soldier", "height": 165, "t_in": 12.2, "keys": [[12.2, -7.75, 38.42, {"action": "idle", "facing": 1}]]},
        {
            "design": "soldier",
            "height": 165,
            "t_in": 12.6,
            "t_offset": 0.7,
            "keys": [[12.6, -8.25, 38.62, {"action": "wave", "facing": 1}]],
        },
    ],
    "cards": [
        {"kind": "map_frame", "t_in": 0.0},
        {"kind": "compass", "t_in": 0.4},
        {"kind": "cartouche", "text": "يوسف بن تاشفين", "sub": "من مراكش إلى الأندلس", "t_in": 0.2, "t_out": 5.2, "y": 0.05},
    ],
}

story = {
    "title": "نموذج الأسلوب المصوّر - يوسف بن تاشفين",
    "folder": "Illustrated_Style_Prototype",
    "file_name": "Illustrated_Style_Prototype_15s",
    "language": "ar",
    "duration": 15.0,
    "music_mood": "hijaz",
    "sfx": [[0.2, "hit"], [9.6, "whoosh"]],
    "narration": [
        {"start": 2.0, "end": 7.0, "text": "من مراكش انطلق يوسف بن تاشفين يوحّد مدن المغرب."},
        {"start": 7.6, "end": 13.4, "text": "ثم عبر المضيق إلى الأندلس سنة 1086م، متجهًا نحو الزلاقة."},
    ],
    "scenes": [scene],
    "sources": ["see Youssef_Ibn_Tashfin_Arabic_Documentary"],
    "notes": ["Prototype of the illustrated style. Territories and routes are approximate."],
}
Path(__file__).with_name("prototype_illustrated.json").write_text(json.dumps(story, ensure_ascii=False, indent=1), encoding="utf-8")
print("ok")
