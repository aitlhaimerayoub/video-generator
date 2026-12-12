"""Natural Earth data loading, geometry utilities, projection and country lookup."""

import json
import re

import numpy as np

from . import config
from .util import log, download_file

NE_BASE = "https://raw.githubusercontent.com/nvkelso/natural-earth-vector/master/geojson/"
CORE_LAYERS = [
    "ne_110m_admin_0_countries",
    "ne_50m_admin_0_countries",
    "ne_50m_populated_places_simple",
    "ne_50m_rivers_lake_centerlines",
    "ne_50m_lakes",
]

ALIASES = {
    "usa": "United States of America",
    "us": "United States of America",
    "united states": "United States of America",
    "america": "United States of America",
    "uk": "United Kingdom",
    "britain": "United Kingdom",
    "great britain": "United Kingdom",
    "england": "United Kingdom",
    "russia": "Russia",
    "ussr": "Russia",
    "ivory coast": "Ivory Coast",
    "cote d'ivoire": "Ivory Coast",
    "czech republic": "Czechia",
    "czechia": "Czechia",
    "holland": "Netherlands",
    "burma": "Myanmar",
    "persia": "Iran",
    "south korea": "South Korea",
    "north korea": "North Korea",
    "drc": "Democratic Republic of the Congo",
    "dr congo": "Democratic Republic of the Congo",
    "congo": "Republic of the Congo",
    "uae": "United Arab Emirates",
    "emirates": "United Arab Emirates",
    "vatican": "Vatican",
    "east timor": "East Timor",
    "swaziland": "eSwatini",
    "eswatini": "eSwatini",
    "macedonia": "North Macedonia",
    "turkiye": "Turkey",
    "türkiye": "Turkey",
    "cape verde": "Cabo Verde",
    "western sahara": "Western Sahara",
    "palestine": "Palestine",
    "taiwan": "Taiwan",
    "greenland": "Greenland",
}

# Major physical features that are not countries (lon, lat, zoom hint in degrees of view width)
FEATURES = {
    "sahara": (10.0, 23.0, 55),
    "nile": (31.2, 23.0, 30),
    "amazon": (-60.0, -3.5, 40),
    "himalaya": (84.0, 28.5, 30),
    "himalayas": (84.0, 28.5, 30),
    "alps": (10.0, 46.3, 14),
    "andes": (-68.0, -20.0, 50),
    "rockies": (-110.0, 45.0, 35),
    "mediterranean": (16.0, 37.0, 45),
    "caspian": (51.0, 41.5, 18),
    "black sea": (34.0, 43.0, 18),
    "red sea": (38.0, 20.5, 22),
    "suez": (32.35, 30.6, 8),
    "panama canal": (-79.7, 9.1, 6),
    "strait of gibraltar": (-5.6, 35.95, 5),
    "gibraltar": (-5.35, 36.14, 5),
    "bosphorus": (29.05, 41.1, 4),
    "atlas": (-5.0, 31.5, 16),
    "atlas mountains": (-5.0, 31.5, 16),
    "congo river": (20.0, -1.0, 30),
    "mississippi": (-90.5, 35.0, 30),
    "yangtze": (110.0, 30.5, 30),
    "ganges": (85.0, 25.5, 22),
    "danube": (20.0, 45.5, 25),
    "siberia": (105.0, 62.0, 70),
    "arctic": (0.0, 80.0, 120),
    "antarctica": (0.0, -80.0, 120),
    "sahel": (5.0, 14.0, 60),
    "silk road": (70.0, 40.0, 90),
    "persian gulf": (51.0, 27.0, 14),
    "horn of africa": (45.0, 8.0, 25),
    "balkans": (21.0, 42.5, 16),
    "caucasus": (44.0, 42.5, 14),
    "scandinavia": (15.0, 63.0, 35),
    "middle east": (45.0, 29.0, 45),
    "the nile": (31.2, 23.0, 30),
    "nile delta": (31.0, 30.8, 6),
    "everest": (86.92, 27.99, 6),
    "great rift valley": (36.0, 0.0, 40),
}


