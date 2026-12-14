"""Isolation Forest detector of unusual new values (IN-41, H2 of the Travail de Master), 04.12.2026.

One implementation for the weekly checks (controle_hebdo.py) and the public bench (banc_public/isolation.py).
Each new value of a week (a series x month not in last week's database) is described by 6 signals without units
(robust: median and 1.4826 x MAD of the series' own past, 10 years before the month):
  z_change  the month's change in typical changes (the rules' z; change over 12 months for a series without an
            adjusted version)
  z_12m     the change over 12 months, against the series' past 12-month changes
  z_trend   the change minus the mean of the 6 changes before, in typical changes
  z_peers   z_change minus the median z_change of the other series of the same group for the same month, among those
            already in the week's database (groups: sources/groupes_series.csv)
  scale     |log10(value / previous value)| for level series, 0 for balances
  revision  the largest revision of the series' past values this week, in typical changes
The forest is fitted each week on the new values of the 3 years before (never on the week judged), 200 trees, 3 seeds
averaged; a value's score is its percentile among the training scores. Each flag says which signal is most unusual.
"""
import numpy as np

import propositions
import pandas as pd

SIGNAUX = ["z_change", "z_12m", "z_trend", "z_peers", "scale", "revision"]
NOMS = {"z_change": "change", "z_12m": "change over 12 months", "z_trend": "change against the recent trend",
        "z_peers": "change against the series of the same group", "scale": "level against the previous value",
        "revision": "revision of past values"}


def robuste(x, minimum=36):
    x = x.dropna()
    if len(x) < minimum:
        return np.nan, np.nan
    med = x.median()
    mad = (x - med).abs().median() * 1.4826
    return med, (mad if mad > 0 else np.nan)


def variation(s, niveau, mois=1):
    prev = pd.Series(s.reindex(s.index - pd.DateOffset(months=mois)).values, index=s.index)
    return (s / prev - 1) if niveau else (s - prev)


def z_du_mois(s, niveau, annuel, m):
    ch = variation(s, niveau, 12 if annuel else 1)
    med, mad = robuste(ch[(ch.index < m) & (ch.index >= m - pd.DateOffset(years=10))])
    return (ch.get(m) - med) / mad if pd.notna(mad) and pd.notna(ch.get(m)) else np.nan


def signaux_semaine(now, prev, niveau, annuel, groupes):
    """now, prev: {series: values (Series indexed by month)} of this week's and last week's databases (adjusted
    version, or raw when the series has none: annuel[v] True). Returns one row per new value with its signals."""
    lignes, zcache = [], {}

    def z_pair(p, m):
        if (p, m) not in zcache:
            zcache[(p, m)] = z_du_mois(now[p], niveau[p], annuel[p], m) if m in now[p].index else np.nan
        return zcache[(p, m)]

    for v, s in now.items():
        if v.startswith("fc_") or v not in prev:
            continue
        p = prev[v]
        nouveaux = s.index.difference(p.index)
        if not len(p) or not len(nouveaux):
            continue
        ch = variation(s, niveau[v], 12 if annuel[v] else 1)
        for m in nouveaux:
            h = ch[(ch.index < m) & (ch.index >= m - pd.DateOffset(years=10))]
            med, mad = robuste(h)
            if pd.isna(mad) or pd.isna(ch.get(m)):
                continue
            z = (ch[m] - med) / mad
            c12 = variation(s, niveau[v], 12)
            med12, mad12 = robuste(c12[(c12.index < m) & (c12.index >= m - pd.DateOffset(years=10))])
            z12 = (c12[m] - med12) / mad12 if pd.notna(mad12) and pd.notna(c12.get(m)) else 0.0
            avant = ch[ch.index < m].dropna().tail(6)
            ztr = (ch[m] - avant.mean()) / mad if len(avant) == 6 else 0.0
            pairs = [q for q in now if q != v and not q.startswith("fc_") and groupes.get(q) and
                     groupes.get(q) == groupes.get(v)]
            zs = [z for z in (z_pair(q, m) for q in pairs) if pd.notna(z)]
            zp = z - float(np.median(zs)) if len(zs) >= 2 else 0.0
            pr = s[s.index < m].dropna()
            ech = abs(np.log10(abs(s[m] / pr.iloc[-1]))) if niveau[v] and len(pr) and pr.iloc[-1] != 0 and s[m] != 0 else 0.0
            com = s.index.intersection(p.index)
            e = ((s[com] / p[com] - 1) if niveau[v] else (s[com] - p[com])).abs().dropna() if len(com) else pd.Series(dtype=float)
            rev = float(e.max() / mad) if len(e) else 0.0
            lignes.append({"series": v, "month": f"{m:%Y-%m}", "z_change": z, "z_12m": z12, "z_trend": ztr,
                           "z_peers": zp, "scale": ech, "revision": rev,
                           # the same rule as the check (propositions.rapport_echelle, 07.12.2026)
                           "scale_rule": bool(niveau[v] and propositions.rapport_echelle(s, m)[2])})
    return pd.DataFrame(lignes, columns=["series", "month"] + SIGNAUX + ["scale_rule"])


def scores(train, x, graines=(0, 1, 2), cols=None):
    """Isolation Forest fitted on train; scores of x and their percentile among the training scores."""
    from sklearn.ensemble import IsolationForest
    cols = cols or SIGNAUX
    sx, st = np.zeros(len(x)), np.zeros(len(train))
    for g in graines:
        f = IsolationForest(n_estimators=200, random_state=g).fit(train[cols].values)
        sx += -f.score_samples(x[cols].values)
        st += -f.score_samples(train[cols].values)
    sx, st = sx / len(graines), np.sort(st / len(graines))
    return sx, np.searchsorted(st, sx, side="right") / len(st)


def explication(train, x):
    """For each value, the signal furthest from what the training values usually show (robust z), in words."""
    out = []
    ref = {c: robuste(train[c], minimum=10) for c in SIGNAUX}
    for _, r in x.iterrows():
        d = {c: abs(r[c] - ref[c][0]) / ref[c][1] for c in SIGNAUX if pd.notna(ref[c][1])}
        c = max(d, key=d.get) if d else "z_change"
        out.append(f"{NOMS[c]} ({r[c]:+.2f})")
    return out
