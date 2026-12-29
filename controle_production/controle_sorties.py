"""Weekly checks on the nowcast OUTPUTS (03.12.2026).

The input checks (controle_hebdo.py) look at the data that goes into the models. This script looks at what comes out:
the nowcasts and their weekly news, for each target and period, in the latest run against the previous one.
  1. Not published   : a nowcast published last week is missing this week.
  2. Large change    : weekly change with a robust z of 5 or more against the past weekly changes of the same target
                       (non-zero changes only), and at least 0.5 point.
  3. One series      : a single input series moved the nowcast by 1 point or more and made 60% or more of the week's news.
  4. Revisions       : "Impact of revisions" of 1 point or more.
  5. News add up     : change of the nowcast = sum of the news + revisions, within 0.01 point.
  6. No movement     : nowcast unchanged for 4 runs or more in a row (no news at all).
  7. Actual released : the official figure arrived; error of the last nowcast (for information).
  8. Out of range    : nowcast level outside the range of the target's past levels and official figures, plus a margin
                       (OUT-09, 14.12.2026).
  9. One input dominates the period: since the period's first run, one input made at least half of all the news and
                       moved the nowcast by 1 point or more (OUT-10, 14.12.2026).
 10. Stale inputs    : inputs that carried a quarter or more of the nowcast's news over the last year are silent now
                       (no news for 15 runs) (OUT-02, 14.12.2026).
 12. Thinner information (IN-05): fewer inputs have brought news on the period than usual at the same run of past
                       periods of that nowcast (14.12.2026).
 11. Public vs production: the level published on UNCTADstat differs from the production output of the same run
                       (OUT-12, 14.12.2026; production source only, when the public archive is there).
Alerts are things to check, not confirmed errors: a real shock in a source also moves the nowcast.

Two sources, same checks:
  --source production : update_unctad_nowcasts/output/nowcast_data_output.csv
  --source public     : nowcasts_unctad_archive/derived/contributions_long.csv (files published on UNCTADstat)
Usage:  python3 controle_sorties.py [--source production|public] [--nowcasts PATH] [--date YYYY-MM-DD] [--replay]
Writes rapports/outputs_check_YYYY-MM-DD_<source>.md and rapports/outputs_alerts_YYYY-MM-DD_<source>.csv;
with --replay, every run of the history in rapports/outputs_replay_<source>.csv.
"""
import argparse, json, os, sys
from datetime import date
import numpy as np
import pandas as pd

import suivi_alertes as suivi

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
ETAT = os.path.join(ICI, "etat")
JOURNAL = os.path.join(ICI, "journal_revue.csv")
with open(os.path.join(ICI, "config_controles.json")) as _f:
    C = json.load(_f)["outputs"]  # every threshold lives in config_controles.json
Z, MIN_SAUT, MIN_SERIE, PART = C["robust_z"], C["min_change_pt"], C["one_series_pt"], C["one_series_share"]
MIN_REV, TOL, IMMOBILE = C["revisions_pt"], C["add_up_tolerance_pt"], C["frozen_runs"]
NOMS = {"merch_val": "Merchandise, values", "merch_vol": "Merchandise, volumes", "serv": "Services", "gdp": "GDP"}
CODE_PROD = {"x_world": "merch_val", "x_vol_world2": "merch_vol", "x_servs_world": "serv", "gdp_world": "gdp"}
COLONNES = ["date", "check", "nowcast", "period", "series", "detail", "severity"]
NOUVEAUX = ["level out of range", "one input dominates the period", "stale inputs", "public differs from production",
            "information thinner than usual"]


def periode(cible, mois):
    m = pd.Timestamp(mois)
    return str(m.year) if cible == "gdp" else f"{m.year}Q{(m.month - 1) // 3 + 1}"


def lire_production(nc):
    """Long table: run, nowcast, period, series, value (points of %). series = 'nowcast', 'revisions' or an input."""
    d = pd.read_csv(os.path.join(nc, "update_unctad_nowcasts/output/nowcast_data_output.csv"), dtype=str, keep_default_na=False)
    # rows that cannot be read (a repeated header line, a broken date...) are left out here and reported by structure()
    d = d[d.target.isin(CODE_PROD) & d.target_period.str.fullmatch(r"\d{4}-\d{2}-\d{2}")].copy()
    d["value"] = pd.to_numeric(d.value.str.strip(), errors="coerce") * 100
    d["nowcast"] = d.target.map(CODE_PROD)
    d["period"] = [periode(c, m) for c, m in zip(d.nowcast, d.target_period)]
    d = d.rename(columns={"date_forecast": "run", "full_series_name": "name"})
    actual = d[(d.series == "actual") & d.value.notna()][["run", "nowcast", "period", "value"]]
    d = d[d.series != "actual"]
    return d[["run", "nowcast", "period", "series", "name", "value"]], actual, None


