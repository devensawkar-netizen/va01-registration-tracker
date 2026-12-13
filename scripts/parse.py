"""Turn raw congressional reports into per-precinct snapshots for one district.

Writes data/snapshots/YYYY-MM-01.json:
  {"as_of": "...", "district": "CON 01", "precincts": [
      {"locality_code","locality","precinct_code","precinct","active","inactive","total"}]}
"""
import csv, io, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW, SNAP = ROOT / "raw", ROOT / "data" / "snapshots"
DISTRICT = "CON 01"

NUM = re.compile(r"^\d{1,3}(?:,\d{3})*$|^\d+$")
LOCALITY = re.compile(r"Locality:\s*(\d{3})\s*-?\s*(.+?)\s*$")
DIST = re.compile(r"^CON\s*0?(\d{1,2})\b")
PRECINCT = re.compile(r"^(\d{4})\s+(.*)$")
LOC_TOTAL = re.compile(r"# of Voters:\s*([\d,]+)\s+([\d,]+)\s+([\d,]+)")


def n(tok):
    return int(tok.replace(",", ""))


def split_row(rest):
    """'304 - WINFREES STORE 2,905 73 2,978 42 3' -> (name, active, inactive, total).
    Precinct names can end in numbers ('PRECINCT 11'), so find the split where
    active + inactive == all instead of trusting a regex."""
    toks = rest.replace("|", " ").split()
    for i in range(1, len(toks) - 2):
        a, b, c = toks[i:i + 3]
        if NUM.match(a) and NUM.match(b) and NUM.match(c) and n(a) + n(b) == n(c):
            return " ".join(toks[:i]), n(a), n(b), n(c)
    return None


def parse_pdf(path):
    import pdfplumber
    rows, warnings = [], []
    district = locality = None
    loc_sum = {}
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for line in (page.extract_text() or "").splitlines():
                line = line.strip()
                if m := DIST.match(line):
                    district = f"CON {int(m.group(1)):02d}"
                elif m := LOCALITY.search(line):
                    locality = (m.group(1), m.group(2).title())
                elif district == DISTRICT and locality and (m := LOC_TOTAL.search(line)):
                    expected = n(m.group(3))
                    got = loc_sum.get(locality[0], 0)
                    if got != expected:
                        warnings.append(f"{locality[1]}: precincts sum {got:,} vs report {expected:,}")
                elif district == DISTRICT and locality and (m := PRECINCT.match(line)):
                    parsed = split_row(m.group(2))
                    if parsed:
                        name, act, inact, tot = parsed
                        rows.append(dict(locality_code=locality[0], locality=locality[1],
                                         precinct_code=m.group(1), precinct=name.title(),
                                         active=act, inactive=inact, total=tot))
                        loc_sum[locality[0]] = loc_sum.get(locality[0], 0) + tot
    return rows, warnings


def parse_csv(path):
    """Best effort: ELECT's CSV columns aren't documented, so match headers by name.
    Returns None if the layout isn't recognised (the PDF is used instead)."""
    text = path.read_bytes().decode("utf-8-sig", errors="replace")
    reader = list(csv.reader(io.StringIO(text)))
    for h, header in enumerate(reader[:20]):
        low = [c.strip().lower() for c in header]
        def col(*keys):
            return next((i for i, c in enumerate(low) if all(k in c for k in keys)), None)
        pc = col("precinct", "no")
        if pc is None:
            pc = col("precinct", "code")
        pn, ina = col("precinct", "name"), col("inactive")
        act = next((i for i, c in enumerate(low) if "active" in c and "inactive" not in c), None)
        loc, dist = col("locality"), col("district") if col("district") is not None else col("con")
        if None in (pc, pn, act, ina, loc, dist):
            continue
        rows = []
        for r in reader[h + 1:]:
            if len(r) <= max(pc, pn, act, ina, loc, dist):
                continue
            dm = re.search(r"(\d{1,2})\s*$", r[dist])
            if not dm or f"CON {int(dm.group(1)):02d}" != DISTRICT:
                continue
            lm = re.match(r"\s*(?:Locality:\s*)?(\d{3})\s*-?\s*(.*)", r[loc])
            try:
                a, i = n(r[act].strip() or "0"), n(r[ina].strip() or "0")
            except ValueError:
                continue
            rows.append(dict(locality_code=lm.group(1) if lm else r[loc], locality=(lm.group(2) if lm else r[loc]).title(),
                             precinct_code=r[pc].strip().zfill(4), precinct=r[pn].strip().title(),
                             active=a, inactive=i, total=a + i))
        return rows or None
    return None


def main():
    SNAP.mkdir(parents=True, exist_ok=True)
    dates = sorted({p.stem.split("_")[1] for p in RAW.glob("Congressional_*.*")})
    for as_of in dates:
        out = SNAP / f"{as_of}.json"
        if out.exists():
            continue
        rows, warnings = None, []
        if (c := RAW / f"Congressional_{as_of}.csv").exists():
            rows = parse_csv(c)
        if not rows and (p := RAW / f"Congressional_{as_of}.pdf").exists():
            rows, warnings = parse_pdf(p)
        if not rows:
            print(f"! {as_of}: no {DISTRICT} rows parsed", file=sys.stderr)
            continue
        for w in warnings:
            print(f"  warning {as_of}: {w}", file=sys.stderr)
        out.write_text(json.dumps({"as_of": as_of, "district": DISTRICT, "precincts": rows}, indent=0))
        print(f"{as_of}: {len(rows)} precincts, {sum(r['total'] for r in rows):,} voters")


if __name__ == "__main__":
    main()