def layer_path(name):
    return config.NE_DIR / f"{name}.geojson"


def ensure_data(progress=None):
    """Download missing Natural Earth layers (public domain) into data/ne."""
    for i, name in enumerate(CORE_LAYERS):
        p = layer_path(name)
        if not p.exists():
            log.info("Downloading Natural Earth layer %s", name)
            download_file(NE_BASE + name + ".geojson", p)
        if progress:
            progress((i + 1) / len(CORE_LAYERS))


def _load(name):
    p = layer_path(name)
    if not p.exists():
        ensure_data()
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def _rings(geom):
    """Yield polygons as lists of numpy rings (outer first)."""
    if geom is None:
        return []
    t = geom["type"]
    if t == "Polygon":
        polys = [geom["coordinates"]]
    elif t == "MultiPolygon":
        polys = geom["coordinates"]
    else:
        return []
    out = []
    for poly in polys:
        rings = [np.asarray(r, dtype=np.float64)[:, :2] for r in poly if len(r) >= 3]
        if rings:
            out.append(rings)
    return out


def ring_area_km2(ring):
    """Spherical polygon area (km^2) of a lon/lat ring."""
    R = 6371.0088
    lon = np.radians(ring[:, 0])
    lat = np.radians(ring[:, 1])
    lon2, lat2 = np.roll(lon, -1), np.roll(lat, -1)
    dlon = lon2 - lon
    dlon = (dlon + np.pi) % (2 * np.pi) - np.pi
    a = np.sum(dlon * (2 + np.sin(lat) + np.sin(lat2)))
    return abs(a) * R * R / 2.0


class Country:
    __slots__ = (
        "name",
        "short",
        "iso3",
        "a3",
        "continent",
        "subregion",
        "label",
        "pop_est",
        "polys",
        "bbox",
        "area_km2",
        "names",
        "wikidata",
        "formal",
        "main_poly",
    )

    def __init__(self, props, geom):
        p = {k.upper(): v for k, v in props.items()}
        self.name = p.get("ADMIN") or p.get("NAME")
        self.short = p.get("NAME") or self.name
        self.iso3 = p.get("ISO_A3") if p.get("ISO_A3") not in (None, "-99") else p.get("ADM0_A3")
        self.a3 = p.get("ADM0_A3")
        self.continent = p.get("CONTINENT")
        self.subregion = p.get("SUBREGION")
        self.formal = p.get("FORMAL_EN") or self.name
        self.wikidata = p.get("WIKIDATAID")
        self.pop_est = float(p.get("POP_EST") or 0)
        self.polys = _rings(geom)
        allpts = np.vstack([r[0] for r in self.polys]) if self.polys else np.zeros((1, 2))
        # largest polygon defines the "main" body (ignores far-away islands for framing)
        areas = [ring_area_km2(pl[0]) - sum(ring_area_km2(h) for h in pl[1:]) for pl in self.polys]
        self.area_km2 = float(sum(areas))
        self.main_poly = int(np.argmax(areas)) if areas else 0
        if p.get("LABEL_X") is not None:
            self.label = (float(p["LABEL_X"]), float(p["LABEL_Y"]))
        else:
            self.label = tuple(allpts.mean(axis=0))
        self.bbox = (float(allpts[:, 0].min()), float(allpts[:, 1].min()), float(allpts[:, 0].max()), float(allpts[:, 1].max()))
        names = {
            self.name,
            self.short,
            p.get("NAME_LONG"),
            p.get("NAME_EN"),
            p.get("NAME_SORT"),
            p.get("BRK_NAME"),
            p.get("GEOUNIT"),
            p.get("SOVEREIGNT") if p.get("SOVEREIGNT") == self.name else None,
            p.get("FORMAL_EN"),
        }
        alt = p.get("NAME_ALT")
        if alt:
            names.update(a.strip() for a in str(alt).split("|"))
        self.names = {n.lower() for n in names if n}

    def framing_bbox(self, include_islands=False, min_share=0.08):
        """Bounding box of the main landmass plus any part holding a meaningful share of the area."""
        if include_islands or len(self.polys) == 1:
            return self.bbox
        pts = []
        for pl in self.polys:
            a = ring_area_km2(pl[0])
            if a >= min_share * self.area_km2:
                pts.append(pl[0])
        pts = np.vstack(pts) if pts else self.polys[self.main_poly][0]
        return (float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max()))

    def __repr__(self):
        return f"<Country {self.name} {self.iso3}>"


