"""Offline end-to-end Studio test (no internet in the build sandbox).

Wikipedia/Commons responses are replaced by recorded data: real English Wikipedia pages cached by the app
(data/cache) and small TEST FIXTURE texts for French / Arabic. Images are generated test pictures.
Usage: python tests/studio_offline.py <lang> <seconds> <format> [scenario]
scenario: normal | no_wiki | missing_voice | missing_image | render_fail
"""

import json, shutil, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from PIL import Image, ImageDraw
from ggt import config, research_multi as RM, studio

CACHE = ROOT / "data" / "cache"
EN = {}
for f in CACHE.glob("*.json"):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        p = d["query"]["pages"][0]
        if p.get("extract"):
            EN[p["title"]] = d
    except Exception:
        pass
FIX = {
    "fr": {
        "Nil": "Le Nil est un fleuve d'Afrique. Il est souvent considéré comme le plus long fleuve du monde avec environ 6 650 kilomètres. "
        "Le Nil traverse plusieurs pays dont le Soudan et l'Égypte avant de se jeter dans la mer Méditerranée. "
        "En Égypte, presque toute la population vit le long de la vallée du Nil et dans son delta. "
        "Les crues annuelles du Nil apportaient un limon fertile qui permettait l'agriculture dans l'Égypte antique. "
        "Le haut barrage d'Assouan, achevé en 1970, contrôle aujourd'hui les crues du fleuve. "
        "Le lac Nasser s'est formé derrière ce barrage dans le sud de l'Égypte. "
        "Le Caire, la capitale de l'Égypte, est située près du début du delta du Nil.\n\n== Histoire ==\n"
        "Les anciens Égyptiens appelaient le fleuve Iteru, ce qui signifie grand fleuve. "
        "Les pyramides de Gizeh ont été construites non loin de la rive ouest du Nil. "
        "Le fleuve servait aussi de route principale pour transporter les pierres et les marchandises. "
        "Le calendrier égyptien était organisé autour des trois saisons liées au fleuve.",
        "Égypte": "L'Égypte est un pays situé au nord-est de l'Afrique. Sa capitale est Le Caire, la plus grande ville du pays. "
        "La majorité du territoire égyptien est couverte par le désert. "
        "La vallée du Nil forme une étroite bande fertile au milieu du désert. "
        "L'Égypte possède des côtes sur la mer Méditerranée et sur la mer Rouge. "
        "Le canal de Suez relie la Méditerranée à la mer Rouge depuis 1869.",
    },
    "ar": {
        "النيل": "نهر النيل نهر يجري في شمال شرق أفريقيا ويصب في البحر الأبيض المتوسط. "
        "يعد النيل من أطول أنهار العالم إذ يبلغ طوله نحو 6650 كيلومترًا. "
        "يمر النيل بعدة دول منها السودان ومصر قبل أن يصل إلى البحر. "
        "يعيش معظم سكان مصر على ضفاف وادي النيل وفي الدلتا. "
        "كانت فيضانات النيل السنوية تجلب الطمي الخصب الذي قامت عليه الزراعة في مصر القديمة. "
        "يتحكم السد العالي في أسوان اليوم في فيضانات النهر منذ اكتماله عام 1970. "
        "تكونت بحيرة ناصر خلف السد في جنوب مصر.\n\n== التاريخ ==\n"
        "بنيت أهرامات الجيزة بالقرب من الضفة الغربية للنيل. "
        "كان النهر الطريق الرئيسي لنقل الحجارة والبضائع في مصر القديمة. "
        "نظم المصريون القدماء تقويمهم حول ثلاثة فصول مرتبطة بالنهر.",
        "مصر": "مصر دولة تقع في شمال شرق أفريقيا وعاصمتها القاهرة. "
        "تغطي الصحراء الجزء الأكبر من أراضي مصر. "
        "يشكل وادي النيل شريطًا خصبًا ضيقًا وسط الصحراء. "
        "تطل مصر على البحر الأبيض المتوسط والبحر الأحمر. "
        "تربط قناة السويس بين البحر المتوسط والبحر الأحمر منذ عام 1869.",
    },
}
IMG_DIR = ROOT / "tests" / "fixtures" / "images"


