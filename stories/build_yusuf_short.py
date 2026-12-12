"""YouTube Short (30 s, 1080x1920, Arabic, voice-over ready) - illustrated style."""

import json
from pathlib import Path

INK = [78, 50, 30]
SEA_TXT = [232, 246, 240]
SEA_HALO = [22, 84, 92]
TERRA = [196, 84, 58]
RED = [170, 44, 36]
P = {
    "مراكش": (-7.99, 31.63),
    "أغمات": (-7.80, 31.42),
    "فاس": (-4.98, 34.03),
    "سبتة": (-5.32, 35.89),
    "تلمسان": (-1.32, 34.88),
    "الجزائر": (3.06, 36.75),
    "الجزيرة الخضراء": (-5.45, 36.13),
    "إشبيلية": (-5.98, 37.39),
    "الزلاقة": (-6.88, 38.95),
    "طليطلة": (-4.02, 39.86),
    "بطليوس": (-6.97, 38.88),
}
REGION_A = [
    (-17, 21),
    (-13, 27),
    (-10, 29.5),
    (-9.8, 30.6),
    (-9.3, 32.0),
    (-7.6, 32.3),
    (-5.6, 31.9),
    (-3.7, 31.4),
    (-3.4, 29.5),
    (-5.5, 26),
    (-8, 22),
    (-12, 19.2),
    (-16.5, 19.2),
]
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


def city(name, t, size=40, pos="above"):
    return {"text": name, "lonlat": list(P[name]), "size": size, "t_in": t, "marker": True, "pos": pos}


def sea(text, lonlat, t, size=40):
    return {"text": text, "lonlat": lonlat, "size": size, "t_in": t, "color": SEA_TXT, "halo": SEA_HALO}


BASE = {"type": "map", "theme": "illustrated", "sub_style": "parchment", "sub_y": 0.74, "fade_in": 9}
FRAME = [{"kind": "map_frame", "t_in": 0.0}]