class World:
    """All geodata needed for a video, loaded once."""

    def __init__(self, detail="50m"):
        ensure_data()
        hi = layer_path("ne_10m_admin_0_countries")
        self.detail = "10m" if (detail == "10m" and hi.exists()) else "50m"
        log.info("Loading Natural Earth countries (%s)", self.detail)
        self.countries = [Country(f["properties"], f["geometry"]) for f in _load(f"ne_{self.detail}_admin_0_countries")["features"]]
        self.countries = [c for c in self.countries if c.polys]
        self.coarse = {
            c.a3: c for c in (Country(f["properties"], f["geometry"]) for f in _load("ne_110m_admin_0_countries")["features"]) if c.polys
        }
        self.by_a3 = {c.a3: c for c in self.countries}
        self._name_index = {}
        for c in self.countries:
            for n in c.names:
                self._name_index.setdefault(n, c)
        self.cities = []
        for f in _load("ne_50m_populated_places_simple")["features"]:
            p = {k.lower(): v for k, v in f["properties"].items()}
            self.cities.append(
                {
                    "name": p.get("nameascii") or p.get("name"),
                    "country": p.get("adm0name"),
                    "a3": p.get("adm0_a3"),
                    "lon": float(p.get("longitude") or f["geometry"]["coordinates"][0]),
                    "lat": float(p.get("latitude") or f["geometry"]["coordinates"][1]),
                    "pop": float(p.get("pop_max") or 0),
                    "capital": "capital" in str(p.get("featurecla", "")).lower() and "admin-0" in str(p.get("featurecla", "")).lower(),
                    "rank": int(p.get("scalerank") or 10),
                }
            )
        self.rivers = []
        skipped = []
        for f in _load("ne_50m_rivers_lake_centerlines")["features"]:
            p = {k.lower(): v for k, v in f["properties"].items()}
            name = p.get("name") or ""
            lines = _line_parts(f.get("geometry"))
            if not lines:  # Natural Earth contains a few features with empty geometry (e.g. one 'Loire' part)
                skipped.append(name or "(unnamed)")
                continue
            self.rivers.append({"name": name, "rank": int(p.get("scalerank") or 10), "lines": lines})
        if skipped:
            log.info("Skipped %d river features with empty geometry in Natural Earth: %s", len(skipped), ", ".join(skipped[:10]))
        self.lakes = []
        for f in _load("ne_50m_lakes")["features"]:
            p = {k.lower(): v for k, v in f["properties"].items()}
            self.lakes.append({"name": p.get("name") or "", "rank": int(p.get("scalerank") or 10), "polys": _rings(f["geometry"])})
        self._neighbors = None

    # ---------------------------------------------------------- lookup
    def find_country(self, text):
        t = text.lower().strip()
        if t in ALIASES:
            t = ALIASES[t].lower()
        return self._name_index.get(t)

    def countries_in_text(self, text):
        """Find country mentions in free text, longest names first, ordered by first appearance."""
        low = " " + re.sub(r"[^a-z' ]", " ", text.lower()) + " "
        found = {}
        keys = sorted(set(self._name_index) | set(ALIASES), key=len, reverse=True)
        taken = []
        for k in keys:
            if len(k) < 3 and k not in ("uk", "us"):
                continue
            for m in re.finditer(r"(?<=[ ])" + re.escape(k) + r"(?=[ '])", low):
                span = (m.start(), m.end())
                if any(a <= span[0] < b or a < span[1] <= b for a, b in taken):
                    continue
                c = self.find_country(k)
                if c and c.a3 not in found:
                    found[c.a3] = (span[0], c)
                    taken.append(span)
        return [c for _, c in sorted(found.values(), key=lambda x: x[0])]

    def features_in_text(self, text):
        low = text.lower()
        out = []
        for k in sorted(FEATURES, key=len, reverse=True):
            if re.search(r"\b" + re.escape(k) + r"\b", low) and not any(k in o for o, _ in out):
                out.append((k, FEATURES[k]))
        return out

    def cities_of(self, country, n=6):
        cs = [c for c in self.cities if c["a3"] == country.a3 or (c["country"] or "").lower() in country.names]
        cs.sort(key=lambda c: (-int(c["capital"]), -c["pop"]))
        return cs[:n]

    def capital_of(self, country):
        for c in self.cities_of(country, 30):
            if c["capital"]:
                return c
        return None

    def rivers_through(self, country, min_len_km=300):
        """Named rivers whose geometry runs through the country's main landmass.

        Always returns a list (possibly empty) of {"name", "lines", "length_km"}; never raises on empty data.
        """
        if not country.polys:
            log.info("No polygon for %s - river lookup skipped", country.name)
            return []
        x0, y0, x1, y1 = country.bbox
        poly = country.polys[country.main_poly][0]
        out = []
        for r in self.rivers:
            if not r["name"] or r["rank"] > 6 or not r["lines"]:
                continue
            pts = np.vstack(r["lines"])
            inbox = (pts[:, 0] >= x0) & (pts[:, 0] <= x1) & (pts[:, 1] >= y0) & (pts[:, 1] <= y1)
            if inbox.sum() < 3:
                continue
            inside = points_in_polygon(pts[inbox], poly)
            if inside.sum() >= 3:
                out.append(r)
        merged = {}
        for r in out:
            merged.setdefault(r["name"], []).extend(r["lines"])
        res = [{"name": k, "lines": v} for k, v in merged.items()]
        for r in res:
            r["length_km"] = sum(float(np.sum(_seg_km(l))) for l in r["lines"])
        res = [r for r in res if r["length_km"] >= min_len_km]
        res.sort(key=lambda r: -r["length_km"])
        if res:
            log.info(
                "Rivers through %s (Natural Earth): %s",
                country.name,
                ", ".join(f"{r['name']} ({r['length_km']:.0f} km in data)" for r in res[:5]),
            )
        else:
            log.info("No matching river geometry found for %s in Natural Earth (rank <= 6, >= %d km)", country.name, min_len_km)
        return res

    def river_named(self, name):
        name = name.lower().replace("river", "").strip()
        lines = []
        for r in self.rivers:
            if r["name"] and r["name"].lower().replace("river", "").strip() == name:
                lines.extend(l for l in r["lines"] if len(l) > 1)
        if not lines:
            log.info("No river geometry named '%s' in Natural Earth", name)
            return None
        return {"name": name.title(), "lines": lines}

    # ---------------------------------------------------------- neighbours (shared land borders)
    def neighbors(self, country):
        if self._neighbors is None:
            self._neighbors = self._compute_neighbors()
        return [self.by_a3[a] for a in self._neighbors.get(country.a3, []) if a in self.by_a3]

    def _compute_neighbors(self, cell=0.05):
        cells = {}
        for c in self.countries:
            s = set()
            for pl in c.polys:
                for ring in pl[:1]:
                    q = np.round(_densify(ring, cell) / cell).astype(np.int64)
                    s.update(map(tuple, q))
            cells[c.a3] = s
        res = {c.a3: [] for c in self.countries}
        cl = self.countries
        for i, a in enumerate(cl):
            for b in cl[i + 1 :]:
                if a.bbox[0] > b.bbox[2] + 0.2 or b.bbox[0] > a.bbox[2] + 0.2 or a.bbox[1] > b.bbox[3] + 0.2 or b.bbox[1] > a.bbox[3] + 0.2:
                    continue
                shared = len(cells[a.a3] & cells[b.a3])
                if shared >= 6:
                    res[a.a3].append((shared, b.a3))
                    res[b.a3].append((shared, a.a3))
        return {k: [a for _, a in sorted(v, reverse=True)] for k, v in res.items()}


