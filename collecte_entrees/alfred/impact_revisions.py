"""Relie les révisions de données vues semaine par semaine à l'« Impact of revisions » publié par la CNUCED.

Usage :  python3 alfred/impact_revisions.py      (depuis collecte_entrees/, sans internet)
Entrées : ../nowcasts_unctad_archive/derived/contributions_long.csv (dernière version de chaque cible),
          base_versions.csv (notre collecte, depuis le 24.10.2026), alfred/donnees/*_versions.csv (ALFRED, 4 séries
          FRED, depuis 1997-2011), catalogue_series.csv, correspondance_series_cnuced.csv, dernier audit_series_*.csv.
Sorties : alfred/analyse/
  impact_revisions_cnuced.csv   une ligne par semaine publiée : « Impact of revisions » de chaque nowcast et cible (pp)
  revisions_par_semaine.csv     une ligne par semaine et par série révisée : périodes de l'année révisées, somme et
                                maximum des révisions de croissance, maximum en « variations typiques », nowcasts alimentés
  comparaison_hebdo.csv         une ligne par semaine et par nowcast : impact publié (T3, T4) et nos indicateurs de
                                révision sur les séries qui alimentent ce nowcast
Semaine : du mercredi au mardi de publication inclus (la semaine du 10.11 va du 04.11 au 10.11).
Révision : variation de la croissance (ou de la différence pour 50_chg) d'une période, entre l'état de la veille de la
semaine et l'état du mardi, pour les périodes depuis janvier de l'année précédente (ce que le modèle utilise encore).
"""
import glob
import os

import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
COLLECTE = os.path.dirname(ICI)
RACINE = os.path.dirname(COLLECTE)
SORTIE = os.path.join(ICI, "analyse")
TAG = {"merch_vol": "volumes", "merch_val": "values", "serv": "services"}
PREMIERE_SEMAINE_COLLECTE = "2026-10-27"  # la collecte commence le 24.10 : première semaine complète comparable


def variations(s, tr):
    s = s.dropna().sort_index()
    return (s / s.shift(1) - 1) * 100 if tr == "growthr" else s.diff()


def etats(df, d):
    """{id: Series(periode -> valeur)} en vigueur à la date d (incluse)."""
    b = df[df.debut_validite <= d].sort_values("debut_validite")
    b = b[(b.fin_validite == "") | (b.fin_validite > d)] if "fin_validite" in b else b
    return {i: g.groupby("periode")["valeur"].last().sort_index() for i, g in b.groupby("id")}


def revisions_semaine(df, debut, fin, ids, tr_de, source, fiab=None):
    A, E = etats(df, debut), etats(df, fin)
    an0 = f"{int(fin[:4]) - 1}-01"
    lignes = []
    for i in ids:
        if i not in A or i not in E:
            continue
        tr = tr_de(i)
        ca, ce = variations(A[i], tr), variations(E[i], tr)
        com = [p for p in ca.index.intersection(ce.index) if p >= an0 or ("Q" in p and p >= an0[:4] + "-Q1")]
        d = (ce[com] - ca[com]).dropna()
        d = d[d.abs() > 1e-9]
        if d.empty:
            continue
        cr = variations(E[i], tr).dropna()
        typique = 1.4826 * (cr - cr.median()).abs().median()
        lignes.append({"id": i, "source_des_versions": source, "periodes_revisees": len(d),
                       "somme_abs_revision": d.abs().sum(), "max_abs_revision": d.abs().max(),
                       "periode_max": d.abs().idxmax(),
                       "max_en_variations_typiques": d.abs().max() / typique if typique > 0 else np.nan,
                       "fiabilite_date": fiab(i, debut, fin) if fiab else "±1 jour (ALFRED)"})
    return lignes


