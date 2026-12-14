"""Data dictionary of the production pipeline: one row per series of the production catalogue (03.12.2026).

Inputs (read only): ../sharepoint/nowcasts (catalog.csv, parameters.csv, latest weekly database and log),
../sharepoint/audit/episodes_pannes.csv (dated failures since 2020), ../collecte_entrees (public collection,
correspondence with the production codes, backup sources).
Output: data_dictionary_production.csv (English). Secrets in source URLs (API keys) are removed.
"""
import glob, os, re
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
NC = os.path.join(ICI, "..", "sharepoint", "nowcasts")
CO = os.path.join(ICI, "..", "collecte_entrees")

cat = pd.read_csv(os.path.join(NC, "nowcast_data_update/helper/catalog.csv")).drop_duplicates("code")
par = pd.read_csv(os.path.join(NC, "update_unctad_nowcasts/parameters.csv"))
modeles = {}
for _, r in par.iterrows():
    for v in r.explanatory_variables.split(","):
        modeles.setdefault(v, []).append(r.target_variable)
cibles = set(par.target_variable)

bases = sorted(glob.glob(os.path.join(NC, "nowcast_data_update/output/20*_database.csv")))
jour = os.path.basename(bases[-1])[:10]
db = pd.read_csv(bases[-1], parse_dates=["date"])
log = pd.read_csv(os.path.join(NC, f"nowcast_data_update/output/{jour}_log.csv")).drop_duplicates("code").set_index("code")
ep = pd.read_csv(os.path.join(ICI, "..", "sharepoint/audit/episodes_pannes.csv"), sep=";")
cor = pd.read_csv(os.path.join(CO, "correspondance_series_cnuced.csv"), sep=";", dtype=str).set_index("code_cnuced_2024")
mien = pd.read_csv(os.path.join(CO, "catalogue_series.csv"), sep=";", dtype=str, keep_default_na=False).set_index("id")
NOMS = {"x_world": "merchandise values", "x_vol_world2": "merchandise volumes", "x_servs_world": "services", "gdp_world": "GDP"}


def correspondance(texte):
    """English code for the match between the public collection and the production series."""
    t = str(texte)
    if t.startswith("identique"):
        return "same source and code"
    if t.startswith("même contenu"):
        return "same content, table renumbered"
    if t.startswith("source alternative"):
        return "alternative public source (original discontinued or paid)"
    if t.startswith("différente"):
        return "different series (see public data dictionary)"
    return t


def sans_cle(url):
    """Removes API keys and tokens, whatever their form (key=..., token:..., or a long hexadecimal string)."""
    if pd.isna(url):
        return ""
    u = re.sub(r"(?i)((?:subscription-key|api_key|apikey|key|token)[=:])[^&:/]+", r"\1<removed>", str(url))
    return re.sub(r"[0-9a-fA-F]{24,}", "<removed>", u)


lignes = []
for _, r in cat.iterrows():
    v = r.code
    s = db.loc[db[v].notna(), "date"] if v in db else pd.Series(dtype="datetime64[ns]")
    dern = s.max() if len(s) else pd.NaT
    retard = ((pd.Period(jour, "M") - 1 - int(r.publication_lag)) - pd.Period(dern, "M")).n if pd.notna(dern) else None
    lim = 2 + (2 if r.frequency == "q" else 0)
    statut_log = log.status.get(v, "") if v in log.index else ""
    if pd.isna(dern):
        etat = "no data"
    elif retard is not None and retard >= lim:
        etat = "late"
    else:
        etat = "up to date"
    e = ep[ep.serie == v]
    en_cours = e[e.fin_panne == "en cours"]
    c = cor.loc[v] if v in cor.index else None
    sid = c["id"] if c is not None else ""
    m = mien.loc[sid] if sid in mien.index else None
    lignes.append({
        "code": v, "name": r["name"], "country": r.country, "frequency": {"m": "monthly", "q": "quarterly"}.get(r.frequency, r.frequency),
        "source": r.source, "download_group": r.download_group, "publication_lag_months": r.publication_lag,
        "seasonally_adjusted_at_source": {"y": "yes", "n": "no"}.get(r.sa, r.sa), "transformation": r.transformation,
        "is_target": "yes" if v in cibles else "no",
        "is_model_input": "yes" if v in modeles else "no",
        "used_in_models": ", ".join(NOMS.get(t, t) for t in modeles.get(v, [])),
        "as_of": jour,
        "latest_month": dern.strftime("%Y-%m") if pd.notna(dern) else "",
        "status": etat,
        "months_late": retard if retard is not None and retard > 0 else 0,
        "download": "ok" if str(statut_log).startswith("Took") else ("not run" if statut_log == "Not run" else (statut_log or "not in log")),
        "current_failure_since": en_cours.debut_panne.iloc[0] if len(en_cours) else "",
        "failure_episodes_since_2020": len(e) if v in modeles else "",
        "failure_weeks_since_2020": int(e.semaines.sum()) if v in modeles else "",
        "public_collection_id": sid,
        "public_collection_source": m["source"] if m is not None else "",
        "public_collection_match": correspondance(c["correspondance"]) if c is not None else "",
        "backup_source": m["backup_source"] if m is not None else "",
        "backup_code": m["backup_code"] if m is not None else "",
        "backup_status": {"validé": "validated", "proche": "close (different basis or not seasonally adjusted)", "complément": "complement only", "à retester": "to test again", "à creuser": "to investigate"}.get(
            m["backup_status"], m["backup_status"]) if m is not None else "",
        "source_url": sans_cle(r.url),
    })
d = pd.DataFrame(lignes)
d.to_csv(os.path.join(ICI, "data_dictionary_production.csv"), sep=";", index=False)
print(f"{len(d)} series, database {jour}")
print("targets:", (d.is_target == "yes").sum(), "| model inputs:", (d.is_model_input == "yes").sum(),
      "(x_world is both) | collected, not used:", ((d.is_target == "no") & (d.is_model_input == "no")).sum())
print(pd.crosstab(d.is_model_input, d.status))
print("model inputs with a backup:", ((d.is_model_input == "yes") & (d.backup_status.fillna("").str.match("validated|close"))).sum())
print("match values:", d.public_collection_match.value_counts().to_dict())
print("keys removed from URLs:", d.source_url.str.contains("<removed>").sum())
