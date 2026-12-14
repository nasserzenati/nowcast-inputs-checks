"""Construit le dictionnaire de données des 65 séries d'entrée (en anglais, pour l'équipe).

Usage :  python3 construire_dictionnaire.py
Entrées (dans ce dossier) : catalogue_series.csv, correspondance_series_cnuced.csv,
  catalogue_cnuced_2024_extrait.csv (extrait du catalogue public de la CNUCED, sans les adresses),
  le dernier audit_series_<date>.csv et base_versions.csv.
Sortie : data_dictionary.csv (sep « ; », UTF-8), une ligne par série.
Rien n'est inventé : chaque colonne vient d'un de ces fichiers ; une valeur inconnue reste vide.
"""
import glob
import os

import pandas as pd

DATE_AUDIT = ""  # date du dernier audit, au format JJ_MM_AAAA (fixée dans main)

ICI = os.path.dirname(os.path.abspath(__file__))
lire = lambda nom, **k: pd.read_csv(os.path.join(ICI, nom), sep=";", dtype=str, keep_default_na=False, **k)

NOWCASTS = {"volumes": "merchandise trade, volume", "values": "merchandise trade, value",
            "services": "services trade", "gdp": "world GDP", "aucun": "none"}
STATUT = {"active": "active", "reconnectée": "reconnected on 03.11.2026", "alternative": "alternative source",
          "plus utilisée": "no longer used (feeds no nowcast)"}
FREQ = {"m": "monthly", "q": "quarterly"}
TRANSFO = {
    "growthr": "growth rate: x(t) / x(t-1) - 1",
    "50_chg": "change of (x / 2 + 50), divided by 100, i.e. (x(t) - x(t-1)) / 200",
}
SOURCE_UNCTAD = {"oecd": "OECD", "cpb": "CPB", "fred": "FRED", "eurostat": "Eurostat", "ibge": "IBGE",
                 "singstat": "SingStat", "wto": "WTO", "ecb": "ECB", "ons": "ONS", "statcan": "Statistics Canada"}
FRAICHEUR = [("à jour", "up to date"), ("en avance de 1 période(s)", "1 period ahead"),
             ("en retard de 1 période(s)", "1 period behind"), ("en avance de", "ahead by"),
             ("en retard de", "behind by"), ("période(s)", "period(s)"),
             (" (délai de la série Eikon d'origine, pas forcément celui du MOTS)", " (lag of the original Eikon series)"),
             ("sans objet (le fichier contient des prévisions jusqu'en 2027-T4)", "not applicable (includes forecasts)"),
             ("arrêtée en 2025-12 (série I9)", "stopped in 2025-12")]


def correspondance_en(c, notre_code):
    if c == "identique":
        return "same source and code as UNCTAD (2024 catalogue)"
    if c.startswith("source alternative"):
        return "alternative public source: the original series is no longer published or is paid"
    if c.startswith("même contenu"):
        return "same content, table renumbered (UNCTAD M450091, now M451521)"
    if c.startswith("différente"):
        return ("different: UNCTAD uses ECB BP6 euro area 19 (I8), frozen since 02.2023; "
                "collected: ECB BPS euro area 20 (I9), which stops in 2025-12")
    return c


def reserves(r, methode):
    out = []
    if methode == "oecd":
        out.append("OECD: arrival dates before 10.11.2026 are upper bounds (stale cache, fixed)")
    if "incl_forecasts" in r["id"]:
        out.append("includes OECD Economic Outlook projections")
    if r["statut_catalogue"] == "alternative":
        out.append("not UNCTAD's original series: for checks only")
    if r["id"] == "international_tourist_arrivals_thailand":
        out.append("UNCTAD's original source is Eikon (paid)")
    if r["id"] == "merchandise_exports_world":
        out.append("collected from the official WTO API since 10.11.2026 (before: DBnomics copy)")
    if r["id"] == "exports_of_services_euro_area_ez19":
        out.append("no current public equivalent of the euro area 19 series")
    return "; ".join(out)


