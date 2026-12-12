"""Cross-checks facts between independent sources and records every decision.

Rules
  * A number is VERIFIED when two independent sources agree within tolerance.
  * A number with sources that disagree is used only with hedging ("roughly"), and flagged.
  * Single-source claims are allowed only when the Wikipedia text independently mentions them.
  * Narrative sentences whose numbers contradict verified figures are removed.
"""

import re

from .util import log

TOL_POP = 0.10
TOL_AREA = 0.06


def _agree(a, b, tol):
    return a and b and abs(a - b) / max(a, b) <= tol


def _norm(s):
    return re.sub(r"[^a-z]", "", (s or "").lower())


class FactSheet:
    def __init__(self):
        self.items = []  # {claim, value, sources, status, note}

    def add(self, claim, value, sources, status, note=""):
        self.items.append({"claim": claim, "value": value, "sources": sources, "status": status, "note": note})
        return value

    def usable(self, status):
        return status in ("verified", "consistent", "hedged", "single-source-corroborated")


def verify(research, world):
    sheet = FactSheet()
    verified = {}
    alltext = " ".join(p["lead"] + " " + " ".join(p["sections"].values()) for p in research["pages"]).lower()

    for a3 in research["countries"]:
        f = research["facts"].get(a3)
        if not f:
            continue
        c = world.by_a3[a3]
        wd = f.get("wikidata", {}) or {}
        wb = f.get("worldbank", {}) or {}
        v = {"name": c.name, "a3": a3}

        # ---- population
        p_wd, p_wb, p_ne = wd.get("population"), wb.get("population"), f.get("ne_pop_est")
        cands = [
            (x, n)
            for x, n in (
                (p_wb, f"World Bank {wb.get('population_year')}"),
                (p_wd, f"Wikidata {wd.get('population_year')}"),
                (p_ne, "Natural Earth"),
            )
            if x
        ]
        if cands:
            agreeing = [(x, n) for x, n in cands if sum(_agree(x, y, TOL_POP) for y, _ in cands) >= 2]
            if agreeing:
                val, src = agreeing[0]
                v["population"] = sheet.add(f"Population of {c.name}", val, [n for _, n in agreeing], "verified")
            else:
                val, src = cands[0]
                v["population"] = sheet.add(
                    f"Population of {c.name}",
                    val,
                    [n for _, n in cands],
                    "hedged",
                    "sources disagree by more than 10%; narration says 'roughly'",
                )
                v["population_hedged"] = True

        # ---- area
        a_wd, a_wb, a_ne = wd.get("area_km2"), wb.get("area_km2"), f.get("ne_area_km2")
        cands = [
            (x, n) for x, n in ((a_wd, "Wikidata"), (a_wb, f"World Bank {wb.get('area_year')}"), (a_ne, "Natural Earth geometry")) if x
        ]
        if cands:
            agreeing = [(x, n) for x, n in cands if sum(_agree(x, y, TOL_AREA) for y, _ in cands) >= 2]
            if agreeing:
                v["area_km2"] = sheet.add(f"Area of {c.name}", agreeing[0][0], [n for _, n in agreeing], "verified")
            else:
                v["area_km2"] = sheet.add(
                    f"Area of {c.name}",
                    cands[0][0],
                    [n for _, n in cands],
                    "hedged",
                    "sources disagree (often disputed territory or water areas)",
                )
                v["area_hedged"] = True

        # ---- capital
        cap_ne = world.capital_of(c)
        cap_wd = wd.get("capital")
        if cap_ne and cap_wd and (_norm(cap_ne["name"]) in _norm(cap_wd) or _norm(cap_wd) in _norm(cap_ne["name"])):
            v["capital"] = sheet.add(f"Capital of {c.name}", cap_wd, ["Wikidata", "Natural Earth"], "verified")
            v["capital_city"] = cap_ne
        elif cap_wd and _norm(cap_wd) in _norm(alltext):
            v["capital"] = sheet.add(f"Capital of {c.name}", cap_wd, ["Wikidata", "Wikipedia text"], "single-source-corroborated")
            v["capital_city"] = cap_ne if cap_ne else None
        elif cap_ne:
            sheet.add(f"Capital of {c.name}", cap_ne["name"], ["Natural Earth"], "not used", "could not be confirmed by a second source")

        # ---- neighbours: geometry ∩ Wikidata (removes maritime-only borders)
        geo_n = world.neighbors(c)
        wd_n = {_norm(x) for x in (wd.get("borders") or [])}
        conf = []
        for n in geo_n:
            if not wd_n or any(_norm(nm) in wd_n for nm in n.names):
                conf.append(n)
        if conf:
            v["neighbors"] = [n.a3 for n in conf]
            sheet.add(
                f"Land neighbours of {c.name}",
                ", ".join(n.name for n in conf),
                ["Natural Earth geometry", "Wikidata P47"] if wd_n else ["Natural Earth geometry"],
                "verified" if wd_n else "consistent",
            )
        dropped = [n.name for n in geo_n if n not in conf]
        if dropped:
            sheet.add(
                f"Possible neighbours of {c.name}",
                ", ".join(dropped),
                ["Natural Earth geometry"],
                "not used",
                "not listed as a border by Wikidata",
            )

        # ---- highest point (Wikidata, corroborated by text)
        hp = wd.get("highest_point")
        if hp and _norm(hp.split(",")[0]) in _norm(alltext):
            v["highest_point"] = sheet.add(f"Highest point of {c.name}", hp, ["Wikidata", "Wikipedia text"], "single-source-corroborated")
            if wd.get("highest_point_m"):
                v["highest_point_m"] = wd["highest_point_m"]
        langs = wd.get("languages")
        if langs:
            corr = [l for l in langs if _norm(l.split()[0]) in _norm(alltext)]
            if corr:
                v["languages"] = sheet.add(
                    f"Official languages of {c.name}", corr, ["Wikidata", "Wikipedia text"], "single-source-corroborated"
                )
        if wd.get("currency"):
            cur = [x for x in wd["currency"] if _norm(x) in _norm(alltext)]
            if cur:
                v["currency"] = sheet.add(f"Currency of {c.name}", cur[0], ["Wikidata", "Wikipedia text"], "single-source-corroborated")

        # ---- rivers (optional): Natural Earth geometry cross-checked against a Wikipedia text mention.
        # Missing or broken river data must never stop production; it simply means no river claim is made.
        try:
            geo_rivers = world.rivers_through(c)
        except Exception as e:  # defensive: optional layer
            log.warning("River lookup failed for %s: %s - no river claims will be made", c.name, e)
            geo_rivers = []
            sheet.add(f"Major rivers in {c.name}", "-", ["Natural Earth"], "not used", f"river data unavailable ({e.__class__.__name__})")
        rv = [r for r in geo_rivers if _norm(r["name"]) in _norm(alltext)]
        if rv:
            v["rivers"] = [r["name"] for r in rv[:3]]
            sheet.add(f"Major rivers in {c.name}", ", ".join(v["rivers"]), ["Natural Earth geometry", "Wikipedia text"], "verified")
        elif geo_rivers:
            sheet.add(
                f"Rivers in {c.name}",
                ", ".join(r["name"] for r in geo_rivers[:3]),
                ["Natural Earth geometry"],
                "not used",
                "not mentioned in the researched articles",
            )
            log.info(
                "Rivers found in geometry for %s but not mentioned in sources: %s", c.name, ", ".join(r["name"] for r in geo_rivers[:3])
            )
        else:
            log.info("No river geometry found for %s - river section skipped", c.name)
        if v.get("population") and v.get("area_km2"):
            v["density"] = v["population"] / v["area_km2"]
            sheet.add(f"Population density of {c.name}", round(v["density"], 1), ["computed from verified figures"], "verified")
        verified[a3] = v
    log.info("Fact-check: %d claims checked", len(sheet.items))
    return verified, sheet


def check_sentence(sentence, verified):
    """Reject a narrative sentence when its population/area numbers contradict verified facts."""
    s = sentence.lower()
    nums = []
    for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)\s*(million|billion)?", s):
        try:
            x = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        mult = {"million": 1e6, "billion": 1e9}.get(m.group(2) or "", 1)
        nums.append((x * mult, m.start()))
    for v in verified.values():
        for key, words, tol in (
            ("population", ("people", "inhabitants", "population", "residents"), 0.2),
            ("area_km2", ("square kilomet", "km", "area"), 0.15),
        ):
            ref = v.get(key)
            if not ref:
                continue
            if any(w in s for w in words) and v["name"].lower().split()[0] in s:
                for x, pos in nums:
                    if x > 1000 and 1500 < x < 1e11 and not (1000 <= x <= 2100 and x == int(x)):
                        if abs(x - ref) / ref > tol and abs(x - ref) / ref < 50:
                            return False, f"number {x:,.0f} conflicts with verified {key} {ref:,.0f}"
    return True, "ok"
