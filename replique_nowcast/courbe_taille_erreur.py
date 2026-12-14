"""
Test 1 : courbe « détection contre impact » selon la taille de l'erreur (TM, sous-questions 2 et 3).

Sur les séries qui pèsent le plus dans le nowcast en valeur, on décale la dernière variation de k écarts robustes
(k = -5 ... +5 ; un signe inversé est un cas particulier de ce décalage). Pour chaque k :
- impact : écart du nowcast avec la version sans erreur de la même graine ;
- détection : z robuste de la nouvelle variation (règle « unusual change » si |z| >= 5) et règles de révision.
La zone intéressante : les erreurs qui bougent le nowcast de plus que le hasard sans être repérées.

Lancement (environnement conda « nowcast ») :
    python replique_nowcast/courbe_taille_erreur.py                  # 5 séries x 10 tailles x 2 graines (~50 min)
    python replique_nowcast/courbe_taille_erreur.py --graines 1      # moitié moins long
Reprend là où il s'est arrêté. Réutilise les nowcasts sans erreur de experience_erreurs.py s'ils existent.
Résultats : replique_nowcast/resultats/courbe_taille_<date>.csv, .md et .png.
"""
import argparse
import os
import sys
import time

import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
from experience_erreurs import COLLECTE, SORTIE, detection, lancer, rc  # noqa: E402
from replique import injecter  # noqa: E402

