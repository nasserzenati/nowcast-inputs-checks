"""Actualise l'audit des séries d'entrée à une date, à partir du dernier audit complet.

Usage (depuis collecte_entrees/) :  python3 actualiser_audit.py [--date AAAA-MM-JJ] [--verifier]

Le premier audit (audit_series_2026-11-10.csv) a été construit à la main et vérifié par un recalcul
indépendant. Ce script en garde toutes les colonnes et ne recalcule que celles qui bougent chaque semaine :
- les poids depuis le 01.06.2026 (somme des |contributions| publiées, hors « Impact of revisions »,
  dernière version de chaque cible), par nowcast, la part, le rang, le poids hors semaine du 03.11,
  les semaines avec news, le plus gros mouvement ;
- la dernière période collectée, la date de la dernière version (base_versions.csv) ;
- la fraîcheur des séries mensuelles (période attendue d'après le délai CNUCED 2024), sauf les cas
  particuliers commentés à la main, qui sont gardés tels quels.
Le statut, la correspondance, les arrivées et les intégrations restent ceux du dernier audit.

--date : date de l'audit (par défaut, la dernière version des nowcasts archivés).
--verifier : recalcule l'audit au 10.11.2026 et le compare au fichier d'origine, sans rien écrire.
Sortie : audit_series_<date>.csv (le précédent n'est jamais modifié).
"""
import argparse
import glob
import os
import re

import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
DEBUT = "2026-06-01"
SEMAINE_REPRISE = "2026-11-03"
NOM_COLONNE = {"merch_vol": "poids_volume_pp", "merch_val": "poids_valeur_pp", "serv": "poids_services_pp",
               "gdp": "poids_pib_pp"}
MOTIF_FRAICHEUR = re.compile(r"^(à jour|en avance de \d+ période\(s\)|en retard de \d+ période\(s\))$")


def mois(p):
    return pd.Period(p, freq="M")


def poids(contrib, cle_vers_id, date):
    c = contrib[(contrib.vintage <= date) & (contrib.series != "Impact of revisions") & (contrib.week >= DEBUT)]
    c = c[c.vintage == c.groupby(["nowcast", "target"]).vintage.transform("max")].copy()
    c["id"] = c.series.map(cle_vers_id)
    c = c[c.id.notna() & c.contribution_pp.notna() & (c.contribution_pp != 0)]
    c["abs"] = c.contribution_pp.abs()
    par_nowcast = c.pivot_table(index="id", columns="nowcast", values="abs", aggfunc="sum").fillna(0)
    total_nowcast = par_nowcast.sum()
    res = pd.DataFrame(index=par_nowcast.index)
    for n, col in NOM_COLONNE.items():
        res[col] = par_nowcast[n] if n in par_nowcast else 0.0
    res["poids_total_pp"] = res[list(NOM_COLONNE.values())].sum(axis=1)
    principal = par_nowcast.idxmax(axis=1)
    res["part_dans_son_nowcast_principal_pct"] = [100 * par_nowcast.at[i, n] / total_nowcast[n] for i, n in principal.items()]
    res["poids_hors_semaine"] = c[c.week != SEMAINE_REPRISE].groupby("id")["abs"].sum()
    res["semaines_avec_news"] = c[["id", "week", "nowcast", "target"]].drop_duplicates().groupby("id").size()
    res["premiere_semaine_news"] = c.groupby("id").week.min()
    res["derniere_semaine_news"] = c.groupby("id").week.max()
    gros = c.loc[c.groupby("id")["abs"].idxmax()].set_index("id")
    res["plus_gros_mouvement_pp"] = gros.contribution_pp
    res["date_plus_gros_mouvement"] = gros.week
    res["nowcast_plus_gros_mouvement"] = gros.nowcast + " " + gros.target.astype(str).str.replace(r"^(\d{4})Q", r"\1Q", regex=True)
    # Versions archivées où la série a une contribution dans les semaines nouvelles de cette version
    # (toutes les semaines pour la première version archivée de chaque cible).
    toutes = contrib[(contrib.vintage <= date) & (contrib.series != "Impact of revisions") & contrib.contribution_pp.notna()
                     & (contrib.contribution_pp != 0)].copy()
    precedente = {}
    for (n, cible), g in contrib[contrib.vintage <= date].groupby(["nowcast", "target"]):
        versions = sorted(g.vintage.unique())
        precedente.update({(n, cible, v): (versions[k - 1] if k else "") for k, v in enumerate(versions)})
    cles = list(zip(toutes.nowcast, toutes.target, toutes.vintage))
    toutes = toutes[toutes.week.values > pd.Series([precedente[k] for k in cles], index=toutes.index).values]
    toutes["id"] = toutes.series.map(cle_vers_id)
    res["vintages_avec_contribution"] = toutes.groupby("id").vintage.apply(lambda v: ", ".join(sorted(set(v))))
    return res


