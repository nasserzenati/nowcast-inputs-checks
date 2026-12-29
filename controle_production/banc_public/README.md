# Evaluation bench on public data (Travail de Master, 04.12.2026)

Public data only: the public collection (`../../collecte_entrees/`), ALFRED for the 4 FRED series, the published
model lists and contributions. Nothing from the production pipeline. The checks (`../controle_hebdo.py --source public`)
run unchanged, with the public external parameters (annual revision months learnt from ALFRED; no release calendar
before 2026).

| Script | What it does |
|---|---|
| `historique.py` | What a weekly database would have held on each Tuesday 2009-2025, built in memory (rules and bias in its header) |
| `banc.py` | Sampled weeks in three periods (calibration 2010-2019, stress 2020, test 2021-2025): a clean run and two runs with injected errors per week; detection delay of a stopped feed (`--delay`); threshold curves (`--z-min`) |
| `biais_alfred.py` | Size of the bias of the history (today's values instead of the values of the time), on the 4 ALFRED series |
| `derive.py` | Can a slow drift be seen in one series alone? (IN-22) |
| `outils_evaluation.py` | Measures of protocol v3 (09.12.2026), pure functions tested on fabricated cases only (`../tests/test_outils_evaluation.py`): trivial baseline, threshold-free curves, detection at an equal false-alert budget with a paired test, one count per error with its delay, SQ3 effort curve and bootstrap, ranking concordance. Not yet run on any data |

```
python3 banc.py --weeks 40 --parts 6 --part 0 --tag v5     # parts 0 to 5, one per call (about 2 minutes each)
python3 banc.py --merge --parts 6 --tag v5                 # tables with 95% intervals
python3 banc.py --delay 5 --part 0 --tag v5                 # parts 0 to 2: detection delay, 15 trials per period
python3 banc.py --weeks 40 --parts 6 --part 0 --tag z2 --z-min 2   # every z >= 2: threshold curves
python3 biais_alfred.py ; python3 derive.py
```

Since 22.12.2026 the bench reads the public collection as it stood on a fixed day (`bench.collection_day` in
`../config_controles.json`, or `--collection-day`; `latest` for everything): before, each new day of collection moved
the random draws, so the same command gave other errors a week later. Every result file says which day and which data
(`collection_day`, `data_hash`). The files of v5 and z2 (collection of 04.12.2026) do not have these columns.

## Results (v5, checks of 04.12.2026 evening: 90 weeks, 1 216 injected errors)
Detection by the expected check, calibration / 2020 / test (95% Wilson intervals in `banc.py --merge`):

| Error | 2010-2019 | 2020 | 2021-2025 |
|---|---|---|---|
| Unit x1000, decimal comma x10 and /10, sign | 100% | 100% | 100% |
| Value set to 0 | 91% | 80% | 97% |
| New value shifted by 3 / 5 / 7 typical changes | 0 / 37 / 100% | 40 / 50 / 89% | 7 / 64 / 83% |
| Repeated value (all series; 100% where the rule applies) | 74% | 57% | 73% |
| Feed stopped 3 months ago, series missing | 100% | 100% | 100% |
| Past revision of 10 typical changes (2 years back) / 5 (3 months back) | 100 / 98% | 100 / 100% | 100 / 98% |
| History rescaled x1.5 | 100% | 100% | 100% |
| Slow drift over 6 months | 0-2% | 0% | 0% |

- The 6 series not adjusted at the source are judged on their change over 12 months since 04.12.2026: unit, comma and
  sign errors 100% on them too; small shifts are harder to see on 12-month changes (few trials: see `--merge`).
- Repeated value: survey balances rounded to 0.1 repeat often, the rule is off for them by design.
- Slow drift: not adopted as a check (`derive.py`: found 26-42% of the time for 2-3% of series flagged on clean data).

Alerts on clean weeks, to check / for information, per week: 0.05 / 0.0 (2010-2019), 2.7 / 0.3 (2020, Covid values,
extreme but true), 0.18 / 0.32 (2021-2025).

Detection delay of a stopped feed (`--delay`, 45 trials): always found, by "release later than usual", a median 4
weeks after the month was due (maximum 6.7, in 2020). On this bench the release days are modelled the way the check
learns them, so the delay reflects the margin of the rule (at least 21 days), not real release irregularity. 

## Robust z threshold (run z2)
| z | clean alerts/week 2010-19 | 2020 | 2021-25 | shift of 5 typical changes found (2021-25) | shift of 3 |
|---|---|---|---|---|---|
| 3 | 0.10 | 4.5 | 0.57 | 96% | 60% |
| 4 | 0.02 | 3.4 | 0.32 | 80% | 30% |
| 5 | 0.00 | 2.6 | 0.12 | 60% | 7% |
| 6 | 0.00 | 1.8 | 0.12 | 28% | 3% |
A threshold tuned on 2010-2019 would be too low for 2021-2025 (five times more alerts at the same threshold).

## How much does the history flatter the checks? (`biais_alfred.py`)
On the 4 FRED series, new values judged with their real first releases (ALFRED) and with today's values:
|z| >= 5 for 0.5% / 0.5% of new values in 2012-2019, 2.1% / 0.8% in 2021-2025; |z| >= 3: 0.5 / 1.3% and 4.2 / 4.6%.
The gap between periods is much larger than the gap between real and today's values: the period, not the history,
explains most of the difference above (on these 4 series; to confirm on others when their past versions can be found).
What the history does miss entirely: revisions. With real versions, 0.4% (2012-2019) to 1.7% (2021-2025) of weeks have a
revision of 3+ typical changes; with today's values, none.

## Checking list (IN-39)
Each injected error on a new value ranked among the real items of its week. In the first 5 items, by impact (size x
weight) / by size alone: shift of 3 typical changes 86 / 97%, of 5: 87 / 99%, of 7: 98 / 100%; zero 91 / 97%.
On this calm history an injected change stands out by its size; ranking by impact moves errors on light series down,
by design. Which ranking saves effort on the errors that move the nowcast needs the replica (SQ3): measuring it with
the score's own impact proxy would be circular. Weights: today's published weights for every week.

## Isolation Forest against the rules (H2, `isolation.py`, 04.12.2026)
Each new value judged on 6 signals (change, 12-month change, change against the recent trend, change against the
series of the same group, level ratio, revisions of the week). The forest is refitted each week on the new values of
the 3 years before and scored as a percentile of those (never trained on the week judged; 3 seeds averaged).
Thresholds set on clean 2010-2019 values for a budget of 1% of clean new values flagged (about 0.15 a week);
measured on 2021-2025, two draws of weeks and errors pooled (80 errors of each kind, 95% intervals):

| Detector | Clean values flagged | Shift of 3 typical changes | Shift of 5 | Shift of 7 | Slow drift | Zero |
|---|---|---|---|---|---|---|
| Rules today (z >= 5) | 1% [1-2] | 1% [0-7] | 48% [37-58] | 99% | 9% [4-17] | 92% |
| Rules z >= 5 + forest | 2% [1-2] | 12% [7-22] | 59% [48-69] | 99% | 15% [9-24] | 92% |
| Forest alone | 1% [0-1] | 12% [7-22] | 35% [25-46] | 52% [42-63] | 11% [6-20] | 88% |
| Forest on the change only | 0% [0-1] | 8% [3-15] | 36% [27-47] | 51% | 8% [3-15] | 86% |

(Signals and forest from `../detecteur_foret.py`, the same code as the weekly checks; threshold: percentile 0.976 of
the training scores, set on 2010-2019 for the 1% budget.)
Other results (`--merge`): rules with a threshold tuned on 2010-2019 for the same 1% flag 5% of clean values in
2021-2025 (3% with a 3-year window); the forest stays at 1%, because it is refitted and its threshold is a percentile of
the recent past. The simple combination (largest of the signals) flags 7-11% of clean values in 2021-2025: the extra
signals alone add noise. With thresholds set on 2021-2025 itself (same false alarms for all, discrimination only), the
forest is ahead for shifts of 3 typical changes at 1-2% (22-32% against 0-15%) and behind for larger ones.
Reading for H2 (corrected on 22.12.2026): no detection gain shown at an equal number of false alarms. Added to the rules, the
forest finds more subtle errors (shifts of 3: 1% -> 12%; of 5: 48% -> 59%; drift 9% -> 15%), but it also flags more clean
values (17 against 12 of 1,060 in 2021-2025, about 0.07 more alerts a week). The rules alone, with the threshold lowered to
4.34 to flag the same 17, find as many: shifts of 3 found 10 times in 80 by both, of 5: 54 against 47, of 7: 80 against 79,
drift 9 against 12 (no significant difference). That threshold is set after the fact, to compare, not to use: one tuned on
2010-2019 flags 5% of clean values in 2021-2025. The interest of the forest is a steadier workload. Alone it is not enough (misses 4 in 10 large
shifts). Most of its value comes from its adaptive threshold, little from the extra signals (forest on the change only:
close, intervals overlap). The checking list (top 5 a week) surfaces subtle errors far more often, at the cost of 5
items to look at a week: the choice between the two is the budget question of the threshold session.

The forest is not adopted as an alert; it runs in observation during the internship.

## Correction proposals (`corrections.py`, 05.12.2026)

For each flagged value the checks propose a value a person could use instead (`../propositions.py`; nothing is ever
replaced). Same sampled weeks as above, one error per kind and week; distance of the proposal to the true value in
typical changes. Rule written before the results: the proposal shown first must remove at least 80% of the errors of
its kind on 2021-2025, an error being removed when the proposal is within half a typical change of the true value
(the decision column; "80% of the error removed" is shown for information). Results: `resultats/corrections.csv`,
`resultats/corrections_synthese.csv`.

| Error (2021-2025, 40 each) | Proposal shown | Error removed (within half a typical change) | 80% of the error removed |
|---|---|---|---|
| Unit x1000, comma x10, comma /10 | undo the scale | 98% / 98% / 100% (118 of 120) | 100% [91-100] |
| Revision (recent k5, old k10) | last week's value | 100% [91-100] | 100% [91-100] |
| Sign | trend estimate | 40% [26-55] | 100% [91-100] |
| Zero | trend estimate | 42% [29-58] | 88% [74-95] |
| Shift k5 / k7 | trend estimate | 48% / 38% | 72% / 70% |
| Repeated value | trend estimate | 42% [29-58] | 18% [9-32] |

- Undoing the scale passes the rule; it is the only method shown as "recommended".
- Last week's value is exact by construction on an injected revision (distance 0 in all 80 cases): this does not test
  it against genuine revisions, the usual real case. The report says "undoes the revision: check first whether the
  source revised".
- The trend estimate fails the rule. On the replica of the nowcast it does no better than leaving the value empty
  (`../../replique_nowcast/resultats/corrections_impact_2026-12-01.md`). Shown as a rough estimate, never recommended.
- The source's value is not measured here (on this bench the public collection is the truth). Shown as "the source's
  value: check the release date (another vintage?)". When the source has the flagged value (within half a typical
  change, or identical), whatever the check, the report says "keep, confirmed by the source".
