"""Usual annual revision months of each series, learnt from the weekly history (04.12.2026). External parameter of
the input checks (IN-38): a whole-history revision in a month where the series is revised every year is reported as
"annual revision" (for information) instead of "history rescaled" (to check first).

A week is a wide revision of a series when more than half of the values it shares with the previous week changed by
more than a tenth of a typical change. A month of the year is a usual annual revision month when wide revisions
happened in it (or the month before or after) in at least 3 different years, and the series has at most 3 such months
(a series revised widely in most months, such as the OECD confidence indicators, has no usual month: left out).
Sources of the history:
  production : the weekly seasonally adjusted databases since 2020 (internal: rows marked basis "production history");
  ALFRED     : the real past versions of the 4 FRED series (public: rows marked "ALFRED", used by the TM bench).
Writes sources/revisions_annuelles.csv (code;months;years;basis). Rerun every quarter; read it before trusting it.
Usage:  python3 sources/apprendre_revisions_annuelles.py [--nowcasts PATH]
"""
import argparse, os, sys
from collections import defaultdict

import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
PROD = os.path.dirname(ICI)
sys.path.insert(0, PROD)
sys.path.insert(0, os.path.join(PROD, "banc_public"))
import controle_hebdo as ch  # noqa: E402


def mad(s, niveau):
    c = (s.pct_change(fill_method=None) if niveau else s.diff()).dropna().tail(120)
    return (c - c.median()).abs().median() * 1.4826 if len(c) >= 36 else np.nan


def larges(p, s, niveau, m):
    c = p.index.intersection(s.index)
    if len(c) < 24 or not m or pd.isna(m):
        return False
    e = ((s[c] / p[c] - 1) if niveau else (s[c] - p[c])).abs()
    return (e > 0.1 * m).mean() > 0.5


def fenetres(evenements):
    """{series: [(year, month)]} -> {series: (months, years)} for months seen (+-1) in 2 years or more."""
    out = {}
    for v, ev in evenements.items():
        mois = set()
        for mo in range(1, 13):
            ans = {a for a, m in ev if min(abs(m - mo), 12 - abs(m - mo)) <= 1}
            if len(ans) >= 3 and any(m == mo for _, m in ev):
                mois.add(mo)
        if mois and len(mois) <= 3:
            out[v] = (sorted(mois), sorted({a for a, _ in ev}))
    return out


def production(nc):
    return fenetres(evenements_production(nc))


def evenements_production(nc):
    """{series: [(year, month)]} of the weeks with a wide revision in the production history."""
    cat, modeles = ch.lire(nc)
    cvs = ch.bases(nc, "_sa")
    jours = sorted(cvs)
    ev = defaultdict(list)
    avant = None
    for j in jours:
        d = ch.lire_base(cvs[j]).set_index("date")
        if avant is not None:
            for v in modeles:
                if v in d and v in avant:
                    niveau = v in cat.index and str(cat.at[v, "transformation"]).startswith("growthr")
                    s, p = d[v].dropna(), avant[v].dropna()
                    if larges(p, s, niveau, mad(s, niveau)):
                        ev[v].append((int(j[:4]), int(j[5:7])))
        avant = d
    return ev


def alfred():
    import historique
    H = historique.Historique()
    ev = defaultdict(list)
    for v, a in H.alfred.items():
        dates = sorted(a.debut.unique())
        for d0, d1 in zip(dates[:-1], dates[1:]):
            et = lambda d: a[(a.debut <= d) & (a.fin >= d)].drop_duplicates("date", keep="last").set_index("date").valeur
            p, s = et(d0), et(d1)
            if larges(p, s, True, mad(s, True)):
                ev[v].append((pd.Timestamp(d1).year, pd.Timestamp(d1).month))
    return fenetres(ev)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nowcasts", default=os.path.join(os.path.dirname(PROD), "sharepoint", "nowcasts"))
    a = ap.parse_args()
    lignes = []
    for base, f in [("ALFRED", alfred), ("production history", lambda: production(a.nowcasts))]:
        for v, (mois, ans) in f().items():
            lignes.append({"code": v, "months": ",".join(f"{m:02d}" for m in mois),
                           "years": ",".join(map(str, ans)), "basis": base})
    r = pd.DataFrame(lignes, columns=["code", "months", "years", "basis"])
    r.to_csv(os.path.join(ICI, "revisions_annuelles.csv"), sep=";", index=False)
    print(r.to_string(index=False))


if __name__ == "__main__":
    main()
