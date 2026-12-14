# Independent evaluation: where does a hidden error land in the week's checking list? (week ending 2026-11-10)

Replica of the merchandise value nowcast, seed 1. Each trial hides one error in one of the week's 10 new values: its change is shifted by k robust SD, |k| drawn between 0.5 and 4, random sign. The checking list holds the week's 20 items (new values and revision batches). Scale errors (x10) are left out: they are always flagged.

### All errors (100 trials)

| Checking order | Mean rank of the wrong value | Found in the first 3 checks | Found in the first 5 | Share of error impact found in the first 3 |
|---|---|---|---|---|
| By robust z (current report) | 3.0 | 83% | 89% | 88% |
| By stake (proposed) | 4.6 | 56% | 68% | 83% |
| At random (reference) | 10.5 | 15% | 25% | 15% |

Flagged by the weekly report (|z| >= 5): 6%.

### Errors that matter (impact >= 0.1 pp) (56 trials)

| Checking order | Mean rank of the wrong value | Found in the first 3 checks | Found in the first 5 | Share of error impact found in the first 3 |
|---|---|---|---|---|
| By robust z (current report) | 3.0 | 84% | 93% | 89% |
| By stake (proposed) | 2.6 | 82% | 89% | 90% |
| At random (reference) | 10.5 | 15% | 25% | 15% |

Flagged by the weekly report (|z| >= 5): 0%.

### Errors that do not matter (impact < 0.1 pp) (44 trials)

| Checking order | Mean rank of the wrong value | Found in the first 3 checks | Found in the first 5 | Share of error impact found in the first 3 |
|---|---|---|---|---|
| By robust z (current report) | 3.1 | 82% | 84% | 82% |
| By stake (proposed) | 7.1 | 23% | 41% | 32% |
| At random (reference) | 10.5 | 15% | 25% | 15% |

Flagged by the weekly report (|z| >= 5): 14%.

### By series

| Series | Trials | Mean impact (pp) | Mean rank by z | Mean rank by stake | Flagged by report |
|---|---|---|---|---|---|
| merchandise_exports_india | 11.0 | 0.468 | 4.1 | 1.9 | 0% |
| merchandise_exports_united_states | 8.0 | 0.433 | 1.9 | 1.5 | 0% |
| merchandise_exports_canada | 5.0 | 0.389 | 4.2 | 2.8 | 0% |
| merchandise_exports_oecd | 9.0 | 0.260 | 3.1 | 2.7 | 0% |
| industrial_production_index_brazil | 10.0 | 0.255 | 3.2 | 2.8 | 0% |
| manufacturers_new_orders_united_states | 12.0 | 0.153 | 3.1 | 3.8 | 0% |
| manufacturers_shipments_united_states | 11.0 | 0.107 | 3.5 | 5.4 | 0% |
| industrial_production_index_south_korea | 12.0 | 0.061 | 1.4 | 4.6 | 50% |
| manufacturing_business_activity_confidence_indicator_germany | 15.0 | 0.049 | 2.9 | 8.9 | 0% |
| manufacturing_employment_future_tendency_italy | 7.0 | 0.036 | 3.7 | 9.7 | 0% |
