"""Iteration 2 of the Master thesis: candidates C1-C3 and the new injected error types (protocol v3, section 4.4).

Written on 14.12.2026, before any measurement (audit 09.12.2026, P7-03). A module apart from the frozen engine
(controle_hebdo.py is not changed and does not import it). Nothing here has been run on real data: the functions are
tested on fabricated cases only (tests/test_controles.py, class Iteration2). Each candidate returns a SCORE per item,
so that the measurement session can set its threshold at a target load with outils_evaluation.seuil_pour_charge, on
2010-2019 only; the thresholds below are placeholders, not results.

Candidates (protocol v3, 4.4):
  C1 Revision outside the calendar : a revision of the growth rate, scored against the series' past revisions at the
     same horizon (robust: median and MAD). In the series' usual annual revision month the threshold is multiplied by
     CALENDAR_FACTOR (the revision check is relaxed there; the factor is fixed in advance, to submit to Prof. Genoud).
  C2 Non-proportional break        : when most of the history is revised, OLS of the new version on the old one; score
     |slope - 1|. A proportional rebasing (constant ratio) is left to IN-24 and only reported.
  C3 End-of-series typing          : a flagged value at t is typed isolated value (AO), level shift (LS) or temporary
     change (TC, decay DELTA) at t, t+1 and t+2, by least squares on the deviations from a forecast made before t;
     at t the three types cannot be told apart ("undetermined"). The correction proposal follows the type.
The fourth lead of the review (robust level-shift detection, LTS) is not a candidate: it is reported only.

New injected error types (protocol v3, section 3), same signature as banc.injecter:
  shifted_1m      : values dated one month early from a month on (a missing month dropped and the later values
                    moved up one month).
  break_nonprop   : the history from a month on multiplied by a factor (a break in part of the history, not a
                    rebasing of all of it).
  group_older     : a group of series back to an older version (last week's database without its newest month).
"""
import numpy as np
import pandas as pd

# placeholders: set at a target load on 2010-2019 in the measurement session, never on 2021-2025 or 2020
SEUIL_C1 = 5.0           # robust z of a revision against the past revisions at the same horizon
SEUIL_C2 = 0.05          # tolerance on |slope - 1|
# fixed in advance (not tuned), to submit to Prof. Genoud
CALENDAR_FACTOR = 2.0    # C1: threshold multiplied by this in the series' annual revision month
MIN_PAST_REVISIONS = 12  # C1: fewer past revisions at that horizon: no score
HISTORY_SHARE = 0.5      # C2: share of the common months revised for a "revised history" (= rescaled_share_of_history)
PROPORTIONAL_CV = 0.01   # C2: ratio new/old with a coefficient of variation below this = proportional (IN-24)
DELTA = 0.7              # C3: decay of a temporary change (TRAMO-SEATS default)
PRE_WINDOW = 24          # C3: months before t used for the forecast
TYPES = {"AO": "isolated value", "LS": "level shift", "TC": "temporary change"}


def taux(s):
    """Growth in % for a positive series, change otherwise (revisions are measured on growth, decision of SQ1)."""
    s = s.dropna().sort_index()
    return s.pct_change() * 100 if (s > 0).all() else s.diff()


# ---------------------------------------------------------------- C1
def revisions(ancienne, nouvelle):
    """Revisions of the growth rate between two versions: one row per month of both, with its horizon (0 = latest
    month of the new version) and the revision (new growth - old growth). Unrevised months are kept (revision 0)."""
    go, gn = taux(ancienne), taux(nouvelle)
    communs = go.dropna().index.intersection(gn.dropna().index)
    if not len(communs):
        return pd.DataFrame(columns=["month", "horizon", "revision"])
    fin = nouvelle.dropna().index.max()
    h = [(fin.year - m.year) * 12 + fin.month - m.month for m in communs]
    return pd.DataFrame({"month": communs, "horizon": h, "revision": (gn[communs] - go[communs]).values})


def revisions_passees(versions):
    """Past revisions by horizon from a list of (date, Series) versions in date order: one row per pair of
    consecutive versions and month, as in revisions()."""
    morceaux = [revisions(a, b).assign(version=d) for (_, a), (d, b) in zip(versions[:-1], versions[1:])]
    return pd.concat(morceaux, ignore_index=True) if morceaux else pd.DataFrame(columns=["month", "horizon", "revision", "version"])


def c1(ancienne, nouvelle, passees, jour, mois_revision=(), seuil=SEUIL_C1):
    """C1 on one new version: one row per revised month with its score (robust z against the revisions of the same
    horizon in `passees`, non-zero ones only), whether the release month is an annual revision month, and the alert
    (score >= seuil, or >= seuil x CALENDAR_FACTOR in a revision month)."""
    r = revisions(ancienne, nouvelle)
    r = r[r.revision.abs() > 1e-9].copy()
    calendrier = pd.Timestamp(jour).month in set(mois_revision)
    scores = []
    for _, x in r.iterrows():
        h = passees[(passees.horizon == x.horizon) & (passees.revision.abs() > 1e-9)].revision.values
        if len(h) < MIN_PAST_REVISIONS:
            scores.append(np.nan)
            continue
        mad = np.median(np.abs(h - np.median(h))) * 1.4826
        scores.append(np.nan if mad == 0 else abs(x.revision - np.median(h)) / mad)
    r["score"] = scores
    r["annual_revision_month"] = calendrier
    r["alert"] = r.score >= seuil * (CALENDAR_FACTOR if calendrier else 1)
    return r.reset_index(drop=True)