def _line_parts(geom):
    """LineString/MultiLineString -> list of (N,2) arrays with >= 2 points. Empty/invalid parts are dropped."""
    if not geom or not geom.get("coordinates"):
        return []
    t = geom.get("type")
    parts = [geom["coordinates"]] if t == "LineString" else (geom["coordinates"] if t == "MultiLineString" else [])
    out = []
    for part in parts:
        if not part or len(part) < 2:
            continue
        try:
            a = np.asarray(part, dtype=np.float64)
        except ValueError:
            continue
        if a.ndim == 2 and a.shape[0] >= 2 and a.shape[1] >= 2 and np.isfinite(a[:, :2]).all():
            out.append(a[:, :2])
    return out


def _densify(ring, step):
    out = [ring[:1]]
    for a, b in zip(ring[:-1], ring[1:]):
        d = float(np.hypot(*(b - a)))
        n = max(1, int(d / step))
        t = np.linspace(0, 1, n + 1)[1:, None]
        out.append(a + (b - a) * t)
    return np.vstack(out)


def _seg_km(line):
    lon = np.radians(line[:, 0])
    lat = np.radians(line[:, 1])
    dlat = np.diff(lat)
    dlon = np.diff(lon)
    a = np.sin(dlat / 2) ** 2 + np.cos(lat[:-1]) * np.cos(lat[1:]) * np.sin(dlon / 2) ** 2
    return 2 * 6371 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def points_in_polygon(pts, ring):
    """Vectorised even-odd point-in-polygon test."""
    x, y = pts[:, 0][:, None], pts[:, 1][:, None]
    x1, y1 = ring[:-1, 0][None, :], ring[:-1, 1][None, :]
    x2, y2 = ring[1:, 0][None, :], ring[1:, 1][None, :]
    cond = ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / np.where(y2 - y1 == 0, 1e-12, y2 - y1) + x1)
    return (np.sum(cond, axis=1) % 2) == 1


