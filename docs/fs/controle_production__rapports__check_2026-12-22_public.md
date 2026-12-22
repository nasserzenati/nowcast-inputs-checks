# Nowcast input checks – database of 2026-12-22 (public collection)

Compared with the database of 2026-12-15. 65 input series used by the 5 models.

- Download log: 0 of 65 catalogue series not updated this week.
- Database missing: 0 series
- Database incomplete: 0 series
- No new database: 0 series
- File missing: 0 series
- File unreadable: 0 series
- Log missing: 0 series
- Nothing new this week: 0 series
- Log not from this week: 0 series
- Duplicated dates: 0 series
- Unreadable dates: 0 series
- Download failure: 0 series
- Late data: 0 series
- Probably discontinued: 0 series
- Related series disagree: 0 series
- Release later than usual: 4 series
- Silent in the nowcasts: 0 series
- Series empty: 0 series
- Non-numeric value: 0 series
- Value dated in the future: 0 series
- Impossible value: 0 series
- Latest month went back: 0 series
- Values removed from the history: 0 series
- Values added to the history: 0 series
- Duplicated column: 0 series
- Review log row not applied: 0 series
- Frequency mismatch: 0 series
- Catalogue changed: 0 series
- Duplicated catalogue code: 0 series
- Group partly updated: 0 series
- Group back to an older version: 0 series
- Missing from the log: 0 series
- Transformed data rescaled: 0 series
- Rows lost: 0 series
- Transformed data inconsistent: 0 series
- Seasonal adjustment not applied: 0 series
- Check could not run: 0 series
- Possible scale error: 0 series
- Unusual new value: 0 series
- Repeated value: 0 series
- History rescaled: 0 series
- Large revision: 0 series
- Sign of change reversed: 0 series
- Annual revision: 0 series

## New this week (2 series)

| Priority | Series | Checks | Since | Detail |
|---|---|---|---|---|
| For information | Retail trade index, volume, United Kingdom (rti_vol_uk) | release later than usual | 2026-12-22 | 2026-11 announced for 18.12.2026 by ons.gov.uk, not in the database (4 days later); production reads oecd, which may republish later |
| For information | Retail trade index, volume, Canada (rti_vol_ca) | release later than usual | 2026-12-22 | 2026-10 announced for 18.12.2026 by www150.statcan.gc.ca, not in the database (4 days later); production reads oecd, which may republish later |

## Confirmed by the review, not resolved yet (2 series)

| Priority | Series | Checks | Since | Detail |
|---|---|---|---|---|
| For information | Industrial production index, Italy (ipi_it) | release later than usual | 2026-12-15 | 2026-10 announced for 11.12.2026 by istat.it, not in the database (11 days later); production reads oecd, which may republish later |
| For information | Industrial production index, Mexico (ipi_mx) | release later than usual | 2026-12-15 | 2026-10 announced for 11.12.2026 by inegi.org.mx, not in the database (11 days later); production reads oecd, which may republish later |

## Resolved or closed since the last run (1 alerts)

| Series | Check | Since | Status |
|---|---|---|---|
| x_kr | release later than usual | 2026-12-08 | closed after review |

## Corrected copy
- No automatic correction this week: no copy written.

## Checking list: the 5 items most likely to move the nowcasts
Every new value and revised history of the week, whatever the thresholds, ranked by size (robust z or typical changes) x weight of the series in the nowcasts' weekly news. Things to look at, not alerts.

| Rank | Series | Item | Detail | Weight (%) | Alert |
|---|---|---|---|---|---|
| 1 | Merchandise exports, Singapore (x_sg) | new value 2026-11 | change over 12 months +0.508, robust z +3.1 | 18.7 |  |
| 2 | Merchandise exports, South Korea (x_kr) | new value 2026-11 | change +0.0532, robust z +1.1 | 16.5 |  |
| 3 | Merchandise exports, Netherlands (x_nl) | new value 2026-10 | change -0.0354, robust z -1.9 | 2.0 |  |
| 4 | Merchandise exports, Japan (x_jp) | new value 2026-11 | change -0.0288, robust z -1.0 | 1.2 |  |
| 5 | Merchandise exports, Netherlands (x_nl) | revisions (295 values) | largest 2023-03: +0.0155 | 2.0 |  |

## Observation: Isolation Forest (not alerts)
Under test (IN-41): new values that an Isolation Forest finds unusual and the rules did not flag. Recorded to decide whether it should become a check; nothing to do this week.
- not enough history to train the forest (115 values, 200 needed)

Backup sources are documented in the data dictionary; they never replace the production inputs.
