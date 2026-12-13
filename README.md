# VA-01 Voter Registration Growth Tracker

A static site that tracks registered-voter counts in every VA-01 precinct, month by month, and flags fast-growing precincts.

**Source:** Virginia Department of Elections, monthly *Registrant Counts By District Type – Congressional* reports on its 2026 registration statistics page:
https://www.elections.virginia.gov/resultsreports/registration-statistics/2026-registration-statistics/

## How it works

1. **On the 15th of each month**, a GitHub Actions job runs `scripts/fetch.py`. It downloads that month's congressional report (the "as of the 1st" file). If the index page hasn't listed the file yet, it checks ELECT's file server directly.
2. `scripts/parse.py` keeps only the CON 01 precinct rows and writes `data/snapshots/YYYY-MM-01.json`. It cross-checks each locality's precinct sum against the report's own total and logs any mismatch.
3. `scripts/build_site.py` calculates 1-, 3- and 12-month change for the district, each locality (VA-01 portion only) and each precinct. It writes `site/data.json`.
4. The job commits the data and publishes `site/` to GitHub Pages.

## One-time setup

1. Go to **Settings → Pages** and set **Source** to **GitHub Actions**.
2. Go to **Actions → Monthly VA-01 update → Run workflow** and set `backfill_from` to `2025` (or earlier) to load history.

## Growth flag

A precinct is flagged when its 12-month growth is at least double the district rate and at least 2 points above it. It must also have started the period with 500 or more voters. You can change these thresholds in `build_site.py`.

## Caveats

- These are net counts. New registrations and move-ins are offset by removals and deaths.
- Purge cycles and post-election processing of same-day registrations can distort a single month.
- Precincts that are renumbered or redrawn start a new history.
- This uses only public aggregate counts. It does not use the purchased voter list, whose use is restricted under Va. Code § 24.2-405.
