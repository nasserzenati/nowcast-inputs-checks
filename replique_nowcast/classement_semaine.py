"""
Classer les données d'une vraie semaine par leur ENJEU pour le nowcast, et comparer au classement par z (TM, sous-question 3).

Pour une date de publication de la CNUCED (mardi), on prend tout ce que la collecte a vu arriver dans la semaine
(nouvelles périodes et révisions, base_versions.csv), pour les séries du modèle. Pour chaque « élément à vérifier » :
- une nouvelle valeur : on la remplace par sa valeur attendue (dernier niveau x (1 + variation médiane de la série)) ;
- les révisions d'une série dans la semaine : on remet les valeurs d'avant la semaine.
On relance la prédiction (modèle entraîné une seule fois, validé au test 2) : l'écart obtenu est l'ENJEU de l'élément,
c'est-à-dire de combien le nowcast serait faux si l'élément était une erreur et que la vérité était la valeur attendue.

On compare ensuite deux ordres de vérification : par |z| (ce que fait le rapport aujourd'hui) et par enjeu.
Attention : mesurer la couverture de l'enjeu avec le classement par enjeu est circulaire (il est optimal par
construction). La comparaison montre ce que le classement par z laisse de côté ; l'évaluation indépendante se fera
avec des erreurs injectées dans ces vraies semaines.

Lancement (environnement conda « nowcast ») :
    python replique_nowcast/classement_semaine.py                    # semaines du 03.11 et du 10.11, graine 1
    python replique_nowcast/classement_semaine.py --dates 2026-11-17   # une autre semaine
Résultats : replique_nowcast/resultats/classement_semaine_<date>.csv et classement_semaines.md
"""
import argparse
import copy
import os
import sys
import time

import numpy as np
import pandas as pd
import torch

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
import replique as R  # noqa: E402
from experience_erreurs import COLLECTE, SORTIE, rc  # noqa: E402
from sensibilite_sans_reentrainement import predire  # noqa: E402

from nowcast_lstm.LSTM import LSTM  # noqa: E402

PART = 0.80  # part de l'enjeu total à couvrir


def elements_semaine(base, cor, debut, fin, variables):
    """Éléments à vérifier de la semaine ]debut, fin] : nouvelles valeurs (une par période) et révisions (une par série)."""
    sem = base[(base.debut_validite > debut) & (base.debut_validite <= fin) & base.id.isin(variables)]
    apres, avant = rc.etat(base, fin), rc.etat(base, debut)
    out = []
    for sid, g in sem.groupby("id"):
        tr = cor.at[sid, "transformation_cnuced"] if sid in cor.index else "growthr"
        s = apres[sid].dropna().astype(float)
        ch = rc.variations(s, tr)
        nouv = sorted(g.loc[g.type == "nouvelle", "periode"].unique())
        for p in nouv:
            histo = ch.drop(nouv, errors="ignore")
            med, sc = rc.echelle(histo)
            i = list(s.index).index(p)
            if i == 0 or pd.isna(med):
                continue
            prev = s.iloc[i - 1]
            attendu = prev * (1 + med / 100) if tr == "growthr" else prev + med
            c = ch.get(p, np.nan)
            out.append({"id": sid, "element": f"new {p}", "periodes": [p], "remplacement": {p: attendu},
                        "valeur": s[p], "valeur_attendue": attendu, "z": (c - med) / sc if pd.notna(sc) else np.nan,
                        "alerte_rapport": bool(pd.notna(sc) and abs((c - med) / sc) >= rc.Z_ATYPIQUE)})
        rev = sorted(p for p in g.loc[g.type == "révisée", "periode"].unique() if p in avant.get(sid, pd.Series(dtype=float)).index)
        if rev:
            ancien = avant[sid].dropna().astype(float)
            ch_a = rc.variations(ancien, tr)
            _, sc = rc.echelle(ch_a)
            com = ch.index.intersection(ch_a.index)
            dlt = (ch[com] - ch_a[com]).abs().dropna()
            taille = dlt.max() / sc if len(dlt) and pd.notna(sc) and sc > 0 else np.nan
            out.append({"id": sid, "element": f"revisions ({len(rev)} periods, {rev[0]} to {rev[-1]})", "periodes": rev,
                        "remplacement": {p: ancien[p] for p in rev}, "valeur": np.nan, "valeur_attendue": np.nan,
                        "z": taille, "alerte_rapport": bool(pd.notna(taille) and taille >= rc.Z_REVISION)})
    return out


