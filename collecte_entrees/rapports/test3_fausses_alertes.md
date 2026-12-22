# Test 3: false alerts of the weekly report rules on real data (no injected error), 2026-11-12

## A. 'Unusual change' rule on new values

Each monthly or quarterly value since 2010-01 is judged as if it had just arrived, against the series' earlier changes only (robust z, median/MAD). Current vintage of 65 series (12068 values). The 25 series of the merchandise value nowcast bring about 5.5 new values per week.

| Threshold \|z\| ≥ | Share of values flagged, all series | Same, without Covid (2020-03 to 2021-06) | Nowcast series, without Covid | Correct values to check per week (nowcast series, without Covid) |
|---|---|---|---|---|
| 2 | 10.0% | 7.3% | 6.3% | 0.35 |
| 3 | 4.3% | 2.2% | 1.7% | 0.10 |
| 4 | 2.5% | 0.9% | 0.8% | 0.04 |
| 5 | 1.6% | 0.4% | 0.4% | 0.02 |
| 6 | 1.2% | 0.3% | 0.2% | 0.01 |

Series with the most flags at |z| ≥ 5 (without Covid): container_throughput_hong_kong_port 4.5%; total_air_freight_hong_kong_airport 3.8%; retail_trade_index_volume_japan 3.3%; export_volumes_eastern_europe_and_cis 3.3%; consumer_confidence_index_china 3.2%.

Check on first releases (ALFRED, 4 FRED series): share of values flagged at |z| ≥ 3 and ≥ 5, first release vs current vintage (without Covid).

| Series | First release ≥3 | Current ≥3 | First release ≥5 | Current ≥5 |
|---|---|---|---|---|
| AMTMVS | 0.0% | 0.0% | 0.0% | 0.0% |
| AMXDNO | 4.9% | 3.2% | 1.1% | 1.1% |
| BOPSEXP | 2.2% | 1.1% | 0.5% | 0.0% |
| RSXFS | 1.1% | 1.6% | 0.5% | 0.0% |

## B. Revision rules on every ALFRED release (4 FRED series, revisions of the last 24 months)

1058 releases with revisions (80 annual revisions). Without 2020-2021: 968.

| Rule | Releases flagged | Of which annual revisions | Flagged once the annual-revision calendar is known |
|---|---|---|---|
| Large revision ≥ 0.5 SD | 28% (270) | 58 | 22% (212) |
| Large revision ≥ 1 SD | 9% (89) | 32 | 6% (57) |
| Large revision ≥ 2 SD | 1% (14) | 8 | 1% (6) |
| Large revision ≥ 3 SD | 0% (3) | 2 | 0% (1) |
| Sign reversed | 6% (61) | 22 | 4% (39) |

## C. Trade-off: errors that matter caught vs correct values to check

Errors that matter: the 56 hidden errors of evaluation_classement_2026-11-10.csv with an impact ≥ 0.1 pp (discrete errors, 0.5 to 4 SD). Correct values to check per week: from part A (nowcast series, without Covid).

| Rule | Errors that matter caught | Correct values to check per week |
|---|---|---|
| Alert if \|z\| ≥ 2 | 55% | 0.35 |
| Alert if \|z\| ≥ 3 | 27% | 0.10 |
| Alert if \|z\| ≥ 4 | 11% | 0.04 |
| Alert if \|z\| ≥ 5 | 0% | 0.02 |
| Alert if \|z\| ≥ 6 | 0% | 0.01 |
| Check the top 3 by \|z\| each week | 84% | about 3 (fixed budget) |
| Check the top 3 by stake each week | 82% | about 3 (fixed budget) |
| Check the top 5 by \|z\| each week | 93% | about 5 (fixed budget) |
| Check the top 5 by stake each week | 89% | about 5 (fixed budget) |

Note: the hidden errors come from one calm week (20 items); a fixed budget of checks costs the same every week.