scenes = [
    # 0-3.2  HOOK
    {
        **BASE,
        "start": 0.0,
        "end": 3.2,
        "fade_in": 0,
        "view": [-6.5, 33.0, 22],
        "cam_keys": [[0.0, -2.5, 34.5, 46], [3.2, -6.5, 33.0, 22]],
        "ink_labels": [sea("المحيط الأطلسي", [-14.5, 33.0], 0.8, 38)],
        "cards": FRAME
        + [
            {
                "kind": "panel_text",
                "text": "هل تعرف الرجل الذي وحّد المغرب وغيّر تاريخ الأندلس؟",
                "t_in": 0.15,
                "y": 0.27,
                "size": 74,
                "max_w": 0.82,
            },
            {"kind": "compass", "t_in": 0.3, "size": 150},
        ],
        "characters": [{"design": "yusuf", "height": 520, "t_in": 0.9, "screen_keys": [[0.0, 0.5, 0.70, {"action": "wave"}]]}],
    },
    # 3.2-8  WHO IS HE
    {
        **BASE,
        "start": 3.2,
        "end": 8.0,
        "view": [-6.8, 31.8, 13],
        "cam_keys": [[0.0, -6.5, 33.0, 22], [4.8, -6.8, 31.6, 12.5]],
        "regions": [{"polys": [REGION_A], "color": TERRA, "t_in": 1.4, "fill": 0.52, "fade": 1.6}],
        "ink_labels": [
            {"text": "المغرب الأقصى", "lonlat": [-4.6, 34.2], "size": 58, "t_in": 0.8},
            {"text": "الصحراء", "lonlat": [-9.0, 25.6], "size": 46, "t_in": 2.2},
            sea("المحيط الأطلسي", [-11.8, 33.2], 0.4, 36),
        ],
        "cards": FRAME + [{"kind": "cartouche", "text": "يوسف بن تاشفين", "sub": "أمير المرابطين", "t_in": 0.3, "y": 0.08}],
        "characters": [
            {
                "design": "yusuf",
                "height": 470,
                "t_in": 0.0,
                "screen_keys": [[0.0, -0.15, 0.66], [1.5, 0.34, 0.66, {"action": "talk"}], [4.8, 0.34, 0.66, {"action": "talk"}]],
            },
            {"design": "soldier", "height": 330, "t_in": 2.4, "screen_keys": [[2.4, 0.72, 0.62, {"action": "idle", "facing": -1}]]},
        ],
    },
    # 8-15  MARRAKESH + EXPANSION
    {
        **BASE,
        "start": 8.0,
        "end": 15.0,
        "view": [-3.0, 34.5, 13],
        "cam_keys": [
            [0.0, -6.8, 31.6, 12.5],
            [1.6, -7.7, 31.9, 6.0],
            [3.4, -6.0, 33.1, 8.5],
            [5.0, -2.6, 34.4, 12.0],
            [6.2, -0.6, 35.2, 13.0],
            [7.0, -0.9, 35.0, 13.5],
        ],
        "regions": [
            {"polys": [REGION_A], "color": TERRA, "t_in": 0.0, "t_out": 3.6, "fill": 0.45},
            {"polys": [REGION_B], "color": TERRA, "t_in": 3.0, "fill": 0.52, "fade": 2.2},
        ],
        "routes": [
            {"points": [P["مراكش"], P["فاس"], P["تلمسان"], P["الجزائر"]], "t0": 2.8, "t1": 6.6, "curve": 0.06},
            {"points": [P["فاس"], P["سبتة"]], "t0": 4.2, "t1": 5.4, "curve": 0.1, "width": 5},
        ],
        "ink_labels": [
            city("مراكش", 0.9, 52, "below"),
            {"text": "نحو 1070م", "lonlat": [-7.99, 32.55], "size": 46, "t_in": 1.4, "t_out": 3.6, "color": [150, 46, 30]},
            city("فاس", 3.9, 40, "right"),
            city("سبتة", 5.2, 40, "left"),
            city("تلمسان", 5.0, 40, "above"),
            city("الجزائر", 6.4, 40, "below"),
        ],
        "cards": FRAME + [{"kind": "cartouche", "text": "مراكش", "sub": "عاصمة المرابطين", "t_in": 0.4, "t_out": 3.8, "y": 0.08}],
        "characters": [
            {
                "design": "yusuf",
                "height": 300,
                "t_in": 0.3,
                "follow_route": 0,
                "start": {"action": "point", "point_deg": -30},
                "arrive": {"action": "wave"},
            }
        ],
    },
    # 15-22  AL-ZALLAQA
    {
        **BASE,
        "start": 15.0,
        "end": 22.0,
        "view": [-6.6, 38.6, 6.5],
        "cam_keys": [[0.0, -4.6, 35.4, 14], [2.0, -5.5, 36.8, 9.0], [4.6, -6.3, 38.2, 7.0], [7.0, -6.6, 38.7, 6.2]],
        "regions": [{"polys": [REGION_B], "color": TERRA, "t_in": 0.0, "fill": 0.45}],
        "routes": [
            {"points": [P["سبتة"], P["الجزيرة الخضراء"], P["إشبيلية"], P["الزلاقة"]], "t0": 0.6, "t1": 4.4, "curve": 0.06},
            {"points": [P["طليطلة"], [-6.70, 39.05]], "t0": 2.6, "t1": 4.8, "curve": 0.12, "color": RED, "width": 6},
        ],
        "ink_labels": [
            city("إشبيلية", 2.4, 42, "right"),
            {"text": "طليطلة", "lonlat": list(P["طليطلة"]), "size": 40, "t_in": 2.4, "marker": True, "pos": "below"},
            {"text": "معركة الزلاقة", "lonlat": [-5.55, 39.45], "size": 50, "t_in": 4.6, "icon": "swords"},
            {"text": "قشتالة", "lonlat": [-4.4, 40.6], "size": 44, "t_in": 2.8, "color": RED},
        ],
        "cards": FRAME + [{"kind": "cartouche", "text": "معركة الزلاقة", "sub": "23 أكتوبر 1086م", "t_in": 0.3, "y": 0.08}],
        "characters": [
            {
                "design": "yusuf",
                "height": 280,
                "t_in": 0.0,
                "follow_route": 0,
                "start": {"action": "walk"},
                "arrive": {"action": "point", "point_deg": -40},
            },
            {
                "design": "soldier",
                "height": 250,
                "t_in": 4.9,
                "keys": [[4.9, -7.75, 38.55, {"action": "wave", "facing": 1}]],
                "t_offset": 0.3,
            },
            {"design": "soldier", "height": 250, "t_in": 5.3, "keys": [[5.3, -8.35, 38.75, {"action": "idle", "facing": 1}]]},
        ],
    },
    # 22-27  EXTENT
    {
        **BASE,
        "start": 22.0,
        "end": 27.0,
        "view": [-4.2, 34.0, 18],
        "cam_keys": [[0.0, -6.6, 38.7, 6.2], [2.4, -4.5, 34.8, 15.5], [5.0, -4.3, 34.2, 18]],
        "regions": [
            {"polys": [REGION_B], "color": TERRA, "t_in": 0.0, "fill": 0.5},
            {"polys": [REGION_C], "color": TERRA, "t_in": 0.8, "fill": 0.52, "fade": 1.8},
        ],
        "ink_labels": [
            {"text": "الأندلس", "lonlat": [-4.0, 38.6], "size": 56, "t_in": 1.6},
            {"text": "المغرب", "lonlat": [-5.6, 33.0], "size": 56, "t_in": 2.0},
            sea("البحر الأبيض المتوسط", [2.0, 38.5], 2.4, 34),
        ],
        "cards": FRAME + [{"kind": "cartouche", "text": "دولة المرابطين", "sub": "بين إفريقيا والأندلس", "t_in": 2.0, "y": 0.08}],
        "characters": [{"design": "yusuf", "height": 300, "t_in": 2.6, "screen_keys": [[2.6, 0.62, 0.64, {"action": "wave"}]]}],
    },
    # 27-30  FINAL SHOT
    {
        **BASE,
        "start": 27.0,
        "end": 30.0,
        "view": [-5.0, 33.6, 14],
        "cam_keys": [[0.0, -4.3, 34.2, 18], [3.0, -5.0, 33.6, 14]],
        "regions": [
            {"polys": [REGION_B], "color": TERRA, "t_in": 0.0, "fill": 0.5},
            {"polys": [REGION_C], "color": TERRA, "t_in": 0.0, "fill": 0.5},
        ],
        "cards": FRAME
        + [{"kind": "panel_text", "text": "يوسف بن تاشفين... اسمٌ لا يُنسى في التاريخ.", "t_in": 0.2, "y": 0.25, "size": 78, "max_w": 0.80}],
        "characters": [
            {
                "design": "yusuf",
                "height": 560,
                "t_in": 0.3,
                "screen_keys": [[0.3, 0.5, 0.72, {"action": "talk"}], [1.8, 0.5, 0.72, {"action": "wave"}]],
            },
            {"design": "soldier", "height": 340, "t_in": 0.9, "screen_keys": [[0.9, 0.18, 0.69, {"action": "idle", "facing": 1}]]},
            {"design": "scholar", "height": 330, "t_in": 1.2, "screen_keys": [[1.2, 0.80, 0.69, {"action": "talk", "facing": -1}]]},
        ],
    },
]