def lire_public(racine):
    c = pd.read_csv(os.path.join(racine, "nowcasts_unctad_archive/derived/contributions_long.csv"))
    # the past is not rewritten (checked in the archive), so each week is taken from the latest vintage that has it
    c = c.sort_values("vintage").drop_duplicates(["nowcast", "target", "week", "series"], keep="last")
    c = c.rename(columns={"week": "run", "target": "period"})
    nc = c.drop_duplicates(["nowcast", "period", "run"])[["run", "nowcast", "period", "nowcast_pct"]]
    nc = nc.rename(columns={"nowcast_pct": "value"}).assign(series="nowcast", name="Nowcast")
    rev = c.series.str.lower().str.contains("impact of revisions")
    news = c.assign(series=np.where(rev, "revisions", c.series), name=c.series, value=c.contribution_pp)
    d = pd.concat([nc, news[["run", "nowcast", "period", "series", "name", "value"]]], ignore_index=True)
    # nowcasts published in each archived version (a week without any news has no row in the files)
    v = pd.read_csv(os.path.join(racine, "nowcasts_unctad_archive/derived/contributions_long.csv"), usecols=["vintage", "nowcast"])
    publies = v.drop_duplicates().groupby("vintage").nowcast.apply(set).to_dict()
    return d, pd.DataFrame(columns=["run", "nowcast", "period", "value"]), publies


def tableau_large(d):
    """One row per run, nowcast and period: nowcast level, revisions, news total and largest single news."""
    nowc = d[d.series == "nowcast"].groupby(["nowcast", "period", "run"]).value.last()
    rev = d[d.series == "revisions"].groupby(["nowcast", "period", "run"]).value.sum()
    news = d[~d.series.isin(["nowcast", "revisions"])].dropna(subset=["value"]).copy()  # a missing news value is reported
    news["abs"] = news.value.abs()                                                         # by the structure check
    tot = news.groupby(["nowcast", "period", "run"]).agg(news=("value", "sum"), abs_news=("abs", "sum"))
    cle = ["nowcast", "period", "run"]
    top = news.loc[news.groupby(cle)["abs"].idxmax()].set_index(cle)[["series", "name", "value"]]  # one whole row
    top = top.rename(columns={"series": "top_series", "name": "top_name", "value": "top_value"})
    w = pd.concat([nowc.rename("level"), rev.rename("revisions"), tot, top], axis=1).reset_index()
    w[["revisions", "news", "abs_news"]] = w[["revisions", "news", "abs_news"]].fillna(0)
    w = w.dropna(subset=["level"]).sort_values(["nowcast", "period", "run"])
    g = w.groupby(["nowcast", "period"])
    w["previous_run"], w["change"] = g["run"].shift(), g["level"].diff()
    return w


def z_robuste(valeur, historique):
    h = historique[np.abs(historique) > 1e-9]
    if len(h) < C["min_history_changes"]:
        return None
    mad = np.median(np.abs(h - np.median(h))) * 1.4826
    return None if mad == 0 else (valeur - np.median(h)) / mad


def controler(w, actual, run, publies=None):
    """Alerts for one run (all nowcasts and periods updated that run).
    publies: {version date: set of nowcasts} for the public files; None for the production output (one row per run)."""
    alertes = []
    def alerte(check, nowcast, per, series, detail, gr):
        alertes.append({"date": run, "check": check, "nowcast": NOMS.get(nowcast, nowcast), "period": per,
                        "series": series, "detail": detail, "severity": gr})
    runs = sorted(w.run.unique())
    i = runs.index(run)
    precedent = runs[i - 1] if i else None
    cette = w[w.run == run]
    # 1. not published: a nowcast of one of the last runs missing now (keeps firing while it is missing)
    if publies is None and precedent:
        # over a long window, so that a nowcast missing for months keeps firing instead of ending "resolved"
        recents = w[w.run.isin(runs[max(0, i - C["missing_memory_runs"]):i])]
        for n in sorted(set(recents.nowcast) - set(cette.nowcast)):
            alerte("not published", n, "", "", f"last in the output on {recents[recents.nowcast == n].run.max()}, missing on {run}", 3)
    elif publies and run in publies:
        versions = sorted(v for v in publies if v < run)
        for n in sorted(set().union(*(publies[v] for v in versions)) - publies[run]) if versions else []:
            derniere = max(v for v in versions if n in publies[v])
            alerte("not published", n, "", "", f"missing from the files of {run}; last published on {derniere}", 3)
    passe = w[w.run < run]
    for _, r in cette.iterrows():
        n, p = r.nowcast, r.period
        # first run of this period: no previous level, so no weekly change, but its news and revisions are there
        # (22.12.2026: "one series" and "revisions" were skipped too)
        premier = pd.isna(r.change)
        # the change is measured from this period's previous run: if that is not the previous run of the output (the
        # period or the whole nowcast was missing in between), the change covers several runs while the news cover one
        meme_rythme = r.previous_run == precedent
        # 2. large change
        z = z_robuste(r.change, passe[passe.nowcast == n].change.dropna().values) if meme_rythme and not premier else None
        grand = z is not None and abs(z) >= Z and abs(r.change) >= MIN_SAUT
        # 3. one series
        seul = abs(r.top_value) >= MIN_SERIE and r.abs_news > 0 and abs(r.top_value) / r.abs_news >= PART
        if grand:
            alerte("large change", n, p, "", f"{r.level - r.change:.2f}% -> {r.level:.2f}% ({r.change:+.2f} pt, robust z {z:+.1f})",
                   3 if seul else 2)
        if seul:
            alerte("one series", n, p, r.top_series,
                   f"{r.top_name}: {r.top_value:+.2f} pt ({abs(r.top_value) / r.abs_news:.0%} of the week's news); check this input",
                   3 if grand else 2)
        # 4. revisions
        if abs(r.revisions) >= MIN_REV:
            alerte("revisions", n, p, "", f"impact of revisions {r.revisions:+.2f} pt", 2)
        if premier:
            continue
        # 5. news add up
        ecart = r.change - r.news - r.revisions
        if meme_rythme and abs(ecart) > TOL:
            alerte("news do not add up", n, p, "", f"change {r.change:+.3f} pt, news + revisions {r.news + r.revisions:+.3f} pt", 2)
        # 6. no movement
        hist = w[(w.nowcast == n) & (w.period == p) & (w.run <= run)].tail(IMMOBILE)
        if len(hist) == IMMOBILE and (hist.change.abs() < 1e-6).all() and (hist.abs_news < 1e-6).all():
            alerte("no movement", n, p, "", f"unchanged at {r.level:.2f}% for {IMMOBILE} runs in a row, no news", 2)
    # 7. actual released: see actuels_nouveaux (the run that brought a figure is only known by comparing with the
    # previous run's file; 07.12.2026, review lot 2)
    return pd.DataFrame(alertes, columns=COLONNES)


