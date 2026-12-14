"""Error-injection test of the OUTPUT checks (controle_sorties.py), on past production runs (03.12.2026).

For a sample of past runs, one known problem is put into the production output held in memory (never written), for one
nowcast and period. controle_sorties.controler() is then run unchanged on that run, and we record whether a new alert
appears on that nowcast and period, and which one.
  jump_one_X     : nowcast moved by X pt this run (and kept after), all of it as news of one input series
                   -> expect "one series" (X >= 1) and "large change" when X is unusual for that nowcast
  jump_spread_X  : same move, spread equally over 5 input series -> expect "large change" only
  revisions_X    : same move, all of it as "impact of revisions" -> expect "revisions" (X >= 1)
  unexplained_X  : nowcast moved by X pt with no news at all -> expect "news do not add up"
  missing        : one nowcast absent this run while the others are there -> expect "not published"
  frozen         : nowcast and news frozen for the last 4 runs -> expect "no movement"
X in 0.5, 1, 2 and 4 points of %. Usage: python3 injecter_sorties.py [--cases 150] [--seed 1]
Writes resultats_sorties.csv and prints the detection table.
"""
import argparse, os, sys
import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
PROD = os.path.dirname(ICI)
sys.path.insert(0, PROD)
import controle_sorties as cs  # noqa: E402

NC = os.path.join(os.path.dirname(PROD), "sharepoint", "nowcasts")
TAILLES = [0.5, 1, 2, 4]
ERREURS = ([f"jump_one_{x}" for x in TAILLES] + [f"jump_spread_{x}" for x in TAILLES] + [f"revisions_{x}" for x in TAILLES]
           + [f"unexplained_{x}" for x in TAILLES] + ["missing", "frozen"])


def attendu(err):
    if err == "missing":
        return "not published"
    if err == "frozen":
        return "no movement"
    t, x = err.rsplit("_", 1)
    x = float(x)
    return {"jump_one": "one series" if x >= 1 else "", "jump_spread": "large change",
            "revisions": "revisions" if x >= 1 else "", "unexplained": "news do not add up"}[t]


def injecter(d, err, run, n, p, rng):
    d = d.copy()
    cle = (d.nowcast == n) & (d.period == p)
    if err == "missing":  # the whole nowcast (all its periods) is absent this run
        return d[~((d.nowcast == n) & (d.run == run))]
    if err == "frozen":
        runs = sorted(d.loc[cle & (d.series == "nowcast") & (d.run <= run), "run"].unique())[-5:]
        niveau = d.loc[cle & (d.series == "nowcast") & (d.run == runs[0]), "value"].iloc[0]
        d.loc[cle & (d.series == "nowcast") & d.run.isin(runs[1:]), "value"] = niveau
        d = d[~(cle & d.run.isin(runs[1:]) & (d.series != "nowcast"))]
        return d
    t, x = err.rsplit("_", 1)
    x = float(x) * rng.choice([-1, 1])
    d.loc[cle & (d.series == "nowcast") & (d.run >= run), "value"] += x  # the move persists after this run
    if t == "unexplained":
        return d
    if t == "revisions":
        neuf = pd.DataFrame([{"run": run, "nowcast": n, "period": p, "series": "revisions", "name": "Impact of revisions", "value": x}])
    else:
        entrees = sorted(d.loc[cle & ~d.series.isin(["nowcast", "revisions"]), "series"].unique())
        k = 1 if t == "jump_one" else 5
        choix = rng.choice(entrees, size=k, replace=False)
        neuf = pd.DataFrame([{"run": run, "nowcast": n, "period": p, "series": s, "name": f"injected {s}", "value": x / k}
                             for s in choix])
    return pd.concat([d, neuf], ignore_index=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=int, default=150)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    d, actual, _ = cs.lire_production(NC)
    w0 = cs.tableau_large(d)
    # cases: a run from 2021 on and a nowcast/period that has at least 5 earlier runs
    w0["rang"] = w0.groupby(["nowcast", "period"]).cumcount()
    pool = w0[(w0.run >= "2021-01-01") & (w0.rang >= 5)][["run", "nowcast", "period"]].drop_duplicates()
    cas = pool.sample(n=min(a.cases, len(pool)), random_state=a.seed)
    lignes = []
    for i, c in enumerate(cas.itertuples()):
        base = cs.controler(w0, actual, c.run)
        deja = set(base[(base.nowcast == cs.NOMS[c.nowcast]) & (base.period.isin([c.period, ""]))].check)
        for err in ERREURS:
            w = cs.tableau_large(injecter(d, err, c.run, c.nowcast, c.period, rng))
            al = cs.controler(w, actual, c.run)
            mien = al[(al.nowcast == cs.NOMS[c.nowcast]) & (al.period.isin([c.period, ""]))]
            nouv = set(mien.check) - deja
            att = attendu(err)
            lignes.append({"run": c.run, "nowcast": c.nowcast, "period": c.period, "error": err,
                           "already_flagged": ", ".join(sorted(deja)), "new_checks": ", ".join(sorted(nouv)),
                           "detected": bool(nouv), "expected_check": att, "expected_found": (att in nouv) if att else None})
        if i % 25 == 0:
            print(i, flush=True)
    r = pd.DataFrame(lignes)
    r.to_csv(os.path.join(ICI, "resultats_sorties.csv"), sep=";", index=False)
    t = r.groupby("error", sort=False).agg(trials=("detected", "size"), detected=("detected", "mean"),
                                           expected_check=("expected_found", lambda x: x.dropna().mean() if x.notna().any() else np.nan))
    print(t.round(2).to_string())


if __name__ == "__main__":
    main()