def country_at(world, lon, lat):
    pt = np.array([[lon, lat]])
    for c in world.countries:
        x0, y0, x1, y1 = c.bbox
        if x0 <= lon <= x1 and y0 <= lat <= y1:
            for pl in c.polys:
                if points_in_polygon(pt, pl[0])[0]:
                    return c
    return None


# ---------------------------------------------------------------- Web-Mercator "world units" (0..1)
MAX_LAT = 85.0


def merc(lon, lat):
    lon = np.asarray(lon, dtype=np.float64)
    lat = np.clip(np.asarray(lat, dtype=np.float64), -MAX_LAT, MAX_LAT)
    x = lon / 360.0 + 0.5
    y = 0.5 - np.log(np.tan(np.pi / 4 + np.radians(lat) / 2)) / (2 * np.pi)
    return x, y


def inv_merc(x, y):
    lon = (x - 0.5) * 360.0
    lat = np.degrees(2 * np.arctan(np.exp((0.5 - y) * 2 * np.pi)) - np.pi / 2)
    return lon, lat


def bbox_to_view(bbox, aspect, pad=0.25):
    """Return (cx, cy, width) in mercator world units that frames a lon/lat bbox."""
    x0, y1 = merc(bbox[0], bbox[1])
    x1, y0 = merc(bbox[2], bbox[3])
    w, h = float(x1 - x0), float(y1 - y0)
    w = max(w, h * aspect)
    w *= 1 + 2 * pad
    w = min(max(w, 0.004), 1.6)
    return float((x0 + x1) / 2), float((y0 + y1) / 2), w


def lonlat_view(lon, lat, width_deg):
    x, y = merc(lon, lat)
    return float(x), float(y), width_deg / 360.0
