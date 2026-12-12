"""YouTube Short (30 s, 1080x1920, Arabic): Thomas Edison and the practical incandescent lamp.

Funny meme-style cartoon documentary. No AI voice: music + comedic SFX only, narration text for
the creator's own voice-over, burned-in Arabic subtitles.

Historical framing (checked against energy.gov, ETHW, NPS Thomas Edison NHP, Rutgers Edison Papers):
  - Edison did NOT invent the first electric light / incandescent lamp (arc lamps, Swan, Sawyer & Man ... came earlier).
  - Edison and his Menlo Park team tested thousands of materials; Oct 1879 a carbonized cotton-thread
    filament burned for more than 13 hours; later carbonized bamboo lasted over 1,200 hours.
  - The team also developed the rest of a commercially viable electric lighting system.
"""

import json
from pathlib import Path

WHITE, YEL, RED, CYAN = [255, 255, 255], [255, 214, 64], [255, 92, 72], [120, 230, 255]
CAP_Y, CAP2_Y = 0.155, 0.245  # meme captions: upper safe area (below the top UI, above the characters)
FEET = 0.655  # characters stand on the floor line
BASE = {"type": "stage", "sub_y": 0.74, "sub_style": "dark"}


def cap(text, t_in, t_out, y=CAP_Y, size=84, color=WHITE, **kw):
    return {"text": text, "t_in": t_in, "t_out": t_out, "y": y, "size": size, "color": color, **kw}


def bulb_cycle(x, t_in, t_flk, t_pop, scale=0.55, y=0.34):
    """A lamp that flickers and then burns out with a cartoon 'poof'."""
    return (
        {"x": x, "y": y, "scale": scale, "t_in": t_in, "t_out": t_pop + 0.05, "states": [[t_in, "off"], [t_flk, "flicker"]]},
        {"t": t_pop, "x": x, "y": y + 0.02, "size": 0.75},
    )


scenes = []

# ---------------------------------------------------------------- 1. 0-5 s  darkness + candles (hook)
scenes.append(
    {
        **BASE,
        "start": 0.0,
        "end": 5.0,
        "stage": {
            "bg": "dark_room",
            "intro": "zoom",
            "dark": [[0, 0.78]],
            "chars": [
                {
                    "design": "woman_1880",
                    "h": 500,
                    "x": 0.29,
                    "y": FEET,
                    "facing": 1,
                    "pose": {"action": "hold", "expr": "tired", "facing": 1},
                    "keys": [[3.0, 0.29, FEET, {"expr": "shocked", "facing": -1}]],
                },
                {
                    "design": "man_1880",
                    "h": 520,
                    "x": 0.71,
                    "y": FEET,
                    "pose": {"action": "hold", "expr": "tired", "facing": -1},
                    "keys": [
                        [2.6, 0.71, FEET, {"candle_out": True, "expr": "shocked"}],
                        [3.7, 0.71, FEET, {"candle_out": True, "expr": "cry"}],
                    ],
                },
            ],
            "lights": [
                {"char": 0, "dx": 0.27, "dy": -0.60, "r": 520, "i": 1.0, "flicker": True, "seed": 1},
                {"char": 1, "dx": -0.39, "dy": -0.58, "r": 520, "i": 1.0, "flicker": True, "seed": 4, "t_out": 2.6},
                {"x": 0.5, "y": 0.45, "r": 900, "i": 0.25},
            ],
            "cam": [[0, 1.0, 0.5, 0.5], [2.65, 1.55, 0.70, 0.47, 0.18], [3.9, 1.0, 0.5, 0.5, 0.35]],
            "freeze": [[2.65, 3.6]],
            "captions": [
                cap("قبل المصباح الكهربائي...", 0.15, 2.55, size=88),
                cap("انطفأت الشمعة = انتهى اليوم", 2.75, 4.95, size=70, color=YEL, wiggle=1.5),
            ],
        },
    }
)

