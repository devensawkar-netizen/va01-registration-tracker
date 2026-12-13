"""Download the monthly 'Registrant Counts By District Type Congressional' report
from the Virginia Department of Elections registration-statistics pages.

Usage:
  python scripts/fetch.py            # fetch the latest month not yet on disk
  python scripts/fetch.py --backfill 2025   # fetch every month from Jan 2025 on

Files land in raw/ as  Congressional_YYYY-MM-01.(pdf|csv)
"""
import argparse, datetime as dt, re, sys, time
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE = "https://www.elections.virginia.gov"
INDEX = BASE + "/resultsreports/registration-statistics/{year}-registration-statistics/"
RAW = Path(__file__).resolve().parent.parent / "raw"
HEADERS = {"User-Agent": "VA01-registration-tracker (monthly, low volume)"}
# Report file names look like Daily_Registrant_Count_By_Congressional_2026_11_01_053302.pdf
NAME_RE = re.compile(r"Daily_Registrant_Count_By_Congressional_(\d{4})_(\d{2})_(\d{2})_\d{6}\.(pdf|csv)$", re.I)


def get(url, **kw):
    for attempt in range(3):
        try:
            r = requests.get(url, headers=HEADERS, timeout=60, **kw)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            if attempt == 2:
                print(f"  ! {url}: {e}", file=sys.stderr)
                return None
            time.sleep(5)


def links_from_index(year):
    """All congressional report links listed on a year's index page: {as_of_date: {ext: url}}."""
    r = get(INDEX.format(year=year))
    found = {}
    if not r:
        return found
    for a in BeautifulSoup(r.text, "html.parser").find_all("a", href=True):
        url = urljoin(BASE, a["href"])
        m = NAME_RE.search(url.split("?")[0])
        if m:
            y, mo, d, ext = m.groups()
            found.setdefault(f"{y}-{mo}-{d}", {})[ext.lower()] = url
    return found


def probe(as_of):
    """Fallback when the index page lags: the report is generated ~05:20-05:59 on the
    1st and filed under the previous month's folder. Probe that window politely."""
    y, m = as_of.year, as_of.month
    folder = (as_of - dt.timedelta(days=1))
    for hh in (5,):
        for mm in range(20, 60):
            for ss in range(60):
                stamp = f"{hh:02d}{mm:02d}{ss:02d}"
                url = (f"{BASE}/media/registration-statistics/{folder.year}/{folder.month:02d}/pdf/"
                       f"Daily_Registrant_Count_By_Congressional_{y}_{m:02d}_01_{stamp}.pdf")
                try:
                    r = requests.head(url, headers=HEADERS, timeout=20)
                except requests.RequestException:
                    continue
                if r.status_code == 200:
                    return {"pdf": url}
                time.sleep(0.15)
    return {}


def save(as_of_str, urls):
    if (RAW.parent / "data" / "snapshots" / f"{as_of_str}.json").exists():
        return  # already parsed in an earlier run
    for ext in ("csv", "pdf"):  # keep both when available; parser prefers CSV
        if ext in urls:
            dest = RAW / f"Congressional_{as_of_str}.{ext}"
            if dest.exists():
                continue
            r = get(urls[ext])
            if r and len(r.content) > 1000:
                dest.write_bytes(r.content)
                print(f"  saved {dest.name}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backfill", type=int, help="first year to backfill from")
    ap.add_argument("--no-probe", action="store_true")
    args = ap.parse_args()
    RAW.mkdir(exist_ok=True)

    today = dt.date.today()
    years = range(args.backfill, today.year + 1) if args.backfill else sorted({today.year, today.year - 1})
    listed = {}
    for y in years:
        listed.update(links_from_index(y))
        # January 1 reports sit on the previous year's page
        listed.update(links_from_index(y + 1) if y + 1 <= today.year else {})
    print(f"index pages list {len(listed)} congressional reports")

    for as_of, urls in sorted(listed.items()):
        if args.backfill or as_of >= f"{today.year - 1}-01-01":
            save(as_of, urls)

    # Make sure this month's report is present even if the index hasn't caught up.
    latest = today.replace(day=1).isoformat()
    have = any(RAW.glob(f"Congressional_{latest}.*")) or (RAW.parent / "data" / "snapshots" / f"{latest}.json").exists()
    if not have and latest not in listed and not args.no_probe:
        print(f"{latest} not listed yet; probing file server")
        urls = probe(today.replace(day=1))
        if urls:
            save(latest, urls)
        else:
            print(f"  {latest} report not found; site will show the previous month")


if __name__ == "__main__":
    main()
