"""
Test 2 : mesurer l'impact d'une erreur SANS réentraîner le modèle (TM, sous-question 3).

Idée : l'erreur porte sur le dernier mois, après le dernier trimestre où la cible est connue. Elle n'entre donc pas
(ou presque pas : désaisonnalisation STL) dans les données d'entraînement. On entraîne le modèle une fois, sans erreur,
puis on relance seulement la prédiction sur les données avec erreur : quelques secondes au lieu de ~30.

1. Validation : pour les séries de courbe_taille_erreur.py, on compare cet impact « rapide » à l'impact mesuré en
   réentraînant (mêmes graines, mêmes tailles).
2. Sensibilité de TOUTES les variables du modèle : impact d'une erreur de -1 et +1 écart robuste, d'où la pente
   (points de nowcast par écart) et, en unités naturelles, par point de variation de la série.

Lancement (environnement conda « nowcast ») :
    python replique_nowcast/sensibilite_sans_reentrainement.py
Résultats : replique_nowcast/resultats/sensibilite_<date>.csv, .md, et validation_rapide_<date>.csv.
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

from nowcast_lstm.LSTM import LSTM  # noqa: E402


def predire(modele, data, dernier_trimestre, graine):
    torch.manual_seed(graine)
    np.random.seed(graine)
    pred = modele.predict(data, only_actuals_obs=False)
    pred["date"] = pd.to_datetime(pred["date"])
    out = {}
    for m in (3, 6):
        d = dernier_trimestre + pd.DateOffset(months=m)
        p = pred.loc[pred.date == d, "predictions"]
        out[f"{d.year}Q{(d.month - 1) // 3 + 1}"] = 100 * p.iloc[0] if len(p) else np.nan
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-11-10")
    ap.add_argument("--graines", default="1,2")
    ap.add_argument("--tailles_validation", default="-5,-1,1,5")
    ap.add_argument("--remplissage", default="ARMA")
    o = ap.parse_args()
    graines = [int(g) for g in o.graines.split(",")]
    tailles_val = [float(k) for k in o.tailles_validation.split(",")]

    courbe = os.path.join(SORTIE, f"courbe_taille_{o.date}.csv")
    cv = pd.read_csv(courbe, sep=";") if os.path.exists(courbe) else pd.DataFrame(columns=["id"])
    series_val = [s for s in cv.id.unique() if s != "aucune"]

    base = pd.read_csv(os.path.join(COLLECTE, "base_versions.csv"), sep=";", dtype=str, keep_default_na=False)
    base["valeur"] = pd.to_numeric(base["valeur"], errors="coerce")
    etat = rc.etat(base, o.date)
    cor = pd.read_csv(os.path.join(COLLECTE, "correspondance_series_cnuced.csv"), sep=";", dtype=str).set_index("id")
    audit = sorted(f for f in os.listdir(COLLECTE) if f.startswith("audit_series_") and f.endswith(".csv"))[-1]
    poids = pd.read_csv(os.path.join(COLLECTE, audit), sep=";").set_index("id")["poids_valeur_pp"]

    lignes = []
    t0, faits, total = time.time(), 0, None
    for g in graines:
        a = R.parser().parse_args(["--date", o.date, "--remplissage", o.remplissage, "--graine", str(g)])
        torch.manual_seed(g)
        np.random.seed(g)
        d = R.construire(a)
        data, dt, variables = d["data"], d["dernier_trimestre"], d["variables"]
        entr = data[data.date <= dt].copy()
        remplissage = "ARMA" if a.remplissage == "ARMA" else np.nanmean
        modele = LSTM(entr, "target", n_timesteps=a.n_timesteps, n_models=a.n_models, train_episodes=a.episodes,
                      fill_na_func=np.nanmean, fill_ragged_edges_func=remplissage)
        print(f"graine {g} : entraînement unique...")
        modele.train(quiet=True)
        ref = predire(modele, data, dt, g)
        print(f"graine {g} : nowcast sans erreur {', '.join(f'{t} {v:.2f}' for t, v in ref.items())}")
        taches = [(sid, k) for sid in variables for k in sorted(set([-1.0, 1.0] + (tailles_val if sid in series_val else [])))]
        total = total or len(taches) * len(graines)
        for sid, k in taches:
            a2 = copy.copy(a)
            a2.injecter, a2.k_revision = f"revision:{sid}", k
            d2 = R.construire(a2)
            e1, e2 = data[data.date <= dt].drop(columns="date"), d2["data"][d2["data"].date <= dt].drop(columns="date")
            touche = not np.allclose(e1.to_numpy(float), e2.to_numpy(float), equal_nan=True)
            p = predire(modele, d2["data"], dt, g)
            ligne = {"graine": g, "id": sid, "k": k, "touche_entrainement": touche}
            for t in ref:
                ligne[f"impact_rapide_{t}"] = p[t] - ref[t]
            lignes.append(ligne)
            faits += 1
            reste = (time.time() - t0) / faits * (total - faits)
            print(f"[{faits}/{total}] graine {g} {sid} k={k:+g} -> "
                  + ", ".join(f"{t} {ligne[f'impact_rapide_{t}']:+.3f}" for t in ref) + f"  (reste ~{reste / 60:.0f} min)")
    res = pd.DataFrame(lignes)
    trims = list(ref)
    res.to_csv(os.path.join(SORTIE, f"impacts_rapides_{o.date}.csv"), sep=";", index=False)

    md = [f"# Impact of an input error without retraining, replica of the merchandise value nowcast, data as of {o.date}", ""]

    # 1. Validation contre l'impact mesuré en réentraînant
    if len(cv) and series_val:
        refv = cv[cv.id == "aucune"].drop_duplicates("graine").set_index("graine")
        vrai = cv[cv.id != "aucune"].copy()
        for t in trims:
            vrai[f"impact_reentraine_{t}"] = vrai[f"nowcast_{t}"] - vrai.graine.map(refv[f"nowcast_{t}"])
        val = res.merge(vrai[["graine", "id", "k"] + [f"impact_reentraine_{t}" for t in trims]], on=["graine", "id", "k"])
        val.to_csv(os.path.join(SORTIE, f"validation_rapide_{o.date}.csv"), sep=";", index=False)
        md += ["## 1. Fast impact (no retraining) vs impact measured with retraining", "",
               f"{len(val)} comparisons (series x size x seed).", "", "| Quarter | Correlation | Largest gap (pp) | Mean gap (pp) |",
               "|---|---|---|---|"]
        for t in trims:
            x, y = val[f"impact_rapide_{t}"], val[f"impact_reentraine_{t}"]
            md.append(f"| {t} | {np.corrcoef(x, y)[0, 1]:.4f} | {(x - y).abs().max():.3f} | {(x - y).abs().mean():.3f} |")
        md += ["", f"Training data changed by the error (STL two-sided adjustment): "
               f"{int(res.touche_entrainement.sum())} of {len(res)} runs.", ""]

    # 2. Sensibilité de toutes les variables
    pm = res[res.k.isin([-1.0, 1.0])].pivot_table(index=["graine", "id"], columns="k",
                                                  values=[f"impact_rapide_{t}" for t in trims])
    sens = pd.DataFrame({t: (pm[(f"impact_rapide_{t}", 1.0)] - pm[(f"impact_rapide_{t}", -1.0)]) / 2 for t in trims})
    sens = sens.groupby("id").mean()
    unite = {}
    for sid in sens.index:
        tr = cor.at[sid, "transformation_cnuced"] if sid in cor.index else "growthr"
        s = etat[sid].dropna().astype(float)
        s1 = R.injecter(s, "revision", tr, 1.0)
        unite[sid] = rc.variations(s1, tr).iloc[-1] - rc.variations(s, tr).iloc[-1]
    sens["un_ecart_en_points"] = pd.Series(unite)
    sens["transformation"] = [cor.at[i, "transformation_cnuced"] if i in cor.index else "growthr" for i in sens.index]
    sens["poids_valeur_pp"] = poids.reindex(sens.index).values
    for t in trims:
        sens[f"par_point_{t}"] = sens[t] / sens.un_ecart_en_points
    sens["sensibilite_max_abs"] = sens[trims].abs().max(axis=1)
    sens = sens.sort_values("sensibilite_max_abs", ascending=False)
    sens.to_csv(os.path.join(SORTIE, f"sensibilite_{o.date}.csv"), sep=";")
    rang_p = sens.poids_valeur_pp.rank(ascending=False)
    rang_s = sens.sensibilite_max_abs.rank(ascending=False)
    md += ["## 2. Sensitivity of every input series", "",
           "Sensitivity = nowcast change (pp) for an error of one robust SD in the latest change of the series "
           f"(mean of seeds {', '.join(map(str, graines))}). 'One SD' is given in the series' own unit "
           "(points of monthly growth in %, or points of difference).", "",
           f"Rank correlation between published weight and sensitivity: {rang_p.corr(rang_s, method='spearman'):.2f}.", "",
           "| Series | Published weight (pp) | One SD = | " + " | ".join(f"Sensitivity {t} (pp per SD)" for t in trims)
           + " | " + " | ".join(f"{t} per point" for t in trims) + " |", "|" + "---|" * (3 + 2 * len(trims))]
    for sid, r in sens.iterrows():
        md.append(f"| {sid} | {r.poids_valeur_pp:.2f} | {r.un_ecart_en_points:.2f} {'%' if r.transformation == 'growthr' else 'pts'} | "
                  + " | ".join(f"{r[t]:+.3f}" for t in trims) + " | "
                  + " | ".join(f"{r[f'par_point_{t}']:+.4f}" for t in trims) + " |")
    open(os.path.join(SORTIE, f"sensibilite_{o.date}.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
