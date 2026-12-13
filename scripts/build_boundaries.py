"""Rebuild site/precincts.geojson (VA-01 precinct shapes) from a statewide precinct file.

Run by hand when precinct lines change (usually after redistricting). It doesn't run monthly.
  pip install geopandas pyogrio
  python scripts/build_boundaries.py path/to/statewide_precincts.gpkg

Default source: the 2025 statewide standardized precinct GeoPackage from
https://github.com/election-archivist/Virginia-2025-Election-Precinct-Results
(fields CountyFIPS + PrcnctFIPS, which match ELECT's locality + precinct codes).
"""
import json, sys
from pathlib import Path
import geopandas as gpd

ROOT = Path(__file__).resolve().parent.parent
src = sys.argv[1] if len(sys.argv) > 1 else "VA_precincts_2025_statewide_standardized.gpkg"
latest = sorted((ROOT / "data" / "snapshots").glob("*.json"))[-1]
keys = {f'{r["locality_code"]}-{r["precinct_code"]}' for r in json.loads(latest.read_text())["precincts"]}

g = gpd.read_file(src)
g["key"] = g.CountyFIPS.astype(str).str.zfill(3) + "-" + g.PrcnctFIPS.astype(str).str.lstrip("0").str.zfill(4)
v = g[g.key.isin(keys)].copy()
missing = keys - set(v.key)
if missing:
    print(f"warning: {len(missing)} VA-01 precincts have no boundary: {sorted(missing)[:10]}")
v["geometry"] = v.to_crs(3857).simplify(25).to_crs(4326).buffer(0)
v[["key", "geometry"]].to_file(ROOT / "site" / "precincts.geojson", driver="GeoJSON", COORDINATE_PRECISION=5)
print(f"wrote {len(v)} precinct shapes")
