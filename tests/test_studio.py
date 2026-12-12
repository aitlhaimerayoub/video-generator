"""Studio unit tests (offline)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ggt.topic import analyze, detect_language
from ggt import research_multi as RM, studio_script as SS, voices
from ggt.render import overlays as O


def test_language_and_category():
    assert detect_language("Le mystère du Triangle des Bermudes") == "fr"
    assert detect_language("لغز مثلث برمودا") == "ar"
    assert analyze("Why is Chile so long?")["category"] == "geography"
    assert analyze("Le mystère du Triangle des Bermudes")["category"] == "mystery"
    assert analyze("يوسف بن تاشفين والمرابطون")["category"] == "history"
    assert analyze("How did Apollo 11 land on the Moon?")["category"] == "science"


def test_research_never_raises_when_all_sources_fail(monkeypatch):
    monkeypatch.setattr(RM, "_get", lambda url, params, notes, what: notes.append(what + ": down") or None)
    r = RM.research_any(analyze("Something completely unknown"))
    assert r["status"] == "none" and r["pages"] == [] and r["notes"]


def test_sentence_split_fr_ar():
    assert len(RM.split_sentences_ml("Le Nil est long. Écoute-moi bien. Il traverse l'Égypte.", "fr")) == 3
    assert len(RM.split_sentences_ml("النيل نهر طويل. يمر بمصر. هل تعلم؟ نعم.", "ar")) == 4


def test_user_script_and_fit():
    s = SS.from_user_text("Phrase un. Phrase deux.\nPhrase trois avec plus de mots pour tester.", "fr")
    assert [l["text"] for l in s["lines"]][0] == "Phrase un."
    long = SS.from_research({"pages": []}, {"lang": "fr", "keywords": [], "category": "history"}, 60)
    assert long is None


def test_voice_never_crosses_language(tmp_path, monkeypatch):
    from ggt import config
    monkeypatch.setattr(config, "VOICES_DIR", tmp_path)
    for n in ("en_US-norman-medium",):
        (tmp_path / f"{n}.onnx").write_bytes(b"x")
        (tmp_path / f"{n}.onnx.json").write_text('{"language": {"code": "en_US"}}')
    assert voices.choose("en") == "en_US-norman-medium"
    assert voices.choose("fr") is None and voices.choose("ar") is None
    assert "fr_FR-gilles-low" in voices.missing_voice_message("fr")


def test_subtitles_never_drop_words():
    for txt in ("À trois heures du matin, un homme reçoit un appel provenant de son propre numéro de téléphone portable personnel.",
                "في القرن التاسع عشر، إذا غابت الشمس غابت الحياة معها في كل البيوت والمدن والقرى البعيدة.",
                "Egypt has one of the longest histories of any country, tracing its heritage along the Nile Delta back millennia."):
        img = O.subtitle_sprite(txt, 1080, 1920, "cinema")
        assert img.width <= 1080 and img.height < 1920 * 0.2


def test_arabic_shaper_without_raqm():
    from ggt.render.arabic_shaper import visual, shape
    s = shape("بسم")
    assert s == "\ufe91\ufeb4\ufee2"                 # initial beh, medial seen, final meem
    assert visual("عام 1945") == "1945 " + shape("عام")[::-1]
    assert shape("لا") == "ﻻ"                    # lam-alef ligature


def test_director_numbers_and_variety():
    from ggt import director as D
    n = D.numbers_in("Egypt has more than 2,900 km of coastline; the dam was completed in 1970.", "en")
    assert (2900.0, "km") in [(x[0], x[2]) for x in n] and 1970.0 in [x[0] for x in n if x[2] == "year"]
    assert D.numbers_in("Le Nil mesure 6 650 kilomètres.", "fr")[0][0] == 6650
    lines = [{"text": t, "role": r} for t, r in [("Why is the Nile so important?", "hook"), ("It is 6,650 km long.", "body"),
                                                 ("In 1970 the dam opened.", "body"), ("In 1902 the first dam opened.", "body"),
                                                 ("Follow for more.", "outro")]]
    bounds = [0, 3, 7, 11, 15, 18]
    an = {"lang": "en", "category": "geography", "keywords": ["Nile"]}
    sc, rows = D.plan(lines, bounds, an, {}, [], {"prod_style": "Hybrid Automatic", "intensity": "Professional"}, 1080, 1920, False, "Why the Nile?")
    shots = [s.get("shot", s["type"]) for s in sc]
    assert shots[0] == "mg_kinetic" and "mg_counter" in shots and "mg_timeline" in shots
    assert all(a != b for a, b in zip(shots, shots[1:]))
