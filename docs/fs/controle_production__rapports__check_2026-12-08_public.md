# Nowcast input checks – database of 2026-12-08 (public collection)

Compared with the database of 2026-12-01. 65 input series used by the 5 models.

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
- Release later than usual: 1 series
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
- Annual revision: 1 series

## New this week (2 series)

| Priority | Series | Checks | Since | Detail |
|---|---|---|---|---|
| For information | Merchandise exports, South Korea (x_kr) | release later than usual | 2026-12-08 | 2026-11 announced for 01.12.2026 by koreatimes.co.kr, not in the database (7 days later); production reads oecd, which may republish later |
| For information | GDP volume incl. forecasts, United Kingdom (fc_gdp_uk) | annual revision | 2026-12-08 | 112 of 112 past values revised, largest 2026-09: +0.0568 (15 typical changes); usual annual revision month for this series (sources/revisions_annuelles.csv) |

## Resolved or closed since the last run (2 alerts)

| Series | Check | Since | Status |
|---|---|---|---|
| x_vol_cis | unusual new value | 2026-12-01 | closed after review |
| x_servs_ez | late data | 2026-11-03 | resolved |

## Corrected copy
- No automatic correction this week: no copy written.

## Checking list: the 5 items most likely to move the nowcasts
Every new value and revised history of the week, whatever the thresholds, ranked by size (robust z or typical changes) x weight of the series in the nowcasts' weekly news. Things to look at, not alerts.

| Rank | Series | Item | Detail | Weight (%) | Alert |
|---|---|---|---|---|---|
| 1 | Industrial production index, Japan (ipi_jp) | new value 2026-10 | change -0.0163, robust z -1.0 | 42.1 |  |
| 2 | Industrial production index, South Korea (ipi_kr) | new value 2026-10 | change -0.0373, robust z -1.6 | 7.0 |  |
| 3 | Industrial production index, Japan (ipi_jp) | revisions (1 values) | largest 2026-09: -0.00192 | 42.1 |  |
| 4 | GDP volume incl. forecasts, United Kingdom (fc_gdp_uk) | revisions (112 values) | largest 2026-09: +0.0568 | 0.0 | annual revision |
| 5 | Business confidence index, United Kingdom (bci_uk) | new value 2026-11 | change +0.00739, robust z +2.0 | 1.9 |  |

## Observation: Isolation Forest (not alerts)
Under test (IN-41): new values that an Isolation Forest finds unusual and the rules did not flag. Recorded to decide whether it should become a check; nothing to do this week.
- not enough history to train the forest (84 values, 200 needed)

Backup sources are documented in the data dictionary; they never replace the production inputs.
