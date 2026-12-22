"""Effect on the nowcast of an input error and of each correction proposal (SQ3 and title of the pre-project), 05.12.2026.

Public replica of the merchandise-value nowcast (replique.py, nowcast_lstm). The model is trained once on the data in
force at --date (no error), then only the prediction is run again with modified inputs (the note of 12.11.2026 shows
that an error on the latest month gives the same impact with or without retraining).
For each variable of the model and each kind of error on its latest month (shift of 5 typical changes, zero, sign,
unit x1000), the nowcast is computed:
  with the error; with each proposal of controle_production/propositions.py (scale, last_week, trend); with the value
  left empty (the model fills it, as nowcast_lstm does for a missing value); and with the true value (the reference).
Impact of the error = |nowcast with error - nowcast true|; what is left after a proposal = |nowcast with proposal -
nowcast true|; impact avoided = 1 - left / impact. Points of % of the quarterly growth nowcast.
Decision rule written before the results: a proposal is recommended for a kind of error if it avoids at least 80% of
the impact in at least 80% of the cases where the error moves the nowcast by 0.1 point or more.
Deviation from the production replica: seasonal adjustment with STL instead of X-13 (R is not available here).
The proposal shown is the one of propositions.proposer for the check that would flag the error (unit x1000:
"possible scale error"; the others: "unusual new value"); the source value cannot be tested here (no second source)
and last week's value does not exist for a new month.
Usage: python3 replique_nowcast/corrections_impact.py --date 2026-12-01 --graines 1   (one process per seed, the
results are appended to resultats/corrections_impact_<date>_seed<g>.csv; then --resume merges them and summarises)
"""
import argparse
import copy
import os
import sys

import numpy as np
import pandas as pd
import torch

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
sys.path.insert(0, ICI)
sys.path.insert(0, os.path.join(RACINE, "controle_production"))
import replique as R  # noqa: E402
import propositions as pr  # noqa: E402
from nowcast_lstm.LSTM import LSTM  # noqa: E402

_lire, _memo = pd.read_csv, {}


def lire_memo(chemin, *a, **k):
    """The input files do not change during the run: read once (construire() reads them at every call)."""
    cle = (str(chemin), repr(sorted(k.items())))
    if cle not in _memo:
        _memo[cle] = _lire(chemin, *a, **k)
    return _memo[cle].copy()


pd.read_csv = lire_memo
R.pd.read_csv = lire_memo

import hashlib  # noqa: E402
import nowcast_lstm.data_setup as _ds  # noqa: E402

_remplir, _cache_arma = _ds.ragged_fill_series, {}


def _cle(x):
    return None if x is None else hashlib.sha1(np.asarray(pd.Series(x), dtype=float).tobytes()).hexdigest()


def remplir_memo(series, function, *args, **kw):
    """nowcast_lstm fits an ARMA model per variable at every prediction (about 15 s). The fill of a column depends only
    on that column, and one experiment changes one column: the others are taken from a cache (same results)."""
    if function != "ARMA" or args or kw.get("fitted_arma") is not None:
        return _remplir(series, function, *args, **kw)
    cle = (_cle(series), _cle(kw.get("est_series")), _cle(kw.get("arma_full_series")), len(series))
    if cle not in _cache_arma:
        _cache_arma[cle] = _remplir(series, function, *args, **kw)
    r, f = _cache_arma[cle]
    return r.copy(), f


_ds.ragged_fill_series = remplir_memo

ERREURS = ["spike_k5", "zero", "sign", "unit_x1000"]
CHECK = {"unit_x1000": "possible scale error"}  # the others: "unusual new value"
torch.set_num_threads(1)


def predire(modele, data, dt, graine):
    torch.manual_seed(graine)
    np.random.seed(graine)
    p = modele.predict(data, only_actuals_obs=False)
    p["date"] = pd.to_datetime(p["date"])
    out = {}
    for m in (3, 6):
        d = dt + pd.DateOffset(months=m)
        x = p.loc[p.date == d, "predictions"]
        out[f"{d.year}Q{(d.month - 1) // 3 + 1}"] = 100 * x.iloc[0] if len(x) else np.nan
    return out


def etat(base, d):
    b = base[(base.debut_validite <= d) & ((base.fin_validite == "") | (base.fin_validite > d))]
    return {i: g.set_index("periode").valeur.astype(float).sort_index() for i, g in b.groupby("id")}