def marge(lo, hi):
    return max(C["range_margin_pt"], C["range_margin_share"] * (hi - lo))


def officiels_plausibles(niveaux, officiels):
    """The official figures inside the range of all the other values (past levels and other official figures), margin
    included: one wrong figure must not widen the range and switch the check off (22.12.2026)."""
    garde = []
    for k, v in enumerate(officiels):
        autres = np.concatenate([niveaux, np.delete(officiels, k)])
        if len(autres) < C["range_min_levels"] or autres.min() - marge(autres.min(), autres.max()) <= v \
                <= autres.max() + marge(autres.min(), autres.max()):
            garde.append(v)
    return np.array(garde, dtype=float)


def finis(x):
    x = np.asarray(x, dtype=float)
    return x[np.isfinite(x)]


def hors_plage(w, actual, run):
    """OUT-09: level of each nowcast updated this run outside [min, max] of the target's past levels (every period, runs
    before this one) and official figures known before it, widened by a margin: the larger of range_margin_pt and
    range_margin_share of the range. Catches a gross error (unit, sign, wrong target) that the weekly change misses
    when it builds up over several runs or arrives with a new period."""
    al = []
    for _, r in w[w.run == run].iterrows():
        niveaux = finis(w[(w.nowcast == r.nowcast) & (w.run < run)].level.values)
        officiels = finis(actual[(actual.nowcast == r.nowcast) & (actual.run < run)].value.values)
        h = np.concatenate([niveaux, officiels_plausibles(niveaux, officiels)])
        if len(h) < C["range_min_levels"]:
            continue
        lo, hi = h.min(), h.max()
        m = marge(lo, hi)
        if r.level < lo - m or r.level > hi + m:
            al.append({"date": run, "check": "level out of range", "nowcast": NOMS.get(r.nowcast, r.nowcast),
                       "period": r.period, "series": "",
                       "detail": f"{r.level:.2f}%, outside the past range {lo:.2f}% to {hi:.2f}% (margin {m:.2f} pt, "
                                 f"{len(h)} past values)", "severity": 2})
    return pd.DataFrame(al, columns=COLONNES)


def domine_periode(d, run):
    """OUT-10: for each nowcast and period updated this run, the news summed by input since the period's first run;
    one input with at least dominant_share of the summed absolute news and dominant_min_pt or more, after
    dominant_min_runs runs. A single week is OUT-06 (one series); this is the slow version: one source steering a
    whole quarter, which is worth a look even when each week looks normal."""
    al = []
    news = d[~d.series.isin(["nowcast", "revisions"]) & (d.run <= run)].dropna(subset=["value"])
    cette = d[(d.run == run) & (d.series == "nowcast")][["nowcast", "period"]].drop_duplicates()
    for _, c in cette.iterrows():
        x = news[(news.nowcast == c.nowcast) & (news.period == c.period)]
        if x.run.nunique() < C["dominant_min_runs"]:
            continue
        cum = x.groupby("series").value.sum()
        tot = cum.abs().sum()
        if tot == 0:
            continue
        s = cum.abs().idxmax()
        if abs(cum[s]) >= C["dominant_min_pt"] and abs(cum[s]) / tot >= C["dominant_share"]:
            nom = x[x.series == s].name.iloc[-1]
            al.append({"date": run, "check": "one input dominates the period", "nowcast": NOMS.get(c.nowcast, c.nowcast),
                       "period": c.period, "series": s,
                       "detail": f"{nom}: {cum[s]:+.2f} pt since {x.run.min()}, {abs(cum[s]) / tot:.0%} of the news of "
                                 f"{x.run.nunique()} runs; check this input", "severity": 2})
    return pd.DataFrame(al, columns=COLONNES)


