"""
Fidélité de la réplique, série par série : enjeu calculé par la réplique (classement_semaine.py) contre contribution
publiée par la CNUCED la même semaine (nowcast marchandises en valeur). À relancer chaque mardi, après
classement_semaine.py ; chaque semaine ajoute des points de comparaison.

Les deux mesures ne sont pas identiques : la CNUCED compare à la semaine d'avant (méthode des news, Hopp 2021),
la réplique compare à une valeur attendue (variation médiane). Elles racontent la même chose quand la nouvelle valeur
s'écarte nettement de l'habituel ; on regarde donc surtout le signe et l'ordre de grandeur.

Classement d'une comparaison (contribution publiée d'au moins 0,02 point) :
  fidèle      : même signe, rapport réplique / CNUCED entre 0,5 et 2
  sous-réagit : même signe, rapport < 0,5
  exagère     : même signe, rapport > 2
  signe opposé

Lancement (sans PyTorch) : python replique_nowcast/fidelite_replique.py
Résultats : replique_nowcast/resultats/fidelite_replique.md et .csv
"""
import glob
import os

import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
SORTIE = os.path.join(ICI, "resultats")
SEUIL = 0.02
# Semaines à écarter du bilan par série : les contributions publiées ne viennent pas de nouvelles données
EXCLURE = {"2026-11-03": "reconnection of the CPB and Singapore series at UNCTAD (no new data for the replica, which always had them)"}


def classe(r, c):
    if abs(c) < SEUIL:
        return ""
    if np.sign(r) != np.sign(c) and abs(r) > 1e-6:
        return "opposite sign"
    q = abs(r) / abs(c)
    return "faithful" if 0.5 <= q <= 2 else ("under-reacts" if q < 0.5 else "over-reacts")


def main():
    co = pd.read_csv(os.path.join(RACINE, "nowcasts_unctad_archive", "derived", "contributions_long.csv"))
    cat = pd.read_csv(os.path.join(RACINE, "collecte_entrees", "catalogue_series.csv"), sep=";", dtype=str, keep_default_na=False)
    cle = dict(zip(cat.grouping + " - " + cat.series, cat.id))
    lignes = []
    for f in sorted(glob.glob(os.path.join(SORTIE, "classement_semaine_*.csv"))):
        nom = os.path.basename(f)[len("classement_semaine_"):-4]
        w, variante = nom[:10], ("x13" if nom.endswith("_x13") else "stl")
        rep = pd.read_csv(f, sep=";")
        cols = [c for c in rep.columns if c.startswith("enjeu_") and c != "enjeu"]
        r = rep.groupby("id")[cols].sum()
        x = co[(co.vintage == w) & (co.week == w) & (co.nowcast == "merch_val") & (co.series != "Impact of revisions")].copy()
        x["id"] = x.series.map(cle)
        p = x.pivot_table(index="id", columns="target", values="contribution_pp", aggfunc="sum")
        for sid in sorted(set(r.index) | set(p.index)):
            for c in cols:
                t = c[len("enjeu_"):]
                rv = float(r.at[sid, c]) if sid in r.index else 0.0
                cv = float(p.at[sid, t]) if sid in p.index and t in p.columns and pd.notna(p.at[sid, t]) else 0.0
                lignes.append({"semaine": w, "variante": variante, "id": sid, "trimestre": t, "replique_pp": rv, "cnuced_pp": cv,
                               "verdict": classe(rv, cv)})
    df = pd.DataFrame(lignes)
    os.makedirs(SORTIE, exist_ok=True)
    df.to_csv(os.path.join(SORTIE, "fidelite_replique.csv"), sep=";", index=False)

    md = ["# How faithful is the replica? Replica stake vs UNCTAD's published contribution (merchandise value nowcast)", "",
          f"Weeks: {', '.join(sorted(df.semaine.unique()))}. A comparison counts when the published contribution is at least "
          f"{SEUIL} pp. Faithful = same sign and ratio between 0.5 and 2.", "",
          "Note: UNCTAD compares with the previous week (news method), the replica with an expected value; "
          "read sign and order of magnitude, not exact values.", "", "## By week", "",
          "| Seasonal adjustment | Week | Quarter | Comparisons | Faithful | Under-reacts | Over-reacts | Opposite sign | Rank correlation |",
          "|---|---|---|---|---|---|---|---|---|"]
    for (var, w, t), g in df.groupby(["variante", "semaine", "trimestre"]):
        v = g[g.verdict != ""]
        both = g[(g.replique_pp != 0) | (g.cnuced_pp != 0)]
        rc = both.replique_pp.corr(both.cnuced_pp, method="spearman") if len(both) >= 3 else np.nan
        md.append(f"| {var} | {w} | {t} | {len(v)} | {(v.verdict == 'faithful').sum()} | {(v.verdict == 'under-reacts').sum()} | "
                  f"{(v.verdict == 'over-reacts').sum()} | {(v.verdict == 'opposite sign').sum()} | "
                  f"{'' if pd.isna(rc) else f'{rc:.2f}'} |")
    md += [f"Week {w} is left out of the series summary: {raison}." for w, raison in EXCLURE.items() if w in set(df.semaine)]
    v = df[(df.verdict != "") & ~df.semaine.isin(EXCLURE)].copy()
    v["rapport"] = v.replique_pp / v.cnuced_pp
    s = (v.groupby(["variante", "id"]).agg(comparaisons=("verdict", "size"),
                             fideles=("verdict", lambda x: (x == "faithful").sum()),
                             rapport_median=("rapport", "median"),
                             verdicts=("verdict", lambda x: ", ".join(sorted(set(x)))))
         .sort_values(["variante", "comparaisons", "rapport_median"], ascending=[True, False, True]))
    md += ["", "## By series (weeks kept, both quarters)", "",
           "| Seasonal adjustment | Series | Comparisons | Faithful | Median ratio replica / UNCTAD | Verdicts |", "|---|---|---|---|---|---|"]
    for (var, sid), r in s.iterrows():
        md.append(f"| {var} | {sid} | {r.comparaisons} | {r.fideles} | {r.rapport_median:.2f} | {r.verdicts} |")
    md += ["", "## Detail", "", "| Seasonal adjustment | Week | Series | Quarter | Replica (pp) | UNCTAD (pp) | Verdict |", "|---|---|---|---|---|---|---|"]
    for _, r in v.sort_values(["variante", "semaine", "id", "trimestre"]).iterrows():
        md.append(f"| {r.variante} | {r.semaine} | {r.id} | {r.trimestre} | {r.replique_pp:+.3f} | {r.cnuced_pp:+.3f} | {r.verdict} |")
    open(os.path.join(SORTIE, "fidelite_replique.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
