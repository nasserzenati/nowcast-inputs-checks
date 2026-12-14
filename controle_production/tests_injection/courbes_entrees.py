"""Detection curves of the INPUT checks (03.12.2026).

Same principle as injecter_entrees.py (known errors put into past databases in memory, controle_hebdo.py run unchanged),
but the error SIZE varies, to see where each check starts to catch errors. In each sampled week, every eligible model
input gets one error of a random family and size (errors on different series do not interact: each check looks at
one series at a time). The clean run of the same week gives the false-alarm side: how often a check fires on a
series-week with no injected error (an upper bound: some of those are real errors or real shocks).

Families and sizes:
  spike    k typical changes (robust MAD of the monthly change) added to the new change: 1 2 3 4 5 6 7 8 10 15 20
  scale    new value multiplied by f (level series only): 0.01 0.1 0.5 0.8 1.2 1.5 2 3 5 10 100 1000
  revision one value 2 years back moved by k typical changes: 1 2 3 4 5 10 20
  stale    last m months removed (feed stopped): 1 2 3 4 6
Usage: python3 courbes_entrees.py --weeks 120 --seed 11 --parts 4 --part 0   (then 1, 2, 3, then --parts 4 --merge)
Writes courbes_entrees.csv (one row per trial) and fausses_alertes_entrees.csv (clean series-weeks).
"""
import argparse, os, tempfile
import numpy as np
import pandas as pd

import injecter_entrees as ie  # read_csv cache, in-memory replacement and the unchanged check

ch, ICI = ie.ch, ie.ICI
GRILLE = {"spike": [1, 2, 3, 4, 5, 6, 7, 8, 10, 15, 20],
          "scale": [0.01, 0.1, 0.5, 0.8, 1.2, 1.5, 2, 3, 5, 10, 100, 1000],
          "revision": [1, 2, 3, 4, 5, 10, 20],
          "stale": [1, 2, 3, 4, 6]}
ATTENDU = {"spike": {"unusual new value", "possible scale error"},
           "scale": {"possible scale error", "unusual new value"},
           "revision": {"large revision", "history rescaled"},
           "stale": {"late data"}}


def injecter(b, s, v, nouv, mad, niveau, famille, taille, rng):
    for d in (b, s):
        i = d.index[d.date == nouv]
        if famille == "scale":
            d.loc[i, v] = d.loc[i, v] * taille
        elif famille == "spike":
            prec = d.loc[d.date < nouv, v].dropna().iloc[-1]
            sens = rng.choice([-1, 1])
            if niveau:
                g = d.loc[i, v].iloc[0] / prec - 1
                d.loc[i, v] = prec * (1 + g + taille * mad * sens)
            else:
                d.loc[i, v] = d.loc[i, v] + taille * mad * sens
        elif famille == "revision":
            j = d.index[d.date == nouv - pd.DateOffset(years=2)]
            d.loc[j, v] = d.loc[j, v] * (1 + taille * mad) if niveau else d.loc[j, v] + taille * mad
        elif famille == "stale":
            dernier = d.loc[d[v].notna(), "date"].max()
            d.loc[d.date > dernier - pd.DateOffset(months=int(taille)), v] = np.nan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weeks", type=int, default=120)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--part", type=int, default=0)
    ap.add_argument("--parts", type=int, default=1)
    ap.add_argument("--merge", action="store_true")
    a = ap.parse_args()
    if a.merge:
        for nom in ["courbes_entrees", "fausses_alertes_entrees"]:
            pd.concat([pd.read_csv(os.path.join(ICI, f"{nom}_part{i}.csv"), sep=";") for i in range(a.parts)]
                      ).to_csv(os.path.join(ICI, f"{nom}.csv"), sep=";", index=False)
        return
    cat, modeles = ch.lire(ie.NC)
    series = sorted(modeles)
    brut, cvs = ch.bases(ie.NC, ""), ch.bases(ie.NC, "_sa")
    jours = sorted(d for d in brut if d in cvs and "2021-01-01" <= d <= "2026-12-01")
    tirage = sorted(np.random.default_rng(a.seed).choice(jours, size=min(a.weeks, len(jours)), replace=False))
    tirage = [j for k, j in enumerate(tirage) if k % a.parts == a.part]
    rng = np.random.default_rng([a.seed, a.part])
    tmp = tempfile.mkdtemp(prefix="courbes_")
    essais, propres = [], []
    for jour in tirage:
        veille = [d for d in sorted(cvs) if d < jour][-1]
        b0, s0 = ie.lire(brut[jour], parse_dates=["date"]), ie.lire(cvs[jour], parse_dates=["date"])
        s1 = ie.lire(cvs[veille], parse_dates=["date"])
        base = ie.lancer(jour, tmp)
        elig = []
        for v in series:
            if v not in s0 or v not in s1 or v not in b0:
                continue
            x, p = s0.set_index("date")[v].dropna(), s1.set_index("date")[v].dropna()
            nv = x.index.difference(p.index)
            deja = set(base.loc[base.series == v, "check"])
            propres.append({"week": jour, "series": v, "new_month": bool(len(nv)), "checks": ", ".join(sorted(deja))})
            if len(nv) and len(x) >= 36:
                niveau = str(cat.at[v, "transformation"]).startswith("growthr")
                c = x.pct_change(fill_method=None) if niveau else x.diff()
                h = c[(c.index < nv.min()) & (c.index >= nv.min() - pd.DateOffset(years=10))].dropna()
                mad = (h - h.median()).abs().median() * 1.4826
                if mad > 0 and (nv.max() - pd.DateOffset(years=2)) in x.index:
                    elig.append((v, nv.max(), mad, niveau, deja))
        if not elig:
            continue
        b, s = b0.copy(), s0.copy()
        plan = []
        for v, nouv, mad, niveau, deja in elig:
            familles = [f for f in GRILLE if niveau or f != "scale"]
            famille = familles[rng.integers(len(familles))]
            taille = GRILLE[famille][rng.integers(len(GRILLE[famille]))]
            injecter(b, s, v, nouv, mad, niveau, famille, taille, rng)
            plan.append((v, nouv, niveau, deja, famille, taille))
        ie.REMPLACE.clear()
        ie.REMPLACE[brut[jour]], ie.REMPLACE[cvs[jour]] = b, s
        try:
            al = ie.lancer(jour, tmp)
        finally:
            ie.REMPLACE.clear()
        for v, nouv, niveau, deja, famille, taille in plan:
            apres = set(al.loc[al.series == v, "check"])
            essais.append({"week": jour, "series": v, "month": f"{nouv:%Y-%m}", "level_series": niveau,
                           "family": famille, "size": taille, "already": ", ".join(sorted(deja)),
                           "after": ", ".join(sorted(apres)), "caught": bool(ATTENDU[famille] & apres),
                           "caught_new": bool(ATTENDU[famille] & (apres - deja))})
        print(jour, len(essais), flush=True)
    suffixe = "" if a.parts == 1 else f"_part{a.part}"
    pd.DataFrame(essais).to_csv(os.path.join(ICI, f"courbes_entrees{suffixe}.csv"), sep=";", index=False)
    pd.DataFrame(propres).to_csv(os.path.join(ICI, f"fausses_alertes_entrees{suffixe}.csv"), sep=";", index=False)


if __name__ == "__main__":
    main()
