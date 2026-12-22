"""Can a slow drift be seen in one series alone? Experiment for IN-22 (04.12.2026). Public data only.

For every monthly series adjusted at the source and every third month 2010-2025, the last 6 monthly changes are
shifted by d typical changes (d = 0: clean; 1, 1.5, 2: drifts), and two statistics are computed:
  z6  : robust z of the sum of the last 6 changes against the series' 6-month sums of the 10 years before;
  run : how many of the last 6 changes are on the same side of the usual change by more than half a typical change.
Prints the share flagged at several thresholds. Values are today's (bias stated in historique.py).
"""
import numpy as np
import pandas as pd

import historique


def main():
    H = historique.Historique()
    rng = np.random.default_rng(3)
    cat = H.catalogue.set_index("code")
    res = []
    for v in sorted(H.cvs):
        if v.startswith("fc_") or cat.at[v, "frequency"] == "q":
            continue
        niveau = str(cat.at[v, "transformation"]).startswith("growthr")
        s = H.U[v].dropna()
        for fin in s.index[(s.index >= "2010-01-01") & (s.index <= "2025-12-01")][::3]:
            x = s[s.index <= fin]
            if len(x) < 130:
                continue
            c = x.pct_change(fill_method=None) if niveau else x.diff()
            hist = c[c.index <= fin - pd.DateOffset(months=6)].dropna().tail(120)
            mad = (hist - hist.median()).abs().median() * 1.4826
            r = c[c.index <= fin - pd.DateOffset(months=6)].rolling(6).sum().dropna().tail(120)
            madr = (r - r.median()).abs().median() * 1.4826
            if not mad or not madr:
                continue
            for d in [0, 1.0, 1.5, 2.0]:
                c2 = c.copy()
                c2.iloc[-6:] = c2.iloc[-6:] + d * mad * rng.choice([-1, 1])
                e = (c2.iloc[-6:] - hist.median()) / mad
                res.append({"drift": d, "z6": abs((c2.iloc[-6:].sum() - r.median()) / madr),
                            "run": max((e > 0.5).sum(), (e < -0.5).sum())})
    r = pd.DataFrame(res)
    lignes = [{"rule": f"z6 >= {t}", **{f"drift {d}": round(100 * (g.z6 >= t).mean(), 1) for d, g in r.groupby("drift")}}
              for t in (3, 4, 5)]
    lignes += [{"rule": f"run >= {t}", **{f"drift {d}": round(100 * (g.run >= t).mean(), 1) for d, g in r.groupby("drift")}}
               for t in (5, 6)]
    print(f"{len(r) // 4} series x months; % flagged (drift 0.0 = clean):")
    print(pd.DataFrame(lignes).to_string(index=False))


if __name__ == "__main__":
    main()
