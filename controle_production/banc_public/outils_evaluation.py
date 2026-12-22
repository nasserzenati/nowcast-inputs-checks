"""Evaluation tools for the tuning session, protocol v3 (Travail de Master, 09.12.2026).

Pure functions, no data access: they take what the bench (banc.py), the replica or the replays produce and turn it into
the measures of protocol v3, section 3 and rules R1-R7. Written and tested on fabricated cases only
(tests/test_outils_evaluation.py), before any measurement: nothing here has been run on 2010-2025 data.

  score_trivial          the trivial baseline (one line: non-robust z of the change, Wu & Keogh 2023)
  courbe                 threshold-free curve: detection against false alerts per week, for any score
  seuil_pour_charge      the threshold that gives a target number of false alerts per week on clean weeks
  detection_a_charge     detection at a given false-alert budget (step curve, never interpolated)
  comparer_a_charge      two methods at the same budget, paired on the same injected errors (McNemar, exact)
  evenements / resume_evenements   one count per error (even when it lasts several weeks) and its detection delay
  courbe_effort / points_pour_couvrir / bootstrap_reduction   SQ3: effort to cover a share of the impact (rule R5)
  concordance            do methods rank the same on the bench and on real cases (Kendall tau)
  wilson                 95% Wilson interval, as in banc.py
"""
import numpy as np
import pandas as pd
from scipy import stats


def wilson(k, n, z=1.96):
    """95% Wilson interval of a share k/n, in % (same formula as banc.wilson)."""
    if n == 0:
        return (np.nan, np.nan)
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, 100 * (c - h)), min(100.0, 100 * (c + h)))


# --- trivial baseline ------------------------------------------------------------------------------------------------

def score_trivial(changements_passes, changement):
    """Trivial baseline: |change - mean of past changes| / standard deviation of past changes (plain mean and sd, not
    robust). One line, one threshold common to all series, the form of the "one-liners" of Wu & Keogh (2023). The rule
    under test differs only by using the median and the median absolute deviation. nan when it cannot be computed."""
    h = pd.Series(changements_passes, dtype=float).dropna()
    if len(h) < 2 or pd.isna(changement):
        return np.nan
    sd = h.std(ddof=1)
    if not np.isfinite(sd) or sd <= 0:
        return np.nan
    return float(abs(changement - h.mean()) / sd)


# --- threshold-free curves and equal budget ---------------------------------------------------------------------------

def _scores(x):
    return pd.Series(x, dtype=float).to_numpy()


def courbe(scores_erreurs, scores_propres, n_semaines, seuils=None):
    """Detection against false alerts per week, one row per threshold (alert when score >= threshold).

    scores_erreurs: one score per injected error (nan = the method gives it no score: never found).
    scores_propres: the scores of every item the method could flag on the clean weeks (nan ignored).
    n_semaines: number of clean weeks. Thresholds: every distinct score, unless given.
    Columns: threshold, found, n, detection (share), low, high (Wilson, %), false_per_week."""
    e, p = _scores(scores_erreurs), _scores(scores_propres)
    p = p[np.isfinite(p)]
    if seuils is None:
        seuils = np.unique(np.concatenate([e[np.isfinite(e)], p, [np.inf]]))
    lignes = []
    for t in sorted(seuils, reverse=True):
        k = int(np.sum(np.isfinite(e) & (e >= t)))
        lo, hi = wilson(k, len(e))
        lignes.append({"threshold": float(t), "found": k, "n": len(e), "detection": k / len(e) if len(e) else np.nan,
                       "low": lo, "high": hi, "false_per_week": float(np.sum(p >= t)) / n_semaines})
    return pd.DataFrame(lignes)


def seuil_pour_charge(scores_propres, n_semaines, charge):
    """Lowest threshold whose false alerts per week on the clean weeks stay at or under `charge` (rule R1). With ties,
    a threshold equal to a clean score flags it, so the threshold returned is just above the first excluded score."""
    p = np.sort(_scores(scores_propres)[np.isfinite(_scores(scores_propres))])[::-1]
    permis = int(np.floor(charge * n_semaines + 1e-9))  # number of clean items allowed above the threshold
    if permis >= len(p):
        return -np.inf
    # the threshold must leave out p[permis] and every score equal to it
    t = np.nextafter(p[permis], np.inf)
    return float(t)


def detection_a_charge(scores_erreurs, scores_propres, n_semaines, charge):
    """Detection at a false-alert budget: threshold from seuil_pour_charge, then the share of errors found. Returns a
    dict (threshold, found, n, detection, low, high, false_per_week). No interpolation between thresholds."""
    t = seuil_pour_charge(scores_propres, n_semaines, charge)
    e, p = _scores(scores_erreurs), _scores(scores_propres)
    k = int(np.sum(np.isfinite(e) & (e >= t)))
    lo, hi = wilson(k, len(e))
    return {"threshold": t, "found": k, "n": len(e), "detection": k / len(e) if len(e) else np.nan, "low": lo,
            "high": hi, "false_per_week": float(np.sum(p[np.isfinite(p)] >= t)) / n_semaines}


def mcnemar_exact(trouve_a, trouve_b):
    """Paired comparison on the same errors: b = found by A only, c = by B only, two-sided exact binomial p-value."""
    a, b_ = np.asarray(trouve_a, dtype=bool), np.asarray(trouve_b, dtype=bool)
    if a.shape != b_.shape:
        raise ValueError("the two methods must be judged on the same errors")
    b, c = int(np.sum(a & ~b_)), int(np.sum(~a & b_))
    p = 1.0 if b + c == 0 else float(stats.binomtest(b, b + c, 0.5).pvalue)
    return b, c, p


