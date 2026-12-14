"""Révisions vues par notre collecte, pour les 65 séries, selon la transformation utilisée par la CNUCED.

Usage :  python3 alfred/revisions_collecte.py      (depuis collecte_entrees/, sans internet)
Entrées : base_versions.csv, correspondance_series_cnuced.csv, catalogue_series.csv
Sortie : alfred/analyse/revisions_collecte.csv, une ligne par série et par date où la collecte a vu des révisions :
  transformation (growthr = taux de croissance, 50_chg = différence), nombre de périodes révisées (toutes et 24 derniers
  mois), part des révisions « d'arrondi » (au plus une unité de la dernière décimale publiée), écart moyen et maximal du
  niveau, révision moyenne et maximale de la grandeur reçue par le modèle (croissance en pp ou différence en points),
  maximum en variations typiques, part de l'écart qui passe dans la grandeur transformée, fiabilité de la date.
Réserve : avant le 10.11.2026, les réponses de l'OCDE étaient périmées (cache) ; une révision vue le 10.11 peut cumuler
plusieurs mises à jour de l'OCDE.
"""
import os

import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
COLLECTE = os.path.dirname(ICI)


def decimales(s):
    """Nombre de décimales publiées (le plus fréquent sur les 36 dernières valeurs)."""
    txt = s.dropna().tail(36).map(lambda x: f"{x:.10f}".rstrip("0").split(".")[1] if "." in f"{x:.10f}".rstrip("0") else "")
    return int(txt.str.len().mode().iloc[0]) if len(txt) else 0


def transforme(s, tr):
    return (s / s.shift(1) - 1) * 100 if tr == "growthr" else s.diff()


def main():
    base = pd.read_csv(os.path.join(COLLECTE, "base_versions.csv"), sep=";", dtype=str, keep_default_na=False)
    base["valeur"] = pd.to_numeric(base["valeur"], errors="coerce")
    cor = pd.read_csv(os.path.join(COLLECTE, "correspondance_series_cnuced.csv"), sep=";", dtype=str).set_index("id")
    cat = pd.read_csv(os.path.join(COLLECTE, "catalogue_series.csv"), sep=";", dtype=str, keep_default_na=False).set_index("id")

    def etat(b, d):
        x = b[(b.debut_validite <= d) & ((b.fin_validite == "") | (b.fin_validite > d))]
        return x.set_index("periode")["valeur"].sort_index()

    lignes = []
    for sid, b in base.groupby("id"):
        tr = cor.at[sid, "transformation_cnuced"] if sid in cor.index else "growthr"
        cour = etat(b, "9999-12-31")
        t = transforme(cour, tr).dropna()
        typique = 1.4826 * (t - t.median()).abs().median()
        pas = 10 ** -decimales(cour)
        for d in sorted(set(b.loc[b.type == "révisée", "debut_validite"])):
            veille = (pd.Timestamp(d) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            a, e = etat(b, veille), etat(b, d)
            com = a.index.intersection(e.index)
            lv = (e[com] - a[com]).dropna()
            lv = lv[lv.abs() > 1e-9]
            if lv.empty:
                continue
            lvp = lv / a[lv.index].abs().replace(0, np.nan) * 100
            dt = (transforme(e, tr) - transforme(a, tr)).reindex(com).dropna()
            dt = dt[dt.abs() > 1e-9]
            limite = (pd.Timestamp(d) - pd.DateOffset(months=24)).strftime("%Y-%m")
            ecart = lv.abs().mean() if tr == "50_chg" else lvp.abs().mean()
            lignes.append({
                "id": sid, "serie": cat.at[sid, "series"] if sid in cat.index else sid, "transformation": tr,
                "methode": cat.at[sid, "method"] if sid in cat.index else "", "date": d,
                "periodes_revisees": len(lv), "periodes_revisees_24_mois": int((lv.index >= limite).sum()),
                "plus_ancienne": lv.index.min(), "pas_publie": pas,
                "part_revisions_arrondi_pct": 100 * (lv.abs() <= pas * 1.0001).mean(),
                "ecart_niveau_moy_abs": ecart, "unite_ecart": "points" if tr == "50_chg" else "%",
                "revision_transformee_moy_abs": dt.abs().mean() if len(dt) else 0.0,
                "revision_transformee_max_abs": dt.abs().max() if len(dt) else 0.0,
                "max_en_variations_typiques": (dt.abs().max() / typique) if len(dt) and typique > 0 else 0.0,
                "part_passee_dans_la_transformation": ((dt.abs().mean() if len(dt) else 0.0) / ecart) if ecart else np.nan,
                "fiabilite_date": "; ".join(sorted(set(b.loc[(b.debut_validite == d) & (b.type == "révisée"), "fiabilite_date"]))),
            })
    r = pd.DataFrame(lignes).sort_values(["transformation", "max_en_variations_typiques"], ascending=[True, False])
    r.round(4).to_csv(os.path.join(ICI, "analyse", "revisions_collecte.csv"), sep=";", index=False)
    res = r.groupby("transformation").agg(
        series=("id", "nunique"), evenements=("date", "size"),
        periodes_revisees_mediane=("periodes_revisees", "median"),
        part_arrondi_mediane_pct=("part_revisions_arrondi_pct", "median"),
        max_en_variations_typiques_mediane=("max_en_variations_typiques", "median"),
        evenements_au_dessus_1_variation_typique=("max_en_variations_typiques", lambda s: int((s >= 1).sum())),
        part_passee_mediane=("part_passee_dans_la_transformation", "median"))
    pd.set_option("display.width", 220)
    print(res.round(2).to_string())


if __name__ == "__main__":
    main()
