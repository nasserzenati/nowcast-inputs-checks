"""
Test 5 : règle « série muette » rejouée sur les nowcasts publiés depuis juin 2026 (TM, sous-question 2).

Règle : une série cochée dans la liste Metadata d'un nowcast déclenche une alerte quand elle n'a eu AUCUNE contribution
(« news », révisions comprises) dans ce nowcast depuis N semaines : 6 semaines pour une série mensuelle, 15 pour une
série trimestrielle (seuils testés : 5, 6, 8 et 10 semaines pour les mensuelles).
On rejoue la règle semaine de publication par semaine de publication (fichiers archivés, le passé n'est jamais réécrit).

Évaluation :
- les 14 séries silencieuses de l'audit (dont les 7 reconnectées le 03.11 : 6 CPB + Singapour) : la règle les
  aurait-elle signalées, et combien de semaines avant le 03.11 ?
- les séries actives : combien d'alertes à tort (épisodes) ?

Lancement : python collecte_entrees/series_muettes.py
Résultats : collecte_entrees/rapports/test5_series_muettes.md et .csv
"""
import glob
import os

import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
SORTIE = os.path.join(ICI, "rapports")
ARCHIVE = os.path.join(RACINE, "nowcasts_unctad_archive")
NOWCASTS = {"merch_vol": "volumes", "merch_val": "values", "serv": "services"}
SEUILS_MENS = [5, 6, 8, 10]
SEUIL_TRIM = 15
RECONNEXION = "2026-11-03"


def main():
    co = pd.read_csv(os.path.join(ARCHIVE, "derived", "contributions_long.csv"))
    co = co[co.nowcast.isin(NOWCASTS)]
    vu = set(zip(co.nowcast, co.week, co.series))
    metas = sorted(glob.glob(os.path.join(ARCHIVE, "metadata", "*_input_series.csv")))
    meta = pd.read_csv(metas[0], sep=";")  # liste en vigueur pendant la période (avant le retrait du PIB)
    meta["cle"] = meta.grouping + " - " + meta.series
    cat = pd.read_csv(os.path.join(ICI, "catalogue_series.csv"), sep=";", dtype=str, keep_default_na=False)
    ids = dict(zip(cat.grouping + " - " + cat.series, cat.id))
    audit = sorted(glob.glob(os.path.join(ICI, "audit_series_*.csv")))[-1]
    statut = pd.read_csv(audit, sep=";").set_index("id").statut_detail.astype(str)

    lignes, episodes = [], []
    for nc, col in NOWCASTS.items():
        semaines = sorted(co.loc[co.nowcast == nc, "week"].unique())
        debut = pd.Timestamp(semaines[0])
        for _, m in meta[meta[col] == 1].iterrows():
            sid = ids.get(m.cle, m.cle)
            st = statut.get(sid, "")
            groupe = ("reconnectée le 03.11" if "reconnectée" in st else "silencieuse" if "silencieuse" in st
                      else "active")
            trim = m.frequency == "Quarterly"
            for seuil in ([SEUIL_TRIM] if trim else SEUILS_MENS):
                dernier, en_alerte, premiere, nb_sem_alerte, n_epi = None, False, None, 0, 0
                for w in semaines:
                    t = pd.Timestamp(w)
                    if (nc, w, m.cle) in vu:
                        if en_alerte:
                            episodes.append({"nowcast": nc, "id": sid, "groupe": groupe, "seuil_semaines": seuil,
                                             "fin_alerte": w})
                        dernier, en_alerte = t, False
                        continue
                    ecart = (t - (dernier if dernier is not None else debut)).days / 7
                    if ecart >= seuil:
                        nb_sem_alerte += 1
                        if not en_alerte:
                            n_epi += 1
                            premiere = premiere or w
                        en_alerte = True
                lignes.append({"nowcast": nc, "id": sid, "serie": m.cle, "frequence": m.frequency, "groupe": groupe,
                               "seuil_semaines": seuil, "premiere_alerte": premiere or "", "episodes": n_epi,
                               "semaines_en_alerte": nb_sem_alerte, "semaines_publiees": len(semaines),
                               "avance_sur_reconnexion_semaines":
                                   ((pd.Timestamp(RECONNEXION) - pd.Timestamp(premiere)).days / 7) if premiere else None})
    df = pd.DataFrame(lignes)
    os.makedirs(SORTIE, exist_ok=True)
    df.to_csv(os.path.join(SORTIE, "test5_series_muettes.csv"), sep=";", index=False)

    md = ["# Test 5: 'silent series' rule replayed on the published nowcasts (June to November 2026)", "",
          f"Rule: a series ticked for a nowcast is flagged when it has had no contribution (news or revisions) in that "
          f"nowcast for N weeks (monthly series: N tested at {', '.join(map(str, SEUILS_MENS))}; quarterly: {SEUIL_TRIM}). "
          f"Replayed publication week by publication week. Ticked lists: {os.path.basename(metas[0])[:10]}. "
          "Series x nowcast pairs: a series used in two nowcasts counts twice.", "",
          "| Threshold (monthly) | Silent or reconnected pairs flagged | Weeks of warning before the 03.11 reconnection (median) | "
          "Active pairs flagged at least once (false alerts) | False-alert episodes | Active pairs |",
          "|---|---|---|---|---|---|"]
    for s in SEUILS_MENS:
        d = df[(df.seuil_semaines == s) | ((df.frequence == "Quarterly") & (df.seuil_semaines == SEUIL_TRIM))]
        mu, ac = d[d.groupe != "active"], d[d.groupe == "active"]
        rec = d[d.groupe == "reconnectée le 03.11"]
        md.append(f"| {s} weeks | {int((mu.episodes > 0).sum())} of {len(mu)} | "
                  f"{rec.avance_sur_reconnexion_semaines.median():.0f} | {int((ac.episodes > 0).sum())} | "
                  f"{int(ac.episodes.sum())} | {len(ac)} |")
    d6 = df[(df.seuil_semaines == 6) | ((df.frequence == "Quarterly") & (df.seuil_semaines == SEUIL_TRIM))]
    md += ["", "## Silent and reconnected series (threshold 6 weeks)", "",
           "| Nowcast | Series | Status in the audit | First alert | Weeks of warning before 03.11 |", "|---|---|---|---|---|"]
    for _, r in d6[d6.groupe != "active"].sort_values(["groupe", "nowcast"]).iterrows():
        av = "" if pd.isna(r.avance_sur_reconnexion_semaines) else f"{r.avance_sur_reconnexion_semaines:.0f}"
        md.append(f"| {r.nowcast} | {r.serie} | {r.groupe} | {r.premiere_alerte or 'never'} | {av} |")
    fa = d6[(d6.groupe == "active") & (d6.episodes > 0)].sort_values("semaines_en_alerte", ascending=False)
    md += ["", "## Active series flagged at least once (threshold 6 weeks)", "",
           "| Nowcast | Series | Frequency | Episodes | Weeks in alert | First alert |", "|---|---|---|---|---|---|"]
    for _, r in fa.iterrows():
        md.append(f"| {r.nowcast} | {r.serie} | {r.frequence} | {r.episodes} | {r.semaines_en_alerte} | {r.premiere_alerte} |")
    open(os.path.join(SORTIE, "test5_series_muettes.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
