"""
Évaluation indépendante du classement par enjeu (TM, sous-questions 2 et 3).

Dans une vraie semaine (éléments de classement_semaine.py), on glisse UNE erreur au hasard dans une nouvelle valeur :
sa variation est décalée de k écarts robustes, |k| tiré entre 0,5 et 4, signe au hasard (un signe inversé est un cas
particulier). On recalcule le z et l'enjeu de l'élément faussé, puis on regarde à quel rang il arrive dans la liste
de vérification de la semaine :
- ordre par |z| (ce que fait le rapport aujourd'hui),
- ordre par enjeu (score proposé),
- ordre au hasard (référence : rang moyen (n+1)/2).
On répète l'expérience N fois. Les erreurs d'échelle (x10) ne sont pas tirées : elles sont toujours repérées.

Calcul : enjeu de l'élément faussé = enjeu sans erreur + impact de l'erreur (une seule prédiction par essai,
le modèle étant presque linéaire, test 1 ; modèle entraîné une fois, validé au test 2).

Lancement (environnement conda « nowcast ») :
    python replique_nowcast/evaluation_classement.py                 # semaine du 10.11, 100 essais (~10 min)
    python replique_nowcast/evaluation_classement.py --essais 200
Résultats : replique_nowcast/resultats/evaluation_classement_<date>.csv et .md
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
from classement_semaine import elements_semaine  # noqa: E402
from experience_erreurs import COLLECTE, SORTIE, rc  # noqa: E402
from sensibilite_sans_reentrainement import predire  # noqa: E402

from nowcast_lstm.LSTM import LSTM  # noqa: E402

SEUIL_IMPACT = 0.10


def rang(valeurs, i):
    """Rang (1 = vérifié en premier) de l'élément i quand on trie par valeur décroissante ; ex aequo : pire cas."""
    v = np.asarray(valeurs, float)
    return int((v > v[i]).sum() + (v[np.arange(len(v)) != i] == v[i]).sum() + 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-11-10")
    ap.add_argument("--essais", type=int, default=100)
    ap.add_argument("--k_min", type=float, default=0.5)
    ap.add_argument("--k_max", type=float, default=4.0)
    ap.add_argument("--graine", type=int, default=1)
    ap.add_argument("--tirage", type=int, default=2026, help="graine du tirage des erreurs")
    ap.add_argument("--remplissage", default="ARMA")
    o = ap.parse_args()
    rng = np.random.default_rng(o.tirage)

    base = pd.read_csv(os.path.join(COLLECTE, "base_versions.csv"), sep=";", dtype=str, keep_default_na=False)
    base["valeur"] = pd.to_numeric(base["valeur"], errors="coerce")
    cor = pd.read_csv(os.path.join(COLLECTE, "correspondance_series_cnuced.csv"), sep=";", dtype=str).set_index("id")
    debut = (pd.Timestamp(o.date) - pd.Timedelta(days=7)).strftime("%Y-%m-%d")

    a = R.parser().parse_args(["--date", o.date, "--remplissage", o.remplissage, "--graine", str(o.graine)])
    torch.manual_seed(o.graine)
    np.random.seed(o.graine)
    d = R.construire(a)
    data, dt, variables = d["data"], d["dernier_trimestre"], d["variables"]
    elements = elements_semaine(base, cor, debut, o.date, variables)
    print(f"{o.date} : {len(elements)} éléments dans la semaine. Entraînement unique...")
    modele = LSTM(data[data.date <= dt].copy(), "target", n_timesteps=a.n_timesteps, n_models=a.n_models,
                  train_episodes=a.episodes, fill_na_func=np.nanmean,
                  fill_ragged_edges_func="ARMA" if a.remplissage == "ARMA" else np.nanmean)
    modele.train(quiet=True)
    ref = predire(modele, data, dt, o.graine)
    trims = list(ref)

    # enjeu sans erreur de chaque élément
    t0 = time.time()
    for i, e in enumerate(elements, 1):
        a2 = copy.copy(a)
        a2.remplacements = {e["id"]: e["remplacement"]}
        p = predire(modele, R.construire(a2)["data"], dt, o.graine)
        e["enjeu_vec"] = np.array([ref[t] - p[t] for t in trims])
        print(f"enjeu sans erreur [{i}/{len(elements)}] {e['id']} {e['element']}")
    z0 = np.array([abs(e["z"]) if pd.notna(e["z"]) else 0.0 for e in elements])
    enjeu0 = np.array([np.abs(e["enjeu_vec"]).max() for e in elements])
    nouvelles = [i for i, e in enumerate(elements) if e["element"].startswith("new")]

    # historique de chaque série (pour décaler la variation en unités d'écart robuste)
    apres = rc.etat(base, o.date)
    lignes = []
    for n in range(1, o.essais + 1):
        i = int(rng.choice(nouvelles))
        e = elements[i]
        k = float(rng.choice([-1, 1]) * rng.uniform(o.k_min, o.k_max))
        sid, p = e["id"], e["element"].split()[-1]
        tr = cor.at[sid, "transformation_cnuced"] if sid in cor.index else "growthr"
        s = apres[sid].dropna().astype(float)
        ch = rc.variations(s, tr)
        med, sc = rc.echelle(ch.drop([q for q in ch.index if q >= p], errors="ignore"))
        j = list(s.index).index(p)
        prev, c = s.iloc[j - 1], ch[p]
        faux = prev * (1 + (c + k * sc) / 100) if tr == "growthr" else s[p] + k * sc
        a2 = copy.copy(a)
        a2.remplacements = {sid: {p: faux}}
        pc = predire(modele, R.construire(a2)["data"], dt, o.graine)
        impact = np.array([pc[t] - ref[t] for t in trims])
        z_err = abs((c + k * sc - med) / sc)
        zs, ens = z0.copy(), enjeu0.copy()
        zs[i], ens[i] = z_err, np.abs(e["enjeu_vec"] + impact).max()
        ligne = {"essai": n, "id": sid, "periode": p, "k": round(k, 2), "valeur_juste": s[p], "valeur_fausse": faux,
                 "z_faux": round(z_err, 2), "repere_par_rapport": z_err >= rc.Z_ATYPIQUE,
                 "impact_max_abs": np.abs(impact).max(), "rang_z": rang(zs, i), "rang_enjeu": rang(ens, i),
                 "n_elements": len(elements)}
        for t, v in zip(trims, impact):
            ligne[f"impact_{t}"] = v
        lignes.append(ligne)
        reste = (time.time() - t0) / (n + len(elements)) * (o.essais - n)
        print(f"[{n}/{o.essais}] {sid} {p} k={k:+.2f} impact {np.abs(impact).max():.3f} -> rang z {ligne['rang_z']}, "
              f"rang enjeu {ligne['rang_enjeu']} sur {len(elements)}  (reste ~{reste / 60:.0f} min)")

    df = pd.DataFrame(lignes)
    df.to_csv(os.path.join(SORTIE, f"evaluation_classement_{o.date}.csv"), sep=";", index=False)
    n_el = len(elements)

    def bloc(sous, titre):
        if sous.empty:
            return [f"### {titre}", "", "No trial.", ""]
        poids = sous.impact_max_abs / sous.impact_max_abs.sum()
        lignes_md = [f"### {titre} ({len(sous)} trials)", "",
                     "| Checking order | Mean rank of the wrong value | Found in the first 3 checks | Found in the first 5 | "
                     "Share of error impact found in the first 3 |", "|---|---|---|---|---|"]
        for nom, col in [("By robust z (current report)", "rang_z"), ("By stake (proposed)", "rang_enjeu")]:
            lignes_md.append(f"| {nom} | {sous[col].mean():.1f} | {(sous[col] <= 3).mean():.0%} | {(sous[col] <= 5).mean():.0%} | "
                             f"{(poids * (sous[col] <= 3)).sum():.0%} |")
        lignes_md.append(f"| At random (reference) | {(n_el + 1) / 2:.1f} | {3 / n_el:.0%} | {5 / n_el:.0%} | {3 / n_el:.0%} |")
        lignes_md += ["", f"Flagged by the weekly report (|z| >= {rc.Z_ATYPIQUE:g}): {sous.repere_par_rapport.mean():.0%}.", ""]
        return lignes_md

    md = [f"# Independent evaluation: where does a hidden error land in the week's checking list? (week ending {o.date})", "",
          f"Replica of the merchandise value nowcast, seed {o.graine}. Each trial hides one error in one of the week's "
          f"{len(nouvelles)} new values: its change is shifted by k robust SD, |k| drawn between {o.k_min:g} and {o.k_max:g}, "
          f"random sign. The checking list holds the week's {n_el} items (new values and revision batches). "
          f"Scale errors (x10) are left out: they are always flagged.", ""]
    md += bloc(df, "All errors")
    md += bloc(df[df.impact_max_abs >= SEUIL_IMPACT], f"Errors that matter (impact >= {SEUIL_IMPACT} pp)")
    md += bloc(df[df.impact_max_abs < SEUIL_IMPACT], f"Errors that do not matter (impact < {SEUIL_IMPACT} pp)")
    par_serie = (df.groupby("id").agg(essais=("essai", "count"), impact_moyen=("impact_max_abs", "mean"),
                                      rang_z=("rang_z", "mean"), rang_enjeu=("rang_enjeu", "mean"),
                                      repere=("repere_par_rapport", "mean"))
                 .sort_values("impact_moyen", ascending=False))
    md += ["### By series", "", "| Series | Trials | Mean impact (pp) | Mean rank by z | Mean rank by stake | Flagged by report |",
           "|---|---|---|---|---|---|"]
    for sid, r in par_serie.iterrows():
        md.append(f"| {sid} | {r.essais} | {r.impact_moyen:.3f} | {r.rang_z:.1f} | {r.rang_enjeu:.1f} | {r.repere:.0%} |")
    open(os.path.join(SORTIE, f"evaluation_classement_{o.date}.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
