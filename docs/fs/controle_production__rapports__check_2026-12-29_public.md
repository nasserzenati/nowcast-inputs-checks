# Nowcast input checks – database of 2026-12-29 (public collection)

Compared with the database of 2026-12-22. 65 input series used by the 5 models.

- Download log: 0 of 65 catalogue series not updated this week.
- Nothing from the 45 checks.

## Resolved or closed since the last run (4 alerts)

| Series | Check | Since | Status |
|---|---|---|---|
| ipi_it | release later than usual | 2026-12-15 | resolved |
| ipi_mx | release later than usual | 2026-12-15 | resolved |
| rti_vol_ca | release later than usual | 2026-12-22 | resolved |
| rti_vol_uk | release later than usual | 2026-12-22 | resolved |

## Corrected copy
- No automatic correction this week: no copy written.

## Checking list: the 5 items most likely to move the nowcasts
Every new value and revised history of the week, whatever the thresholds, ranked by size (robust z or typical changes) x weight of the series in the nowcasts' weekly news. Things to look at, not alerts.

| Rank | Series | Item | Detail | Weight (%) | Alert |
|---|---|---|---|---|---|
| 1 | Export volumes, Africa and Middle East (x_vol_afr) | new value 2026-10 | change +0.0519, robust z +2.2 | 67.4 |  |
| 2 | Export volumes, Africa and Middle East (x_vol_afr) | revisions (321 values) | largest 2026-09: +0.031 | 67.4 |  |
| 3 | Export volumes, emerging Asia (x_vol_ema) | revisions (321 values) | largest 2026-09: +0.0359 | 22.2 |  |
| 4 | Unit value of exports, World (x_uv_world) | revisions (321 values) | largest 2026-09: -0.00555 | 33.9 |  |
| 5 | Industrial production index, Germany (ipi_de) | new value 2026-10 | change -0.0302, robust z -1.8 | 8.8 |  |

## Observation: Isolation Forest (not alerts)
Under test (IN-41): new values that an Isolation Forest finds unusual and the rules did not flag. Recorded to decide whether it should become a check; nothing to do this week.
- not enough history to train the forest (127 values, 200 needed)

Backup sources are documented in the data dictionary; they never replace the production inputs.
