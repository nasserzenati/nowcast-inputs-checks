"""Construit la base de versions des séries d'entrée à partir de l'archive de la collecte.

Une ligne = une valeur d'une série pour une période, valable d'une date de version à une autre
(même principe qu'ALFRED : début et fin de validité). Le script relit toute l'archive à chaque
lancement : on peut le relancer sans risque, le résultat est toujours le même pour la même archive.

Usage :  python3 construire_base_versions.py
Sortie : base_versions.csv (sep « ; », UTF-8), dans le même dossier que ce script.
"""
import glob
import os

import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
ARCHIVE = os.path.join(ICI, "archive")
SORTIE = os.path.join(ICI, "base_versions.csv")

# Réserves sur les dates d'arrivée (voir le README de la collecte)
FIN_CACHE_OCDE = "2026-11-10"            # réponses périmées de l'OCDE jusqu'au correctif du 10.11
PANNE = ("2026-10-26", "2026-10-27")     # API de l'OCDE injoignable (ConnectionError) ces deux jours
CHANGEMENT_SOURCE = {"merchandise_exports_world": "2026-11-10"}  # OMC : copie DBnomics -> API officielle

# Marques des sources qui signalent une valeur provisoire
PROVISOIRE = {"p": "oui", "#": "oui", "§": "non", "": "non"}
SOURCES_AVEC_MARQUE = {"international_tourist_arrivals_thailand", "total_air_freight_hong_kong_airport"}


def lire_versions():
    """Renvoie {id: [(date_version, DataFrame period/value/flag), ...]} trié par date."""
    versions = {}
    for f in sorted(glob.glob(os.path.join(ARCHIVE, "*", "series", "*.csv"))):
        date = os.path.basename(os.path.dirname(os.path.dirname(f)))
        sid = os.path.splitext(os.path.basename(f))[0]
        d = pd.read_csv(f, sep=";", dtype={"period": str, "flag": str})
        if "flag" not in d:
            d["flag"] = ""
        d["flag"] = d["flag"].fillna("").astype(str).str.strip()
        d = d.dropna(subset=["period"]).drop_duplicates("period", keep="last").set_index("period")
        versions.setdefault(sid, []).append((date, d))
    return versions


def jours_collectes(journal):
    """Dates où la série a eu une collecte réussie (ok, inchangée ou modifiée)."""
    ok = journal[journal.statut.isin(["ok", "inchangée", "modifiée"])]
    return ok.groupby("serie").date.apply(set).to_dict()


def fiabilite(sid, methode, date, premiere, jours_ok):
    if date == premiere:
        return "début de collecte (date réelle inconnue)"
    if CHANGEMENT_SOURCE.get(sid) == date:
        return "borne haute : changement de source"
    raisons = []
    if methode == "oecd" and date <= FIN_CACHE_OCDE:
        raisons.append("cache OCDE")
    veille = (pd.Timestamp(date) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    if veille in PANNE:
        raisons.append("API OCDE injoignable 26-27.10")
    elif veille not in jours_ok.get(sid, set()):
        raisons.append("pas de collecte réussie la veille")
    return "borne haute : " + " + ".join(raisons) if raisons else "fiable (±1 jour)"


def meme_valeur(a, b):
    if pd.isna(a) and pd.isna(b):
        return True
    if pd.isna(a) or pd.isna(b):
        return False
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


def main():
    cat = pd.read_csv(os.path.join(ICI, "catalogue_series.csv"), sep=";", dtype=str, keep_default_na=False).set_index("id")
    journal = pd.read_csv(os.path.join(ARCHIVE, "journal.csv"), sep=";", dtype=str)
    jours_ok = jours_collectes(journal)
    lignes = []
    for sid, vs in sorted(lire_versions().items()):
        methode = cat.at[sid, "method"] if sid in cat.index else ""
        premiere = vs[0][0]
        ouvertes = {}  # période -> ligne en cours de validité
        for date, d in vs:
            for per in list(ouvertes):
                if per not in d.index:  # période disparue de la source
                    ouvertes.pop(per)["fin_validite"] = date
            for per, x in d.iterrows():
                val = pd.to_numeric(x["value"], errors="coerce")
                marque = x["flag"]
                old = ouvertes.get(per)
                if old is not None and meme_valeur(old["valeur"], val) and old["marque"] == marque:
                    continue
                if old is None:
                    type_ = "initiale" if date == premiere else "nouvelle"
                else:
                    old["fin_validite"] = date
                    type_ = "révisée" if not meme_valeur(old["valeur"], val) else "marque changée"
                ligne = {
                    "id": sid, "periode": per, "valeur": val, "marque": marque,
                    "provisoire": PROVISOIRE.get(marque, "") if sid in SOURCES_AVEC_MARQUE else "",
                    "debut_validite": date, "fin_validite": "", "type": type_,
                    "fiabilite_date": fiabilite(sid, methode, date, premiere, jours_ok),
                    "source": cat.at[sid, "source"] if sid in cat.index else "",
                    "methode": methode,
                    "statut_catalogue": cat.at[sid, "status"] if sid in cat.index else "",
                }
                lignes.append(ligne)
                ouvertes[per] = ligne
    base = pd.DataFrame(lignes)
    base = base.sort_values(["id", "periode", "debut_validite"])
    base.to_csv(SORTIE, sep=";", index=False, encoding="utf-8")

    # Résumé et contrôles
    print(f"{len(base)} lignes, {base.id.nunique()} séries, versions du {base.debut_validite.min()} au {base.debut_validite.max()}")
    print(base.type.value_counts().to_string())
    hors_init = base[base.type != "initiale"]
    print("\nFiabilité des dates (hors valeurs initiales) :")
    print(hors_init.fiabilite_date.value_counts().to_string())
    en_cours = base[base.fin_validite == ""]
    assert not en_cours.duplicated(["id", "periode"]).any(), "deux valeurs en vigueur pour une même période"
    manquantes = set(cat.index) - set(base.id)
    if manquantes:
        print("\nSéries du catalogue sans version archivée :", sorted(manquantes))


if __name__ == "__main__":
    main()