def vers_mois(s):
    s = s.copy()
    s.index = s.index.map(R.periode_vers_date)
    return s.sort_index()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-12-01")
    ap.add_argument("--graines", default="1,2")
    ap.add_argument("--n_models", type=int, default=10)
    ap.add_argument("--episodes", type=int, default=100)
    ap.add_argument("--max_variables", type=int, default=0, help="for a quick test")
    ap.add_argument("--resume", action="store_true", help="merge the per-seed files and summarise")
    o = ap.parse_args()
    if o.resume:
        fs = sorted(f for f in os.listdir(R.SORTIE) if f.startswith(f"corrections_impact_{o.date}_seed"))
        r = pd.concat([pd.read_csv(os.path.join(R.SORTIE, f), sep=";") for f in fs])
        r.to_csv(os.path.join(R.SORTIE, f"corrections_impact_{o.date}.csv"), sep=";", index=False)
        print(f"{len(fs)} files: {', '.join(fs)}")
        resume(r)
        return
    base = _lire(os.path.join(R.COLLECTE, "base_versions.csv"), sep=";", dtype=str, keep_default_na=False)
    base["valeur"] = pd.to_numeric(base.valeur, errors="coerce")
    veille = (pd.Timestamp(o.date) - pd.Timedelta(days=7)).strftime("%Y-%m-%d")
    E, E0 = etat(base, o.date), etat(base, veille)
    cor = _lire(os.path.join(R.COLLECTE, "correspondance_series_cnuced.csv"), sep=";", dtype=str).set_index("id")
    rng = np.random.default_rng(5)
    os.makedirs(R.SORTIE, exist_ok=True)
    lignes = []
    for g in [int(x) for x in o.graines.split(",")]:
        a = R.parser().parse_args(["--date", o.date, "--desaison", "stl", "--remplissage", "ARMA", "--graine", str(g),
                                   "--n_models", str(o.n_models), "--episodes", str(o.episodes)])
        torch.manual_seed(g)
        np.random.seed(g)
        d = R.construire(a)
        data, dt, variables = d["data"], d["dernier_trimestre"], d["variables"]
        modele = LSTM(data[data.date <= dt].copy(), "target", n_timesteps=a.n_timesteps, n_models=a.n_models,
                      train_episodes=a.episodes, fill_na_func=np.nanmean, fill_ragged_edges_func="ARMA")
        modele.train(quiet=True)
        ref = predire(modele, data, dt, g)
        print(f"seed {g}: nowcast without error {ref}", flush=True)
        for sid in variables[:o.max_variables or None]:
            tr = cor.at[sid, "transformation_cnuced"] if sid in cor.index else "growthr"
            niveau = tr == "growthr"
            annuel = (cor.at[sid, "cvs_a_la_source"] if sid in cor.index else "y") == "n"
            s_txt = E[sid].dropna()
            per = s_txt.index.max()  # latest period of the series at the date (as text, e.g. 2026-09 or 2026-Q3)
            s, s0 = vers_mois(s_txt), vers_mois(E0[sid].dropna()) if sid in E0 else None
            m = R.periode_vers_date(per)
            ch = (s.pct_change(fill_method=None) if niveau else s.diff()).dropna().tail(120)
            mad = (ch - ch.median()).abs().median() * 1.4826
            for err in ERREURS:
                if err in ("sign", "unit_x1000") and not niveau:
                    continue
                vrai = s[m]
                sg = rng.choice([-1, 1])
                faux = {"spike_k5": vrai * (1 + 5 * mad * sg) if niveau else vrai + 5 * mad * sg, "zero": 0.0,
                        "sign": -vrai, "unit_x1000": vrai * 1000}[err]
                s_err = s.copy()
                s_err[m] = faux
                cands = pr.candidates(s_err, m, niveau, annuel=annuel,
                                      s_prec=s0 if s0 is not None and m in s0.index else None)
                montre, _ = pr.proposer(s_err, m, niveau, check=CHECK.get(err, "unusual new value"), annuel=annuel,
                                        s_prec=s0 if s0 is not None and m in s0.index else None)
                essais = {"error": faux, "missing": np.nan, **cands}
                res = {}
                for nom, val in essais.items():
                    a2 = copy.copy(a)
                    a2.remplacements = {sid: {per: val}}
                    res[nom] = predire(modele, R.construire(a2)["data"], dt, g)
                nouvelles = []
                for t in ref:
                    imp = abs(res["error"][t] - ref[t])
                    l = {"seed": g, "series": sid, "error": err, "month": per, "true_value": vrai, "error_value": faux,
                         "quarter": t, "impact": imp, "shown": montre or ""}
                    for nom in ["missing"] + pr.METHODES:
                        if nom in res:
                            l[f"left_{nom}"] = abs(res[nom][t] - ref[t])
                        if nom in cands:
                            l[f"value_{nom}"] = cands[nom]
                    nouvelles.append(l)
                lignes += nouvelles
                f = os.path.join(R.SORTIE, f"corrections_impact_{o.date}_seed{g}.csv")
                cols = ["seed", "series", "error", "month", "true_value", "error_value", "quarter", "impact", "shown"] + \
                    [f"left_{n}" for n in ["missing"] + pr.METHODES] + [f"value_{n}" for n in pr.METHODES]
                pd.DataFrame(nouvelles).reindex(columns=cols).to_csv(f, sep=";", index=False, mode="a",
                                                                     header=not os.path.exists(f))
                print(f"  {sid} {err}: impact {abs(res['error'][list(ref)[0]] - ref[list(ref)[0]]):.3f}", flush=True)
    resume(pd.DataFrame(lignes))


def resume(r):
    t1 = r.quarter.min()  # the quarter being nowcast now
    x = r[(r.quarter == t1) & (r.impact >= 0.1)]
    print(f"\nQuarter {t1}: {len(x)} cases where the error moves the nowcast by 0.1 point or more "
          f"(of {len(r[r.quarter == t1])}); median impact {x.impact.median():.2f} pt")
    lignes = []
    for err, g in x.groupby("error"):
        l = {"error": err, "cases": len(g), "median impact (pt)": round(g.impact.median(), 2)}
        for nom in ["shown", "missing"] + pr.METHODES:
            if nom == "shown":
                left = pd.Series([row.get(f"left_{row['shown']}", np.nan) if row["shown"] else np.nan
                                  for _, row in g.iterrows()], index=g.index)
            else:
                left = g.get(f"left_{nom}")
            if left is None or left.dropna().empty:
                continue
            ok = (1 - left / g.impact) >= 0.8
            l[f"{nom}: 80% avoided"] = f"{100 * ok[left.notna()].mean():.0f}% (n={int(left.notna().sum())})"
        lignes.append(l)
    pd.set_option("display.width", 250)
    print(pd.DataFrame(lignes).to_string(index=False))


if __name__ == "__main__":
    main()