narration = [
    {"start": 0.3, "end": 3.0, "text": "هل تعرف الرجل الذي وحّد المغرب وغيّر تاريخ الأندلس؟", "burn": False},
    {"start": 3.5, "end": 7.8, "text": "إنه يوسف بن تاشفين، أمير المرابطين، من قبائل صنهاجة."},
    {"start": 8.3, "end": 14.8, "text": "نحو سنة 1070م بدأ تشييد مراكش، فجعلها عاصمته، ومنها امتدّت دولته شمالًا وشرقًا."},
    {"start": 15.3, "end": 21.8, "text": "وفي سنة 1086م عبر إلى الأندلس، وهزم ألفونسو السادس في معركة الزلاقة."},
    {"start": 22.3, "end": 26.8, "text": "فامتدّت دولة المرابطين من الصحراء الكبرى حتى قلب الأندلس."},
    {"start": 27.3, "end": 29.8, "text": "يوسف بن تاشفين... اسمٌ لا يُنسى في التاريخ.", "burn": False},
]

story = {
    "title": "يوسف بن تاشفين - مقطع قصير",
    "folder": "Youssef_Ibn_Tashfin_Short",
    "file_name": "final_short",
    "output_names": {"srt": "subtitles_ar.srt", "script": "narration_script_ar"},
    "format": [1080, 1920],
    "fps": 30,
    "language": "ar",
    "duration": 30.0,
    "music_mood": "hijaz",
    "drum_ranges": [[15.0, 22.0]],
    "qc_motion": True,
    "sfx": [
        [0.05, "hit"],
        [3.2, "whoosh"],
        [8.0, "whoosh"],
        [15.0, "whoosh"],
        [19.6, "hit"],
        [22.0, "whoosh"],
        [25.6, "riser"],
        [27.1, "hit"],
    ],
    "narration": narration,
    "scenes": scenes,
    "sources": [
        "Britannica: Yusuf ibn Tashufin; Battle of al-Zallaqah (23 Oct 1086, near Badajoz)",
        "Wikipedia: Yusuf ibn Tashfin; Battle of Sagrajas; Timeline of Marrakesh (founded c. 1070)",
    ],
    "notes": [
        "الحدود والمسارات تقريبية. يُنسب بدء تشييد مراكش إلى أبي بكر بن عمر، وأتمّها يوسف وجعلها عاصمته.",
        "عبارة «وحّد المغرب» في الافتتاحية جملة تشويقية من طلبك؛ والمقصود ضمّ مدن المغرب تحت حكم المرابطين.",
    ],
}
Path(__file__).with_name("yusuf_short_ar.json").write_text(json.dumps(story, ensure_ascii=False, indent=1), encoding="utf-8")
print("ok")