def main():
    cat = pd.read_csv(os.path.join(COLLECTE, "catalogue_series.csv"), sep=";", dtype=str, keep_default_na=False).set_index("id")
    cor = pd.read_csv(os.path.join(COLLECTE, "correspondance_series_cnuced.csv"), sep=";", dtype=str).set_index("id")
    aud = pd.read_csv(sorted(glob.glob(os.path.join(COLLECTE, "audit_series_*.csv")))[-1], sep=";").set_index("id")
    tr_de = lambda i: cor.at[i, "transformation_cnuced"] if i in cor.index else "growthr"

    # 1. Impact publié par la CNUCED (dernière version de chaque cible : le passé n'est pas réécrit)
    c = pd.read_csv(os.path.join(RACINE, "nowcasts_unctad_archive", "derived", "contributions_long.csv"))
    c = c[c.nowcast.isin(TAG)]
    c = c[c.vintage == c.groupby(["nowcast", "target"]).vintage.transform("max")]
    imp = (c[c.series == "Impact of revisions"].pivot_table(index="week", columns=["nowcast", "target"],
                                                            values="contribution_pp", aggfunc="sum"))
    imp.columns = [f"{n}_{t}" for n, t in imp.columns]
    imp = imp.sort_index()
    os.makedirs(SORTIE, exist_ok=True)
    imp.round(4).to_csv(os.path.join(SORTIE, "impact_revisions_cnuced.csv"), sep=";")
    semaines = list(imp.index)

    # 2. Nos révisions, semaine par semaine
    base = pd.read_csv(os.path.join(COLLECTE, "base_versions.csv"), sep=";", dtype=str, keep_default_na=False)
    base["valeur"] = pd.to_numeric(base["valeur"], errors="coerce")
    fiab_base = (base[base.type == "révisée"].groupby(["id", "debut_validite"])["fiabilite_date"].first())

    def fiab(i, debut, fin):
        if i not in fiab_base.index.get_level_values(0):
            return ""
        f = fiab_base.xs(i, level=0)  # une série indexée par debut_validite (texte)
        f.index = f.index.astype(str)
        f = f[(f.index > debut) & (f.index <= fin)]
        return "; ".join(sorted(set(f))) if len(f) else ""

    alfred = []
    for f in glob.glob(os.path.join(ICI, "donnees", "*_versions.csv")):
        v = pd.read_csv(f, sep=";", dtype={"fin_validite": str, "periode": str})
        code = v["code"].iloc[0]
        ids = cat.index[(cat.method == "fred") & (cat.code == code)]
        if len(ids):
            alfred.append(v.assign(id=ids[0])[["id", "periode", "valeur", "debut_validite"]])
    alfred = pd.concat(alfred) if alfred else pd.DataFrame(columns=["id", "periode", "valeur", "debut_validite"])
    ids_alfred = set(alfred.id)

    lignes = []
    for w in semaines:
        debut = (pd.Timestamp(w) - pd.Timedelta(days=7)).strftime("%Y-%m-%d")
        if w >= PREMIERE_SEMAINE_COLLECTE:
            ids = [i for i in cat.index if i not in ids_alfred]
            lignes += [dict(r, semaine=w) for r in revisions_semaine(base, debut, w, ids, tr_de, "collecte", fiab)]
        lignes += [dict(r, semaine=w) for r in revisions_semaine(alfred, debut, w, sorted(ids_alfred), tr_de, "ALFRED")]
    rv = pd.DataFrame(lignes)
    if not rv.empty:
        rv["serie"] = rv["id"].map(cat["series"])
        rv["nowcasts"] = rv["id"].map(cat["nowcasts"])
        rv["poids_pct"] = rv["id"].map(aud["part_total_pct"])
        rv = rv[["semaine", "serie", "id", "nowcasts", "poids_pct", "source_des_versions", "periodes_revisees",
                 "somme_abs_revision", "max_abs_revision", "periode_max", "max_en_variations_typiques", "fiabilite_date"]]
        rv = rv.sort_values(["semaine", "max_en_variations_typiques"], ascending=[True, False])
    rv.round(4).to_csv(os.path.join(SORTIE, "revisions_par_semaine.csv"), sep=";", index=False)

    # 3. Comparaison par semaine et par nowcast
    comp = []
    for w in semaines:
        for n, tag in TAG.items():
            s = rv[(rv.semaine == w) & rv.nowcasts.str.contains(tag)] if not rv.empty else rv
            comp.append({"semaine": w, "nowcast": n,
                         "impact_T3_pp": imp.at[w, f"{n}_2026Q3"] if f"{n}_2026Q3" in imp else np.nan,
                         "impact_T4_pp": imp.at[w, f"{n}_2026Q4"] if f"{n}_2026Q4" in imp else np.nan,
                         "periode_couverte": "65 séries" if w >= PREMIERE_SEMAINE_COLLECTE else "4 séries FRED (ALFRED)",
                         "series_revisees": len(s),
                         "somme_max_en_variations_typiques": s["max_en_variations_typiques"].sum() if len(s) else 0.0,
                         "series_principales": "; ".join(f"{r.serie} ({r.max_en_variations_typiques:.2f})"
                                                         for r in s.head(3).itertuples()) if len(s) else ""})
    pd.DataFrame(comp).round(4).to_csv(os.path.join(SORTIE, "comparaison_hebdo.csv"), sep=";", index=False)
    print(f"{len(semaines)} semaines publiées, {len(rv)} lignes de révisions ; fichiers dans alfred/analyse/")


if __name__ == "__main__":
    main()
