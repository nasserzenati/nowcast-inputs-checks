# Injected errors, replica of the merchandise value nowcast, data as of 2026-11-10

Seeds: 1, 2, 3. Baseline nowcasts (no error): 2026Q3 4.18; 2026Q4 3.04. Spread across seeds (SD): {'nowcast_2026Q3': 0.07, 'nowcast_2026Q4': 0.11}.

| Series | Error | Period | Impact 2026Q3 (mean, min to max) | Impact 2026Q4 (mean, min to max) | Robust z | Flagged as new value | Flagged as revision |
|---|---|---|---|---|---|---|
| merchandise_exports_india | scale x10 | 2026-09 | +0.55 (-0.04 to +0.98) | +3.92 (+3.04 to +4.45) | 135.0 | scale + unusual (z=+135.0) | large revision (138.3 SD) + sign reversed |
| merchandise_exports_india | frozen 3 periods | 2026-09 | -0.65 (-0.67 to -0.62) | -0.22 (-0.24 to -0.21) | -0.1 | repeated | large revision (1.8 SD) |
| merchandise_exports_india | revision +3 SD | 2026-09 | +0.29 (+0.26 to +0.32) | +0.75 (+0.71 to +0.78) | 2.3 | none | large revision (3.1 SD) + sign reversed |
| merchandise_exports_india | sign flipped | 2026-09 | +0.12 (+0.10 to +0.13) | +0.29 (+0.27 to +0.30) | 0.4 | none | large revision (1.2 SD) + sign reversed |
| merchandise_exports_south_korea | scale x10 | 2026-09 | +1.07 (+0.44 to +1.54) | +9.79 (+8.80 to +10.45) | 230.5 | scale + unusual (z=+230.5) | large revision (226.7 SD) |
| merchandise_exports_south_korea | frozen 3 periods | 2026-09 | -0.11 (-0.15 to -0.09) | -0.61 (-0.62 to -0.60) | -0.1 | repeated | large revision (3.5 SD) |
| merchandise_exports_south_korea | revision +3 SD | 2026-09 | +0.12 (+0.10 to +0.15) | +0.50 (+0.49 to +0.52) | 6.4 | unusual (z=+6.4) | large revision (3.0 SD) |
| merchandise_exports_south_korea | sign flipped | 2026-09 | -0.32 (-0.38 to -0.27) | -1.15 (-1.18 to -1.14) | -3.7 | none | large revision (7.0 SD) + sign reversed |
| merchandise_exports_united_kingdom | scale x10 | 2026-08 | +3.83 (+3.74 to +3.91) | +5.98 (+5.33 to +6.37) | 243.5 | scale + unusual (z=+243.5) | large revision (243.2 SD) |
| merchandise_exports_united_kingdom | frozen 3 periods | 2026-08 | +0.25 (+0.19 to +0.33) | -0.07 (-0.13 to +0.04) | -0.1 | repeated | large revision (2.6 SD) |
| merchandise_exports_united_kingdom | revision +3 SD | 2026-08 | +0.42 (+0.41 to +0.43) | +0.34 (+0.33 to +0.35) | 2.9 | none | large revision (3.0 SD) |
| merchandise_exports_united_kingdom | sign flipped | 2026-08 | +0.00 (+0.00 to +0.00) | +0.00 (+0.00 to +0.00) | -0.1 | none | none |
| export_volumes_eastern_europe_and_cis | scale x10 | 2026-08 | +1.03 (-1.20 to +2.72) | +9.72 (+7.46 to +12.08) | 415.0 | scale + unusual (z=+415.0) | large revision (414.9 SD) + sign reversed |
| export_volumes_eastern_europe_and_cis | frozen 3 periods | 2026-08 | -0.14 (-0.20 to -0.04) | +0.14 (+0.11 to +0.19) | -0.2 | repeated | large revision (3.6 SD) |
| export_volumes_eastern_europe_and_cis | revision +3 SD | 2026-08 | +0.07 (+0.05 to +0.09) | +0.09 (+0.06 to +0.10) | 0.5 | none | large revision (3.0 SD) + sign reversed |
| export_volumes_eastern_europe_and_cis | sign flipped | 2026-08 | +0.11 (+0.09 to +0.14) | +0.14 (+0.10 to +0.17) | 2.2 | none | large revision (4.7 SD) + sign reversed |
| industrial_production_index_south_korea | scale x10 | 2026-09 | -4.27 (-5.19 to -3.48) | -6.00 (-7.97 to -3.63) | 439.5 | scale + unusual (z=+439.5) | large revision (434.0 SD) |
| industrial_production_index_south_korea | frozen 3 periods | 2026-09 | +0.04 (+0.03 to +0.05) | +0.11 (+0.09 to +0.13) | -0.2 | repeated | large revision (4.3 SD) |
| industrial_production_index_south_korea | revision +3 SD | 2026-09 | -0.08 (-0.10 to -0.06) | -0.09 (-0.10 to -0.06) | 7.2 | unusual (z=+7.2) | large revision (3.0 SD) |
| industrial_production_index_south_korea | sign flipped | 2026-09 | +0.24 (+0.18 to +0.29) | +0.30 (+0.22 to +0.35) | -4.5 | none | large revision (8.7 SD) + sign reversed |
