"""How close are the correction proposals to the true value? Public bench, 05.12.2026.

On the sampled weeks of banc.py (seed 1, 40 per period, 10 in 2020), one error is injected in a new value (or, for
revisions, in a value that was already in last week's database); every proposal method of ../propositions.py is
computed on the erroneous database, and its distance to the true value is measured in typical changes of the series.
"Error removed" = the proposal is closer to the true value than half a typical change; "80% of the error removed" =
the proposal is at most a fifth of the error away from the true value.
The "source" method is not measured here: on this bench the public collection IS the truth (it would always be exact).
On real data, 57 of the 59 same-source series are identical to the last digit between production and the collection
(tests_injection/README.md), so the source value is exact whenever the collection is up to date.
Decision rule written before the results: the proposal shown first must remove at least 80% of the errors of its kind
on 2021-2025; otherwise the report shows the candidates without a recommendation.
Usage: python3 corrections.py   -> resultats/corrections.csv and the table
"""
import os, sys
import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(ICI))
import historique  # noqa: E402
import propositions as pr  # noqa: E402
import banc  # noqa: E402

ERREURS = {"unit_x1000": "new", "comma_x10": "new", "comma_div10": "new", "sign": "new", "zero": "new",
           "spike_k5": "new", "spike_k7": "new", "repeat": "new", "revision_recent_k5": "old", "revision_old_k10": "old"}

# the check that flags each kind of error (the order of the proposals depends on it, ../propositions.py ORDRE)
CHECK = {"unit_x1000": "possible scale error", "comma_x10": "possible scale error", "comma_div10": "possible scale error",
         "spike_k5": "unusual new value", "spike_k7": "unusual new value", "repeat": "repeated value",
         "revision_recent_k5": "large revision", "revision_old_k10": "large revision"}


def check_de(err, niv):
    if err in CHECK:
        return CHECK[err]
    return "impossible value" if niv else "unusual new value"  # sign and zero


def main():
    H = historique.Historique()
    banc.H = H
    cat = H.catalogue.set_index("code")
    niveau = {c: str(cat.at[c, "transformation"]).startswith("growthr") for c in H.codes}
    rng = np.random.default_rng(11)
    jours = H.mardis("2009-01-01", "2025-12-31")
    lignes = []
    for per, j in banc.semaines(1, 40):
        b, bp = H.base(j), H.base(jours[jours.index(j) - 1])
        cand = [c for c in H.codes if not c.startswith("fc_") and c in b and c in bp and b[c].notna().sum() >= 60
                and len(b[c].dropna().index.difference(bp[c].dropna().index))
                and H.U[c].first_valid_index() < pd.Timestamp(j) - pd.DateOffset(years=3)]
        for err, quoi in ERREURS.items():
            pool = [c for c in cand if niveau[c] or err not in banc.NIVEAU_SEUL]
            c = pool[rng.integers(len(pool))]
            s, p = b[c].dropna(), bp[c].dropna()
            annuel = c not in H.cvs
            nouv = s.index.difference(p.index)[-1]
            if quoi == "new":
                m = nouv
            else:  # the month banc.injecter revises: 2 years or 3 months before the week's new month
                ans = 24 if err == "revision_old_k10" else 3
                m = s.index[s.index <= nouv - pd.DateOffset(months=ans)][-1]
            mad = banc.mad_de(H.U[c].dropna(), niveau[c], nouv)
            if pd.isna(mad) or mad <= 0:
                continue
            vrai = s[m]
            faux_b, _ = banc.injecter(err, b, bp, c, nouv, mad, niveau[c], rng)
            s2 = faux_b[c].dropna()
            faux = s2.get(m)
            dist = lambda x: (abs(x / vrai - 1) if niveau[c] and vrai != 0 else abs(x - vrai)) / mad
            cands = pr.candidates(s2, m, niveau[c], annuel=annuel, s_prec=p)
            meth, val = pr.proposer(s2, m, niveau[c], check=check_de(err, niveau[c]), annuel=annuel, s_prec=p)
            l = {"period": per, "week": j, "error": err, "series": c, "month": f"{m:%Y-%m}",
                 "error_size": dist(faux), "shown": meth or "", "shown_distance": dist(val) if val is not None else np.nan}
            for k in pr.METHODES:
                l[k] = dist(cands[k]) if k in cands else np.nan
            lignes.append(l)
    r = pd.DataFrame(lignes)
    r.to_csv(os.path.join(ICI, "resultats", "corrections.csv"), sep=";", index=False)
    pd.set_option("display.width", 250)
    t = r[r.period == "test 2021-2025"]
    tab = []
    for e, g in t.groupby("error"):
        l = {"error": e, "n": len(g), "error size (median)": round(g.error_size.median(), 1),
             "shown first": g.shown.mode().iloc[0] if len(g.shown.dropna()) else "",
             "shown: error removed": banc.avec_intervalle(g.shown_distance < 0.5),
             "shown: 80% of the error removed": banc.avec_intervalle(g.shown_distance <= 0.2 * g.error_size),
             "shown: distance left (median)": round(g.shown_distance.median(), 2)}
        for k in ["scale", "last_week", "trend"]:
            x = g[k].dropna()
            l[f"{k}: removed"] = f"{100 * (x < 0.5).mean():.0f}% (n={len(x)})" if len(x) else ""
        tab.append(l)
    print("2021-2025: share of errors removed (proposal within half a typical change of the true value):")
    print(pd.DataFrame(tab).to_string(index=False))
    pd.DataFrame(tab).to_csv(os.path.join(ICI, "resultats", "corrections_synthese.csv"), sep=";", index=False)


if __name__ == "__main__":
    main()