# ---------------------------------------------------------------- 2. 5-10 s  Edison's dramatic entrance
scenes.append(
    {
        **BASE,
        "start": 5.0,
        "end": 10.0,
        "stage": {
            "bg": "burst",
            "intro": "zoom",
            "flash": [0.0],
            "speedlines": [[0.0, 0.9, 0.5, 0.5]],
            "chars": [
                {
                    "design": "edison",
                    "h": 560,
                    "x": 0.5,
                    "y": FEET,
                    "t_in": 0.08,
                    "pose": {"action": "cheer", "expr": "smug"},
                    "keys": [
                        [1.4, 0.5, FEET, {"action": "point", "point_deg": -40, "expr": "smug"}],
                        [2.6, 0.5, FEET, {"action": "idle", "expr": "happy"}],
                    ],
                },
                {
                    "design": "assistant",
                    "h": 470,
                    "x": 0.17,
                    "y": FEET + 0.01,
                    "t_in": 2.6,
                    "pose": {"action": "wave", "expr": "happy", "facing": 1},
                },
                {
                    "design": "assistant_2",
                    "h": 470,
                    "x": 0.84,
                    "y": FEET + 0.01,
                    "t_in": 2.75,
                    "pose": {"action": "cheer", "expr": "happy", "facing": -1},
                },
            ],
            "cam": [[0, 1.35, 0.5, 0.48], [0.1, 1.0, 0.5, 0.5, 0.45]],
            "shake": [[0.0, 0.5, 1.4]],
            "name_tag": {"name": "توماس إديسون", "sub": "مخترع أمريكي • مختبر مِنلو بارك", "t_in": 0.55, "y": 0.105},
            "captions": [cap("ومعه فريق كامل من المساعدين!", 2.7, 4.95, y=0.265, size=74, color=YEL)],
        },
    }
)

# ---------------------------------------------------------------- 3. 10-17 s  lab experiments and failures
bulbs, poofs = [], []
for x, ti, tf, tp in [(0.27, 0.0, 0.55, 1.35), (0.73, 1.7, 2.2, 2.95), (0.27, 3.3, 3.75, 4.35), (0.73, 4.55, 4.85, 5.35)]:
    b, p = bulb_cycle(x, ti, tf, tp)
    bulbs.append(b)
    poofs.append(p)
