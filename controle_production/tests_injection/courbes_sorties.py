"""Detection curves of the OUTPUT checks (03.12.2026): same injections as injecter_sorties.py, on a finer grid of
sizes (0.25 to 5 points), for each nowcast. Writes courbes_sorties.csv.
Usage: python3 courbes_sorties.py [--cases 120] [--seed 5]
"""
import argparse, os
import numpy as np
import pandas as pd

import injecter_sorties as isx

cs, ICI = isx.cs, isx.ICI
TAILLES = [0.25, 0.5, 0.75, 1, 1.5, 2, 3, 5]
TYPES = {"jump_one": {"one series", "large change"}, "jump_spread": {"large change"},
         "revisions": {"revisions", "large change"}, "unexplained": {"news do not add up"}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=int, default=120)
    ap.add_argument("--seed", type=int, default=5)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    d, actual, _ = cs.lire_production(isx.NC)
    w0 = cs.tableau_large(d)
    w0["rang"] = w0.groupby(["nowcast", "period"]).cumcount()
    pool = w0[(w0.run >= "2021-01-01") & (w0.rang >= 5)][["run", "nowcast", "period"]].drop_duplicates()
    lignes = []
    for c in pool.sample(n=a.cases, random_state=a.seed).itertuples():
        base = cs.controler(w0, actual, c.run)
        deja = set(base[(base.nowcast == cs.NOMS[c.nowcast]) & base.period.isin([c.period, ""])].check)
        for t, attendus in TYPES.items():
            for x in TAILLES:
                al = cs.controler(cs.tableau_large(isx.injecter(d, f"{t}_{x}", c.run, c.nowcast, c.period, rng)), actual, c.run)
                apres = set(al[(al.nowcast == cs.NOMS[c.nowcast]) & al.period.isin([c.period, ""])].check)
                lignes.append({"run": c.run, "nowcast": c.nowcast, "period": c.period, "type": t, "size": x,
                               "already": ", ".join(sorted(deja)), "after": ", ".join(sorted(apres)),
                               "caught": bool(attendus & apres)})
    r = pd.DataFrame(lignes)
    r.to_csv(os.path.join(ICI, "courbes_sorties.csv"), sep=";", index=False)
    print(r.pivot_table(index=["type"], columns="size", values="caught", aggfunc="mean").round(2).to_string())
    print(r[r.type == "jump_spread"].pivot_table(index="nowcast", columns="size", values="caught", aggfunc="mean").round(2).to_string())


if __name__ == "__main__":
    main()