def comparer_a_charge(erreurs_a, propres_a, erreurs_b, propres_b, n_semaines, charge):
    """Two methods at the same false-alert budget (Heydari & Nyarko, 2026), on the same injected errors in the same
    order. Returns a dict with each method's detection at the budget and the paired McNemar test."""
    ra = detection_a_charge(erreurs_a, propres_a, n_semaines, charge)
    rb = detection_a_charge(erreurs_b, propres_b, n_semaines, charge)
    ea, eb = _scores(erreurs_a), _scores(erreurs_b)
    fa = np.isfinite(ea) & (ea >= ra["threshold"])
    fb = np.isfinite(eb) & (eb >= rb["threshold"])
    b, c, p = mcnemar_exact(fa, fb)
    return {"a": ra, "b": rb, "only_a": b, "only_b": c, "p_mcnemar": p}


# --- one count per error, with its delay ------------------------------------------------------------------------------

def evenements(erreurs, alertes, deja=None):
    """One row per injected error, however many weeks it lasts.

    erreurs: DataFrame with id, series, start, end (weeks as dates; end = start for a one-week error).
    alertes: DataFrame with series, week (and any other column): the alerts of the runs with the errors.
    deja: optional set of (series, week) already alerted in the clean run of the same week; those alerts do not count
    (the bench's "found_any" rule).
    An error is found when an alert on its series falls in [start, end]; its delay is the number of weeks from start to
    the first such alert (Kim et al., 2022; Zhong et al., 2026). Missed errors get no delay."""
    al = alertes.copy()
    al["week"] = pd.to_datetime(al["week"])
    if deja:
        cle = list(zip(al["series"], al["week"].dt.strftime("%Y-%m-%d")))
        al = al[[k not in deja for k in cle]]
    lignes = []
    for _, r in erreurs.iterrows():
        debut, fin = pd.Timestamp(r["start"]), pd.Timestamp(r["end"])
        x = al[(al["series"] == r["series"]) & (al["week"] >= debut) & (al["week"] <= fin)]
        premiere = x["week"].min() if len(x) else pd.NaT
        lignes.append({"id": r["id"], "series": r["series"], "start": debut, "end": fin, "found": len(x) > 0,
                       "first_alert": premiere,
                       "delay_weeks": (premiere - debut).days / 7 if len(x) else np.nan})
    return pd.DataFrame(lignes)


def resume_evenements(ev):
    """Detection share with its Wilson interval; delay over the errors found only (mean, median, max); missed apart."""
    n, k = len(ev), int(ev["found"].sum())
    lo, hi = wilson(k, n)
    d = ev.loc[ev["found"], "delay_weeks"]
    return {"n": n, "found": k, "missed": n - k, "detection": k / n if n else np.nan, "low": lo, "high": hi,
            "delay_mean": float(d.mean()) if len(d) else np.nan,
            "delay_median": float(d.median()) if len(d) else np.nan,
            "delay_max": float(d.max()) if len(d) else np.nan}


# --- SQ3: effort to cover a share of the impact (rule R5) -------------------------------------------------------------

def courbe_effort(impacts_dans_l_ordre):
    """Share of the total impact of the errors covered after checking 1, 2, ... points in the given order.
    impacts_dans_l_ordre: the impact (absolute, points of %) of each checked point, in checking order; a genuine point
    (no error) has impact 0 and still costs one check."""
    x = np.abs(np.asarray(impacts_dans_l_ordre, dtype=float))
    tot = x.sum()
    if tot <= 0:
        return pd.DataFrame({"checked": np.arange(1, len(x) + 1), "covered": np.ones(len(x))})
    return pd.DataFrame({"checked": np.arange(1, len(x) + 1), "covered": np.cumsum(x) / tot})


def points_pour_couvrir(impacts_dans_l_ordre, part=0.80):
    """Number of points to check, in the given order, to cover at least `part` of the total impact."""
    c = courbe_effort(impacts_dans_l_ordre)
    ok = c[c["covered"] >= part - 1e-12]
    return int(ok["checked"].iloc[0]) if len(ok) else len(c)


def ordre_ideal(impacts):
    """The ideal order (oracle): largest impact first."""
    return sorted(np.abs(np.asarray(impacts, dtype=float)), reverse=True)


def bootstrap_reduction(efforts_a, efforts_b, n=2000, graine=1):
    """Relative reduction of the effort of order B against order A, summed over weeks, with a 95% bootstrap interval
    resampling weeks (rule R5: B replaces A only if the reduction is at least 20% and the interval excludes 0)."""
    a, b = np.asarray(efforts_a, dtype=float), np.asarray(efforts_b, dtype=float)
    if a.shape != b.shape or not len(a):
        raise ValueError("one effort per week for each order, same weeks")
    rng = np.random.default_rng(graine)
    obs = 1 - b.sum() / a.sum()
    tirages = []
    for _ in range(n):
        i = rng.integers(0, len(a), len(a))
        if a[i].sum() > 0:
            tirages.append(1 - b[i].sum() / a[i].sum())
    lo, hi = np.percentile(tirages, [2.5, 97.5])
    return {"reduction": float(obs), "low": float(lo), "high": float(hi)}


# --- realism: same ranking on the bench and on real cases -------------------------------------------------------------

def concordance(sur_banc, sur_cas_reels):
    """Kendall tau between the methods' results on the bench and on real cases (Yoon et al., 2026), for the methods
    present in both. Dicts method -> result (e.g. detection share). Reported descriptively: few real cases."""
    m = sorted(set(sur_banc) & set(sur_cas_reels))
    if len(m) < 3:
        return {"methods": m, "tau": np.nan, "p": np.nan}
    r = stats.kendalltau([sur_banc[k] for k in m], [sur_cas_reels[k] for k in m])
    return {"methods": m, "tau": float(r.statistic), "p": float(r.pvalue)}
