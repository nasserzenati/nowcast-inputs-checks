"""Error-injection test of the comparison with the public collection (comparer_sources.py), 04.12.2026.

On each common week (27.10 to 01.12.2026), one known error is put into one model input with the same source and code
in both sources, in a copy held in memory, and comparer() is run unchanged. Errors:
  prod_shift_m1       : production dated one month early since 2020        -> "dated off by months"
  prod_shift_p1       : production dated one month late since 2020                            -> "dated off by months"
  prod_value_k1/k2/k5 : one month of the last 24 moved by 1, 2 or 5 typical changes            -> "value differs from the source"
  prod_value_old_k5   : one month 5 years back moved by 5 typical changes (outside the window) -> nothing expected (scope)
  prod_behind_2m      : production misses its last 2 months, this week and last week          -> "newer data at the source"
  pub_behind_1m       : the public collection misses its last month                           -> "older data in the public collection"
Series already flagged on the clean week are left out. Clean weeks: every alert is listed with its explanation.
Usage (from controle_production/tests_injection): python3 injecter_comparaison.py [--per-week 10] [--seed 1]
Writes resultats_comparaison.csv and prints the detection table.
"""
import argparse, os, sys
import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
PROD = os.path.dirname(ICI)
sys.path.insert(0, PROD)
import controle_hebdo as ch  # noqa: E402
import comparer_sources as cmp  # noqa: E402

# the files do not change during the test: read once (comparer() itself runs unchanged)
_lire_base, _lire, _memo = ch.lire_base, ch.lire, {}


def lire_base_memo(f, usecols=None):
    cle = ("b", f, None if usecols is None else tuple(sorted(c for c in pd.read_csv(f, nrows=0).columns if usecols(c))))
    if cle not in _memo:
        _memo[cle] = _lire_base(f, usecols=usecols)
    return _memo[cle].copy()


def lire_memo(nc):
    if ("l", nc) not in _memo:
        _memo[("l", nc)] = _lire(nc)
    return _memo[("l", nc)]


ch.lire_base, ch.lire = lire_base_memo, lire_memo

ERREURS = {"prod_shift_m1": "dated off by months", "prod_shift_p1": "dated off by months",
           "prod_value_k1": "value differs from the source", "prod_value_k2": "value differs from the source",
           "prod_value_k5": "value differs from the source", "prod_value_old_k5": "",
           "prod_behind_2m": "newer data at the source", "pub_behind_1m": "older data in the public collection"}


def lancer(jour, prod, pub, remplace=None):
    al = []
    cmp.comparer(jour, prod, pub, lambda check, v, detail, *a, **k: al.append((check, v)), remplace)
    return al


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-week", type=int, default=10)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--week", help="only this common week (to split the run); --merge to merge the week files")
    ap.add_argument("--merge", action="store_true")
    a = ap.parse_args()
    if a.merge:
        import glob
        r = pd.concat([pd.read_csv(f, sep=";") for f in sorted(glob.glob(os.path.join(ICI, "resultats_comparaison_20*.csv")))])
        p = pd.concat([pd.read_csv(f, sep=";") for f in sorted(glob.glob(os.path.join(ICI, "comparaison_propres_20*.csv")))])
        r.to_csv(os.path.join(ICI, "resultats_comparaison.csv"), sep=";", index=False)
        p.to_csv(os.path.join(ICI, "comparaison_semaines_propres.csv"), sep=";", index=False)
        return tableau(r, p)
    rng = np.random.default_rng([a.seed, int((a.week or "0").replace("-", ""))])
    prod, pub = cmp.dossier("production"), cmp.dossier("public")
    cat_u = pd.read_csv(os.path.join(pub, "nowcast_data_update", "helper", "catalog.csv")).set_index("code")
    cat_p, modeles = ch.lire(prod)
    sp, su = cmp.semaines(prod), cmp.semaines(pub)
    jours = sorted(set(sp) & set(su))
    lignes, propres = [], []
    for k, jour in enumerate(jours):
        if a.week and jour != a.week:
            continue
        base = lancer(jour, prod, pub)
        propres += [{"week": jour, "check": c, "series": v} for c, v in base]
        deja = {v for _, v in base}
        P = ch.lire_base(sp[jour]).set_index("date")
        U = ch.lire_base(su[jour]).set_index("date")
        Pp = ch.lire_base(sp[jours[k - 1]]).set_index("date") if k else None
        cand = sorted(v for v in modeles if v in cat_u.index and cat_u.at[v, "match"] == "same source and code"
                      and v not in deja and v in P and v in U and not v.startswith("fc_") and P[v].notna().sum() > 60)
        for err, attendu in ERREURS.items():
            if err == "prod_behind_2m" and Pp is None:
                continue  # needs last week
            for v in rng.choice(cand, size=min(a.per_week, len(cand)), replace=False):
                niveau = str(cat_p.at[v, "transformation"]).startswith("growthr")
                u = U[v].dropna()
                c = (u.pct_change(fill_method=None) if niveau else u.diff()).dropna().tail(120)
                mad = (c - c.median()).abs().median() * 1.4826
                p2, u2 = P.copy(), U.copy()
                x = p2[v].dropna()
                if err.startswith("prod_shift"):
                    d = -1 if err.endswith("m1") else 1
                    y = x[x.index >= "2020-01-01"]
                    z = y.copy()
                    z.index = z.index + pd.DateOffset(months=d)
                    p2.loc[y.index, v] = np.nan
                    p2 = p2.reindex(p2.index.union(z.index))
                    p2.loc[z.index, v] = z.values
                elif err.startswith("prod_value"):
                    kk = int(err.split("_k")[1])
                    vieux = "old" in err
                    par_an = 4 if cat_p.at[v, "frequency"] == "q" else 12  # within / outside the 24-month window
                    m = x.index[-5 * par_an] if vieux else x.index[-rng.integers(1, 2 * par_an)]
                    s = rng.choice([-1, 1])
                    p2.loc[m, v] = x[m] * (1 + kk * mad * s) if niveau else x[m] + kk * mad * s
                elif err == "prod_behind_2m":
                    p2.loc[x.index[-2:], v] = np.nan
                elif err == "pub_behind_1m":
                    u2.loc[u.index[-1], v] = np.nan
                remplace = {"production": p2, "public": u2}
                al = lancer(jour, prod, pub, remplace)
                trouves = {c for c, w in al if w == v}
                lignes.append({"week": jour, "error": err, "series": v, "expected": attendu,
                               "found": attendu in trouves if attendu else not trouves,
                               "checks": ", ".join(sorted(trouves))})
    r, p = pd.DataFrame(lignes), pd.DataFrame(propres, columns=["week", "check", "series"])
    suffixe = f"_{a.week}" if a.week else ""
    r.to_csv(os.path.join(ICI, f"resultats_comparaison{suffixe}.csv"), sep=";", index=False)
    p.to_csv(os.path.join(ICI, f"comparaison_propres{suffixe}.csv" if a.week else "comparaison_semaines_propres.csv"),
             sep=";", index=False)
    tableau(r, p)


def tableau(r, propres):
    t = r.groupby("error").found.agg(["mean", "size"])
    t["mean"] = (100 * t["mean"]).round(0)
    print(t.rename(columns={"mean": "% as expected", "size": "trials"}).to_string())
    print(f"\nClean weeks: {len(propres)} alerts in {propres.week.nunique()} weeks; by check:",
          propres.groupby("check").size().to_dict())


if __name__ == "__main__":
    main()
