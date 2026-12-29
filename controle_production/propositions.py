"""Correction proposals for flagged values (title of the pre-project: "proposition de correction"), 05.12.2026.

GSDEM "treatment" step, kept as a proposal: for a flagged value the checks propose a replacement, say where it comes
from and what it would change; a person decides (nothing is ever replaced automatically).
Methods (the order in which they are tried depends on the check, see ORDRE; the first one that applies is shown and
the others are kept for comparison):
  scale       undo a scale error: the value divided by the power of 10 closest to its ratio to the previous value
              (only when the ratio is close to 10, 100 or 1000, as in the check "possible scale error")
  source      the value of the same month at the source, from the public collection (same source and code only)
  last_week   the value of the same month in last week's database (a value that was already there and changed)
  trend       the previous value moved by the series' median change of the last 12 months (12-month change for
              a series without an adjusted version, from the value 12 months before)
"""
import numpy as np
import pandas as pd

METHODES = ["scale", "source", "last_week", "trend"]

# Order of the methods by check, written before the results (05.12.2026): a scale error is undone first; otherwise the
# source's own value comes first whenever it is available (same source and code), since it is the reference; then a
# revision goes back to last week's value and any other doubtful value gets a rough trend estimate.
# Changed the same day: the first version put last week's value before the source for revisions, and so would propose to
# undo a genuine rebasing that the source confirms.
# Before the order by check existed, corrections.py ran once with the fixed order METHODES (resultats/
# corrections_avant_ordre.csv): one case differs (an old revision shown as a scale error, now last week's value); the
# order was not tuned on that run.
# Checks with no value to replace (missing, late, removed...) get no proposal. "Value differs from the source"
# (comparer_sources.py) already shows the source's value in its own report.
ORDRE = {
    "possible scale error": ["scale", "source", "trend"],
    "large revision": ["source", "last_week"],
    "very large revision": ["source", "last_week"],
    "history rescaled": ["source", "last_week"],
    "unusual new value": ["source", "trend"],
    "impossible value": ["source", "trend"],
    "impossible value (revised)": ["source", "last_week", "trend"],
    "repeated value": ["source", "trend"],
    "unusual zero": ["source", "trend"],
    "long repeat": ["source", "trend"],
    "unusual combination of signals": ["source", "trend"],
}
# How far each method can be trusted, from the evaluation (banc_public/corrections.py and
# replique_nowcast/corrections_impact.py, independent review of 05.12.2026): only undoing a scale error was tested
# against genuine errors. Last week's value was tested only on injected revisions (where it is exact by construction),
# not on genuine revisions; the source's value was not tested (no second source on the bench or the replica).
CONFIANCE = {"scale": "recommended",
             "last_week": "undoes the revision: check first whether the source revised",
             "source": "the source's value: check the release date (another vintage?)",
             "trend": "rough estimate (for the nowcast, no better than leaving the value empty)"}
CONFIANCE_PAR_CHECK = {("history rescaled", "last_week"): "previous level: check first whether the source rescaled"}


def confiance(check, meth):
    return CONFIANCE_PAR_CHECK.get((check, meth), CONFIANCE.get(meth, ""))


def variation_12_mois(s, niveau):
    """Change over 12 months aligned on the calendar (same month a year before, also for quarterly series and series
    with gaps), as in the check of controle_hebdo.py."""
    avant = pd.Series(s.reindex(s.index - pd.DateOffset(months=12)).values, index=s.index)
    return (s / avant - 1).where(avant != 0) if niveau else (s - avant)


# Scale errors (07.12.2026, two reviews): a ratio to a power of 10 must show both against the previous month (within
# the series' own tolerance) and against the median of the 12 months before (within the fixed ceiling). The correct
# month after a scale error (previous month wrong, median right) and the months after a genuine level shift (previous
# month shifted too) are then not taken for one. Parameters from config_controles.json ("inputs").
def _config():
    import json, os
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config_controles.json")) as f:
            c = json.load(f)["inputs"]
        return {"plafond": c["scale_tolerance_log10"], "plancher": c["scale_tolerance_min_log10"],
                "nb": c["scale_tolerance_typical_changes"], "ans": c["history_years"],
                "hors_ligne": c.get("scale_reference_log10", 0.5)}
    except Exception:  # noqa: BLE001 - defaults if the configuration cannot be read
        return {"plafond": 0.15, "plancher": 0.05, "nb": 3.0, "ans": 10, "hors_ligne": 0.5}


ECHELLE = _config()


def mediane_avant(s, m, n=12):
    prec = s[s.index < m].dropna().tail(n)
    return float(prec.median()) if len(prec) >= 3 else np.nan


def reference_echelle(s, m):
    """Value a new value's change is measured from: the previous value, unless it is itself out of line with the 12
    values before it (more than a factor 10**0.5 away from their median) and the new value is closer to that median
    than to it, then that median (the previous month is then probably the wrong one)."""
    prec = s[s.index < m].dropna()
    if not len(prec):
        return None
    p = prec.iloc[-1]
    med = mediane_avant(s, prec.index[-1])
    if pd.notna(med) and med > 0 and (p <= 0 or abs(np.log10(p / med)) >= ECHELLE["hors_ligne"]):
        v = s.get(m)
        # the median only when the new value is closer to it than to the previous month (the correct month after an
        # error); a level that moved for good and stays there keeps the previous month (07.12.2026, second review: each
        # month after a genuine change of level was flagged for about 6 months)
        if p > 0 and v is not None and pd.notna(v) and v > 0 and abs(np.log10(v / med)) >= abs(np.log10(v / p)):
            return float(p)
        return float(med)
    return float(p)