scenes.append(
    {
        **BASE,
        "start": 10.0,
        "end": 17.0,
        "stage": {
            "bg": "lab",
            "intro": "zoom",
            "clock": {"x": 0.12, "y": 0.375, "speed": 14.0},
            "bulbs": bulbs,
            "poofs": poofs,
            "chars": [
                {
                    "design": "edison",
                    "h": 540,
                    "x": 0.33,
                    "y": FEET,
                    "pose": {"action": "point", "point_deg": -55, "expr": "determined", "facing": 1},
                    "keys": [
                        [1.4, 0.33, FEET, {"action": "idle", "expr": "shocked", "soot": True, "frazzled": True}],
                        [3.3, 0.33, FEET, {"action": "point", "point_deg": -55, "expr": "determined", "soot": True}],
                        [4.4, 0.33, FEET, {"action": "idle", "expr": "cry", "soot": True, "frazzled": True}],
                        [
                            5.6,
                            0.33,
                            FEET,
                            {"action": "hold", "hold_prop": "bulb", "bulb_on": False, "expr": "determined", "soot": True, "frazzled": True},
                        ],
                    ],
                },
                {
                    "design": "assistant",
                    "h": 480,
                    "x": 0.74,
                    "y": FEET + 0.005,
                    "pose": {"action": "talk", "expr": "happy", "facing": -1},
                    "keys": [
                        [1.4, 0.74, FEET + 0.005, {"action": "cheer", "expr": "shocked", "facing": -1}],
                        [3.0, 0.74, FEET + 0.005, {"action": "idle", "expr": "shocked", "soot": True, "frazzled": True, "facing": -1}],
                        [5.4, 0.74, FEET + 0.005, {"action": "idle", "expr": "tired", "soot": True, "frazzled": True, "facing": -1}],
                    ],
                },
            ],
            "cam": [
                [0, 1.0, 0.5, 0.5],
                [1.4, 1.6, 0.33, 0.47, 0.15],
                [2.3, 1.0, 0.5, 0.5, 0.3],
                [3.0, 1.6, 0.74, 0.47, 0.15],
                [3.8, 1.0, 0.5, 0.5, 0.3],
                [4.4, 1.25, 0.45, 0.5, 0.2],
                [5.6, 1.0, 0.5, 0.5, 0.4],
            ],
            "shake": [[1.35, 1.75, 1.2], [2.95, 3.35, 1.2], [4.35, 4.7, 1.0], [5.35, 5.7, 1.0]],
            "counter": {
                "t0": 0.2,
                "t1": 6.4,
                "from": 1,
                "to": 1000,
                "fmt": "المحاولة رقم {v}",
                "x": 0.5,
                "y": CAP2_Y,
                "size": 64,
                "color": YEL,
            },
            "captions": [
                cap("تجارب الفتيل:", 0.1, 1.3, size=80),
                cap("احترق!", 1.4, 2.4, size=120, color=RED, rot=-7),
                cap("وهذا أيضًا!", 3.0, 3.9, size=104, color=RED, rot=6),
                cap("آلاف المواد... ولا استسلام", 4.4, 6.95, size=76),
            ],
        },
    }
)

# ---------------------------------------------------------------- 4. 17-23 s  dramatic pause -> it glows
scenes.append(
    {
        **BASE,
        "start": 17.0,
        "end": 23.0,
        "stage": {
            "bg": "lab",
            "dark": [[0, 0.86], [1.3, 0.86], [1.75, 0.12]],
            "clock": {"x": 0.12, "y": 0.375, "speed": 1.0},
            "bulbs": [{"x": 0.5, "y": 0.33, "scale": 0.95, "states": [[0, "off"], [1.3, "on"]], "on_ramp": 0.45}],
            "lights": [{"x": 0.5, "y": 0.36, "r": 700, "i": 0.0, "t_out": 1.3}, {"x": 0.5, "y": 0.36, "r": 900, "i": 1.0, "t_in": 1.3}],
            "chars": [
                {
                    "design": "edison",
                    "h": 540,
                    "x": 0.25,
                    "y": FEET,
                    "pose": {"action": "idle", "expr": "determined", "facing": 1, "soot": True},
                    "keys": [
                        [1.35, 0.25, FEET, {"action": "cheer", "expr": "happy", "facing": 1, "soot": True, "bump": 18.35 - 17.0}],
                        [3.7, 0.25, FEET, {"action": "point", "point_deg": -50, "expr": "smug", "facing": 1, "soot": True}],
                    ],
                },
                {
                    "design": "assistant_2",
                    "h": 490,
                    "x": 0.77,
                    "y": FEET + 0.005,
                    "pose": {"action": "idle", "expr": "tired", "facing": -1, "soot": True},
                    "keys": [
                        [1.35, 0.77, FEET + 0.005, {"action": "cheer", "expr": "shocked", "facing": -1, "soot": True}],
                        [2.2, 0.77, FEET + 0.005, {"action": "cheer", "expr": "cry", "facing": -1, "soot": True}],
                    ],
                },
            ],
            "cam": [[0, 1.0, 0.5, 0.5], [0.05, 1.28, 0.5, 0.40, 1.2], [1.3, 1.0, 0.5, 0.5, 0.25]],
            "freeze": [[0.25, 1.25]],
            "flash": [1.3],
            "shake": [[1.3, 1.6, 0.8]],
            "captions": [
                cap("المحاولة الحاسمة...", 0.15, 1.25, size=84),
                cap("1879: أضاء أكثر من 13 ساعة!", 1.5, 3.65, size=70, color=YEL),
                cap("ثم الخيزران: أكثر من 1200 ساعة!", 3.7, 5.95, size=66, color=CYAN, wiggle=1.2),
            ],
        },
    }
)

