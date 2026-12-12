"""YouTube Short (FR, 59 s, 1080x1920): « L'appel venu de l'au-delà… » - fictional mystery story.

Dark cinematic "noir" shots, local Piper narration (fr_FR-gilles-low, deepened), phone-filtered voice for the
caller, original suspense score + rain + phone / knock / breath / thunder SFX, large French subtitles.
Run: scripts/windows/make_appel_short.bat (downloads the voice once, then renders), or
     python scripts/make_story_video.py stories/appel_au_dela_fr.json [--no-voice]
"""

import json
from pathlib import Path

RED, WHITE = [255, 70, 60], [255, 255, 255]


def noir(start, end, shot, **p):
    if shot == "phone":  # keep the phone (and its buttons) above the subtitle area
        p.setdefault("phone_scale", 0.80)
        p.setdefault("phone_y", 0.385)
    return {"type": "noir", "start": start, "end": end, "shot": shot, "sub_style": "cinema", "sub_y": 0.74, "noir": p}


scenes = [
    # 1. HOOK 0-5: phone ringing at 3 a.m. in a dark bedroom
    noir(
        0.0,
        5.0,
        "bedroom",
        ringing=[[0, 5]],
        lightning=[2.2],
        zoom=[[0, 1.0], [5, 1.22]],
        focus=(0.32, 0.58),
        clock="03:00",
        texts=[{"text": "03:00", "t_in": 0.0, "t_out": 2.0, "y": 0.20, "size": 190, "color": RED, "glow": True, "fade": 0.12}],
    ),
    # 2. THE MYSTERY 5-15
    noir(5.0, 9.5, "man_bed", phone_on=[[0, 1.0]], zoom=[[0, 1.0], [4.5, 1.14]], focus=(0.55, 0.40)),
    noir(
        9.5,
        12.6,
        "phone",
        mode="incoming",
        ringing=[[0, 3.1]],
        label="Mon numéro",
        phone_zoom=[[0, 0.92], [3.1, 1.02]],
        status_time="03:00",
    ),
    noir(12.6, 15.0, "phone", mode="call", timer_from=0, phone_zoom=[[0, 1.02], [2.4, 1.08]], status_time="03:00"),
    # 3. THE THREAT 15-28
    noir(
        15.0,
        21.0,
        "hallway",
        lightning=[2.0, 4.6],
        zoom=[[0, 1.0], [6, 1.3]],
        focus=(0.55, 0.50),
        man_x=0.56,
        man_h=0.50,
        brightness=[[0, 1.3]],
        handheld=1.6,
        flicker=1.0,
    ),
    noir(
        21.0,
        28.0,
        "phone",
        mode="call",
        timer_from=8,
        voice_level=0.55,
        phone_zoom=[[0, 1.0], [7, 1.16]],
        lightning=[2.5],
        status_time="03:01",
    ),
    # 4. SUSPENSE 28-42
    noir(
        28.0,
        33.0,
        "phone",
        mode="clock",
        times=[[0, "03:04"], [2.6, "03:07"]],
        note="",
        phone_zoom=[[0, 1.0], [5, 1.12]],
        handheld=1.6,
        status_time="03:04",
        date="mardi 13 novembre",
    ),
    noir(
        33.0,
        42.0,
        "door",
        zoom=[[0, 1.05], [2.6, 1.12], [3.0, 1.0], [9, 1.3]],
        focus=(0.66, 0.48),
        handheld=1.8,
        brightness=[[0, 1.2]],
        shake=[[1.6, 1.95, 1.0], [2.1, 2.45, 1.1], [2.6, 3.0, 1.3]],
        feet=[[0, 0.0], [0.6, 0.0], [1.4, 1.0]],
        handle=[[0, 0], [4.6, 0], [7.8, 26]],
        handle_jitter=[[3.2, 0], [3.5, 0.6], [4.6, 1.0], [7.8, 0.4]],
        man=True,
        man_x=[[0, -0.5], [5.0, -0.5], [5.5, 0.16], [9, 0.0]],
        phone_on=[[0, 1.0]],
    ),
    # 5. FINAL TWIST 42-55
    noir(
        42.0,
        46.5,
        "phone",
        mode="incoming",
        ringing=[[0, 4.5]],
        label="Mon numéro",
        phone_zoom=[[0, 0.95], [4.5, 1.05]],
        status_time="03:08",
    ),
    noir(
        46.5,
        52.5,
        "phone",
        mode="voicemail",
        play_at=0.3,
        play_len=7.5,
        handheld=1.5,
        msg_len=7,
        phone_zoom=[[0, 1.0], [6, 1.12]],
        status_time="03:08",
    ),
    noir(
        52.5,
        55.0,
        "door",
        zoom=[[0, 1.15], [2.5, 1.6]],
        focus=(0.55, 0.86),
        feet=[[0, 1.0]],
        handle=[[0, 0]],
        lightning=[0.75],
        brightness=[[0, 1.0], [2.3, 0.6]],
    ),
    # 6. END 55-59: black, the phone rings one last time, the question stays on screen
    noir(
        55.0,
        59.0,
        "black",
        ringing=[[0, 4.0]],
        vignette=0.5,
        texts=[{"text": "Alors… qui était réellement au téléphone ?", "t_in": 0.25, "y": 0.70, "size": 82, "grow": 0.02}],
    ),
]