def entrees_muettes(d, run):
    """OUT-02: share of a nowcast's news over the last stale_weight_runs runs (all periods) coming from inputs with no
    news in the last stale_silent_runs runs. Alert when that share reaches stale_share: the nowcast leans on inputs
    that have stopped updating (download failure, source stopped)."""
    al = []
    runs = sorted(r for r in d.run.unique() if r <= run)
    if len(runs) < C["stale_weight_runs"]:
        return pd.DataFrame(al, columns=COLONNES)
    fenetre, recents = runs[-C["stale_weight_runs"]:], set(runs[-C["stale_silent_runs"]:])
    news = d[~d.series.isin(["nowcast", "revisions"]) & d.run.isin(fenetre)].dropna(subset=["value"])
    news = news[news.value.abs() > 1e-9]
    for n in sorted(d[d.run == run].nowcast.unique()):
        x = news[news.nowcast == n]
        poids = x.value.abs().groupby(x.series).sum()
        if poids.sum() == 0:
            continue
        muettes = sorted(set(poids.index) - set(x[x.run.isin(recents)].series))
        part = poids[muettes].sum() / poids.sum()
        if part >= C["stale_share"]:
            detail = ", ".join(f"{s} ({poids[s] / poids.sum():.0%})" for s in poids[muettes].sort_values(ascending=False).index[:5])
            al.append({"date": run, "check": "stale inputs", "nowcast": NOMS.get(n, n), "period": "", "series": ";".join(muettes),
                       "detail": f"{part:.0%} of the news of the last {len(fenetre)} runs came from inputs silent for "
                                 f"{C['stale_silent_runs']} runs: {detail}", "severity": 2})
    return pd.DataFrame(al, columns=COLONNES)


def information_mince(d, run):
    """IN-05: for each nowcast and period updated this run, the number of inputs that have brought news on the period
    since its first run, against the same number at the same run (k-th) of the past periods of the nowcast: alert when
    below info_share of their median (info_min_periods past periods at least). A period resting on few inputs at a
    point where it usually has many: inputs late, stopped or not downloaded."""
    al = []
    news = d[~d.series.isin(["nowcast", "revisions"]) & (d.run <= run)].dropna(subset=["value"])
    news = news[news.value.abs() > 1e-9]
    runs_p = d[d.series == "nowcast"].groupby(["nowcast", "period"]).run.apply(lambda x: sorted(set(x)))
    cette = d[(d.run == run) & (d.series == "nowcast")][["nowcast", "period"]].drop_duplicates()
    for _, c in cette.iterrows():
        mes_runs = [r for r in runs_p[(c.nowcast, c.period)] if r <= run]
        k = len(mes_runs)
        nombre = news[(news.nowcast == c.nowcast) & (news.period == c.period) & news.run.isin(mes_runs)].series.nunique()
        passes = []
        for (n, p), rs in runs_p.items():
            if n != c.nowcast or p == c.period or len(rs) < k or rs[k - 1] >= mes_runs[0]:
                continue  # same nowcast, an earlier period that had a k-th run before this period started
            passes.append(news[(news.nowcast == n) & (news.period == p) & news.run.isin(rs[:k])].series.nunique())
        if len(passes) < C["info_min_periods"] or k < C["info_min_runs"]:  # the first runs of a period are thin anyway
            continue
        med = float(np.median(passes))
        if med > 0 and nombre < C["info_share"] * med:
            al.append({"date": run, "check": "information thinner than usual", "nowcast": NOMS.get(c.nowcast, c.nowcast),
                       "period": c.period, "series": "",
                       "detail": f"{nombre} inputs with news after {k} runs, against a median of {med:g} at the same "
                                 f"run of {len(passes)} past periods; inputs late or not downloaded?", "severity": 2})
    return pd.DataFrame(al, columns=COLONNES)


def public_contre_production(w, wp, run):
    """OUT-12: level published on UNCTADstat (public archive) against the production output of the same run, nowcast and
    period. Runs the public archive does not have are skipped: the public side is checked by its own report."""
    al = []
    if wp is None or run not in set(wp.run):
        return pd.DataFrame(al, columns=COLONNES)
    m = w[w.run == run].merge(wp[wp.run == run], on=["nowcast", "period", "run"], suffixes=("", "_pub"))
    for _, r in m.iterrows():
        if abs(r.level - r.level_pub) > C["public_tolerance_pt"]:
            al.append({"date": run, "check": "public differs from production", "nowcast": NOMS.get(r.nowcast, r.nowcast),
                       "period": r.period, "series": "",
                       "detail": f"production {r.level:.3f}%, published {r.level_pub:.3f}% ({r.level_pub - r.level:+.3f} pt)",
                       "severity": 2})
    return pd.DataFrame(al, columns=COLONNES)