- Order of the proposals by check (`propositions.ORDRE`): undo the scale for a scale error; otherwise the source's
  value first when the collection has it (same source and code, raw values or series adjusted at the source); then
  last week's value for a revision, or the trend estimate for a new value.
- Changes after results, disclosed: (1) a first run of `corrections.py` used a fixed order before `ORDRE` existed
  (`resultats/corrections_avant_ordre.csv`, one case differs: an old revision shown as a scale error); `ORDRE` was not
  tuned on it. (2) The first `ORDRE` put last week's value before the source and could
  propose undoing a genuine rebasing that the source confirms; changed the same day. (3) After the
  independent review: labels made more cautious (above), 12-month changes aligned on the calendar (quarterly series),
  no trend from a zero value, no proposal for an alert without a base; the bench and the replica were rerun: identical. (4) 06.12.2026, second review: "undo
  the scale" now requires the same sign as the previous value (a sentinel -999 next to 104 had a "scale" candidate);
  rerun: one candidate disappears (an old revision, at 19 typical changes from the true value), the proposal shown is
  unchanged in every case; the replica's errors never had such a candidate (unchanged). (5) 07.12.2026, third
  review: a scale error is judged with the series' own tolerance and confirmed against the median of the 12 months
  before (a genuine fall of 88% in a calm series was taken for /10); rerun: 2 of the 120 scale errors of 2021-2025
  (x1000 in container_hk 2022-02, x10 in is_br 2023-01, both on a month with a genuine move of about 20%) are no
  longer labelled scale errors and get the trend estimate (still flagged); same for 2 of the 2020 stress cases.
  The floor of the tolerance was chosen by a rule written before measuring (`../evaluation/regle_plancher_echelle.md`).