narration = [
    {"start": 0.25, "end": 4.9, "text": "À 3 heures du matin, un homme reçoit un appel… provenant de son propre numéro."},
    {"start": 5.25, "end": 9.3, "text": "Au début, il pense à une erreur."},
    {"start": 9.5, "end": 14.85, "text": "Mais lorsqu'il décroche, il entend une voix terrifiée… qui lui ressemble étrangement."},
    {"start": 15.3, "end": 17.0, "text": "La voix murmure :"},
    {
        "start": 17.2,
        "end": 27.7,
        "fx": "phone",
        "text": "« Écoute-moi attentivement… Dans quelques minutes, quelqu'un va frapper à ta porte. Surtout, ne l'ouvre pas. »",
    },
    {"start": 28.3, "end": 34.2, "text": "Il regarde l'heure. Trois minutes plus tard…"},
    {"start": 36.2, "end": 41.8, "text": "trois coups retentissent à la porte. Exactement comme annoncé."},
    {"start": 42.3, "end": 46.3, "text": "Son téléphone sonne une dernière fois."},
    {"start": 46.6, "end": 48.5, "text": "Cette fois, la voix dit :"},
    {"start": 48.7, "end": 54.8, "fx": "phone", "text": "« Je t'avais prévenu… parce que c'était moi, derrière la porte. »"},
    {"start": 55.3, "end": 58.8, "burn": False, "text": "Alors… qui était réellement au téléphone ?"},
]

sfx = [
    [0.0, "phone_ring"],
    [0.0, "vibrate"],
    [2.0, "phone_ring"],
    [2.2, "thunder"],
    [4.0, "phone_ring"],
    [6.0, "breath"],
    [9.5, "phone_ring"],
    [11.5, "phone_ring"],
    [12.6, "static"],
    [15.0, "whoosh"],
    [17.0, "thunder"],
    [21.0, "static"],
    [23.5, "thunder"],
    [30.0, "breath"],
    [33.0, "whoosh"],
    [34.6, "knock"],
    [35.1, "knock"],
    [35.6, "knock"],
    [35.6, "impact"],
    [38.0, "breath"],
    [42.0, "phone_ring"],
    [44.0, "phone_ring"],
    [46.6, "static"],
    [53.25, "thunder"],
    [53.3, "impact"],
    [55.0, "phone_ring"],
    [57.0, "phone_ring"],
]

story = {
    "title": "L'appel venu de l'au-delà…",
    "folder": "Appel_Au_Dela_Short",
    "file_name": "final_short",
    "lang": "fr",
    "lang3": "fra",
    "format": [1080, 1920],
    "fps": 30,
    "duration": 59.0,
    "qc_motion": True,
    "output_names": {"srt": "sous_titres_fr.srt", "script": "narration_fr"},
    "narration_engine": "piper",
    "voice": "fr_FR-gilles-low",
    "length_scale": 1.04,
    "voice_pitch": 0.90,
    "max_speedup": 1.22,
    "music_mood": "suspense",
    "music_rise": [0.15, 1.0],
    "pulse_from": 28.0,
    "music_stops": [[34.45, 35.95]],
    "music_fade_out": 0.4,
    "music_gain_db": 3,
    "music_lufs": -16,
    "rain": [[0, 0.6], [15, 1.0], [28, 0.85], [42, 0.9], [55, 0.45], [59, 0.35]],
    "rain_gain": 0.16,
    "duck_db": -8.0,
    "bed_under_voice_db": -2.0,
    "scenes": scenes,
    "narration": narration,
    "sfx": sfx,
    "notes": [
        "Histoire de fiction (court récit d'angoisse). Le numéro 06 39 98 47 12 appartient à la plage réservée à la fiction par l'ARCEP.",
        "Voix : Piper fr_FR-gilles-low (modèle local, jeu de données CC0), rendue plus grave ; voix au téléphone filtrée.",
        "Musique et effets sonores : générés par GeoGlobeTales (œuvres originales).",
    ],
}

Path(__file__).with_name("appel_au_dela_fr.json").write_text(json.dumps(story, ensure_ascii=False, indent=1), encoding="utf-8")
print("wrote appel_au_dela_fr.json")