def actuels_nouveaux(w, actual, run, dossier):
    """Official figures (actual rows) new or changed since the last followed run before this one (one state file per
    run in `dossier`, so running the same run again gives the same result), with the last nowcast of their period made
    before this run. Without an earlier file (first run): nothing is reported, the figures become the reference. A
    change smaller than actual_tolerance_pt (a file saved again with rounding) is not a revision.
    Returns (alerts, current figures)."""
    act = actual.drop_duplicates(["nowcast", "period"], keep="last")[["nowcast", "period", "value"]]
    alertes = []
    avant = sorted(f[:-4] for f in os.listdir(dossier) if f.endswith(".csv") and f[:-4] < run) if os.path.isdir(dossier) else []
    if avant:
        vus = pd.read_csv(os.path.join(dossier, avant[-1] + ".csv"), sep=";", dtype={"nowcast": str, "period": str})
        cle = vus.set_index(["nowcast", "period"]).value.to_dict()
        for _, a in act.iterrows():
            ancien = cle.get((a.nowcast, a.period))
            if ancien is not None and abs(float(ancien) - a.value) < C["actual_tolerance_pt"]:
                continue
            avant = w[(w.nowcast == a.nowcast) & (w.period == a.period) & (w.run < run)]
            if not len(avant):
                continue  # a period this output never nowcast
            d = avant.iloc[-1].level - a.value
            quoi = "actual released" if ancien is None else "actual revised"
            # a figure outside everything seen before for this target: to check, not only for information (22.12.2026)
            h = np.concatenate([finis(w[(w.nowcast == a.nowcast) & (w.run < run)].level.values),
                                finis(act[(act.nowcast == a.nowcast) & (act.period != a.period)].value.values)])
            loin = len(h) >= C["range_min_levels"] and not (h.min() - marge(h.min(), h.max()) <= a.value
                                                            <= h.max() + marge(h.min(), h.max()))
            alertes.append({"date": run, "check": "actual released", "nowcast": NOMS.get(a.nowcast, a.nowcast),
                            "period": a.period, "series": "", "severity": 2 if loin else 1,
                            "detail": f"{quoi}: {a.value:.2f}%" + ("" if ancien is None else f" (was {float(ancien):.2f}%)")
                            + f", last nowcast {avant.iloc[-1].level:.2f}% on {avant.iloc[-1].run} "
                              f"(error {d:+.2f} pt)"
                            + (f"; outside the past range {h.min():.2f}% to {h.max():.2f}%: check the figure" if loin else "")})
    return pd.DataFrame(alertes, columns=COLONNES), act


def lire_brut(nc):
    """The production output file as it is (no conversion), for the structure checks."""
    return pd.read_csv(os.path.join(nc, "update_unctad_nowcasts/output/nowcast_data_output.csv"), dtype=str, keep_default_na=False)


def modeles_params(nc):
    par = pd.read_csv(os.path.join(nc, "update_unctad_nowcasts/parameters.csv"))
    return {CODE_PROD.get(r.target_variable, r.target_variable): set(r.explanatory_variables.split(",")) for _, r in par.iterrows()}


def fin_normale(w, n, p, precedent, run):
    """A period normally leaves the output when it is the oldest one of its nowcast and ended long enough before the
    run (config: period_end_days; a quarter is nowcast until its first official figure, a year of GDP much longer)."""
    avant = sorted(w[(w.run == precedent) & (w.nowcast == n)].period)
    if not avant or p != avant[0]:
        return False
    fin = (pd.Period(p, "Q") if "Q" in p else pd.Period(p, "Y")).end_time
    return (pd.Timestamp(run) - fin).days >= C["period_end_days"]["quarter" if "Q" in p else "year"]


