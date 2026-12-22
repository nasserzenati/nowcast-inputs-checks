"""Révisions annuelles des séries FRED : quelle part du choc sur le niveau passe dans la croissance ?

Usage :  python3 alfred/revisions_annuelles.py      (depuis collecte_entrees/, après analyser_revisions.py)
Entrées : alfred/donnees/<code>_versions.csv, alfred/analyse/calendrier_revisions.csv (révisions annuelles repérées)
Sorties : alfred/analyse/
  revisions_annuelles.csv      une ligne par série et par publication (annuelle ou courante) : écart moyen du niveau (%),
                               irrégularité de cet écart d'un mois à l'autre, révision moyenne et maximale de la croissance
                               (pp et en variations typiques), part passée dans la croissance, sur toutes les périodes
                               révisées et sur les 24 derniers mois (ceux que contrôle le rapport hebdomadaire)
  revisions_annuelles_resume.csv  une ligne par série et par type de publication (annuelle / courante)
Part passée dans la croissance = moyenne |révision de la croissance| / moyenne |écart du niveau en %|.
Une multiplication uniforme du niveau donne 0 ; un écart qui change d'un mois à l'autre passe dans la croissance.
"""
import os

import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
SORTIE = os.path.join(ICI, "analyse")


def etat(v, d):
    return v[v.debut_validite <= d].sort_values("debut_validite").groupby("periode")["valeur"].last().sort_index()


def mesurer(av, ap, typique, periodes):
    com = [p for p in av.index.intersection(ap.index) if p in periodes]
    lvl = (ap[com] / av[com] - 1) * 100
    ga, gp = (av / av.shift(1) - 1) * 100, (ap / ap.shift(1) - 1) * 100
    dg = (gp - ga).reindex(com).dropna()
    lvl = lvl[lvl.abs() > 1e-9]
    dg = dg[dg.abs() > 1e-9]
    if lvl.empty:
        return None
    return {"periodes_revisees": len(lvl), "ecart_niveau_moyen_pct": lvl.mean(),
            "ecart_niveau_moy_abs_pct": lvl.abs().mean(),
            "irregularite_niveau_pct": lvl.diff().abs().mean() if len(lvl) > 1 else np.nan,
            "revision_croissance_moy_abs_pp": dg.abs().mean() if len(dg) else 0.0,
            "revision_croissance_max_abs_pp": dg.abs().max() if len(dg) else 0.0,
            "max_en_variations_typiques": dg.abs().max() / typique if len(dg) else 0.0,
            "periodes_au_dessus_1_variation_typique": int((dg.abs() >= typique).sum()),
            "part_passee_dans_la_croissance": (dg.abs().mean() if len(dg) else 0.0) / lvl.abs().mean()}


def main():
    cal = pd.read_csv(os.path.join(SORTIE, "calendrier_revisions.csv"), sep=";")
    lignes = []
    for code, c in cal.groupby("code"):
        v = pd.read_csv(os.path.join(ICI, "donnees", f"{code}_versions.csv"), sep=";", dtype={"fin_validite": str, "periode": str})
        cour = etat(v, "9999-12-31")
        cr = (cour / cour.shift(1) - 1) * 100
        typique = 1.4826 * (cr - cr.median()).abs().median()
        for _, r in c[c.periodes_revisees > 0].iterrows():
            d = r["date_publication"]
            veille = (pd.Timestamp(d) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            av, ap = etat(v, veille), etat(v, d)
            limite = (pd.Timestamp(d) - pd.DateOffset(months=24)).strftime("%Y-%m")
            for portee, per in [("toutes", set(ap.index)), ("24 derniers mois", {p for p in ap.index if p >= limite})]:
                m = mesurer(av, ap, typique, per)
                if m:
                    lignes.append({"code": code, "date": d, "type": "annuelle" if r["revision_annuelle"] else "courante",
                                   "portee": portee, "variation_typique_pct": typique, **m})
    t = pd.DataFrame(lignes)
    t.round(4).to_csv(os.path.join(SORTIE, "revisions_annuelles.csv"), sep=";", index=False)
    res = (t.groupby(["code", "type", "portee"])
             .agg(publications=("date", "size"),
                  periodes_revisees_mediane=("periodes_revisees", "median"),
                  ecart_niveau_moy_abs_pct=("ecart_niveau_moy_abs_pct", "mean"),
                  revision_croissance_moy_abs_pp=("revision_croissance_moy_abs_pp", "mean"),
                  part_passee_dans_la_croissance=("part_passee_dans_la_croissance", "median"),
                  publications_avec_alerte_croissance=("periodes_au_dessus_1_variation_typique", lambda s: int((s > 0).sum())))
             .reset_index())
    res.round(3).to_csv(os.path.join(SORTIE, "revisions_annuelles_resume.csv"), sep=";", index=False)
    pd.set_option("display.width", 220)
    print(res.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
