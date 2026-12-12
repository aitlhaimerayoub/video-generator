"""Unit tests. Run: .venv\\Scripts\\python.exe -m unittest discover -s tests -v"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from ggt import config, geo  # noqa: E402

HAVE_NE = all((config.NE_DIR / f"{n}.geojson").exists() for n in geo.CORE_LAYERS)
_WORLD = None


def world():
    global _WORLD
    if _WORLD is None:
        _WORLD = geo.World("50m")
    return _WORLD


class TestLineParts(unittest.TestCase):
    def test_empty_and_invalid_geometries(self):
        self.assertEqual(geo._line_parts(None), [])
        self.assertEqual(geo._line_parts({"type": "MultiLineString", "coordinates": []}), [])
        self.assertEqual(geo._line_parts({"type": "MultiLineString", "coordinates": [[], [[1, 2]]]}), [])
        self.assertEqual(geo._line_parts({"type": "Point", "coordinates": [1, 2]}), [])

    def test_valid_parts_kept(self):
        parts = geo._line_parts({"type": "MultiLineString", "coordinates": [[[0, 0], [1, 1]], [], [[2, 2], [3, 3], [4, 4]]]})
        self.assertEqual([len(p) for p in parts], [2, 3])


@unittest.skipUnless(HAVE_NE, "Natural Earth data not downloaded")
class TestRivers(unittest.TestCase):
    def test_no_empty_river_entries_loaded(self):
        self.assertTrue(all(r["lines"] for r in world().rivers))

    def test_rivers_through_survives_empty_entry(self):
        w = world()
        w.rivers.append({"name": "Broken test river", "rank": 1, "lines": []})
        try:
            egypt = w.find_country("Egypt")
            res = w.rivers_through(egypt)
            self.assertIsInstance(res, list)
            self.assertIn("Nile", [r["name"] for r in res])
        finally:
            w.rivers.pop()

    def test_country_without_rivers_returns_empty_list(self):
        w = world()
        qatar = w.find_country("Qatar")
        self.assertEqual(w.rivers_through(qatar), [])

    def test_river_named_unknown(self):
        self.assertIsNone(world().river_named("Definitely Not A River"))


@unittest.skipUnless(HAVE_NE, "Natural Earth data not downloaded")
class TestFactCheck(unittest.TestCase):
    def _research(self):
        w = world()
        eg = w.find_country("Egypt")
        text = "Egypt's capital is Cairo. The Nile flows north through Egypt."
        return {
            "countries": ["EGY"],
            "features": ["nile"],
            "pages": [{"title": "t", "url": "u", "lead": text, "sections": {"_lead": text}}],
            "facts": {
                "EGY": {
                    "name": "Egypt",
                    "a3": "EGY",
                    "iso3": "EGY",
                    "ne_area_km2": eg.area_km2,
                    "ne_pop_est": eg.pop_est,
                    "wikidata": {"population": 1.0e8, "area_km2": 1001450, "capital": "Cairo"},
                    "worldbank": {"population": 1.02e8, "area_km2": 1001450},
                }
            },
        }

    def test_river_failure_does_not_stop_factcheck(self):
        from ggt import factcheck

        w = world()
        orig = w.rivers_through

        def boom(c, *a, **k):
            raise ValueError("need at least one array to concatenate")

        w.rivers_through = boom
        try:
            verified, sheet = factcheck.verify(self._research(), w)
        finally:
            w.rivers_through = orig
        v = verified["EGY"]
        self.assertIn("population", v)
        self.assertIn("area_km2", v)
        self.assertEqual(v["capital"], "Cairo")
        self.assertNotIn("rivers", v)  # never claim a river that was not checked
        self.assertTrue(any(i["status"] == "not used" and "river" in i["claim"].lower() for i in sheet.items))

    def test_river_verified_only_with_geometry_and_text(self):
        from ggt import factcheck

        verified, sheet = factcheck.verify(self._research(), world())
        self.assertIn("Nile", verified["EGY"].get("rivers", []))


class TestSubtitlesAndScript(unittest.TestCase):
    def test_chunks_cover_sentence_and_are_monotonic(self):
        from ggt.render.overlays import chunk_subtitles

        txt = "That works out to an average of 111 people per square kilometre, but averages hide the real story: people are not spread evenly."
        ch = chunk_subtitles(txt, 1.0, 7.0, 1920, 1080)
        self.assertEqual(" ".join(c[2] for c in ch), txt)
        self.assertAlmostEqual(ch[0][0], 1.0)
        self.assertAlmostEqual(ch[-1][1], 7.0)
        for a, b in zip(ch, ch[1:]):
            self.assertAlmostEqual(a[1], b[0])

    def test_srt_format(self):
        from ggt.compose import srt_time

        self.assertEqual(srt_time(3661.5), "01:01:01,500")


class TestValidation(unittest.TestCase):
    def test_missing_video_is_a_failure(self):
        from ggt.pipeline import validate_output

        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(validate_output({"video": str(Path(d) / "nope.mp4")}))


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestStoryMode(unittest.TestCase):
    STORY = ROOT / "stories" / "yusuf_ibn_tashfin_ar.json"

    @unittest.skipUnless((ROOT / "stories" / "yusuf_ibn_tashfin_ar.json").exists(), "story file missing")
    def test_timeline_is_exactly_three_minutes(self):
        import json
        from ggt import story

        st = json.loads(self.STORY.read_text(encoding="utf-8"))
        specs, srt = story.build_specs(st, 1920, 1080, 30)
        self.assertEqual(sum(s["frames"] for s in specs), 5400)
        windows = [(n["start"], n["end"]) for n in st["narration"]]
        for a, b, _ in srt:
            self.assertTrue(any(w0 - 1e-6 <= a and b <= w1 + 1e-6 for w0, w1 in windows))
        self.assertFalse(any("TTS" in json.dumps(s) for s in specs))

    def test_validator_accepts_voice_over_ready_mode(self):
        from ggt.pipeline import validate_output

        # with narration_mode "none" a silent voice engine must not be reported as a problem
        probs = validate_output({"video": "missing.mp4", "narration_mode": "none", "voice_engine": "silent"})
        self.assertTrue(all("silent placeholder" not in p for p in probs))


class TestIllustrated(unittest.TestCase):
    def test_character_is_consistent_and_has_sticker_outline(self):
        from ggt.render.characters import Character

        c = Character("yusuf", 200)
        a, _ = c.render({"action": "idle", "t": 0.5})
        b, _ = c.render({"action": "idle", "t": 0.5})
        self.assertEqual(a.tobytes(), b.tobytes())  # same pose -> identical drawing
        self.assertTrue(a.getchannel("A").getextrema()[1] == 255)
        # the outermost opaque ring is the near-white sticker border
        alpha = a.getchannel("A")
        y = next(yy for yy in range(a.height) if alpha.getpixel((a.width // 2, yy)) > 200)
        r, g, b_, _ = a.getpixel((a.width // 2, y))
        self.assertTrue(min(r, g, b_) > 200)

    def test_all_designs_render_all_actions(self):
        from ggt.render.characters import Character, DESIGNS

        for d in DESIGNS:
            for act in ("idle", "walk", "point", "wave", "talk"):
                img, anchor = Character(d, 120).render({"action": act, "t": 0.3, "facing": -1})
                self.assertGreater(img.width, 20)