def make_images():
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for i, (w, h) in enumerate([(2400, 1600), (1800, 2400), (2600, 1500), (2000, 1400), (1600, 2200), (3000, 1300)]):
        p = IMG_DIR / f"test_{i}.jpg"
        if not p.exists():
            im = Image.new("RGB", (w, h))
            d = ImageDraw.Draw(im)
            for y in range(h):
                c = (int(40 + 120 * y / h), int(60 + 80 * (i % 3) / 3), int(140 - 90 * y / h))
                d.line([(0, y), (w, y)], fill=c)
            for k in range(25):
                x, y = (k * 397 + i * 131) % w, (k * 211 + i * 89) % h
                d.ellipse((x, y, x + 140, y + 140), outline=(255, 230, 180), width=8)
            d.text((60, 60), f"TEST IMAGE {i}", fill=(255, 255, 255))
            im.save(p, quality=92)
        out.append(p)
    return out


def install_fakes(lang, scenario):
    imgs = make_images()

    def fake_get(url, params, notes, what):
        if scenario == "no_wiki" and "wikipedia" in url:
            notes.append(f"{what}: simulated outage")
            return None
        if "commons" in url:
            pages = {}
            for i, p in enumerate(imgs):
                url_ = "file://missing/broken.jpg" if scenario == "missing_image" and i % 2 == 0 else p.as_uri()
                pages[str(i)] = {
                    "title": f"File:Nile Egypt النيل test {i}.jpg",
                    "index": i,
                    "imageinfo": [
                        {
                            "thumburl": url_,
                            "url": url_,
                            "descriptionurl": f"https://commons.example/{i}",
                            "width": 2400,
                            "height": 1600,
                            "mime": "image/jpeg",
                            "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"}, "Artist": {"value": "Test author"}},
                        }
                    ],
                }
            return {"query": {"pages": pages}}
        if "wikidata" in url:
            return {"search": []}
        L = url.split("//")[1].split(".")[0]
        if params.get("prop") == "langlinks":
            m = {("en", "fr"): {"Egypt": "Égypte", "Nile": "Nil"}, ("en", "ar"): {"Egypt": "مصر", "Nile": "النيل"}}
            t2 = m.get((L, params["lllang"]), {}).get(params["titles"])
            return {"query": {"pages": [{"title": params["titles"], "langlinks": [{"lang": params["lllang"], "title": t2}] if t2 else []}]}}
        src = (
            EN
            if L == "en"
            else {
                t: {"query": {"pages": [{"title": t, "extract": x, "fullurl": f"https://{L}.wikipedia.org/wiki/{t}", "pageprops": {}}]}}
                for t, x in FIX.get(L, {}).items()
            }
        )
        if params.get("list") == "search":
            return {"query": {"search": [{"title": t} for t in src]}}
        t = params.get("titles")
        return src.get(t)

    RM._get = fake_get

    def fake_dl(url, dest, progress=None):
        if url.startswith("file://missing"):
            raise IOError("404 simulated missing image")
        shutil.copy(url.replace("file://", ""), dest)
        return dest

    studio.download_file = fake_dl
    if scenario == "missing_voice":
        config.VOICES_DIR = ROOT / "tests" / "fixtures" / "no_voices"
        config.VOICES_DIR.mkdir(exist_ok=True)
    if scenario == "render_fail":
        from ggt.render import noir

        def boom(*a, **k):
            raise RuntimeError("simulated renderer crash")

        noir._photo = boom


if __name__ == "__main__":
    lang, secs, fmt = sys.argv[1], float(sys.argv[2]), sys.argv[3]
    scenario = sys.argv[4] if len(sys.argv) > 4 else "normal"
    install_fakes(lang, scenario)
    topic = {"en": "Egypt: How the Nile Shaped a Nation", "fr": "Le Nil, le fleuve qui a façonné l'Égypte", "ar": "نهر النيل الذي صنع مصر"}[
        lang
    ]
    if scenario == "cross_lang":
        topic = "Egypt: How the Nile Shaped a Nation"
    events = []

    def cb(e):
        events.append(e)
        if e["type"] in ("stage", "error", "done", "cancelled"):
            print(json.dumps(e, ensure_ascii=False), flush=True)

    t = time.time()
    import os

    rep = studio.run(
        {
            "topic": topic,
            "lang": lang,
            "duration": secs,
            "format": fmt,
            "prod_style": os.environ.get("GGT_STYLE", "Hybrid Automatic"),
            "intensity": os.environ.get("GGT_INTENSITY", "Professional"),
            "narration": "auto" if scenario == "missing_voice" else "none",
        },
        cb,
    )
    print(
        "RESULT", json.dumps({k: rep.get(k) for k in ("video", "error", "checks", "warnings", "cancelled")}, ensure_ascii=False, indent=1)
    )
    print(f"elapsed {time.time() - t:.0f}s")
