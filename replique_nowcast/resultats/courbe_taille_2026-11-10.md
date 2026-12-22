# Error size vs detection vs impact, replica of the merchandise value nowcast, data as of 2026-11-10

Error = latest change shifted by k robust SD of the series. Seeds: 1, 2. An impact counts when it reaches 0.1 pp on at least one quarter (spread across seeds without error: {'nowcast_2026Q3': 0.07, 'nowcast_2026Q4': 0.11}).

- Cases: 50. Impact counts: 30. Flagged as new value: 11. Flagged as revision: 32.
- **Blind spot** (impact counts, not flagged as new value): 23 of 30.

| Series | k | Change: true -> wrong | Robust z | Impact 2026Q3 | Impact 2026Q4 | Flagged as new value | Flagged as revision |
|---|---|---|---|---|---|---|---|
| merchandise_exports_india | -5 | -3.66 -> -35.62 | -5.7 | -0.58 | -1.27 | unusual (z=-5.7) | large revision (5.1 SD) |
| merchandise_exports_india | -3 | -3.66 -> -22.83 | -3.7 | -0.33 | -0.76 | none | large revision (3.1 SD) |
| merchandise_exports_india | -2 | -3.66 -> -16.44 | -2.7 | -0.22 | -0.50 | none | large revision (2.0 SD) |
| merchandise_exports_india | -1 | -3.66 -> -10.05 | -1.7 | -0.10 | -0.25 | none | large revision (1.0 SD) |
| merchandise_exports_india | -0.5 | -3.66 -> -6.86 | -1.2 | -0.05 | -0.12 | none | none |
| merchandise_exports_india | +0.5 | -3.66 -> -0.46 | -0.2 | +0.05 | +0.12 | none | none |
| merchandise_exports_india | +1 | -3.66 -> 2.73 | 0.3 | +0.10 | +0.25 | none | large revision (1.0 SD) + sign reversed |
| merchandise_exports_india | +2 | -3.66 -> 9.12 | 1.3 | +0.19 | +0.49 | none | large revision (2.0 SD) + sign reversed |
| merchandise_exports_india | +3 | -3.66 -> 15.52 | 2.3 | +0.28 | +0.73 | none | large revision (3.1 SD) + sign reversed |
| merchandise_exports_india | +5 | -3.66 -> 28.30 | 4.3 | +0.44 | +1.19 | none | large revision (5.1 SD) + sign reversed |
| merchandise_exports_south_korea | -5 | 16.18 -> -6.84 | -1.6 | -0.20 | -0.82 | none | large revision (5.0 SD) + sign reversed |
| merchandise_exports_south_korea | -3 | 16.18 -> 2.37 | 0.4 | -0.12 | -0.49 | none | large revision (3.0 SD) |
| merchandise_exports_south_korea | -2 | 16.18 -> 6.98 | 1.4 | -0.08 | -0.33 | none | large revision (2.0 SD) |
| merchandise_exports_south_korea | -1 | 16.18 -> 11.58 | 2.4 | -0.04 | -0.17 | none | none |
| merchandise_exports_south_korea | -0.5 | 16.18 -> 13.88 | 2.9 | -0.02 | -0.08 | none | none |
| merchandise_exports_south_korea | +0.5 | 16.18 -> 18.49 | 3.9 | +0.02 | +0.08 | none | none |
| merchandise_exports_south_korea | +1 | 16.18 -> 20.79 | 4.4 | +0.04 | +0.16 | none | none |
| merchandise_exports_south_korea | +2 | 16.18 -> 25.39 | 5.4 | +0.07 | +0.33 | unusual (z=+5.4) | large revision (2.0 SD) |
| merchandise_exports_south_korea | +3 | 16.18 -> 30.00 | 6.4 | +0.11 | +0.49 | unusual (z=+6.4) | large revision (3.0 SD) |
| merchandise_exports_south_korea | +5 | 16.18 -> 39.20 | 8.4 | +0.18 | +0.82 | unusual (z=+8.4) | large revision (5.0 SD) |
| merchandise_exports_united_kingdom | -5 | -0.06 -> -18.52 | -5.1 | -0.75 | -0.59 | unusual (z=-5.1) | large revision (5.0 SD) |
| merchandise_exports_united_kingdom | -3 | -0.06 -> -11.14 | -3.1 | -0.44 | -0.35 | none | large revision (3.0 SD) |
| merchandise_exports_united_kingdom | -2 | -0.06 -> -7.44 | -2.1 | -0.29 | -0.23 | none | large revision (2.0 SD) |
| merchandise_exports_united_kingdom | -1 | -0.06 -> -3.75 | -1.1 | -0.14 | -0.12 | none | none |
| merchandise_exports_united_kingdom | -0.5 | -0.06 -> -1.91 | -0.6 | -0.07 | -0.06 | none | none |
| merchandise_exports_united_kingdom | +0.5 | -0.06 -> 1.79 | 0.4 | +0.07 | +0.06 | none | none |
| merchandise_exports_united_kingdom | +1 | -0.06 -> 3.63 | 0.9 | +0.14 | +0.12 | none | none |
| merchandise_exports_united_kingdom | +2 | -0.06 -> 7.33 | 1.9 | +0.28 | +0.23 | none | large revision (2.0 SD) |
| merchandise_exports_united_kingdom | +3 | -0.06 -> 11.02 | 2.9 | +0.41 | +0.35 | none | large revision (3.0 SD) |
| merchandise_exports_united_kingdom | +5 | -0.06 -> 18.40 | 4.9 | +0.67 | +0.57 | none | large revision (5.0 SD) |
| export_volumes_eastern_europe_and_cis | -5 | -4.87 -> -15.12 | -7.5 | -0.10 | -0.16 | unusual (z=-7.5) | large revision (5.0 SD) |
| export_volumes_eastern_europe_and_cis | -3 | -4.87 -> -11.02 | -5.5 | -0.06 | -0.10 | unusual (z=-5.5) | large revision (3.0 SD) |
| export_volumes_eastern_europe_and_cis | -2 | -4.87 -> -8.97 | -4.5 | -0.04 | -0.07 | none | large revision (2.0 SD) |
| export_volumes_eastern_europe_and_cis | -1 | -4.87 -> -6.92 | -3.5 | -0.02 | -0.03 | none | none |
| export_volumes_eastern_europe_and_cis | -0.5 | -4.87 -> -5.89 | -3.0 | -0.01 | -0.02 | none | none |
| export_volumes_eastern_europe_and_cis | +0.5 | -4.87 -> -3.84 | -2.0 | +0.01 | +0.02 | none | none |
| export_volumes_eastern_europe_and_cis | +1 | -4.87 -> -2.81 | -1.5 | +0.02 | +0.03 | none | none |
| export_volumes_eastern_europe_and_cis | +2 | -4.87 -> -0.77 | -0.5 | +0.04 | +0.07 | none | large revision (2.0 SD) |
| export_volumes_eastern_europe_and_cis | +3 | -4.87 -> 1.29 | 0.5 | +0.06 | +0.10 | none | large revision (3.0 SD) + sign reversed |
| export_volumes_eastern_europe_and_cis | +5 | -4.87 -> 5.39 | 2.5 | +0.10 | +0.17 | none | large revision (5.0 SD) + sign reversed |
| industrial_production_index_south_korea | -5 | 9.89 -> -1.47 | -0.8 | +0.13 | +0.15 | none | large revision (5.0 SD) + sign reversed |
| industrial_production_index_south_korea | -3 | 9.89 -> 3.07 | 1.2 | +0.08 | +0.09 | none | large revision (3.0 SD) |
| industrial_production_index_south_korea | -2 | 9.89 -> 5.34 | 2.2 | +0.05 | +0.06 | none | large revision (2.0 SD) |
| industrial_production_index_south_korea | -1 | 9.89 -> 7.62 | 3.2 | +0.03 | +0.03 | none | none |
| industrial_production_index_south_korea | -0.5 | 9.89 -> 8.75 | 3.7 | +0.01 | +0.01 | none | none |
| industrial_production_index_south_korea | +0.5 | 9.89 -> 11.03 | 4.7 | -0.01 | -0.01 | none | none |
| industrial_production_index_south_korea | +1 | 9.89 -> 12.16 | 5.2 | -0.03 | -0.03 | unusual (z=+5.2) | none |
| industrial_production_index_south_korea | +2 | 9.89 -> 14.43 | 6.2 | -0.05 | -0.05 | unusual (z=+6.2) | large revision (2.0 SD) |
| industrial_production_index_south_korea | +3 | 9.89 -> 16.70 | 7.2 | -0.08 | -0.08 | unusual (z=+7.2) | large revision (3.0 SD) |
| industrial_production_index_south_korea | +5 | 9.89 -> 21.25 | 9.2 | -0.14 | -0.13 | unusual (z=+9.2) | large revision (5.0 SD) |

Smallest |k| whose impact counts, and smallest |k| flagged as new value, by series:

| Series | Impact counts from | Flagged as new value from |
|---|---|---|
| merchandise_exports_india | 0.5 SD | 5 SD |
| merchandise_exports_south_korea | 1 SD | 2 SD |
| merchandise_exports_united_kingdom | 1 SD | 5 SD |
| export_volumes_eastern_europe_and_cis | 5 SD | 3 SD |
| industrial_production_index_south_korea | 5 SD | 1 SD |