SEUIL_IMPACT = 0.10  # point de pourcentage : au-delà, l'effet dépasse le hasard de l'entraînement (écart-type ~0,07-0,11)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-11-10")
    ap.add_argument("--series", type=int, default=5)
    ap.add_argument("--tailles", default="-5,-3,-2,-1,-0.5,0.5,1,2,3,5")
    ap.add_argument("--graines", default="1,2")
    ap.add_argument("--remplissage", default="ARMA")
    a = ap.parse_args()
    graines = [int(g) for g in a.graines.split(",")]
    tailles = [float(k) for k in a.tailles.split(",")]

    audit = sorted(f for f in os.listdir(COLLECTE) if f.startswith("audit_series_") and f.endswith(".csv"))[-1]
    aud = pd.read_csv(os.path.join(COLLECTE, audit), sep=";")
    aud = aud[~aud.statut_detail.astype(str).str.contains("silencieuse") & (aud.poids_valeur_pp > 0)]
    choix = aud.sort_values("poids_valeur_pp", ascending=False).head(a.series)

    base = pd.read_csv(os.path.join(COLLECTE, "base_versions.csv"), sep=";", dtype=str, keep_default_na=False)
    base["valeur"] = pd.to_numeric(base["valeur"], errors="coerce")
    etat = rc.etat(base, a.date)
    cor = pd.read_csv(os.path.join(COLLECTE, "correspondance_series_cnuced.csv"), sep=";", dtype=str).set_index("id")

    fichier = os.path.join(SORTIE, f"courbe_taille_{a.date}.csv")
    fait = pd.read_csv(fichier, sep=";") if os.path.exists(fichier) else pd.DataFrame()
    # nowcasts sans erreur déjà calculés par experience_erreurs.py
    exp = os.path.join(SORTIE, f"experience_erreurs_{a.date}.csv")
    if (fait.empty or "aucune" not in set(fait.get("id", []))) and os.path.exists(exp):
        e = pd.read_csv(exp, sep=";")
        fait = pd.concat([fait, e[e.id == "aucune"][["graine", "id"] + [c for c in e.columns if c.startswith("nowcast_")]]],
                         ignore_index=True)
    deja = {(int(r.graine), r.id, float(r.k) if "k" in fait.columns and pd.notna(r.k) else None)
            for r in fait.itertuples()}
    args_base = ["--date", a.date, "--remplissage", a.remplissage]

    combos = [(g, "aucune", None) for g in graines]
    combos += [(g, sid, k) for g in graines for sid in choix.id for k in tailles]
    combos = [c for c in combos if c not in deja]
    print(f"{len(combos)} lancements à faire. Séries : {', '.join(choix.id)} ; tailles : {a.tailles}")
    t0 = time.time()
    for i, (g, sid, k) in enumerate(combos, 1):
        if sid == "aucune":
            res = lancer(args_base, g, "")
        else:
            res = lancer(args_base + ["--k_revision", str(k)], g, f"revision:{sid}")
        if res is None:
            continue
        ligne = {"graine": g, "id": sid}
        if sid != "aucune":
            tr = cor.at[sid, "transformation_cnuced"] if sid in cor.index else "growthr"
            s = etat[sid].dropna().astype(float)
            s2 = injecter(s, "revision", tr, k)
            ch, ch2 = rc.variations(s, tr), rc.variations(s2, tr)
            ligne.update({"k": k, "periode": s.index[-1], "variation_juste": round(ch.iloc[-1], 3),
                          "variation_erronee": round(ch2.iloc[-1], 3),
                          "poids_valeur_pp": float(choix.set_index("id").at[sid, "poids_valeur_pp"])})
            ligne["alertes_si_nouvelle"], ligne["alertes_si_revision"], ligne["z_robuste"] = detection(s, s2, tr)
        for t, v in sorted(res.items()):
            ligne[f"nowcast_{t}"] = round(v, 3)
        fait = pd.concat([fait, pd.DataFrame([ligne])], ignore_index=True)
        fait.to_csv(fichier, sep=";", index=False)
        reste = (time.time() - t0) / i * (len(combos) - i)
        print(f"[{i}/{len(combos)}] graine {g} {sid} k={k} -> "
              f"{', '.join(f'{t} {v:.2f}' for t, v in sorted(res.items()))}  (reste ~{reste / 60:.0f} min)")

    # ---------- synthèse ----------
    cols = [c for c in fait.columns if c.startswith("nowcast_")]
    ref = fait[fait.id == "aucune"].drop_duplicates("graine").set_index("graine")[cols]
    err = fait[(fait.id != "aucune") & fait.graine.isin(graines)].copy()
    for c in cols:
        err["impact_" + c[8:]] = err[c] - err.graine.map(ref[c])
    imp = [c for c in err.columns if c.startswith("impact_")]
    syn = (err.groupby(["id", "k"]).agg(poids_valeur_pp=("poids_valeur_pp", "first"), periode=("periode", "first"),
                                         variation_juste=("variation_juste", "first"),
                                         variation_erronee=("variation_erronee", "first"),
                                         z_robuste=("z_robuste", "first"),
                                         alertes_si_nouvelle=("alertes_si_nouvelle", "first"),
                                         alertes_si_revision=("alertes_si_revision", "first"),
                                         **{c: (c, "mean") for c in imp})
           .reset_index().sort_values(["poids_valeur_pp", "k"], ascending=[False, True]))
    syn["impact_max_abs"] = syn[imp].abs().max(axis=1)
    syn["compte"] = syn.impact_max_abs >= SEUIL_IMPACT
    syn["vue_si_nouvelle"] = syn.alertes_si_nouvelle != "none"
    syn["vue_si_revision"] = syn.alertes_si_revision != "none"
    syn.to_csv(os.path.join(SORTIE, f"courbe_taille_{a.date}_synthese.csv"), sep=";", index=False)

    n = len(syn)
    angle_mort = syn[syn.compte & ~syn.vue_si_nouvelle]
    md = [f"# Error size vs detection vs impact, replica of the merchandise value nowcast, data as of {a.date}", "",
          f"Error = latest change shifted by k robust SD of the series. Seeds: {', '.join(map(str, graines))}. "
          f"An impact counts when it reaches {SEUIL_IMPACT} pp on at least one quarter "
          f"(spread across seeds without error: {ref[cols].std().round(2).to_dict()}).", "",
          f"- Cases: {n}. Impact counts: {int(syn.compte.sum())}. Flagged as new value: {int(syn.vue_si_nouvelle.sum())}. "
          f"Flagged as revision: {int(syn.vue_si_revision.sum())}.",
          f"- **Blind spot** (impact counts, not flagged as new value): {len(angle_mort)} of {int(syn.compte.sum())}.", "",
          "| Series | k | Change: true -> wrong | Robust z | " + " | ".join(f"Impact {c[7:]}" for c in imp)
          + " | Flagged as new value | Flagged as revision |",
          "|" + "---|" * (6 + len(imp))]
    for _, r in syn.iterrows():
        md.append(f"| {r.id} | {r.k:+g} | {r.variation_juste:.2f} -> {r.variation_erronee:.2f} | {r.z_robuste} | "
                  + " | ".join(f"{r[c]:+.2f}" for c in imp) + f" | {r.alertes_si_nouvelle} | {r.alertes_si_revision} |")
    md += ["", "Smallest |k| whose impact counts, and smallest |k| flagged as new value, by series:", "",
           "| Series | Impact counts from | Flagged as new value from |", "|---|---|---|"]
    for sid, g in syn.groupby("id", sort=False):
        a1 = g.loc[g.compte, "k"].abs().min()
        a2 = g.loc[g.vue_si_nouvelle, "k"].abs().min()
        md.append(f"| {sid} | {'never' if pd.isna(a1) else f'{a1:g} SD'} | {'never' if pd.isna(a2) else f'{a2:g} SD'} |")
    open(os.path.join(SORTIE, f"courbe_taille_{a.date}.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(1, len(imp), figsize=(6 * len(imp), 4.5), sharey=False)
        axes = np.atleast_1d(axes)
        for ax, c in zip(axes, imp):
            for sid, g in syn.groupby("id", sort=False):
                ligne, = ax.plot(g.k, g[c], marker="", lw=1.5, label=sid.replace("_", " "))
                vu = g[g.vue_si_nouvelle]
                ax.scatter(g.k, g[c], s=25, facecolors="none", edgecolors=ligne.get_color())
                ax.scatter(vu.k, vu[c], s=25, color=ligne.get_color())
            ax.axhspan(-SEUIL_IMPACT, SEUIL_IMPACT, color="0.9", zorder=0)
            ax.axhline(0, color="0.6", lw=0.8)
            ax.set_title(f"Impact on {c[7:]} nowcast (pp)")
            ax.set_xlabel("Error size k (robust SD of the series' change)")
        axes[0].legend(fontsize=7, frameon=False)
        fig.text(0.5, -0.02, "Filled dot = flagged by the weekly report as a new value; hollow = not flagged. "
                 "Grey band = within training noise.", ha="center", fontsize=8)
        fig.tight_layout()
        fig.savefig(os.path.join(SORTIE, f"courbe_taille_{a.date}.png"), dpi=150, bbox_inches="tight")
        print(f"Graphique : resultats/courbe_taille_{a.date}.png")
    except ImportError:
        print("matplotlib absent : pas de graphique (pip install matplotlib)")


if __name__ == "__main__":
    main()
