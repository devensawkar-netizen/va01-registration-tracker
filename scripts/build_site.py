"""Combine monthly VA-01 snapshots into site/data.json, with precinct-level growth insights.

Growth is measured on *total* registered voters (active + inactive). Active-only counts swing
when registrars move voters to inactive status during list maintenance, which is not real
population change.
"""
import json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAP, SITE = ROOT / "data" / "snapshots", ROOT / "site"
MIN_BASE = 500       # precincts smaller than this at the start of the window aren't flagged
DECLINE_PCT = -1.5   # 12-month % change at or below this = declining


def clean_name(s):
    return re.sub(r"^\d{3}\s*-\s*", "", s).strip()


def chg(series, back, field="total"):
    if len(series) <= back or not series[-1] or not series[-1 - back]:
        return None
    a, b = series[-1 - back][field], series[-1][field]
    return {"abs": b - a, "pct": round((b - a) / a * 100, 2) if a else None}


def main():
    snaps = [json.loads(p.read_text()) for p in sorted(SNAP.glob("*.json"))]
    if not snaps:
        raise SystemExit("no snapshots yet")
    dates = [s["as_of"] for s in snaps]
    L = min(12, len(snaps) - 1)  # look-back window in months

    pre, meta = {}, {}
    for i, s in enumerate(snaps):
        for r in s["precincts"]:
            k = f'{r["locality_code"]}-{r["precinct_code"]}'
            pre.setdefault(k, [None] * len(snaps))[i] = {"total": r["total"], "active": r["active"]}
            meta[k] = {"locality": r["locality"], "code": r["precinct_code"].lstrip("0") or "0",
                       "precinct": clean_name(r["precinct"])}

    def rollup(keys):
        out = []
        for i in range(len(snaps)):
            v = [pre[k][i] for k in keys if pre[k][i]]
            out.append({"total": sum(x["total"] for x in v), "active": sum(x["active"] for x in v)} if v else None)
        return out

    def summ(series):
        return {f: {"latest": series[-1][f] if series[-1] else None, "m1": chg(series, 1, f),
                    "m3": chg(series, 3, f), "m12": chg(series, L, f)} for f in ("total", "active")}

    dist = rollup(list(pre))
    d12 = chg(dist, L)
    dist_pct, dist_abs = (d12["pct"], d12["abs"]) if d12 else (None, None)
    d3 = chg(dist, 3)
    d3pct = d3["pct"] if d3 else None

    precincts = []
    for k, ser in pre.items():
        s = summ(ser)
        m12, m3 = s["total"]["m12"], s["total"]["m3"]
        start = ser[-1 - L]["total"] if ser[-1 - L] else 0
        tags = []
        if m12 and m12["pct"] is not None and dist_pct is not None and start >= MIN_BASE:
            if m12["pct"] >= max(2 * dist_pct, dist_pct + 2):
                tags.append("growth")
            if m12["pct"] <= DECLINE_PCT:
                tags.append("declining")
            # accelerating: last 3 months' pace (annualized) well above the 12-month pace
            # (relative to the district's own 3-month pace, so pre-election surges don't tag everyone)
            if (m3 and m3["pct"] is not None and d3pct and L >= 6 and m3["abs"] >= 15
                    and m3["pct"] >= 2 * d3pct and m3["pct"] * 4 >= 1.5 * max(m12["pct"], 0.1)):
                tags.append("accelerating")
        precincts.append({
            "key": k, **meta[k], **s, "tags": tags,
            "share": round(m12["abs"] / dist_abs * 100, 1) if m12 and dist_abs else None,
            "series": [v["total"] if v else None for v in ser],
        })

    # Concentration: what share of all net gains comes from the top 10% of precincts?
    gains = sorted([p["total"]["m12"]["abs"] for p in precincts if p["total"]["m12"] and p["total"]["m12"]["abs"] > 0], reverse=True)
    top_n = max(1, round(len(precincts) * 0.10))
    concentration = round(sum(gains[:top_n]) / sum(gains) * 100) if gains else None

    by_loc = {}
    for k, m in meta.items():
        by_loc.setdefault(m["locality"], []).append(k)
    localities = []
    for loc, keys in sorted(by_loc.items()):
        r = rollup(keys); s = summ(r)
        m12 = s["total"]["m12"]
        localities.append({"locality": loc, "precincts": len(keys), **s,
                           "share": round(m12["abs"] / dist_abs * 100, 1) if m12 and dist_abs else None,
                           "growth_precincts": sum("growth" in p["tags"] for p in precincts if p["locality"] == loc),
                           "series": [v["total"] if v else None for v in r]})

    out = {
        "district": snaps[-1]["district"], "dates": dates, "lookback_months": L,
        "summary": summ(dist), "concentration": {"top_n": top_n, "pct": concentration},
        "district_series": [v["total"] if v else None for v in dist],
        "district_active_series": [v["active"] if v else None for v in dist],
        "localities": localities, "precincts": precincts,
        "thresholds": {"min_base": MIN_BASE, "decline_pct": DECLINE_PCT},
    }
    SITE.mkdir(exist_ok=True)
    (SITE / "data.json").write_text(json.dumps(out, separators=(",", ":")))
    tag = lambda t: sum(t in p["tags"] for p in precincts)
    print(f"site data: {len(dates)} months, {len(precincts)} precincts | growth {tag('growth')}, "
          f"accelerating {tag('accelerating')}, declining {tag('declining')} | top {top_n} = {concentration}% of gains")


if __name__ == "__main__":
    main()
