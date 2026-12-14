# Impact of an input error without retraining, replica of the merchandise value nowcast, data as of 2026-11-10

## 1. Fast impact (no retraining) vs impact measured with retraining

40 comparisons (series x size x seed).

| Quarter | Correlation | Largest gap (pp) | Mean gap (pp) |
|---|---|---|---|
| 2026Q3 | 1.0000 | 0.001 | 0.000 |
| 2026Q4 | 1.0000 | 0.001 | 0.000 |

Training data changed by the error (STL two-sided adjustment): 12 of 120 runs.

## 2. Sensitivity of every input series

Sensitivity = nowcast change (pp) for an error of one robust SD in the latest change of the series (mean of seeds 1, 2). 'One SD' is given in the series' own unit (points of monthly growth in %, or points of difference).

Rank correlation between published weight and sensitivity: 0.55.

| Series | Published weight (pp) | One SD = | Sensitivity 2026Q3 (pp per SD) | Sensitivity 2026Q4 (pp per SD) | 2026Q3 per point | 2026Q4 per point |
|---|---|---|---|---|---|---|
| merchandise_exports_india | 2.72 | 6.39 % | +0.103 | +0.249 | +0.0160 | +0.0389 |
| merchandise_exports_netherlands | 0.21 | 2.77 % | +0.161 | +0.244 | +0.0581 | +0.0882 |
| merchandise_exports_canada | 0.73 | 3.33 % | +0.075 | +0.216 | +0.0227 | +0.0648 |
| unit_value_of_exports_world | 0.04 | 1.30 % | +0.130 | +0.200 | +0.1001 | +0.1542 |
| merchandise_exports_japan | 0.17 | 3.26 % | +0.098 | +0.170 | +0.0302 | +0.0522 |
| merchandise_exports_south_korea | 1.95 | 4.60 % | +0.038 | +0.165 | +0.0083 | +0.0358 |
| merchandise_exports_united_states | 0.61 | 2.29 % | +0.052 | +0.148 | +0.0228 | +0.0648 |
| merchandise_exports_united_kingdom | 1.08 | 3.69 % | +0.142 | +0.117 | +0.0385 | +0.0316 |
| merchandise_exports_oecd | 0.27 | 1.80 % | +0.124 | +0.142 | +0.0685 | +0.0786 |
| industrial_production_index_brazil | 0.39 | 6.26 % | +0.093 | +0.127 | +0.0149 | +0.0203 |
| exports_of_services_france | 0.31 | 10.32 % | +0.120 | -0.066 | +0.0117 | -0.0064 |
| export_volumes_japan | 0.10 | 2.53 % | -0.015 | -0.067 | -0.0061 | -0.0264 |
| manufacturers_shipments_united_states | 0.16 | 1.06 % | +0.012 | +0.066 | +0.0117 | +0.0623 |
| manufacturers_new_orders_united_states | 0.20 | 1.70 % | +0.031 | +0.065 | +0.0181 | +0.0386 |
| export_volumes_eastern_europe_and_cis | 1.07 | 2.05 % | +0.020 | +0.033 | +0.0098 | +0.0160 |
| export_volumes_world | 0.11 | 1.09 % | +0.018 | +0.030 | +0.0170 | +0.0273 |
| manufacturing_export_order_books_netherlands | 0.03 | 1.63 pts | +0.000 | +0.028 | +0.0000 | +0.0172 |
| industrial_production_index_south_korea | 0.91 | 2.27 % | -0.027 | -0.028 | -0.0120 | -0.0122 |
| export_volumes_emerging_asia | 0.21 | 3.03 % | +0.027 | +0.027 | +0.0089 | +0.0090 |
| merchandise_exports_singapore | 0.23 | 7.62 % | -0.027 | -0.012 | -0.0036 | -0.0015 |
| manufacturing_business_activity_confidence_indicator_germany | 0.15 | 1.93 pts | +0.000 | -0.025 | +0.0000 | -0.0129 |
| total_air_freight_hong_kong_airport | 0.04 | 6.78 % | -0.020 | +0.012 | -0.0030 | +0.0018 |
| industrial_production_index_italy | 0.09 | 1.30 % | +0.018 | +0.010 | +0.0135 | +0.0077 |
| manufacturing_employment_future_tendency_italy | 0.07 | 1.48 pts | +0.000 | +0.013 | +0.0000 | +0.0085 |
| export_volume_of_goods_and_services_incl_forecasts_japan | 0.00 | 2.51 % | +0.000 | +0.000 | +0.0000 | +0.0000 |
