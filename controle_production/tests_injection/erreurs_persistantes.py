"""Persistent errors (03.12.2026): an error that arrived LAST week and is still in the data this week.

A unit error (x10) or a shock (10 typical changes) is put into the newest month of last week's database, and kept in
this week's database (the source did not correct it). We check whether last week's run flags it, and whether this
week's run still does, without and with the follow-up of alerts (suivi_alertes.py). Usage: python3 erreurs_persistantes.py [--weeks 30] [--seed 21]. Writes erreurs_persistantes.csv.
"""
import argparse, os, tempfile
import numpy as np
import pandas as pd

import injecter_entrees as ie

ch, ICI = ie.ch, ie.ICI


def lancer_suivi(jour, dossier, etat, journal):
    """controle_hebdo.main() unchanged, with the follow-up switched on in a temporary state folder."""
    import contextlib, io, sys
    ch.ICI = dossier
    sys.argv = ["controle_hebdo.py", "--nowcasts", ie.NC, "--date", jour, "--suivi", "--suivi-dir", etat, "--journal", journal]
    with contextlib.redirect_stdout(io.StringIO()):
        ch.main()
    return pd.read_csv(os.path.join(dossier, "rapports", f"alerts_{jour}.csv"), sep=";", dtype=str, keep_default_na=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weeks", type=int, default=30)
    ap.add_argument("--seed", type=int, default=21)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    cat, modeles = ch.lire(ie.NC)
    brut, cvs = ch.bases(ie.NC, ""), ch.bases(ie.NC, "_sa")
    jours = sorted(d for d in brut if d in cvs and "2021-02-01" <= d <= "2026-12-01")
    tmp = tempfile.mkdtemp(prefix="persist_")
    lignes = []
    for jour in sorted(rng.choice(jours, size=a.weeks, replace=False)):
        avant = [d for d in sorted(cvs) if d < jour]
        veille, avant_veille = avant[-1], avant[-2]
        sv, sav = ie.lire(cvs[veille], parse_dates=["date"]), ie.lire(cvs[avant_veille], parse_dates=["date"])
        bv, bj, sj = (ie.lire(brut[veille], parse_dates=["date"]), ie.lire(brut[jour], parse_dates=["date"]),
                      ie.lire(cvs[jour], parse_dates=["date"]))
        for v in sorted(modeles):
            if not all(v in x for x in (sv, sav, bv, bj, sj)):
                continue
            x, p = sv.set_index("date")[v].dropna(), sav.set_index("date")[v].dropna()
            nv = x.index.difference(p.index)
            niveau = str(cat.at[v, "transformation"]).startswith("growthr")
            if not len(nv) or len(x) < 36 or not niveau:
                continue
            m = nv.max()
            if m not in sj.set_index("date")[v].dropna().index:
                continue
            for err in ["scale_x10", "shock_10"]:
                copies = []
                for d in (bv, sv, bj, sj):
                    d = d.copy()
                    i = d.index[d.date == m]
                    if err == "scale_x10":
                        d.loc[i, v] = d.loc[i, v] * 10
                    else:
                        c = x.pct_change(fill_method=None)
                        h = c[(c.index < m) & (c.index >= m - pd.DateOffset(years=10))].dropna()
                        mad = (h - h.median()).abs().median() * 1.4826
                        d.loc[i, v] = d.loc[i, v] * (1 + 10 * mad)
                    copies.append(d)
                res = {}
                for semaine, (b, s) in [(veille, copies[:2]), (jour, copies[2:])]:
                    ie.REMPLACE.clear()
                    if semaine == jour:  # last week's files keep the error too (it was never corrected)
                        ie.REMPLACE[brut[veille]], ie.REMPLACE[cvs[veille]] = copies[0], copies[1]
                    ie.REMPLACE[brut[semaine]], ie.REMPLACE[cvs[semaine]] = b, s
                    try:
                        al = ie.lancer(semaine, tmp)
                    finally:
                        ie.REMPLACE.clear()
                    propre = ie.lancer(semaine, tmp)
                    res[semaine] = set(al.loc[al.series == v, "check"]) - set(propre.loc[propre.series == v, "check"])
                # same two weeks with the follow-up switched on (temporary state and empty review log)
                etat = tempfile.mkdtemp(prefix="suivi_")
                journal = os.path.join(etat, "journal.csv")
                open(journal, "w").write("date;side;check;target;month;verdict;comment\n")
                statut = ""
                for semaine, (b, s) in [(veille, copies[:2]), (jour, copies[2:])]:
                    ie.REMPLACE.clear()
                    if semaine == jour:
                        ie.REMPLACE[brut[veille]], ie.REMPLACE[cvs[veille]] = copies[0], copies[1]
                    ie.REMPLACE[brut[semaine]], ie.REMPLACE[cvs[semaine]] = b, s
                    try:
                        al = lancer_suivi(semaine, tmp, etat, journal)
                    finally:
                        ie.REMPLACE.clear()
                    if semaine == jour:
                        vus = al[(al.series == v) & al.check.isin(["possible scale error", "unusual new value"])]
                        statut = ", ".join(sorted(set(vus.status))) if len(vus) else ""
                lignes.append({"week": jour, "series": v, "month": f"{m:%Y-%m}", "error": err,
                               "status_this_week_with_follow_up": statut,
                               "flagged_last_week": ", ".join(sorted(res[veille])), "flagged_this_week": ", ".join(sorted(res[jour]))})
            break  # one series per week is enough
    r = pd.DataFrame(lignes)
    r.to_csv(os.path.join(ICI, "erreurs_persistantes.csv"), sep=";", index=False)
    r["last"], r["this"] = r.flagged_last_week != "", r.flagged_this_week != ""
    r["this_with_follow_up"] = r.status_this_week_with_follow_up != ""
    print(r.groupby("error")[["last", "this", "this_with_follow_up"]].mean().round(2).to_string())
    print(r.status_this_week_with_follow_up.value_counts().to_string())


if __name__ == "__main__":
    main()
