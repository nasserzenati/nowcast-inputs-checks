"""Export the public collection in the layout of the production pipeline, so that the same checks run on it (04.12.2026).

The public collection (collecte_entrees/) downloads every day, from the sources' public websites, the 65 series that
feed the UNCTAD nowcasts, under the same codes as the production catalogue. Its history of versions
(base_versions.csv) gives the values as they stood on any day since 24.10.2026. This script writes, for every Tuesday
from 27.10.2026 to --date, what a weekly production update would contain on that day:

  public/nowcast_data_update/output/YYYY-MM-DD_database.csv     values as collected (one column per series code)
  public/nowcast_data_update/output/YYYY-MM-DD_database_sa.csv  same values, only for series seasonally adjusted at the
                                                                 source (the collection does not adjust the 6 others)
  public/nowcast_data_update/output/YYYY-MM-DD_log.csv          last collection attempt of the week, per series
  public/nowcast_data_update/helper/catalog.csv                  codes, frequency, publication lag, source...
  public/update_unctad_nowcasts/parameters.csv                   which series feed which published nowcast
  public/update_unctad_nowcasts/output/nowcast_data_output.csv   weekly news per series, from the published files
  calendrier_publications.csv                                    release calendar by series code (for every source)
  groupes_series.csv                                             group of each series (for every source)

Then:  python3 controle_hebdo.py --source public
Public data only: the collection, the published nowcast files (nowcasts_unctad_archive/) and nothing internal.
Usage:  python3 sources/exporter_collecte_publique.py [--date YYYY-MM-DD] [--rebuild]
        --rebuild first rebuilds base_versions.csv from the daily archive (what the weekly run should do).
"""
import argparse, glob, os, sys
from datetime import date

import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(os.path.dirname(ICI))
COLLECTE = os.path.join(RACINE, "collecte_entrees")
ARCHIVE_NC = os.path.join(RACINE, "nowcasts_unctad_archive")
DEBUT = "2026-10-27"  # first Tuesday after the start of the collection (24.10.2026)
NOWCASTS = {"volumes": "merch_vol", "values": "merch_val", "services": "serv"}  # Metadata column -> published nowcast


def mois(p):
    """'2026-08' -> 2026-08-01 ; '2026-Q3' -> 2026-09-01 (quarters dated at their last month, as in production)."""
    if "Q" in p:
        a, q = p.split("-Q")
        return f"{a}-{int(q) * 3:02d}-01"
    return p + "-01"


def mardis(fin):
    d, out = pd.Timestamp(DEBUT), []
    while d <= pd.Timestamp(fin):
        out.append(d.strftime("%Y-%m-%d"))
        d += pd.Timedelta(days=7)
    return out


def lire_collecte():
    lire = lambda f: pd.read_csv(os.path.join(COLLECTE, f), sep=";", dtype=str, keep_default_na=False)
    cat, cor, base = lire("catalogue_series.csv"), lire("correspondance_series_cnuced.csv"), lire("base_versions.csv")
    journal = pd.read_csv(os.path.join(COLLECTE, "archive", "journal.csv"), sep=";", dtype=str, keep_default_na=False)
    code = dict(zip(cor.id, cor.code_cnuced_2024))
    manque = sorted(set(cat.id) - set(code))
    if manque:
        sys.exit(f"Series of the public catalogue without a production code in correspondance_series_cnuced.csv: {manque}")
    return cat, cor, base, journal, code


def catalogue(cat, cor, code):
    c = cat.merge(cor[["id", "publication_lag_mois", "cvs_a_la_source", "transformation_cnuced", "correspondance"]], on="id")
    return pd.DataFrame({"code": c.id.map(code), "name": c.series,
                         "frequency": c.frequency.map({"Monthly": "m", "Quarterly": "q"}),
                         "publication_lag": c.publication_lag_mois, "source": c.source,
                         "sa": c.cvs_a_la_source, "transformation": c.transformation_cnuced,
                         "download_group": c.method, "public_id": c.id,
                         "match": c.correspondance.map(lambda x: "same source and code" if x == "identique" else
                                                       "alternative source" if x.startswith("source alternative")
                                                       else "different series")})


def parametres(cat, code):
    """Published nowcasts fed by each series: the latest Metadata list of the published files (volumes, values,
    services) and, for GDP (not ticked in the Metadata), the series with news in the published GDP nowcast."""
    cle = {f"{r.grouping} - {r.series}": code[r.id] for r in cat.itertuples()}
    modeles = {}
    metas = sorted(glob.glob(os.path.join(ARCHIVE_NC, "metadata", "*_input_series.csv")))
    if metas:
        m = pd.read_csv(metas[-1], sep=";")
        for col, nc in NOWCASTS.items():
            if col in m:
                modeles[nc] = [cle[k] for k in (m.grouping + " - " + m.series)[m[col] == 1] if k in cle]
    contrib = os.path.join(ARCHIVE_NC, "derived", "contributions_long.csv")
    if os.path.exists(contrib):
        co = pd.read_csv(contrib, usecols=["nowcast", "series"])
        modeles["gdp"] = sorted({cle[s] for s in co.series[co.nowcast == "gdp"] if s in cle})
    # series of the collection in no published nowcast: checked all the same, under their own heading
    vus = set(sum(modeles.values(), []))
    modeles["not_in_published_nowcasts"] = sorted(set(code.values()) - vus)
    return pd.DataFrame([{"target_variable": k, "explanatory_variables": ",".join(sorted(v))}
                         for k, v in modeles.items() if v]), cle