# ---------------------------------------------------------------- C2
def c2(ancienne, nouvelle, seuil=SEUIL_C2):
    """C2: None when the history is not revised (less than HISTORY_SHARE of the common months changed); otherwise a
    dict with the OLS slope and intercept of the new version on the old one, R2, the share revised, whether the
    change is proportional (left to IN-24), the score |slope - 1| and the alert (not proportional and score >= seuil).
    The intercept is reported, not scored: an additive shift keeps a slope of 1 (a limit to report)."""
    communs = ancienne.dropna().index.intersection(nouvelle.dropna().index)
    if len(communs) < 3:
        return None
    o, n = ancienne[communs].astype(float), nouvelle[communs].astype(float)
    revise = (n - o).abs() > 1e-9 * np.maximum(1, o.abs())
    if revise.mean() < HISTORY_SHARE:
        return None
    pente, ordonnee = np.polyfit(o.values, n.values, 1)
    r2 = np.corrcoef(o, n)[0, 1] ** 2 if o.std() > 0 and n.std() > 0 else np.nan
    ratio = (n / o)[o.abs() > 1e-12]
    prop = len(ratio) > 0 and ratio.std() <= PROPORTIONAL_CV * abs(ratio.mean())
    score = abs(pente - 1)
    return {"slope": pente, "intercept": ordonnee, "r2": r2, "share_revised": revise.mean(), "proportional": bool(prop),
            "score": score, "alert": bool(not prop and score >= seuil)}


# ---------------------------------------------------------------- C3
def c3(serie, t):
    """C3: type of the value at month t from what is known at t, t+1 and t+2 (keys 0, 1, 2; a key is missing when the
    series does not reach it). Forecast from the PRE_WINDOW months before t: last value plus the median change; the
    deviations from t on are fitted with each pattern (AO 1,0,0; LS 1,1,1; TC 1,DELTA,DELTA^2) by least squares; the
    type with the smallest residual wins. At t the patterns are the same: "undetermined"."""
    s = serie.dropna().sort_index()
    t = pd.Timestamp(t)
    avant = s[s.index < t].tail(PRE_WINDOW)
    if len(avant) < 3 or t not in s.index:
        return {}
    pente = np.median(np.diff(avant.values))
    apres = s[s.index >= t]
    out = {}
    for k in range(3):
        if len(apres) < k + 1:
            break
        y = apres.iloc[:k + 1].values
        e = y - (avant.iloc[-1] + pente * np.arange(1, k + 2))
        if k == 0:
            out[0] = {"type": "undetermined", "size": float(e[0]), "proposal": float(avant.iloc[-1] + pente)}
            continue
        sse = {}
        for nom, x in {"AO": np.r_[1.0, np.zeros(k)], "LS": np.ones(k + 1), "TC": DELTA ** np.arange(k + 1)}.items():
            b = (e @ x) / (x @ x)
            sse[nom] = (float(np.sum((e - b * x) ** 2)), float(b))
        typ = min(sse, key=lambda z: sse[z][0])
        out[k] = {"type": TYPES[typ], "size": sse[typ][1], "proposal": proposition(typ, avant.iloc[-1] + pente, y[0])}
    return out


def proposition(typ, prevision, valeur):
    """Correction proposal by type: an isolated value is replaced by the forecast; a level shift is kept (a person
    decides: new level or wrong rebasing); a temporary change is replaced by the forecast at t."""
    return float(valeur) if typ == "LS" else float(prevision)


# ---------------------------------------------------------------- new injected error types
def injecter_iteration2(err, b, b_prec, v, nouv, rng, groupe=None, facteur=None):
    """New error types of protocol v3, same convention as banc.injecter: returns (this week's database, last week's
    or None). b, b_prec: databases indexed by month (one column per series); v: the series; nouv: this week's new
    month; groupe: the series of v's download group (group_older); facteur: break_nonprop (default 1.1 or 0.9)."""
    b, p = b.copy(), None
    if err == "shifted_1m":  # from 12 to 36 months back: values dated one month early, the newest month dropped
        s = b[v].dropna()
        debut = s.index[-int(rng.integers(12, 37))]
        apres = s[s.index > debut]
        b.loc[b.index >= debut, v] = np.nan
        b.loc[apres.index - pd.DateOffset(months=1), v] = apres.values
    elif err == "break_nonprop":  # history from 24 to 120 months back multiplied by a factor
        s = b[v].dropna()
        debut = s.index[-int(rng.integers(24, min(121, len(s))))]
        f = facteur if facteur is not None else float(rng.choice([1.1, 0.9]))
        b.loc[b.index >= debut, v] = b.loc[b.index >= debut, v] * f
    elif err == "group_older":  # the whole group back to last week's version without its newest month
        for g in (groupe or [v]):
            if g in b and g in b_prec:
                old = b_prec[g].copy()
                old[old.index >= old.dropna().index.max()] = np.nan
                b[g] = old.reindex(b.index)
    else:
        raise ValueError(f"unknown error type {err}")
    return b, p