def structure(brut, run, precedent, params, w):
    """Structure of the output file for one run (validation levels 0 and 1), added 03.12.2026 after the blind test."""
    alertes = []
    def alerte(check, nowcast, per, series, detail, gr):
        alertes.append({"date": run, "check": check, "nowcast": NOMS.get(nowcast, nowcast), "period": per,
                        "series": series, "detail": detail, "severity": gr})
    lisible = brut.target.isin(CODE_PROD) & brut.target_period.str.fullmatch(r"\d{4}-\d{2}-\d{2}")
    if (~lisible).any():
        alerte("unreadable rows", "ALL", "", "", f"{int((~lisible).sum())} rows with an unknown target or period, for example "
               f"'{brut[~lisible].iloc[0].to_dict()}'"[:250], 3)
    brut = brut[lisible]
    iso = brut.date_forecast.str.fullmatch(r"\d{4}-\d{2}-\d{2}")
    if (~iso).any():
        alerte("unreadable dates", "ALL", "", "", f"{int((~iso).sum())} rows with a run date not in YYYY-MM-DD, "
               f"for example '{brut.date_forecast[~iso].iloc[0]}'", 3)
    b = brut[brut.date_forecast == run].copy()
    b["nowcast"] = b.target.map(CODE_PROD).fillna(b.target)
    b["period"] = [periode(n, m) if len(m) >= 7 else m for n, m in zip(b.nowcast, b.target_period)]
    mois_p = b.target_period.str[5:7].astype(int)
    faux = b[((b.nowcast == "gdp") & (mois_p != 12)) | ((b.nowcast != "gdp") & ~mois_p.isin([3, 6, 9, 12]))]
    for (n, tp), g in faux.groupby(["nowcast", "target_period"]):
        alerte("impossible period", n, tp, "", f"period {tp} is not a {'year' if n == 'gdp' else 'quarter'} end ({len(g)} rows)", 3)
    dup = b[b.duplicated(["target", "target_period", "series"], keep=False)]
    for (n, p), g in dup.groupby(["nowcast", "period"]):
        alerte("duplicated rows", n, p, "", f"{len(g)} rows for {g.series.nunique()} series ({', '.join(sorted(set(g.series))[:4])})", 3)
    val = pd.to_numeric(b.value.str.strip(), errors="coerce")
    for (n, p, sr), g in b[val.isna() & (b.series != "actual")].groupby(["nowcast", "period", "series"]):
        alerte("missing value", n, p, sr, f"{sr}: value '{g.value.iloc[0]}' is not a number", 3)
    for (n, p), g in b[~b.series.isin(["nowcast", "revisions", "actual"])].groupby(["nowcast", "period"]):
        hors = sorted(set(g.series) - params.get(n, set(g.series)))
        if hors:
            alerte("input not in this model", n, p, hors[0], f"news from {', '.join(hors)}, not inputs of this model", 3)
    presents = b[b.series == "nowcast"]  # a period is there when its nowcast is: news alone do not count (22.12.2026)
    # a target period nowcast at the previous run, without its official figure yet, and absent now
    # (looking at the last runs, so the alert keeps firing while the period is missing)
    signales = set()
    if precedent:
        runs = sorted(w.run.unique())
        i = runs.index(run) if run in runs else len(runs)
        recents = w[w.run.isin(runs[max(0, i - C["missing_memory_runs"]):i])]
        maintenant = set(zip(presents.nowcast, presents.period))
        for (n, p), g in recents.groupby(["nowcast", "period"]):
            derniere = g.run.max()
            if (n, p) not in maintenant and not fin_normale(w, n, p, derniere, run) and n in set(b.nowcast):
                alerte("period missing", n, p, "", f"nowcast on {derniere}, missing on {run}", 2)
                signales.add((n, p))
    # quarterly nowcasts cover the same quarters: a quarter that the others have this run and this one has not
    trim = [n for n in ["merch_val", "merch_vol", "serv"] if n in set(b.nowcast)]
    for n in trim:
        autres = set().union(*[set(presents.period[presents.nowcast == m]) for m in trim if m != n]) if len(trim) > 1 else set()
        for p in sorted(autres - set(presents.period[presents.nowcast == n])):
            if (n, p) not in signales:
                alerte("period missing", n, p, "", f"the other quarterly nowcasts have {p} on {run}, this one has not", 2)
    return pd.DataFrame(alertes, columns=COLONNES)