def news(cle):
    """Weekly news per series as published (contribution of the series in the week of each file), production layout."""
    contrib = os.path.join(ARCHIVE_NC, "derived", "contributions_long.csv")
    if not os.path.exists(contrib):
        return pd.DataFrame(columns=["date_forecast", "target", "series", "value"])
    co = pd.read_csv(contrib)
    co = co[(co.vintage == co.week) & co.series.isin(cle)]
    return pd.DataFrame({"date_forecast": co.week, "target": co.nowcast, "series": co.series.map(cle),
                         "value": co.contribution_pp / 100})


def calendrier(cat, code):
    """Release calendar of the sources (tableau_de_bord/calendrier_officiel.csv, dates read on the sources' own
    calendars), keyed by series code: one row per series and period, dated as in production. Used by the checks as an
    external parameter (check "release later than usual"). The CPB row covers its 5 export volume series."""
    src = os.path.join(RACINE, "tableau_de_bord", "calendrier_officiel.csv")
    if not os.path.exists(src):
        return pd.DataFrame(columns=["code", "period", "date", "status", "source_url"])
    c = pd.read_csv(src, sep=";", dtype=str, keep_default_na=False)
    par_nom = {r.series: code[r.id] for r in cat.itertuples()}
    cpb = [code[i] for i in cat.id if i.startswith("export_volumes_") and "incl_forecasts" not in i]
    lignes = []
    for r in c.itertuples():
        codes = cpb if r.serie.startswith("Export volumes (CPB") else [par_nom[r.serie]] if r.serie in par_nom else []
        lignes += [{"code": k, "period": mois(r.periode), "date": r.date_annoncee, "status": r.statut_date,
                    "source_url": r.url} for k in codes]
    return pd.DataFrame(lignes, columns=["code", "period", "date", "status", "source_url"])


def instantane(base, code, ordre, jour):
    """Values in force on `jour` (collected on or before it), one column per series code, dated as in production."""
    b = base[(base.debut_validite <= jour) & ((base.fin_validite == "") | (base.fin_validite > jour))]
    b = b.assign(date=b.periode.map(mois), code=b.id.map(code), valeur=pd.to_numeric(b.valeur, errors="coerce"))
    large = b.pivot_table(index="date", columns="code", values="valeur", aggfunc="last")
    return large.reindex(columns=[c for c in ordre if c in large.columns]).sort_index()


def journal_semaine(journal, code, jour, groupes):
    """Last collection attempt of the 7 days up to `jour`, in the production log layout ("Took ..." = it ran)."""
    debut = (pd.Timestamp(jour) - pd.Timedelta(days=7)).strftime("%Y-%m-%d")
    j = journal[(journal.date > debut) & (journal.date <= jour) & journal.serie.isin(code)]
    lignes = []
    for sid, g in j.groupby("serie"):
        r = g.iloc[-1]
        # "à faire à la main": the collection could not get the series by itself (no stable endpoint): not collected,
        # so not "Took ..." (07.12.2026, review lot 2: it was exported as a successful download)
        etat = (f"Failed on {r.date}: {r.detail[:100]}" if r.statut == "échec"
                else f"Failed on {r.date}: shorter than the version in force, not used. {r.detail[:100]}" if r.statut == "suspecte"
                else f"Not collected on {r.date}: manual collection needed. {r.detail[:80]}" if r.statut == "à faire à la main"
                else f"Took 0 minutes on {r.date}")
        lignes.append({"code": code[sid], "download_group": groupes.get(code[sid], ""), "status": etat})
    return pd.DataFrame(lignes, columns=["code", "download_group", "status"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=date.today().isoformat(), help="last day to export (default: today)")
    ap.add_argument("--out", default=os.path.join(ICI, "public"))
    ap.add_argument("--rebuild", action="store_true", help="rebuild base_versions.csv from the daily archive first")
    a = ap.parse_args()
    if a.rebuild:
        sys.path.insert(0, COLLECTE)
        import construire_base_versions
        construire_base_versions.main()
    cat, cor, base, journal, code = lire_collecte()
    helper = os.path.join(a.out, "nowcast_data_update", "helper")
    sortie = os.path.join(a.out, "nowcast_data_update", "output")
    modeles_dir = os.path.join(a.out, "update_unctad_nowcasts", "output")
    for d in (helper, sortie, modeles_dir):
        os.makedirs(d, exist_ok=True)
    catal = catalogue(cat, cor, code)
    catal.to_csv(os.path.join(helper, "catalog.csv"), index=False)
    par, cle = parametres(cat, code)
    par.to_csv(os.path.join(a.out, "update_unctad_nowcasts", "parameters.csv"), index=False)
    news(cle).to_csv(os.path.join(modeles_dir, "nowcast_data_output.csv"), index=False)
    calendrier(cat, code).to_csv(os.path.join(ICI, "calendrier_publications.csv"), sep=";", index=False)
    # groups of series (Manufacturing, Retail trade...), used by the forest detector for the "peers" signal
    pd.DataFrame({"code": cat.id.map(code), "grouping": cat.grouping}).to_csv(
        os.path.join(ICI, "groupes_series.csv"), sep=";", index=False)
    ordre = list(catal.code)
    cvs = set(catal.code[catal.sa == "y"])
    groupes = dict(zip(catal.code, catal.download_group))
    jours = mardis(a.date)
    for jour in jours:
        large = instantane(base, code, ordre, jour)
        large.to_csv(os.path.join(sortie, f"{jour}_database.csv"), index_label="date")
        large[[c for c in large.columns if c in cvs]].to_csv(os.path.join(sortie, f"{jour}_database_sa.csv"),
                                                            index_label="date")
        journal_semaine(journal, code, jour, groupes).to_csv(os.path.join(sortie, f"{jour}_log.csv"), index=False)
    print(f"{len(jours)} weekly databases ({jours[0]} to {jours[-1]}), {len(ordre)} series -> {a.out}")


if __name__ == "__main__":
    main()
