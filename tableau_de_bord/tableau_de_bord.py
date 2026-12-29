"""Prépare les données du tableau de bord (visuels 1 et 2).

Usage, depuis ~/Desktop/CNUCED_TM :  python3 tableau_de_bord/tableau_de_bord.py

Entrées (déjà dans le dossier) :
  nowcasts_unctad_archive/derived/contributions_long.csv   (refait par outils/mettre_a_jour.py)
  nowcasts_unctad_archive/metadata/<date>_input_series.csv (la plus récente)
  collecte_entrees/archive/journal.csv
  collecte_entrees/catalogue_series.csv
  tableau_de_bord/calendrier_officiel.csv                  (dates des sources, à compléter à la main)
Sorties (dans tableau_de_bord/) :
  impact_series_depuis_juin.csv / .json      visuel 1
  calendrier_publications.csv / .json        visuel 2
Les .json sont ceux à remplacer dans le tableau de bord (Sources > fichier).
"""
import glob, json, os
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "tableau_de_bord")
DEBUT = "2026-06-01"
CPB = ["Export volumes, Africa and Middle East", "Export volumes, Eastern Europe and CIS",
       "Export volumes, emerging Asia", "Export volumes, World", "Export volumes, Japan"]
LAB = {"merch_vol": "Marchandises, volume", "merch_val": "Marchandises, valeur", "serv": "Services", "gdp": "PIB mondial"}


def ecrire(df, nom):
    df.to_csv(os.path.join(OUT, nom + ".csv"), index=False)
    recs = df.to_dict("records")
    for r in recs:
        for k, v in r.items():
            if isinstance(v, float) and pd.isna(v):
                r[k] = None
    with open(os.path.join(OUT, nom + ".json"), "w", encoding="utf-8") as f:
        json.dump(recs, f, ensure_ascii=False, allow_nan=False)


def contributions():
    d = pd.read_csv(os.path.join(ROOT, "nowcasts_unctad_archive/derived/contributions_long.csv"))
    last = d.groupby(["nowcast", "target"]).vintage.max().reset_index()
    x = d.merge(last, on=["nowcast", "target", "vintage"])
    x = x[x.week >= DEBUT].copy()
    x["abs"] = x.contribution_pp.abs()
    x["name"] = x.series.str.split(" - ", n=1).str[-1]
    return x[x["abs"] > 0]


def visuel1(x):
    meta = sorted(glob.glob(os.path.join(ROOT, "nowcasts_unctad_archive/metadata/*_input_series.csv")))[-1]
    m = pd.read_csv(meta, sep=";")
    src, grp = dict(zip(m.series, m.source)), dict(zip(m.series, m.grouping))
    x = x.copy()
    x["nowcast_label"] = x.nowcast.map(LAB)
    x["cible"] = x.target.astype(str).map(lambda t: f"T{t[-1]} {t[:4]}" if "Q" in t else f"Année {t}")
    keys = ["name", "nowcast_label", "cible"]
    g = x.groupby(keys).agg(impact_pp=("abs", "sum"), semaines=("week", "nunique"), plus_forte_pp=("abs", "max")).reset_index()
    idx = x.loc[x.groupby(keys)["abs"].idxmax()][keys + ["week"]]
    g = g.merge(idx, on=keys).rename(columns={"week": "semaine_plus_forte", "name": "serie", "nowcast_label": "nowcast"})
    g["source"] = g.serie.map(src).fillna("—")
    g["groupe"] = g.serie.map(grp).fillna("Révisions")
    g.loc[g.serie == "Impact of revisions", "serie"] = "Impact des révisions (toutes séries)"
    g["impact_pp"] = g.impact_pp.round(4)
    g["plus_forte_pp"] = g.plus_forte_pp.round(4)
    cols = ["serie", "groupe", "source", "nowcast", "cible", "impact_pp", "semaines", "plus_forte_pp", "semaine_plus_forte"]
    ecrire(g[cols].sort_values(["serie", "nowcast", "cible"]), "impact_series_depuis_juin")


def visuel2(x):
    cal = pd.read_csv(os.path.join(OUT, "calendrier_officiel.csv"), sep=";")
    j = pd.read_csv(os.path.join(ROOT, "collecte_entrees/archive/journal.csv"), sep=";")
    cat = pd.read_csv(os.path.join(ROOT, "collecte_entrees/catalogue_series.csv"), sep=";")
    name2id = dict(zip(cat.series, cat.id))
    x = x[x.series != "Impact of revisions"]
    derniere_semaine = x.week.max()
    rows = []
    for _, r in cal.iterrows():
        d = pd.Timestamp(r.date_annoncee)
        mem = CPB if r.serie.startswith("Export volumes (CPB") else [r.serie]
        w = sorted(pd.Timestamp(s) for s in x[x.name.isin(mem)].week.unique() if pd.Timestamp(s) >= d)
        integ = w[0] if w else None
        jj = j[j.serie.isin([name2id.get(m) for m in mem]) & j.derniere_periode.notna()
               & j.statut.isin(["ok", "inchangée", "modifiée"])]
        arr, premier = None, False
        if len(jj):
            hit = jj[jj.derniere_periode.astype(str) >= r.periode].sort_values("date")
            if len(hit):
                arr = pd.Timestamp(hit.iloc[0].date)
                premier = hit.iloc[0].date == jj.date.min()
        # 14.12.2026: a release already collected is never "à venir" (the test compared the announced date with the
        # latest archived nowcast week, so releases of the days after it stayed "à venir" once collected)
        if arr is None and r.statut_date == "annoncée" and d > max(pd.Timestamp(derniere_semaine), pd.Timestamp.today().normalize()):
            note = "À venir"
        elif arr is None:
            note = "Pas encore dans la collecte"
        elif premier:
            note = f"Déjà présente au 1er passage ({pd.Timestamp(jj.date.min()):%d.%m})"
        elif r.voie_collecte == "OCDE" and arr <= pd.Timestamp("2026-11-10"):
            note = "Borne haute : cache OCDE corrigé le 10.11"
        else:
            note = "Date fiable (à un jour près)"
        montre = note.startswith(("Borne", "Date fiable"))
        rows.append(dict(
            cle=f"{r.serie} | {r.periode}", serie=r.serie, source_origine=r.source_origine,
            voie_collecte=r.voie_collecte, periode=r.periode, date_source=f"{d:%Y-%m-%d}",
            statut_date=r.statut_date, arrivee_collecte=f"{arr:%Y-%m-%d}" if montre else "",
            note_collecte=note, integration_cnuced=f"{integ:%Y-%m-%d}" if integ is not None else "",
            delai_collecte_j=(arr - d).days if montre else None,
            delai_cnuced_j=(integ - d).days if integ is not None else None, url=r.url))
    ecrire(pd.DataFrame(rows), "calendrier_publications")


if __name__ == "__main__":
    x = contributions()
    visuel1(x)
    visuel2(x)
    print("Fichiers écrits dans", OUT)