def actualiser(audit, contrib, base, cle_vers_id, date):
    a = audit.copy().set_index("id")
    p = poids(contrib, cle_vers_id, date)
    a = a.join(p, rsuffix="_n")
    for col in list(NOM_COLONNE.values()) + ["poids_total_pp", "part_dans_son_nowcast_principal_pct", "semaines_avec_news",
                                             "premiere_semaine_news", "derniere_semaine_news", "plus_gros_mouvement_pp",
                                             "date_plus_gros_mouvement", "nowcast_plus_gros_mouvement",
                                             "vintages_avec_contribution"]:
        nouveau = a.pop(col + "_n")
        if col in ("plus_gros_mouvement_pp", "part_dans_son_nowcast_principal_pct"):
            a[col] = nouveau  # vide pour une série sans contribution, comme dans l'audit d'origine
        elif col == "vintages_avec_contribution":
            a[col] = nouveau.fillna("aucun")
        else:
            a[col] = nouveau.fillna(0.0) if col.endswith("_pp") or col == "semaines_avec_news" else nouveau.fillna("")
    col_hors = next(c for c in a.columns if c.startswith("poids_hors_semaine_"))
    a[col_hors] = a.pop("poids_hors_semaine").fillna(0.0)
    total = a["poids_total_pp"].sum()
    a["part_total_pct"] = 100 * a["poids_total_pp"] / total if total else 0.0
    a["rang_total"] = a["poids_total_pp"].rank(ascending=False, method="min").astype(int)
    a["semaines_avec_news"] = a["semaines_avec_news"].astype(int)

    # Base de versions : dernière période et dernière version, valeurs en vigueur à la date
    b = base[base.debut_validite <= date]
    if len(b):
        cle = b.periode.str.replace(r"-Q(\d)", lambda m: f"-{int(m.group(1)) * 3:02d}", regex=True)
        b = b.assign(_tri=cle)
        a["derniere_periode_collectee"] = b.sort_values("_tri").groupby("id").periode.last().reindex(a.index).fillna(a["derniere_periode_collectee"])
        a["date_derniere_version"] = b.groupby("id").debut_validite.max().reindex(a.index).fillna(a["date_derniere_version"])

    # Fraîcheur des séries mensuelles
    ancienne = next(c for c in a.columns if c.startswith("periode_attendue_au_"))
    nouvelle = f"periode_attendue_au_{date}"
    m = pd.Period(date, freq="M")
    for i in a.index:
        if a.at[i, "frequence"] != "Monthly" or not MOTIF_FRAICHEUR.match(str(a.at[i, "retard_par_rapport_au_delai_cnuced"])):
            continue
        try:
            lag = int(float(a.at[i, "delai_annonce_cnuced_mois"]))
            der = mois(a.at[i, "derniere_periode_collectee"])
        except (ValueError, TypeError):
            continue
        bas, haut = m - lag - 1, m - lag
        a.at[i, ancienne] = f"{bas} à {haut}"
        ecart = (der - bas).n if der < bas else (der - haut).n if der > haut else 0
        a.at[i, "retard_par_rapport_au_delai_cnuced"] = ("à jour" if ecart == 0 else
                                                         f"en retard de {-ecart} période(s)" if ecart < 0 else
                                                         f"en avance de {ecart} période(s)")
    a = a.rename(columns={ancienne: nouvelle})
    for col in list(NOM_COLONNE.values()) + ["poids_total_pp", col_hors, "part_total_pct",
                                             "part_dans_son_nowcast_principal_pct", "plus_gros_mouvement_pp"]:
        a[col] = pd.to_numeric(a[col], errors="coerce").round(4)
    return a.reset_index()[[c if c != ancienne else nouvelle for c in audit.columns]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--verifier", action="store_true")
    args = ap.parse_args()
    cat = pd.read_csv(os.path.join(ICI, "catalogue_series.csv"), sep=";", dtype=str, keep_default_na=False)
    cle_vers_id = {f"{g} - {s}": i for i, g, s in zip(cat.id, cat.grouping, cat.series)}
    contrib = pd.read_csv(os.path.join(RACINE, "nowcasts_unctad_archive", "derived", "contributions_long.csv"),
                          dtype={"target": str})
    base = pd.read_csv(os.path.join(ICI, "base_versions.csv"), sep=";", dtype=str, keep_default_na=False)
    fichiers = sorted(glob.glob(os.path.join(ICI, "audit_series_20??-??-??.csv")))

    if args.verifier:
        ref = pd.read_csv(os.path.join(ICI, "audit_series_2026-11-10.csv"), sep=";", dtype=str, keep_default_na=False)
        new = actualiser(ref, contrib, base, cle_vers_id, "2026-11-10").set_index("id")
        ref = ref.set_index("id")
        for col in ["poids_total_pp", "poids_volume_pp", "poids_valeur_pp", "poids_services_pp", "part_total_pct",
                    "rang_total", "semaines_avec_news", "derniere_semaine_news", "plus_gros_mouvement_pp",
                    "derniere_periode_collectee", "retard_par_rapport_au_delai_cnuced", "vintages_avec_contribution"]:
            x, y = ref[col].astype(str), new[col].astype(str)
            try:
                diff = (pd.to_numeric(x) - pd.to_numeric(y)).abs() > 1e-3
            except (ValueError, TypeError):
                diff = x != y
            print(f"{col:40s} écarts : {int(diff.sum())}" + (f"  ex. {list(diff[diff].index[:3])}" if diff.any() else ""))
        return

    date = args.date or contrib.vintage.max()
    precedent = [f for f in fichiers if os.path.basename(f) <= f"audit_series_{date}.csv"][-1]
    audit = pd.read_csv(precedent, sep=";", dtype=str, keep_default_na=False)
    a = actualiser(audit, contrib, base, cle_vers_id, date)
    sortie = os.path.join(ICI, f"audit_series_{date}.csv")
    a.to_csv(sortie, sep=";", index=False, encoding="utf-8")
    print(f"{os.path.basename(sortie)} : {len(a)} séries, à partir de {os.path.basename(precedent)} ; "
          f"poids total depuis juin {a.poids_total_pp.sum():.2f} pp")


if __name__ == "__main__":
    main()