# ---------------------------------------------------------------- 5. 23-27 s  the truth (accuracy card)
scenes.append(
    {
        **BASE,
        "start": 23.0,
        "end": 27.0,
        "stage": {
            "bg": "burst_pink",
            "intro": "zoom",
            "flash": [0.0],
            "chars": [
                {
                    "design": "swan",
                    "h": 540,
                    "x": 0.27,
                    "y": FEET,
                    "t_in": 0.12,
                    "pose": {"action": "point", "point_deg": -10, "expr": "smug", "facing": 1},
                    "keys": [[2.0, 0.27, FEET, {"action": "idle", "expr": "happy", "facing": 1}]],
                },
                {
                    "design": "edison",
                    "h": 540,
                    "x": 0.73,
                    "y": FEET,
                    "pose": {"action": "idle", "expr": "shocked", "facing": -1},
                    "keys": [[2.0, 0.73, FEET, {"action": "hold", "hold_prop": "bulb", "bulb_on": True, "expr": "smug", "facing": -1}]],
                },
            ],
            "cam": [[0, 1.0, 0.5, 0.5], [0.05, 1.18, 0.62, 0.48, 0.12], [1.9, 1.0, 0.5, 0.5, 0.3]],
            "captions": [
                cap("لحظة! لم يخترع أول مصباح!", 0.1, 1.95, size=82, color=WHITE, stroke=[150, 20, 30]),
                cap("سبقه آخرون مثل جوزيف سوان", 0.5, 1.95, y=CAP2_Y, size=58, color=YEL),
                cap("لكنه جعله عمليًا...", 2.0, 3.98, size=84, color=WHITE),
                cap("+ نظام إضاءة كامل يُباع للناس", 2.35, 3.98, y=CAP2_Y, size=60, color=YEL),
            ],
        },
    }
)

# ---------------------------------------------------------------- 6. 27-30 s  modern punchline
scenes.append(
    {
        **BASE,
        "start": 27.0,
        "end": 30.0,
        "stage": {
            "bg": "bedroom",
            "intro": "zoom",
            "dark": [[0, 0.55]],
            "lights": [{"x": 0.83, "y": 0.43, "r": 560, "i": 1.0}, {"char": 0, "dx": 0.36, "dy": -0.55, "r": 300, "i": 0.9}],
            "chars": [
                {
                    "design": "teen",
                    "h": 540,
                    "x": 0.42,
                    "y": FEET,
                    "pose": {"action": "hold", "expr": "tired", "facing": 1},
                    "keys": [[1.4, 0.42, FEET, {"action": "hold", "expr": "happy", "facing": 1}]],
                },
            ],
            "cam": [[0, 1.0, 0.5, 0.5], [1.4, 1.5, 0.45, 0.43, 0.15]],
            "shake": [[1.4, 1.65, 0.6]],
            "captions": [
                cap("اليوم... الساعة 3:00 فجرًا", 0.1, 1.35, size=84),
                cap("شكرًا يا إديسون!", 1.45, 3.0, size=104, color=YEL, rot=-4, wiggle=1.5),
            ],
        },
    }
)

