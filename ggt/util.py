"""Shared helpers: logging, cached HTTP, number words, text cleanup."""
import hashlib
import json
import logging
import math
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import config

log = logging.getLogger("ggt")
if not log.handlers:
    log.setLevel(logging.INFO)
    _fh = logging.FileHandler(config.LOGS / "ggt.log", encoding="utf-8")
    _fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(_fh)
    _sh = logging.StreamHandler()
    _sh.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
    log.addHandler(_sh)


class OfflineError(RuntimeError):
    pass


def http_get(url, params=None, as_json=True, cache_days=14, timeout=30, retries=3):
    """GET with on-disk cache (data/cache). Polite User-Agent as required by Wikimedia."""
    if params:
        url = url + ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    key = hashlib.sha1(url.encode("utf-8")).hexdigest()
    cpath = config.CACHE_DIR / f"{key}.{'json' if as_json else 'txt'}"
    if cpath.exists() and (time.time() - cpath.stat().st_mtime) < cache_days * 86400:
        txt = cpath.read_text(encoding="utf-8")
        return json.loads(txt) if as_json else txt
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT, "Accept": "application/json" if as_json else "*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                txt = r.read().decode("utf-8", errors="replace")
            cpath.write_text(txt, encoding="utf-8")
            (config.CACHE_DIR / "index.tsv").open("a", encoding="utf-8").write(f"{key}\t{url}\n")
            return json.loads(txt) if as_json else txt
        except Exception as e:  # noqa
            last = e
            time.sleep(1.5 * (attempt + 1))
    if cpath.exists():  # stale cache is better than nothing
        txt = cpath.read_text(encoding="utf-8")
        return json.loads(txt) if as_json else txt
    raise OfflineError(f"Could not download {url}: {last}")


def download_file(url, dest, progress=None):
    dest = Path(dest)
    if dest.exists() and dest.stat().st_size > 1000:
        return dest
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length", 0) or 0)
        done = 0
        while True:
            chunk = r.read(1 << 16)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if progress and total:
                progress(done / total)
    tmp.replace(dest)
    return dest


# ------------------------------------------------------------------ numbers for narration
_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def num_words_small(n):
    n = int(n)
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("" if n % 10 == 0 else "-" + _ONES[n % 10])
    if n < 1000:
        return _ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " and " + num_words_small(n % 100))
    return f"{n:,}"


def spoken_number(x, unit="", approx=True):
    """1013000 -> 'about 1 million'. Keeps it natural for narration."""
    if x is None:
        return ""
    x = float(x)
    pre = "about " if approx else ""
    if x >= 1e9:
        v = round(x / 1e9, 1)
        s = f"{v:g} billion"
    elif x >= 1e6:
        v = round(x / 1e6, 1) if x < 1e8 else round(x / 1e6)
        s = f"{v:g} million"
    elif x >= 10000:
        s = f"{round(x, -3):,.0f}"
    elif x >= 1000:
        s = f"{round(x, -2):,.0f}"
    else:
        s = f"{round(x):,.0f}"
        pre = "" if not approx else pre
    return (pre + s + (" " + unit if unit else "")).strip()


def short_number(x):
    """For on-screen numbers: 1.01M, 112.7M, 3,500."""
    x = float(x)
    if x >= 1e9:
        return f"{x/1e9:.2f}B".replace(".00B", "B")
    if x >= 1e7:
        return f"{x/1e6:.1f}M".replace(".0M", "M")
    if x >= 1e6:
        return (f"{x/1e6:.2f}".rstrip("0").rstrip(".")) + "M"
    if x >= 1e4:
        return f"{x/1e3:.0f}K"
    return f"{x:,.0f}"


def clean_wiki_sentence(s):
    s = re.sub(r"\[[^\]]*\]", "", s)                  # [1], [citation needed]
    s = re.sub(r"\s*\([^()]*\)", "", s)               # (parentheticals: pronunciations, conversions)
    s = re.sub(r"\s*\([^()]*\)", "", s)
    s = s.replace("km2", "square kilometres").replace("km²", "square kilometres")
    s = re.sub(r"\bc\.\s*(\d)", r"around \1", s)
    s = re.sub(r"(\d)\s?BC\b", r"\1 BC", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = s.replace(" ,", ",").replace(" .", ".")
    return s


def split_sentences(text):
    text = re.sub(r"\s+", " ", text)
    # avoid splitting on common abbreviations
    protected = re.sub(r"\b(St|Mt|Dr|Mr|Mrs|U\.S|e\.g|i\.e|c|ca|approx|vs)\.", lambda m: m.group(0).replace(".", "§"), text)
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", protected)
    return [p.replace("§", ".").strip() for p in parts if p.strip()]


def ease_in_out(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def ease_out_cubic(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def ease_in_out_cubic(t):
    t = max(0.0, min(1.0, t))
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def lerp(a, b, t):
    return a + (b - a) * t


def haversine_km(lon1, lat1, lon2, lat2):
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def bearing_word(lon1, lat1, lon2, lat2):
    """Compass direction from point 1 to point 2."""
    y = math.sin(math.radians(lon2 - lon1)) * math.cos(math.radians(lat2))
    x = math.cos(math.radians(lat1)) * math.sin(math.radians(lat2)) - math.sin(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.cos(math.radians(lon2 - lon1))
    b = (math.degrees(math.atan2(y, x)) + 360) % 360
    words = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"]
    return words[int((b + 22.5) // 45) % 8]


def slugify(s, maxlen=60):
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")
    return s[:maxlen] or "video"
