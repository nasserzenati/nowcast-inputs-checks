# Effect of the correction proposals on the nowcast (replica of the merchandise-value nowcast, data of 01.12.2026)

Script: `replique_nowcast/corrections_impact.py` (05.12.2026). Results: `corrections_impact_2026-12-01.csv` (4 seeds).

## Question and rule written before the results

The checks propose a value for each flagged value (`controle_production/propositions.py`); a person decides. Does using
the proposal remove the effect of the error on the nowcast?
For each input of the model (25 series) and four errors on its latest month (shift of 5 typical changes, zero, sign,
unit x1000; sign and unit only for series in levels), the nowcast is computed with the error, with each proposal, with
the value left empty (the model fills it, as for any missing value) and with the true value.
Impact = |nowcast with the error - nowcast with the true value|; avoided = 1 - |with the proposal - true| / impact.
Rule written before the results: a proposal is recommended for a kind of error if it avoids at least 80% of the impact
in at least 80% of the cases where the error moves the nowcast by 0.1 point or more.

Set-up: the model is trained once per seed on the data without error (10 networks, 100 episodes, ARMA ragged-edge
filling); only the prediction is run again (an error on the latest month gives the same impact with or without
retraining, note of 12.11.2026). Seasonal adjustment by STL (R is not available in the cloud workspace; the replica
uses X-13 on the Mac). The ARMA fill of the unchanged columns is taken from a cache: same results, checked on one case.

## Results, quarter being nowcast (2026Q3): 254 cases moving the nowcast by 0.1 point or more, 18 series

Share of cases where at least 80% of the impact is avoided, Wilson 95% interval in brackets.

| Error | Cases | Median impact (pt) | Trend estimate | Value left empty | Undo the scale | Last week's value |
|---|---|---|---|---|---|---|
| Sign | 71 | 3.08 | 96% [88-99] | 97% [90-99] | - | 100% (n=47) |
| Zero | 69 | 1.40 | 100% [95-100] | 100% [95-100] | - | 100% (n=48) |
| Unit x1000 | 66 | 1.27 | 94% [85-98] | 95% [87-98] | 100% [94-100] | 100% (n=43) |
| Shift of 5 typical changes | 48 | 0.28 | 58% [44-71] | 60% [46-73] | - | 100% (n=34) |

Next quarter (2026Q4), 337 cases: the same pattern (trend: sign 100%, unit 100%, zero 98%, shift 66% [56-76]).
Last week's value exists when the month was already in last week's database (a revision); it is then the true value.
Seeds 1 to 4 give 88% to 92% of cases with 80% avoided by the trend estimate: the result does not depend on the seed.

## Reading (revised after the independent review of 05.12.2026)

- Against the rule: undoing the scale avoids the impact in 100% of the cases. Last week's value also gives 100%, but by
  construction: here it is the true value (an injected revision), so it says nothing about genuine revisions.
- The trend estimate passes the rule for a zero and a sign error (100%, 96%) and fails for a moderate shift (58%, where
  the error itself is small: median 0.28 point, 0.03 point left). For a unit error production shows "undo the scale"
  first, so the trend's 94% does not apply there.
- The trend estimate does no better than leaving the value empty (better in 49% of the cases, median difference 0):
  for the nowcast it adds nothing to the model's own fill. It is therefore labelled in the report "rough estimate (for
  the nowcast, no better than leaving the value empty)" and is never a recommendation. A first label, "enough for the
  nowcast", chosen after these results, was withdrawn after the review.
- With the public bench (`controle_production/banc_public/README.md`, section "Correction proposals"): the trend
  estimate is within half a typical change of the true value in only 38-48% of cases.
- The source's value cannot be tested here (no second source). On real data 57 of the 59 same-source series are
  identical between production and the public collection; this shows they usually agree, not which is right when they
  differ, which is when the proposal appears. The report therefore says "check the release date (another vintage?)".

## Limits

- One week of data (01.12.2026), one nowcast (merchandise value), errors on the latest month only, STL instead of
  X-13. The model is trained once per seed (acceptable for an error on the latest month, note of 12.11.2026).
- 25 series in the model, 24 really tested: the Japanese export volume ends with a forecast period and never moves the
  nowcast.
- The cases of the four seeds are not independent (same series). Bootstrap by series (18 series, 4 000 draws): trend
  estimate on zero, sign and unit errors 97% [90-100]; sign 96% [87-100]; unit 94% [84-100]; moderate shift 58%
  [29-83] (6 of 13 series fail in every seed: the result depends on the series).
- The ARMA-fill cache was checked on one case only (identical predictions with and without it); a full run without
  the cache would take several hours.
- Rerun after the review's fixes to `propositions.py` (12-month changes aligned on the calendar, no trend from a zero
  value): identical results (752 rows, largest difference 0).
