"""Combine snapshots into site/data.json for the static dashboard."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAP, SITE = ROOT / "data" / "snapshots", ROOT / "site"
MIN_BASE = 500  # ignore tiny precincts when flagging growth


def change(series, months_back, field):
    """Change between the latest snapshot and the one `months_back` earlier."""
    if len(series) <= months_back or series[-1] is None or series[-1 - months_back] is None:
        return None
    a, b = series[-1 - months_back][field], series[-1][field]
    return {"abs": b - a, "pct": round((b - a) / a * 100, 2) if a else None}


def main():
    snaps = [json.loads(p.read_text()) for p in sorted(SNAP.glob("*.json"))]
    if not snaps:
        raise SystemExit("no snapshots yet")
    dates = [s["as_of"] for s in snaps]
    lookback = min(12, len(snaps) - 1)

    # precinct key -> list of rows aligned with dates (None where missing)
    precincts, meta = {}, {}
    for i, s in enumerate(snaps):
        for r in s["precincts"]:
            k = f'{r["locality_code"]}-{r["precinct_code"]}'
            precincts.setdefault(k, [None] * len(snaps))[i] = {"total": r["total"], "active": r["active"]}
            meta[k] = {"locality": r["locality"], "precinct": r["precinct"]}

    def rollup(keys):
        out = []
        for i in range(len(snaps)):
            vals = [precincts[k][i] for k in keys if precincts[k][i]]
            out.append({"total": sum(v["total"] for v in vals), "active": sum(v["active"] for v in vals)} if vals else None)
        return out

    def summarize(series):
        return {f: {"latest": series[-1][f] if series[-1] else None,
                    "m1": change(series, 1, f), "m3": change(series, 3, f),
                    "m12": change(series, lookback, f)} for f in ("total", "active")}

    district = rollup(list(precincts))
    dist_pct = summarize(district)["total"]["m12"]
    dist_pct = dist_pct["pct"] if dist_pct else None

    by_loc = {}
    for k, m in meta.items():
        by_loc.setdefault(m["locality"], []).append(k)

    prec_out = []
    for k, series in precincts.items():
        s = summarize(series)
        m12 = s["total"]["m12"]
        growth = bool(m12 and m12["pct"] is not None and dist_pct is not None and series[-1]
                      and series[-1 - lookback] and series[-1 - lookback]["total"] >= MIN_BASE
                      and m12["pct"] >= max(2 * dist_pct, dist_pct + 2))
        prec_out.append({"key": k, **meta[k], **s, "growth": growth,
                         "series": [v["total"] if v else None for v in series]})

    out = {
        "district": snaps[-1]["district"], "dates": dates, "lookback_months": lookback,
        "summary": summarize(district),
        "district_series": [v["total"] if v else None for v in district],
        "district_active_series": [v["active"] if v else None for v in district],
        "localities": [{"locality": loc, **summarize(rollup(keys)), "precincts": len(keys),
                        "series": [v["total"] if v else None for v in rollup(keys)]}
                       for loc, keys in sorted(by_loc.items())],
        "precincts": prec_out,
    }
    SITE.mkdir(exist_ok=True)
    (SITE / "data.json").write_text(json.dumps(out))
    print(f"site data: {len(dates)} months, {len(prec_out)} precincts, "
          f"{sum(p['growth'] for p in prec_out)} flagged growth precincts")


if __name__ == "__main__":
    main()