def main():
    cat = lire("catalogue_series.csv")
    cor = lire("correspondance_series_cnuced.csv")
    unc = lire("catalogue_cnuced_2024_extrait.csv").rename(columns=lambda c: "u_" + c)
    audit_path = sorted(glob.glob(os.path.join(ICI, "audit_series_*.csv")))[-1]
    aud = pd.read_csv(audit_path, sep=";", dtype=str, keep_default_na=False)
    global DATE_AUDIT
    DATE_AUDIT = "_".join(reversed(os.path.basename(audit_path)[13:23].split("-")))  # ex. 01_12_2026
    base = lire("base_versions.csv")

    en_vigueur = base[base.fin_validite == ""].copy()
    en_vigueur["_ordre"] = en_vigueur.periode
    derniere = en_vigueur.sort_values("_ordre").groupby("id").tail(1).set_index("id")
    premiere = en_vigueur.sort_values("_ordre").groupby("id").head(1).set_index("id")
    versions = base.groupby("id").debut_validite.agg(["min", "max", "nunique"])

    d = (cat.merge(cor[["id", "code_cnuced_2024", "source_cnuced_2024", "correspondance"]], on="id")
            .merge(unc, left_on="code_cnuced_2024", right_on="u_code", how="left")
            .merge(aud[["id", "statut", "part_total_pct", "rang_total", "retard_par_rapport_au_delai_cnuced"]], on="id"))

    lignes = []
    for _, r in d.iterrows():
        sid = r["id"]
        r = r.copy()
        r["statut_catalogue"] = r["status"]
        fr = r["retard_par_rapport_au_delai_cnuced"]
        for a, b in FRAICHEUR:
            fr = fr.replace(a, b)
        lignes.append({
            "id": sid,
            "series": r["series"],
            "grouping": r["grouping"],
            "frequency": r["frequency"].lower(),
            "nowcasts_fed_10_11_2026": ", ".join(NOWCASTS.get(x, x) for x in r["nowcasts"].split("+")),
            "status": STATUT.get(r["statut"], r["statut"]),
            "share_of_nowcast_movements_since_june_pct": r["part_total_pct"],
            "rank_by_share": r["rang_total"],
            "unctad_code_2024": r["code_cnuced_2024"],
            "unctad_source_2024": SOURCE_UNCTAD.get(r["u_source"], r["u_source"]),
            "unctad_units_2024": r["u_units"],
            "unctad_start_2024": r["u_start_date"][:7],
            "unctad_publication_lag_months": r["u_publication_lag"],
            "unctad_seasonally_adjusted_at_source": {"y": "yes", "n": "no"}.get(r["u_sa"], r["u_sa"]),
            "unctad_cumulative": {"y": "yes", "n": "no"}.get(r["u_cumulative"], r["u_cumulative"]),
            "unctad_transformation": r["u_transformation"],
            "transformation_formula": TRANSFO.get(r["u_transformation"], ""),
            "collection_source": r["source"],
            "collection_method": r["method"],
            "collection_dataflow": r["dataflow"],
            "collection_code": r["code"],
            "collection_url": r["url"] if r["url"].startswith("http") else "",
            "match_with_unctad": correspondance_en(r["correspondance"], r["code"]),
            "first_period_collected": premiere.periode.get(sid, ""),
            "latest_period_collected": derniere.periode.get(sid, ""),
            "latest_value": derniere.valeur.get(sid, ""),
            "latest_value_provisional": {"oui": "yes", "non": "no"}.get(derniere.provisoire.get(sid, ""), ""),
            "collected_since": versions["min"].get(sid, ""),
            "latest_version": versions["max"].get(sid, ""),
            "number_of_versions": versions["nunique"].get(sid, ""),
            "freshness_vs_unctad_lag_" + DATE_AUDIT: fr,
            "backup_source": r.get("backup_source", ""),
            "backup_code": r.get("backup_code", ""),
            "backup_status": {"validé": "validated", "à retester": "to test again", "à creuser": "to investigate", "complément": "complement only", "proche": "close (different basis or not seasonally adjusted)"}.get(
                r.get("backup_status", ""), r.get("backup_status", "")),
            "caveats": reserves(r, r["method"]),
        })
    out = pd.DataFrame(lignes)
    rang = pd.to_numeric(out.rank_by_share, errors="coerce")
    out = out.assign(_r=rang).sort_values(["_r", "series"]).drop(columns="_r")
    out.to_csv(os.path.join(ICI, "data_dictionary.csv"), sep=";", index=False, encoding="utf-8")
    vides = {c: int((out[c] == "").sum()) for c in out.columns if (out[c] == "").any()}
    print(f"data_dictionary.csv : {len(out)} séries, {len(out.columns)} colonnes (audit : {os.path.basename(audit_path)})")
    print("Cases vides par colonne :", vides)


if __name__ == "__main__":
    main()