def couverture(enjeu_trie, total):
    """Nombre d'éléments à vérifier, dans cet ordre, pour couvrir PART de l'enjeu total."""
    if total <= 0:
        return 0
    cum = np.cumsum(enjeu_trie) / total
    return int(np.argmax(cum >= PART - 1e-12) + 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dates", default="2026-11-03,2026-11-10")
    ap.add_argument("--graine", type=int, default=1)
    ap.add_argument("--remplissage", default="ARMA")
    ap.add_argument("--desaison", default="x13", choices=["stl", "x13"])
    o = ap.parse_args()
    suff = "_x13" if o.desaison == "x13" else ""

    base = pd.read_csv(os.path.join(COLLECTE, "base_versions.csv"), sep=";", dtype=str, keep_default_na=False)
    base["valeur"] = pd.to_numeric(base["valeur"], errors="coerce")
    cor = pd.read_csv(os.path.join(COLLECTE, "correspondance_series_cnuced.csv"), sep=";", dtype=str).set_index("id")
    md = ["# Weekly items ranked by stake for the nowcast vs by robust z (replica, merchandise value nowcast)", "",
          "Stake = how much the nowcast would be off if the item were wrong and the truth were its expected value "
          "(new value: last level x (1 + median change); revisions: values before the week). "
          f"Seed {o.graine}. Coverage = items to check, in that order, to cover {PART:.0%} of the total stake.", "",
          "Note: coverage by the stake ranking is optimal by construction; the comparison shows what the z ranking misses.", ""]

    for date in o.dates.split(","):
        debut = (pd.Timestamp(date) - pd.Timedelta(days=7)).strftime("%Y-%m-%d")
        a = R.parser().parse_args(["--date", date, "--remplissage", o.remplissage, "--graine", str(o.graine),
                                   "--desaison", o.desaison])
        torch.manual_seed(o.graine)
        np.random.seed(o.graine)
        d = R.construire(a)
        data, dt, variables = d["data"], d["dernier_trimestre"], d["variables"]
        elements = elements_semaine(base, cor, debut, date, variables)
        print(f"{date} : {len(elements)} éléments à vérifier. Entraînement unique...")
        modele = LSTM(data[data.date <= dt].copy(), "target", n_timesteps=a.n_timesteps, n_models=a.n_models,
                      train_episodes=a.episodes, fill_na_func=np.nanmean,
                      fill_ragged_edges_func="ARMA" if a.remplissage == "ARMA" else np.nanmean)
        modele.train(quiet=True)
        ref = predire(modele, data, dt, o.graine)
        trims = list(ref)
        t0 = time.time()
        for i, e in enumerate(elements, 1):
            a2 = copy.copy(a)
            a2.remplacements = {e["id"]: e["remplacement"]}
            p = predire(modele, R.construire(a2)["data"], dt, o.graine)
            for t in trims:
                e[f"enjeu_{t}"] = ref[t] - p[t]  # contribution de l'élément au nowcast, face à la valeur attendue
            reste = (time.time() - t0) / i * (len(elements) - i)
            print(f"[{i}/{len(elements)}] {e['id']} {e['element']} -> "
                  + ", ".join(f"{t} {e[f'enjeu_{t}']:+.3f}" for t in trims) + f"  (reste ~{reste / 60:.0f} min)")
        df = pd.DataFrame(elements).drop(columns=["periodes", "remplacement"])
        df["enjeu"] = df[[f"enjeu_{t}" for t in trims]].abs().max(axis=1)
        df["rang_z"] = df.z.abs().rank(ascending=False, method="first")
        df["rang_enjeu"] = df.enjeu.rank(ascending=False, method="first")
        df = df.sort_values("enjeu", ascending=False)
        df.to_csv(os.path.join(SORTIE, f"classement_semaine_{date}{suff}.csv"), sep=";", index=False)

        total = df.enjeu.sum()
        n_z = couverture(df.sort_values("z", key=abs, ascending=False).enjeu.to_numpy(), total)
        n_e = couverture(df.enjeu.to_numpy(), total)
        top5 = lambda col: df.sort_values(col, key=abs, ascending=False).head(5).enjeu.sum() / total if total else 0
        alertes = df[df.alerte_rapport]
        md += [f"## Week ending {date}", "",
               f"Nowcast without change: {', '.join(f'{t} {v:.2f}' for t, v in ref.items())}. "
               f"Items: {len(df)} ({int(df.element.str.startswith('new').sum())} new values, "
               f"{int(df.element.str.startswith('rev').sum())} series with revisions). Total stake: {total:.2f} pp.", "",
               f"- Items to check to cover {PART:.0%} of the stake: **{n_z} by robust z** vs **{n_e} by stake**.",
               f"- Share of the stake in the top 5: {top5('z'):.0%} by z, {top5('enjeu'):.0%} by stake.",
               f"- Items flagged by the weekly report: {len(alertes)}, holding {alertes.enjeu.sum() / total if total else 0:.0%} of the stake.", "",
               "| Rank by stake | Rank by z | Series | Item | Value -> expected | Robust z (revision: size in SD) | "
               + " | ".join(f"Stake {t} (pp)" for t in trims) + " | Flagged by report |",
               "|" + "---|" * (7 + len(trims))]
        for _, r in df.iterrows():
            v = f"{r.valeur:.4g} -> {r.valeur_attendue:.4g}" if pd.notna(r.valeur) else ""
            md.append(f"| {int(r.rang_enjeu)} | {int(r.rang_z)} | {r.id} | {r.element} | {v} | "
                      f"{'' if pd.isna(r.z) else f'{r.z:+.1f}'} | "
                      + " | ".join(f"{r[f'enjeu_{t}']:+.3f}" for t in trims) + f" | {'yes' if r.alerte_rapport else ''} |")
        md.append("")
    open(os.path.join(SORTIE, f"classement_semaines{suff}.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
