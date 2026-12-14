"""Isolation Forest against the rules, on the public bench (H2 of the Travail de Master), 04.12.2026. Public data only.

Question (H2): does an unsupervised method that combines several signals find more subtle errors in new values than
the robust rules, without more false alarms?
Unit: each new value of a week (a series x month that was not in last week's database).
Signals, all without units (robust: median and 1.4826 x MAD of the series' own past, 10 years before the month):
  z_change  : the month's change, in typical changes (the rules' z; 12-month change for series not adjusted at source)
  z_12m     : the change over 12 months, against the series' past 12-month changes
  z_trend   : the month's change minus the mean of the 6 changes before, in typical changes (breaks, start of a drift)
  z_peers   : z_change minus the median z_change of the series of the same group (Manufacturing, Retail trade...)
              for the same month, among those already published that week (the signal no rule uses)
  scale     : |log10(value / previous value)| for level series (0 for balances)
  revision  : the largest revision of the series' past values this week, in typical changes
Detectors, compared at the SAME false-alarm budget (share of clean new values flagged, set on 2010-2019):
  rules     : |z_change| (plus the scale rule: a level ratio close to 10, 100, 1000 is always flagged, as in the checks)
  max       : the largest |signal| among z_change, z_12m, z_trend, z_peers (a simple combination: the baseline that tells
              whether a forest is worth its complexity)
  forest    : Isolation Forest (scikit-learn, 200 trees, 3 seeds averaged), fitted each week on the new values of the
              3 years before (never on the week judged), score = -score_samples
  rules+forest: flagged by the rules OR by the forest, the forest's threshold set so that together they keep the budget
Errors injected (as the bench): unit x1000, comma x10, sign, zero, shifts of 3/5/7 typical changes, slow drift (last 6
months, 1.5 typical changes a month). Same sampled weeks as banc.py (seed 1, 40 per period, 10 in 2020).
Usage: python3 isolation.py --features   (once: signals of every clean new value 2006-2025 -> resultats/signaux.csv)
       python3 isolation.py --part 0 --parts 3   then  --merge --parts 3
"""
import argparse, os

import numpy as np
import pandas as pd

import historique

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import detecteur_foret as df  # noqa: E402

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "resultats")
SIGNAUX = ["z_change", "z_12m", "z_trend", "z_peers", "scale", "revision"]  # same list as detecteur_foret.SIGNAUX
PERIODES = {"calibration 2010-2019": ("2010-01-01", "2019-12-31"), "stress 2020": ("2020-01-01", "2020-12-31"),
            "test 2021-2025": ("2021-01-01", "2025-12-31")}
ERREURS = ["unit_x1000", "comma_x10", "sign", "zero", "spike_k3", "spike_k5", "spike_k7", "drift_6m"]
NIVEAU_SEUL = {"unit_x1000", "comma_x10", "sign"}
H = None


def robuste(x):
    return df.robuste(x)


class Contexte:
    """Series of a week's database in the form the detector reads (one implementation: ../detecteur_foret.py)."""

    def __init__(self):
        self.cat = H.catalogue.set_index("code")
        g = pd.read_csv(os.path.join(os.path.dirname(ICI), "sources", "groupes_series.csv"), sep=";", dtype=str)
        self.groupe = dict(zip(g.code, g.grouping))
        self.niveau = {c: str(self.cat.at[c, "transformation"]).startswith("growthr") for c in H.codes}
        self.annuel = {c: c not in H.cvs for c in H.codes}

    def series(self, b):
        return {c: b[c].dropna() for c in H.codes if c in b}

    def variation(self, s, c, mois=1):
        return df.variation(s, self.niveau[c], 12 if self.annuel[c] and mois == 1 else mois)

    def signaux(self, now, prev):
        x = df.signaux_semaine(now, prev, self.niveau, self.annuel, self.groupe)
        # an extra column for the comparison only: the rules' z on a 3-year window (a simpler adaptive alternative)
        z3 = []
        for v, m in zip(x.series, x.month):
            ch = self.variation(now[v], v)
            mm = pd.Timestamp(m + "-01")
            h3 = ch[(ch.index < mm) & (ch.index >= mm - pd.DateOffset(years=3))].dropna()
            mad3 = (h3 - h3.median()).abs().median() * 1.4826 if len(h3) >= 24 else np.nan
            z3.append((ch[mm] - h3.median()) / mad3 if pd.notna(mad3) and mad3 > 0 else np.nan)
        x["z_change_3y"] = z3
        x["z_change_3y"] = x.z_change_3y.fillna(x.z_change)
        return x


