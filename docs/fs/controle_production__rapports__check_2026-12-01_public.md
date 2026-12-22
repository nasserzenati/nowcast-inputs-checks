# Nowcast input checks – database of 2026-12-01 (public collection)

Compared with the database of 2026-11-24. 65 input series used by the 5 models.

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
- Late data: 1 series
- Release later than usual: 0 series
- Silent in the nowcasts: 0 series
- Series empty: 0 series
- Non-numeric value: 0 series
- Value dated in the future: 0 series
- Impossible value: 0 series
- Latest month went back: 0 series
- Values removed from the history: 0 series
- Frequency mismatch: 0 series
- Catalogue changed: 0 series
- Duplicated catalogue code: 0 series
- Group partly updated: 0 series
- Group back to an older version: 0 series
- Missing from the log: 0 series
- Transformed data rescaled: 0 series
- Rows lost: 0 series
- Check could not run: 0 series
- Possible scale error: 0 series
- Unusual new value: 1 series
- Repeated value: 0 series
- History rescaled: 0 series
- Large revision: 1 series
- Sign of change reversed: 0 series
- Annual revision: 0 series

## To check first

| Series | Models | Checks | Detail |
|---|---|---|---|
| Exports of services, Euro Area (EZ19) (x_servs_ez) | not_in_published_nowcasts | late data | latest month 2025-12, 9 months behind its usual lag; late since 2026-10-27 |

## To check

| Series | Models | Checks | Detail |
|---|---|---|---|
| Export volumes, Eastern Europe and CIS (x_vol_cis) | merch_val | unusual new value | 2026-09: change -0.145, robust z -5.5 |

## For information

| Series | Models | Checks | Detail |
|---|---|---|---|
| Export volumes, Africa and Middle East (x_vol_afr) | serv | large revision | 17 of 320 past values revised, largest 2008-07: +0.071 (4 typical changes) |

## Proposed values (a person decides; nothing is replaced)
For each flagged value, a value that could be used instead, on the same base (raw or adjusted). Method: keep (the source has the same value within half a typical change), scale (undo a scale error: the only method tested against genuine errors), source (the value at the source, from the public collection), last_week (the value before this week's revision), trend (rough estimate from the series' recent changes). Gap: flagged value vs proposal (vs the source for keep), in typical changes of the series.

| Series | Month | Check | Base | Value | Proposed | Method | Confidence | Gap | At the source |
|---|---|---|---|---|---|---|---|---|---|
| Export volumes, Eastern Europe and CIS (x_vol_cis) | 2026-09 | unusual new value | adjusted | 90.1264 | 106.103 | trend | rough estimate (for the nowcast, no better than leaving the value empty) | 5.6 |  |
| Export volumes, Africa and Middle East (x_vol_afr) | 2008-07 | large revision | adjusted | 143.615 | 134.096 | last_week | undoes the revision: check first whether the source revised | 1.3 |  |

## Checking list: the 5 items most likely to move the nowcasts
Every new value and revised history of the week, whatever the thresholds, ranked by size (robust z or typical changes) x weight of the series in the nowcasts' weekly news. Things to look at, not alerts.

| Rank | Series | Item | Detail | Weight (%) | Alert |
|---|---|---|---|---|---|
| 1 | Export volumes, Africa and Middle East (x_vol_afr) | new value 2026-09 | change +0.0852, robust z +4.1 | 72.6 |  |
| 2 | Export volumes, Africa and Middle East (x_vol_afr) | revisions (320 values) | largest 2008-07: +0.071 | 72.6 | large revision |
| 3 | Export volumes, Eastern Europe and CIS (x_vol_cis) | new value 2026-09 | change -0.145, robust z -5.5 | 13.6 | unusual new value |
| 4 | Merchandise exports, India (x_in) | new value 2026-10 | change +0.162, robust z +2.5 | 18.3 |  |
| 5 | Unit value of exports, World (x_uv_world) | new value 2026-09 | change +0.012, robust z +0.9 | 33.9 |  |

## Observation: Isolation Forest (not alerts)
Under test (IN-41): new values that an Isolation Forest finds unusual and the rules did not flag. Recorded to decide whether it should become a check; nothing to do this week.
- not enough history to train the forest (61 values, 200 needed)

Backup sources are documented in the data dictionary; they never replace the production inputs.