## Iteration 2: candidates C1-C3 and new error types (`iteration2.py`, 14.12.2026)
Coded and tested on fabricated cases only (class `Iteration2` in `tests/test_controles.py`, 16 tests), before any
measurement, in a module apart from the frozen engine (protocol v3, 4.4; audit 09.12.2026, P7-03). One run on real
public data since: the audit of 22.12.2026 ran C2 on 577 breaks injected into
40 weeks of 2010-2019 (28% found, no answer for 70%, see the limit below); nothing was tuned on it. Each candidate returns a score per item, so that its threshold can be set at a target load on 2010-2019
only (`outils_evaluation.seuil_pour_charge`); the thresholds in the module are placeholders.
- **C1, revision outside the calendar**: revision of the growth rate, robust z against the series' past revisions at
  the same horizon (12 at least); threshold x2 in the series' annual revision month (`sources/revisions_annuelles.csv`).
- **C2, non-proportional break**: when half of the history or more is revised, OLS of the new version on the old;
  score |slope - 1|; a proportional rebasing is left to IN-24. Limit: an additive shift keeps a slope of 1 (the
  intercept is reported, not scored). As coded, it gives no answer for about 7 in 10 of the breaks injected to test it,
  which change less than half of the history: to settle before any measurement.
- **C3, end-of-series typing**: isolated value, level shift or temporary change (decay 0.7) at t+1 and t+2, by least
  squares on the deviations from a forecast made before t; "undetermined" at t. Proposal: the forecast for an isolated
  value or a temporary change; the value kept for a level shift (a person decides).
- **New error types** (`injecter_iteration2`, same convention as `banc.injecter`): `shifted_1m` (dated one month early,
  a missing month dropped), `break_nonprop` (part of the history multiplied by 1.1 or 0.9), `group_older` (a download group
  back to an older version).
- Fixed in advance: the x2 factor in the revision month, 12 past revisions, half of the
  history for C2, 1% for "proportional", decay 0.7, 24 months before t. The fourth lead of the review (robust
  level-shift detection, LTS) stays a lead, reported only.

## Limits
- Today's values outside ALFRED: no real revisions, regular release days (see above for the size of the bias).
- The silent-series check is off (no published news before 2026).
- Run A puts 9 errors in 9 different series in the same week, run B 6: they may interact through the group checks.
- Weights for the checking list: today's, for every week.
- 40 weeks per period (10 in 2020): intervals of +-10 points on most shares.