def calculer_signaux():
    ctx = Contexte()
    jours = H.mardis("2006-01-01", "2025-12-31")
    lignes, prec = [], ctx.series(H.base(jours[0]))
    for j in jours[1:]:
        now = ctx.series(H.base(j))
        x = ctx.signaux(now, prec)
        if len(x):
            lignes.append(x.assign(week=j))
        prec = now
    f = pd.concat(lignes, ignore_index=True)
    f.to_csv(os.path.join(SORTIE, "signaux.csv"), sep=";", index=False)
    print(f"{len(f)} new values with their signals, {f.week.nunique()} weeks")


def injecter(err, s, m, mad, niveau, sg):
    """The series s with the error on month m (sg: sign of the shift). For a drift, the months before m are drifted
    too, so the same function applied to last week's series gives last week's (already drifting) values."""
    s = s.copy()
    if err in ("unit_x1000", "comma_x10"):
        s[m] = s[m] * (1000 if err == "unit_x1000" else 10)
    elif err == "sign":
        s[m] = -s[m]
    elif err == "zero":
        s[m] = 0.0
    elif err.startswith("spike"):
        k = int(err.split("_k")[1])
        s[m] = s[m] * (1 + k * mad * sg) if niveau else s[m] + k * mad * sg
    elif err == "drift_6m":
        for i, mm in enumerate(pd.date_range(m - pd.DateOffset(months=5), m, freq="MS"), start=1):
            if mm in s.index:
                s[mm] = s[mm] * (1 + 1.5 * i * mad * sg) if niveau else s[mm] + 1.5 * i * mad * sg
    return s