def ecrire_rapport(al, run, precedent, source, fermees=None):
    suffixe = f"{run}_{source}"
    os.makedirs(os.path.join(ICI, "rapports"), exist_ok=True)
    al = al.sort_values(["severity", "nowcast", "check"], ascending=[False, True, True])
    al.to_csv(os.path.join(ICI, "rapports", f"outputs_alerts_{suffixe}.csv"), sep=";", index=False)
    lignes = [f"# Nowcast output checks – run of {run}", "",
              f"Source: {source} outputs. Compared with the run of {precedent}.", ""]
    comptes = {c: int((al.check == c).sum()) for c in ["check could not run", "no new run", "run missing", "unreadable rows", "unreadable dates", "impossible period",
              "duplicated rows", "missing value", "input not in this model",
              "period missing", "not published", "large change", "one series", "revisions", "news do not add up",
              "no movement", *NOUVEAUX, "actual released", "review log row not applied", "review log unreadable"]}
    lignes += suivi.compte_controles(comptes, "")
    niveaux = {3: "To check first", 2: "To check", 1: "For information"}
    if "status" in al:  # follow-up on: to act on, then to know; by status, most severe first inside each group
        agir = suivi.a_traiter(al.assign(series=al.nowcast.astype(str) + "|" + al.period.astype(str))) if len(al) else []
        for partie, titre_p, statut, titre in [(p, tp, s, ti) for p, tp in (
                [(al[agir], "To act on"), (al[~agir], "To know")] if len(al) else [])
                for s, ti in [("", ""), ("new", "New this run"), ("confirmed error", "Confirmed by the review, not resolved yet"),
                              ("ongoing", "Still open"), ("known issue", "Known issues (review log)")]]:
            if not statut:
                lignes += ["", f"## {titre_p} ({len(partie)})"] + ([] if len(partie) else ["Nothing this run."])
                continue
            sub = partie[partie.status == statut]
            if len(sub):
                lignes += ["", f"### {titre} ({len(sub)})", "", "| Priority | Nowcast | Period | Check | Since | Detail |",
                           "|---|---|---|---|---|---|"]
                lignes += [f"| {niveaux[int(r.severity)]} | {r.nowcast} | {r.period} | {r.check} | {r.first_seen} | {r.detail} |"
                           for _, r in sub.iterrows()]
        if fermees is not None and len(fermees):
            lignes += ["", f"## Resolved or closed since the last run ({len(fermees)})", "", "| Target | Check | Since | Status |",
                       "|---|---|---|---|"]
            lignes += [f"| {r.target} | {r.check} | {r.first_seen} | {r.status} |" for _, r in fermees.iterrows()]
    else:
        for gr, titre in niveaux.items():
            sub = al[al.severity == gr]
            if len(sub):
                lignes += ["", f"## {titre}", "", "| Nowcast | Period | Check | Detail |", "|---|---|---|---|"]
                lignes += [f"| {r.nowcast} | {r.period} | {r.check} | {r.detail} |" for _, r in sub.iterrows()]
    if not len(al):
        lignes += ["", "No alert this run."]
    lignes += ["", "Alerts are things to check, not confirmed errors. For 'one series', see the input checks of the same week."]
    with open(os.path.join(ICI, "rapports", f"outputs_check_{suffixe}.md"), "w") as f:
        f.write("\n".join(lignes) + "\n")
    print("\n".join(lignes[:8]))
    print(f"... {len(al)} alerts -> rapports/outputs_check_{suffixe}.md")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["production", "public"])
    ap.add_argument("--nowcasts", default=os.path.join(RACINE, "production_files", "nowcasts"))
    ap.add_argument("--date", help="run to check, YYYY-MM-DD (default: latest)")
    ap.add_argument("--replay", action="store_true", help="check every run of the history")
    ap.add_argument("--suivi", action="store_true", help="follow alerts across runs even with --date (default: latest run only)")
    ap.add_argument("--suivi-dir", default=ETAT, help="folder of the follow-up state (tests use a temporary one)")
    ap.add_argument("--journal", default=JOURNAL, help="review log (journal_revue.csv)")
    ap.add_argument("--today", help="date of the run, YYYY-MM-DD (default: today; tests set it)")
    a = ap.parse_args()
    if a.date:
        a.date = date.fromisoformat(a.date).isoformat()
    source = a.source or ("production" if os.path.exists(os.path.join(a.nowcasts, "update_unctad_nowcasts")) else "public")
    try:  # an output file that cannot be read at all gives a report that says so, not a crash
        d, actual, publies = lire_production(a.nowcasts) if source == "production" else lire_public(RACINE)
        if source == "production":  # rows with an unreadable run date are reported by the structure check, not used
            d = d[d.run.astype(str).str.fullmatch(r"\d{4}-\d{2}-\d{2}")]
            actual = actual[actual.run.astype(str).str.fullmatch(r"\d{4}-\d{2}-\d{2}")]
            brut, params = lire_brut(a.nowcasts), modeles_params(a.nowcasts)
        w = tableau_large(d)
        wp = None
        if source == "production":  # OUT-12: the public archive, when it is there (never required)
            try:
                wp = tableau_large(lire_public(RACINE)[0])
            except Exception:  # noqa: BLE001
                wp = None
    except Exception as e:  # noqa: BLE001
        jour = a.date or (a.today or date.today().isoformat())
        ecrire_rapport(pd.DataFrame([{"date": jour, "check": "check could not run", "nowcast": "ALL", "period": "",
                                      "series": "", "detail": f"reading the output file: {type(e).__name__}: {str(e)[:150]}",
                                      "severity": 3}]), jour, "", source)
        return
    runs = sorted(w.run.unique())
    def tout(r):
        morceaux = []
        for nom_, f in [("structure", lambda: structure(brut, r, runs[runs.index(r) - 1] if runs.index(r) else None, params, w)
                         if source == "production" else None),
                        ("value checks", lambda: controler(w, actual, r, publies)),
                        ("level out of range", lambda: hors_plage(w, actual, r)),
                        ("one input dominates", lambda: domine_periode(d, r)),
                        ("stale inputs", lambda: entrees_muettes(d, r)),
                        ("thinner information", lambda: information_mince(d, r)),
                        ("public vs production", lambda: public_contre_production(w, wp, r) if source == "production" else None)]:
            try:  # a check that fails on a damaged file says so and lets the others run (blind test, 03.12.2026)
                morceaux.append(f())
            except Exception as e:  # noqa: BLE001
                morceaux.append(pd.DataFrame([{"date": r, "check": "check could not run", "nowcast": "ALL", "period": "",
                                               "series": "", "detail": f"{nom_}: {type(e).__name__}: {str(e)[:150]}",
                                               "severity": 3}]))
        return pd.concat([m for m in morceaux if m is not None], ignore_index=True)
    if a.replay:
        al = pd.concat([tout(r) for r in runs[1:]], ignore_index=True)
        al.to_csv(os.path.join(ICI, "rapports", f"outputs_replay_{source}.csv"), sep=";", index=False)
        print(f"{len(runs)} runs, {len(al)} alerts -> rapports/outputs_replay_{source}.csv")
        print(al.groupby([al.date.str[:4], "check"]).size().unstack(fill_value=0))
        return
    runs = [r for r in runs if a.date is None or r <= a.date]
    if len(runs) < 2:
        sys.exit(f"Need at least two runs on or before {a.date}; found {len(runs)}.")
    al = tout(runs[-1])
    if a.date and runs[-1] != a.date:  # never check another run silently
        print(f"No run dated {a.date}: using the latest one before it, {runs[-1]}.")
        al = pd.concat([pd.DataFrame([{"date": runs[-1], "check": "run missing", "nowcast": "ALL", "period": "",
                                       "series": "", "detail": f"no run dated {a.date}; checked the previous one ({runs[-1]})",
                                       "severity": 3}]), al], ignore_index=True)
    if not a.date:  # on the latest data: has the weekly run happened at all?
        aujourd_hui = date.fromisoformat(a.today) if a.today else date.today()
        age = (aujourd_hui - date.fromisoformat(runs[-1])).days
        if age > C["max_days_without_run"]:
            al = pd.concat([pd.DataFrame([{"date": runs[-1], "check": "no new run", "nowcast": "ALL", "period": "", "series": "",
                                           "detail": f"latest run is {runs[-1]}, {age} days old", "severity": 3}]), al],
                           ignore_index=True)
    fermees = None
    # official figures released since the last followed run: only on the latest run of the file (in a replay of an
    # earlier run the file already holds later figures, which would be credited to that run; second review of lot 2)
    if (a.suivi or not a.date) and source == "production" and runs[-1] == sorted(w.run.unique())[-1]:
        try:
            dossier = os.path.join(a.suivi_dir, source, "actual_seen")
            os.makedirs(dossier, exist_ok=True)
            nouveaux, act = actuels_nouveaux(w, actual, runs[-1], dossier)
            al = pd.concat([al, nouveaux], ignore_index=True)
            act.to_csv(os.path.join(dossier, f"{runs[-1]}.csv"), sep=";", index=False)
        except Exception as e:  # noqa: BLE001
            al = pd.concat([al, pd.DataFrame([{"date": runs[-1], "check": "check could not run", "nowcast": "ALL",
                                               "period": "", "series": "", "severity": 3,
                                               "detail": f"actual released: {type(e).__name__}: {str(e)[:150]}"}])],
                           ignore_index=True)
    if a.suivi or not a.date:  # follow-up only on the latest run, or when asked
        x = al.assign(target=(al.nowcast.astype(str) + " " + al.period.astype(str)).str.strip(), month="", value="",
                      base="", part=al.series.fillna("").astype(str))
        vue, fermees = suivi.suivre(x, "outputs", a.date or runs[-1], os.path.join(a.suivi_dir, source), a.journal,
                                    reporter_evenements=False,
                                    cote_journal="outputs" if source == "production" else "outputs public")
        al = vue if len(vue) else al.iloc[0:0].assign(status="", first_seen="")
        al = al.reindex(columns=list(dict.fromkeys(list(al.columns) + COLONNES)))  # only carried rows: no alert columns
        al[["date", "nowcast", "period", "series"]] = al[["date", "nowcast", "period", "series"]].astype(object)
        if len(al):  # rows carried from the state or added by the review log: rebuilt from the target
            reprises = al.nowcast.isna()
            if "target" in al:
                cible = al.target.astype(str).str.extract(r"^(?P<n>.*\S)\s+(?P<p>\d{4}(?:Q[1-4]|-\d{2}(?:-\d{2})?)?)$")
                al.loc[reprises & cible.n.notna(), "period"] = cible.p
                al.loc[reprises, "nowcast"] = cible.n.where(cible.n.notna(), al.target)
            al["nowcast"] = al.nowcast.fillna("ALL")
            al["period"] = al.period.fillna("")
            if "part" in al:
                al.loc[reprises, "series"] = al.loc[reprises, "part"]
            al.loc[reprises, "date"] = a.date or runs[-1]
    if a.date and runs[-1] != a.date:
        ecrire_rapport(al, a.date, runs[-1], source, fermees)  # named after the requested run, so a missing run cannot go unseen
    else:
        ecrire_rapport(al, runs[-1], runs[-2], source, fermees)


if __name__ == "__main__":
    main()