def tolerance_echelle(s, m, plafond=None, plancher=None, nb=None):
    """How far (log10) from a power of 10 the ratio to the previous month may be and still count as a scale error: the
    series' usual monthly move (median + nb robust sd of its log changes over the last `ans` years), between plancher
    and plafond. A genuine fall of up to about 88% in a calm series is then not taken for a /10 error; between about
    89% and 91% it still is (the corrected copy then uses tolerance_propre, with no floor)."""
    plafond = ECHELLE["plafond"] if plafond is None else plafond
    plancher = ECHELLE["plancher"] if plancher is None else plancher
    nb = ECHELLE["nb"] if nb is None else nb
    prec = s[(s.index < m) & (s.index >= m - pd.DateOffset(years=ECHELLE["ans"]))].dropna()
    prec = prec[prec > 0]
    l = np.log10(prec).diff().dropna()
    if len(l) < 12:
        return plafond
    sd = (l - l.median()).abs().median() * 1.4826
    return float(np.clip(abs(l.median()) + nb * sd, plancher, plafond))


def tolerance_propre(s, m):
    """The series' own tolerance (median + nb robust sd of its log10 monthly changes over the last `ans` years), with no
    floor and at most the ceiling; nan with fewer than 12 changes. Used by the corrected copy, which rewrites a value
    only when the ratio is within this tolerance of a power of 10 (07.12.2026, second review: with the floor of 0.05, a
    genuine fall of 89-91% in a calm series was labelled a /10 error and would have been "fixed" x10)."""
    prec = s[(s.index < m) & (s.index >= m - pd.DateOffset(years=ECHELLE["ans"]))].dropna()
    prec = prec[prec > 0]
    l = np.log10(prec).diff().dropna()
    if len(l) < 12:
        return np.nan
    sd = (l - l.median()).abs().median() * 1.4826
    return float(min(abs(l.median()) + ECHELLE["nb"] * sd, ECHELLE["plafond"]))


def echelle_sure(s, m, ratio):
    """True when `ratio` (value / previous value) is within the series' own tolerance of a power of 10 other than 1."""
    if not (np.isfinite(ratio) and ratio > 0):
        return False
    k = int(round(np.log10(ratio)))
    tol = tolerance_propre(s, m)
    return k != 0 and pd.notna(tol) and abs(np.log10(ratio) - k) < tol


def rapport_echelle(s, m):
    """(ratio of the value to the previous value, power of 10 k, True if a scale error) or (nan, 0, False)."""
    v = s.get(m)
    prec = s[s.index < m].dropna()
    if v is None or pd.isna(v) or not len(prec) or prec.iloc[-1] == 0 or v / prec.iloc[-1] <= 0:
        return np.nan, 0, False
    r = v / prec.iloc[-1]
    if not np.isfinite(r):  # an infinite value, or a previous value too close to 0 (07.12.2026, second review)
        return np.nan, 0, False
    k = int(round(np.log10(r)))
    if k == 0 or abs(np.log10(r) - k) >= tolerance_echelle(s, m):
        return r, k, False
    med = mediane_avant(s, m)
    confirme = pd.notna(med) and med > 0 and v / med > 0 and abs(np.log10(v / med) - k) < ECHELLE["plafond"]
    return r, k, bool(confirme) or pd.isna(med)


def candidates(s, m, niveau, annuel=False, s_prec=None, source=None):
    """All the applicable proposals for month m of series s (values indexed by month). Returns {method: value}."""
    out = {}
    v = s.get(m)
    prec = s[s.index < m].dropna()
    if v is None or pd.isna(v):
        return out
    # a scale error keeps the sign (a negative or sentinel value, -999 next to 104, is never "undone" into another
    # impossible value), and is judged against a robust reference with the series' own tolerance (07.12.2026)
    if niveau:
        r, k, ok = rapport_echelle(s, m)
        if ok:
            out["scale"] = v / 10 ** k
    if source is not None and m in source.index and pd.notna(source.get(m)):
        out["source"] = float(source[m])
    if s_prec is not None and m in s_prec.index and pd.notna(s_prec.get(m)):
        out["last_week"] = float(s_prec[m])
    if annuel:
        base = s.get(m - pd.DateOffset(months=12))
        hist = s[s.index < m].dropna()
        yy = variation_12_mois(hist, niveau).dropna().tail(12)
        if base is not None and pd.notna(base) and (base != 0 or not niveau) and len(yy):
            out["trend"] = base * (1 + yy.median()) if niveau else base + yy.median()
    elif len(prec) >= 13:
        base = reference_echelle(s, m) if niveau else prec.iloc[-1]  # not a previous month that is out of line
        ch = (prec.pct_change(fill_method=None) if niveau else prec.diff()).dropna().tail(12)
        if base is not None and (base != 0 or not niveau):
            out["trend"] = base * (1 + ch.median()) if niveau else base + ch.median()
    return out


def proposer(s, m, niveau, check=None, **kw):
    """The proposal to show: (method, value), the first applicable method in the order of the check (ORDRE; METHODES
    when no check is given), or (None, None) when none applies or the check has no value to replace."""
    if check is not None and check not in ORDRE:
        return None, None
    c = candidates(s, m, niveau, **kw)
    for meth in (ORDRE[check] if check else METHODES):
        if meth in c:
            return meth, c[meth]
    return None, None