def semaines_tirees(seed=1, n=40):
    rng = np.random.default_rng(seed)
    out = []
    for per, (d, f) in PERIODES.items():
        js = H.mardis(d, f)
        k = n if per != "stress 2020" else max(4, n // 4)
        out += [(per, str(j)) for j in sorted(rng.choice(js, size=min(k, len(js)), replace=False))]
    return out


VARIANTES = {"forest": SIGNAUX, "forest z only": ["z_change"], "forest no peers": [x for x in SIGNAUX if x != "z_peers"]}


def foret(train, x, graines=(0, 1, 2), cols=None):
    return df.scores(train, x, graines, cols)


def evaluer(part, parts, seed=1, suffixe=""):
    ctx = Contexte()
    F = pd.read_csv(os.path.join(SORTIE, "signaux.csv"), sep=";")
    jours = H.mardis("2006-01-01", "2025-12-31")
    rng = np.random.default_rng([seed, part])
    lignes = []
    for k, (per, j) in enumerate(semaines_tirees(seed)):
        if k % parts != part:
            continue
        debut = (pd.Timestamp(j) - pd.DateOffset(years=3)).strftime("%Y-%m-%d")
        train = F[(F.week >= debut) & (F.week < j)]
        propres = F[F.week == j].assign(kind="clean", error="")
        b, bp = H.base(j), H.base(jours[jours.index(j) - 1])
        cand = [c for c in H.codes if not c.startswith("fc_") and c in b and c in bp
                and len(b[c].dropna().index.difference(bp[c].dropna().index)) and b[c].notna().sum() >= 60
                and H.U[c].first_valid_index() < pd.Timestamp(j) - pd.DateOffset(years=3)]
        essais = []
        now, prec = ctx.series(b), ctx.series(bp)
        for err in ERREURS:
            pool = [c for c in cand if ctx.niveau[c] or err not in NIVEAU_SEUL]
            if not pool:
                continue
            c = pool[rng.integers(len(pool))]
            s, p = now[c], prec[c]
            m = s.index.difference(p.index)[-1]
            # sizes in typical monthly changes for every series, as in banc.py
            _, mad = robuste((s.pct_change(fill_method=None) if ctx.niveau[c] else s.diff())[s.index < m].tail(120))
            if pd.isna(mad):
                continue
            sg = rng.choice([-1, 1])
            n2, p2 = dict(now), dict(prec)
            n2[c] = injecter(err, s, m, mad, ctx.niveau[c], sg)
            if err == "drift_6m":
                p2[c] = injecter(err, p, m, mad, ctx.niveau[c], sg)
            x = ctx.signaux({k: n2[k] for k in n2}, p2)
            x = x[(x.series == c) & (x.month == f"{m:%Y-%m}")]
            if len(x):
                essais.append(x.iloc[0].to_dict() | {"week": j, "kind": "error", "error": err})
        x = pd.concat([propres, pd.DataFrame(essais)], ignore_index=True)
        if len(train) < 200 or not len(x):
            continue
        for nom, cols in VARIANTES.items():
            x[nom.replace(" ", "_")], x[nom.replace(" ", "_") + "_pct"] = foret(train, x, cols=cols)
        x["forest_pct"] = x["forest_pct"]
        x["period"] = per
        lignes.append(x)
    r = pd.concat(lignes, ignore_index=True)
    r.to_csv(os.path.join(SORTIE, f"isolation{suffixe}_part{part}.csv"), sep=";", index=False)
    print(f"{r.week.nunique()} weeks, {int((r.kind == 'clean').sum())} clean values, {int((r.kind == 'error').sum())} errors")


def main():
    global H
    ap = argparse.ArgumentParser()
    ap.add_argument("--features", action="store_true")
    ap.add_argument("--part", type=int, default=0)
    ap.add_argument("--parts", type=int, default=1)
    ap.add_argument("--merge", action="store_true")
    ap.add_argument("--seed", type=int, default=1, help="draw of the weeks and errors (a second seed checks stability)")
    a = ap.parse_args()
    os.makedirs(SORTIE, exist_ok=True)
    suffixe = "" if a.seed == 1 else f"_seed{a.seed}"
    if a.merge:
        return comparer(pd.concat([pd.read_csv(os.path.join(SORTIE, f"isolation{suffixe}_part{i}.csv"), sep=";")
                                   for i in range(a.parts)], ignore_index=True))
    H = historique.Historique()
    if a.features:
        return calculer_signaux()
    evaluer(a.part, a.parts, a.seed, suffixe)


def comparer(r):
    """Thresholds set on the clean new values of 2010-2019 for each budget (share of clean values flagged); detection
    and false alarms measured on 2021-2025 (and 2020 apart)."""
    pd.set_option("display.width", 250)
    r = r.copy()
    r["scale_rule"] = r.scale_rule.astype(str) == "True"
    r["s_rules"] = np.where(r.scale_rule, np.inf, r.z_change.abs())
    r["s_max"] = np.where(r.scale_rule, np.inf, r[["z_change", "z_12m", "z_trend", "z_peers"]].abs().max(axis=1))
    r["s_forest"] = r.forest_pct
    cal = r[(r.period == "calibration 2010-2019") & (r.kind == "clean")]
    par_semaine = r[r.kind == "clean"].groupby("week").size().mean()
    print(f"{r.week.nunique()} weeks; {int((r.kind == 'clean').sum())} clean new values ({par_semaine:.1f} a week), "
          f"{int((r.kind == 'error').sum())} injected errors")
    erreurs = ["spike_k3", "spike_k5", "spike_k7", "drift_6m", "zero", "sign", "unit_x1000", "comma_x10"]
    for budget in (0.005, 0.01, 0.02):
        lignes = []
        seuils = {d: np.quantile(cal[f"s_{d}"].replace(np.inf, 1e9), 1 - budget) for d in ("rules", "max", "forest")}
        # rules + forest: rules at the checks' threshold (z >= 5, scale rule), the forest's threshold so that together
        # they flag the same share of clean 2010-2019 values
        r5 = cal.s_rules >= 5
        reste = max(budget - r5.mean(), 0)
        f_seuil = np.quantile(cal.s_forest[~r5], 1 - min(1, reste / max(1e-9, (~r5).mean()))) if reste > 0 else 1.01
        drapeaux = {d: r[f"s_{d}"] >= seuils[d] for d in seuils}
        drapeaux["rules z>=5 (today)"] = r.s_rules >= 5
        drapeaux["rules z>=5 + forest"] = (r.s_rules >= 5) | (r.s_forest >= f_seuil)
        for d, f in drapeaux.items():
            l = {"detector": d}
            for per, nom in [("calibration 2010-2019", "clean flagged 2010-19"), ("test 2021-2025", "clean flagged 2021-25")]:
                x = r[(r.period == per) & (r.kind == "clean")]
                l[nom] = f"{100 * f[x.index].mean():.1f}%"
            for e in erreurs:
                x = r[(r.period != "stress 2020") & (r.error == e)]
                l[e] = f"{100 * f[x.index].mean():.0f}"
            lignes.append(l)
        print(f"\nBudget: {100 * budget:.1f}% of clean new values flagged in 2010-2019 (about "
              f"{budget * par_semaine:.2f} alerts a week); detection in %, 2010-2019 and 2021-2025 together:")
        print(pd.DataFrame(lignes).to_string(index=False))
    # same comparison, 2021-2025 only, with 95% intervals, at the 1% budget
    import banc
    budget = 0.01
    r5 = cal.s_rules >= 5
    f_seuil = np.quantile(cal.s_forest[~r5], 1 - (budget - r5.mean()) / (~r5).mean())
    combi = (r.s_rules >= 5) | (r.s_forest >= f_seuil)
    test = r[r.period == "test 2021-2025"]
    print("\n2021-2025 only, budget 1% (thresholds from 2010-2019), with 95% intervals:")
    lignes = []
    r["s_rules3y"] = np.where(r.scale_rule, np.inf, r.z_change_3y.abs())
    cal = r[(r.period == "calibration 2010-2019") & (r.kind == "clean")]
    var = [("rules z>=5 (today)", r.s_rules >= 5), ("rules z>=5 + forest", combi)]
    for col in ["s_rules", "s_rules3y", "forest_pct", "forest_z_only_pct", "forest_no_peers_pct", "s_max"]:
        if col in r:
            var.append((f"{col} at 1% (2010-19)", r[col] >= np.quantile(cal[col].replace(np.inf, 1e9), 1 - budget)))
    for nom, f in var:
        l = {"detector": nom, "clean flagged": banc.avec_intervalle(f[test.index[test.kind == "clean"]])}
        for e in ["spike_k3", "spike_k5", "drift_6m"]:
            l[e] = banc.avec_intervalle(f[test.index[test.error == e]])
        lignes.append(l)
    print(pd.DataFrame(lignes).to_string(index=False))
    # discrimination alone: each detector's threshold set on the clean values of 2021-2025 themselves (an oracle,
    # not usable in practice), so that all flag the same share of clean values there
    print("\nDiscrimination (thresholds set on clean 2021-2025 values: same false alarms for all), detection in %:")
    lignes = []
    xc = test[test.kind == "clean"]
    for budget in (0.01, 0.02, 0.05):
        for d in ("rules", "max", "forest"):
            t_ = np.quantile(xc[f"s_{d}"].replace(np.inf, 1e9), 1 - budget)
            f = test[f"s_{d}"] >= t_
            lignes.append({"clean flagged": f"{100 * budget:.0f}%", "detector": d,
                           **{e: round(100 * f[test.error == e].mean()) for e in ["spike_k3", "spike_k5", "spike_k7", "drift_6m", "zero"]}})
    print(pd.DataFrame(lignes).to_string(index=False))


if __name__ == "__main__":
    main()