narration = [
    {"start": 0.25, "end": 4.85, "text": "في القرن التاسع عشر، إذا غابت الشمس... غابت الحياة معها."},
    {"start": 5.2, "end": 9.85, "text": "ثم ظهر توماس إديسون، ومعه فريق من المساعدين في مختبر مِنلو بارك."},
    {"start": 10.2, "end": 16.85, "text": "جرّبوا آلاف المواد لصنع الفتيل... وكثير منها احترق بسرعة."},
    {"start": 17.3, "end": 22.85, "text": "عام 1879 أضاء مصباح بخيط قطني مُكربَن أكثر من 13 ساعة، ثم تجاوز فتيل الخيزران 1200 ساعة."},
    {"start": 23.15, "end": 26.85, "text": "إديسون لم يخترع أول مصباح، لكنه وفريقه جعلوه عمليًا، وبنوا نظام إضاءة كاملًا قابلًا للبيع."},
    {"start": 27.1, "end": 29.9, "text": "واليوم... بفضل الإضاءة الكهربائية، لم يعد أحد ينام!"},
]

sfx = [
    [0.05, "whoosh"],
    [0.4, "crickets"],
    [2.6, "slide_down"],
    [2.7, "crickets"],
    [5.0, "boom"],
    [5.05, "whoosh"],
    [5.55, "ding"],
    [7.6, "sparkle"],
    [7.62, "boing"],
    [9.95, "whoosh"],
    [10.55, "zap"],
    [11.35, "pop"],
    [11.42, "gasp"],
    [12.2, "zap"],
    [12.95, "pop"],
    [13.0, "boing"],
    [13.75, "zap"],
    [14.35, "pop"],
    [14.85, "zap"],
    [15.35, "pop"],
    [15.45, "slide_down"],
    [16.9, "whoosh"],
    [17.35, "crickets"],
    [18.3, "ding"],
    [18.32, "sparkle"],
    [18.34, "hit"],
    [20.7, "tick"],
    [23.0, "scratch"],
    [24.95, "ding"],
    [26.9, "whoosh"],
    [28.4, "boing"],
]

story = {
    "title": "توماس إديسون والمصباح العملي - مقطع قصير",
    "folder": "Thomas_Edison_Short",
    "file_name": "final_short",
    "format": [1080, 1920],
    "fps": 30,
    "duration": 30.0,
    "qc_motion": True,
    "output_names": {"srt": "subtitles_ar.srt", "script": "narration_ar"},
    "music_mood": "playful",
    "bpm": 112,
    "music_stops": [[2.6, 3.65], [17.0, 18.3], [23.0, 23.45]],
    "music_fade_out": 0.6,
    "music_gain_db": 0,
    "music_lufs": -18,
    "scenes": scenes,
    "narration": narration,
    "sfx": sfx,
    "sources": [
        "U.S. Department of Energy - The History of the Light Bulb (energy.gov)",
        "ETHW (IEEE History Center) - Thomas Edison / incandescent lamp milestones",
        "U.S. National Park Service - Thomas Edison National Historical Park (nps.gov/edis)",
        "Rutgers University - The Thomas A. Edison Papers (edison.rutgers.edu)",
    ],
    "notes": [
        "إديسون لم يخترع أول مصباح كهربائي: سبقته مصابيح القوس الكهربائي ومصابيح متوهجة تجريبية (مثل جوزيف سوان في بريطانيا، وساوير ومان في أمريكا).",
        "دوره الحقيقي: مع فريقه في مِنلو بارك طوّر مصباحًا متوهجًا عمليًا طويل العمر، ونظامًا كاملًا لتوليد الكهرباء وتوزيعها وقياسها، مما جعل الإضاءة الكهربائية قابلة للبيع.",
        "أكتوبر 1879: خيط قطني مُكربَن أضاء أكثر من 13 ساعة. لاحقًا: فتيل من الخيزران المُكربَن تجاوز 1200 ساعة.",
        "رقم 'المحاولة 1000' في الفيديو عدّاد كوميدي يرمز إلى آلاف التجارب، وليس رقمًا موثقًا لتجربة بعينها.",
    ],
}

Path(__file__).with_name("edison_short_ar.json").write_text(json.dumps(story, ensure_ascii=False, indent=1), encoding="utf-8")
print("wrote edison_short_ar.json")
