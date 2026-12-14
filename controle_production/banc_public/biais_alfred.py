"""How much does the public history flatter the checks? Measured on the 4 FRED series, the only ones with their real
past versions (ALFRED), 04.12.2026.

For every Tuesday 2012-2025 and each of the 4 series, the new month of the week is judged as controle_hebdo.py judges
it (robust z of its change against the 10 years before, same formula), twice:
  real   : with the values as they stood that day (ALFRED): first releases, later revised;
  today  : with today's values, as the bench does for the 61 other series.
Also the weekly revisions: the largest change of a past value since the week before, in typical changes.
Prints, for each version, the share of new values with |z| >= 3, 4, 5 and of weeks with a revision of 3+ typical
changes. The ratio real / today is the bias of the bench on these series.
"""
import numpy as np
import pandas as pd

import historique

SERIES = list(historique.ALFRED.values())


def mesures(H, jours):
    lignes = []
    prec = None
    for j in jours:
        b = H.base(j)
        if prec is not None:
            for v in SERIES:
                s, p = b[v].dropna(), prec[v].dropna()
                if len(s) < 60:
                    continue
                c = s.pct_change(fill_method=None)
                for m in s.index.difference(p.index):
                    h = c[(c.index < m) & (c.index >= m - pd.DateOffset(years=10))].dropna()
                    mad = (h - h.median()).abs().median() * 1.4826
                    if mad > 0 and pd.notna(c.get(m)):
                        lignes.append({"week": j, "series": v, "kind": "new", "size": abs((c[m] - h.median()) / mad)})
                com = s.index.intersection(p.index)
                h = c.dropna().tail(120)
                mad = (h - h.median()).abs().median() * 1.4826
                if len(com) and mad > 0:
                    lignes.append({"week": j, "series": v, "kind": "revision",
                                   "size": float((s[com] / p[com] - 1).abs().max() / mad)})
        prec = b
    return pd.DataFrame(lignes)


def main():
    jours = historique.Historique().mardis("2012-01-03", "2025-12-30")
    res = {}
    for nom, H in [("real (ALFRED)", historique.Historique()), ("today's values", historique.Historique(avec_alfred=False))]:
      m_tout = mesures(H, jours)
      for per, (d0, d1) in {"2012-2019": ("2012", "2019-12-31"), "2020": ("2020", "2020-12-31"),
                            "2021-2025": ("2021", "2025-12-31")}.items():
        m = m_tout[(m_tout.week >= d0) & (m_tout.week <= d1)]
        n, r = m[m.kind == "new"], m[m.kind == "revision"]
        res[f"{per}, {nom}"] = {"new values": len(n), "|z| >= 3 (%)": round(100 * (n["size"] >= 3).mean(), 2),
                    "|z| >= 4 (%)": round(100 * (n["size"] >= 4).mean(), 2),
                    "|z| >= 5 (%)": round(100 * (n["size"] >= 5).mean(), 2),
                    "median |z|": round(n["size"].median(), 2),
                    "weeks with a revision of 3+ typical changes (%)": round(100 * (r["size"] >= 3).mean(), 2)}
    pd.set_option("display.width", 250)
    print(pd.DataFrame(res).T.to_string())


if __name__ == "__main__":
    main()
