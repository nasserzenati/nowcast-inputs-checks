"""Page « My work so far » : ce qui a été fait, en bref, avec les détails dans des menus dépliables (14.12.2026).

Réécrite le 14.12.2026 pour aller droit au but : un résumé et six réalisations en haut, puis une section courte par
sujet, les détails et les chiffres dans « Details ». Données publiques uniquement (la page est aussi sur la page
publique) : collecte publique, fichiers publiés sur UNCTADstat, banc public 2009-2025, réplique du modèle. Les chiffres
sur les données et le catalogue des contrôles sont relus dans les fichiers à chaque affichage ; ceux des évaluations
viennent de controle_production/banc_public/README.md et de replique_nowcast/NOTE_REPLIQUE.md.
"""
from html import escape

import pandas as pd
import streamlit as st

import donnees as d
import style

GITHUB = "https://github.com/nasserzenati/nowcast-inputs-checks"


def details(texte_markdown, titre="Details"):
    with st.expander(titre):
        st.markdown(texte_markdown)


cat = d.lire_catalogue()
dico = d.lire_dictionnaire()
e = d.etat_des_donnees()
actives = cat[cat["nowcasts"] != "aucun"]
chemin_cat = d.RACINE / "controle_production" / "catalogue_controles.csv"
controles = pd.read_csv(chemin_cat, sep=";", dtype=str, keep_default_na=False) if chemin_cat.exists() else pd.DataFrame()
en_service = controles[controles.status.isin(["Done", "Tested"])] if len(controles) else controles
n_entrees = int((en_service.side == "Inputs").sum()) if len(controles) else 0
n_sorties = int((en_service.side == "Outputs").sum()) if len(controles) else 0

style.entete("My work so far", "What I did, in short",
             f"Public data only  ·  latest weekly report {d.fmt_date(e['dernier_rapport']) if e['dernier_rapport'] else 'none'}"
             f"  ·  latest nowcast release {d.fmt_date(e['derniere_publication']) if e['derniere_publication'] else 'none'}")
style.note("<b>In one sentence.</b> Every week, before the nowcast update, the 65 input series and the nowcasts that come "
           "out are checked automatically; each alert is a question for the team, never a change to the data. "
           "Open « Details » under each section to go further.")

# ---------- en bref ----------
style.indicateurs([
    {"nom": "Series collected every day", "valeur": len(cat),
     "detail": f"since 24.10.2026, every version kept ({d.fmt_entier(e['lignes'])} values)", "ton": "ok"},
    {"nom": "Checks in service", "valeur": n_entrees + n_sorties,
     "detail": f"{n_entrees} on the inputs, {n_sorties} on the nowcasts", "ton": "ok"},
    {"nom": "Published nowcasts archived", "valeur": "weekly",
     "detail": "downloaded from UNCTADstat automatically since 14.12.2026", "ton": "neutre"},
    {"nom": "Unit tests", "valeur": 266, "detail": "on fabricated data, pandas 2 and 3", "ton": "neutre"},
])
style.tableau([("What I did", ""), ("Where to see it", "")], [
    ["<b>Collected</b> the 65 public input series every day, keeping each version (so revisions are visible)", "Series, Data, Collection health"],
    ["<b>Checked the inputs</b> every week: late or stopped series, silent series, impossible, repeated or unusual values, "
     "unit errors, large revisions, rescaled histories, damaged files", "Weekly checks, Checks overview"],
    ["<b>Checked the nowcasts</b> as published: missing nowcast, large change, a nowcast moved by one input, news that do "
     "not add up, frozen nowcast, level out of range, one input dominating a quarter, stale inputs", "Weekly checks, Nowcasts"],
    ["<b>Ranked</b> each week the 5 items most likely to move the nowcasts, for the modest errors below the thresholds", "Weekly checks"],
    ["<b>Tested</b> the checks with injected errors on a public bench 2009-2025, blind tests and a replica of the model", "below, section 3"],
    ["<b>Published</b> the code and this page, updated every Tuesday", f'<a href="{GITHUB}" target="_blank">GitHub</a>'],
], compact=True)

# ---------- 1 ----------
style.section("1. The data", "The input series of the official list, downloaded every day from their public sources.")
style.indicateurs([
    {"nom": "Input series", "valeur": len(cat), "detail": f"{len(actives)} feed a nowcast today", "ton": "normal"},
    {"nom": "Same source as UNCTAD", "valeur": int(dico["match_with_unctad"].str.startswith("same source").sum()) if len(dico) else "–",
     "detail": "same provider and code as the public 2024 catalogue", "ton": "ok"},
    {"nom": "Replacement source", "valeur": int(dico["match_with_unctad"].str.startswith("alternative").sum()) if len(dico) else "–",
     "detail": "original paid or discontinued; for checks only", "ton": "eleve"},
])
fournisseurs = pd.Series([d.fournisseur(i) for i in cat.index], index=cat.index)
tableau = (pd.DataFrame({"fournisseur": fournisseurs, "active": cat["nowcasts"] != "aucun"})
           .groupby("fournisseur").agg(series=("active", "size"), actives=("active", "sum"))
           .sort_values(["series", "actives"], ascending=False))
with st.expander("Details: providers and special cases"):
    style.tableau([("Collected from", ""), ("Series", "ac-nombre"), ("Feeding a nowcast", "ac-nombre")],
                  [[escape(f), str(r.series), str(int(r.actives))] for f, r in tableau.iterrows()], compact=True)
    style.tableau([("Special case", ""), ("Series", ""), ("What it means", "")], [
        ["Replacement source (5)", "Retail trade index, value: Canada, France, Italy, Spain, United States",
         "The OECD stopped these indices; collected from Statistics Canada, Eurostat and FRED, for checks only."],
        ["Replacement source (1)", "International tourist arrivals, Thailand",
         "The original source is paid; collected from Thailand's Ministry of Tourism and Sports, for checks only."],
        ["Table renumbered", "Merchandise exports, Singapore", "Same content, new table number (M450091, now M451521)."],
        ["Different coverage", "Exports of services, euro area", "Euro area of 19 frozen since 02.2023; collected: euro area of 20."],
        ["Known limit", "OECD series", "Arrival dates before 10.11.2026 are only upper bounds (a cache problem, fixed)."],
    ], compact=True)
    st.markdown("""
- **Every day**, each series is downloaded again and each value is stored with the day it appeared: revisions are kept.
- **Published nowcasts**: only the latest release is online, so each one is archived every Tuesday (downloaded
  automatically from the files behind the UNCTADstat page since 14.12.2026; by hand before).
""")
style.lien("Each series, with its source, code and links", "series")

# ---------- 2 ----------
style.section("2. The checks", "Alerts are questions to check, not confirmed errors. Thresholds are in one configuration file.")
style.tableau([("Side", ""), ("What is checked", "")], [
    ["Inputs", "late, stopped or silent series; impossible, repeated or unusual values (robust z of 5 or more); unit "
               "errors (x10, x100, x1000); large revisions and rescaled histories, with each source's annual revision "
               "calendar; damaged files (a broken file gives a report, never a crash)"],
    ["Two sources", "the same series from two places: values, dating (one month off), newer data at the source"],
    ["Nowcasts", "missing nowcast, large change, one input moving the nowcast, news that do not add up, frozen nowcast, "
                 "level out of range, one input dominating a quarter, share resting on stale inputs"],
], compact=True)
details("""
- **Never automatic**: the original files are never changed. For safe fixes only (unit error, impossible value) a
  corrected copy is written next to them, with a log of every cell; using it is a person's decision.
- **Weekly checking list**: on top of the alerts, the 5 items most likely to move the nowcasts (size of the change x
  weight of the series), without threshold. The errors that matter are often modest: on 17.11.2026 Singapore
  (+15.6% m/m, z 2.0) moved the Q4 merchandise-value nowcast by +1.35 pt; on 01.12.2026 India (+16.2% m/m, z 2.5)
  moved it by +1.02 pt. No threshold rule flagged them; both were first on the list.
- **Follow-up**: an alert stays open until the data are corrected or a reviewer closes it, with a review log.
- **Threshold**: unusual value at robust z of 5 (it was 3 in the first prototype, until 13.12.2026). Final tuning: thesis protocol.
""")
style.lien("Every check, its rule and its status", "checks")

# ---------- 3 ----------
style.section("3. How well it works", "Errors injected into a public history of the inputs rebuilt week by week, 2009-2025.")
style.tableau([("Error", ""), ("Found", "ac-nombre")], [
    ["Unit (x1000), decimal comma (x10, /10), sign", "100%"],
    ["Series stopped or missing", "100% (median 4 weeks after the month was due)"],
    ["Large past revision, history rescaled", "98-100%"],
    ["Value set to zero", "80-97%"],
    ["Jump of 5 typical changes", "37-64%"],
    ["Slow drift over 6 months", "0-2% (not found: a limit)"],
], compact=True)
details("""
| Error | 2010-2019 | 2020 | 2021-2025 |
|---|---|---|---|
| Unit x1000, decimal comma x10 and /10, sign | 100% | 100% | 100% |
| Value set to 0 | 91% | 80% | 97% |
| New value shifted by 3 / 5 / 7 typical changes | 0 / 37 / 100% | 40 / 50 / 89% | 7 / 64 / 83% |
| Repeated value (all series) | 74% | 57% | 73% |
| Feed stopped 3 months ago, series missing | 100% | 100% | 100% |
| Past revision (2 years back / 3 months back) | 100 / 98% | 100 / 100% | 100 / 98% |
| History rescaled x1.5 | 100% | 100% | 100% |
| Slow drift over 6 months | 0-2% | 0% | 0% |

- **False alerts** on clean weeks, per week: 0.05 (2010-2019), 2.7 (2020, extreme but true Covid values), 0.18 (2021-2025).
- **Other tests**: 266 unit tests on fabricated data; blind tests written by independent AI agents (two rounds);
  weekly real runs since 8 December 2026.
- **Bench and code**: `controle_production/banc_public/` on GitHub.
""", "Details: results by period")

# ---------- 4 ----------
style.section("4. Which errors matter", "On a replica of the merchandise-value model (nowcast_lstm), with errors I injected myself.")
style.fiche([
    ("Main finding", "a large anomaly is not always a large impact: ranking by size x weight finds 84-90% of the errors "
                     "that move the nowcast in the top 3, a fixed threshold far fewer"),
    ("Replica", "nowcast_lstm with X-13 adjustment: 0.46 pt from the published Q3 figure on 17.11 (5.88 vs 6.11)"),
])
with st.expander("Details: the tests on the replica"):
    style.tableau([("Test", ""), ("Result", ""), ("Status", "ac-serre")], [
        ["CPB and Singapore series disconnected (as before 03.11)", "−0.68 pt on Q3 (5 seeds: −0.60 to −0.75)",
         style.etiquette("Provisional", "normal")],
        ["Size of an error vs its impact", "impact is linear in the error size, but a large anomaly is not always a large impact",
         style.etiquette("Solid", "ok")],
        ["Prediction without retraining", "same impact as retraining (correlation 1.00): the stake is fast to compute",
         style.etiquette("Solid", "ok")],
        ["Fixed threshold vs ranked list", "|z| ≥ 5 catches 0% of the errors that matter, |z| ≥ 3 27%, a top-3 list 84-90%: "
         "hence alerts at |z| ≥ 5 (few false alerts) plus the weekly list", style.etiquette("Provisional", "normal")],
        ["Silent-series rule", "15 of 15 silent series flagged, about 11 weeks before their reconnection on 03.11",
         style.etiquette("Solid", "ok")],
        ["Annual revision calendar", "removes about a third of the revision alerts", style.etiquette("Provisional", "normal")],
    ], compact=True)
    st.markdown("**Solid:** follows from how the model works. **Provisional:** depends on the error types and a few "
                "calm weeks. The replica is not the production model: its numbers would change with it.")
style.lien("Published nowcasts and contributions", "nowcasts")

# ---------- 5 ----------
style.section("5. Limits", "What the checks cannot see, said plainly.")
style.tableau([("Limit", ""), ("What helps", "")], [
    ["A slow drift in one series", "only a second source of the same series shows it"],
    ["Medium jumps (5 typical changes): found about half the time", "the weekly ranked list"],
    ["A series dated one month off looks normal on its own", "the comparison of two sources"],
    ["Thresholds are provisional", "tuning on public data 2010-2019 (thesis protocol, early 2027)"],
    ["Most alerts come from the data (a series later than usual), not from the download code failing",
     "when the collection pipeline is rebuilt, report each download error directly (Daniel Hopp's suggestion)"],
], compact=True)

# ---------- 6 ----------
style.section("6. Next", "To adjust to the team's priorities.")
style.tableau([("When", ""), ("What", "")], [
    ["Every Tuesday", "collection, checks and this page updated; checks of the production pipeline run on request"],
    ["January", "how many alerts a week the team can look at; feedback on the alerts; detailed thesis plan (28 Jan)"],
    ["January-February", "threshold tuning and evaluation (thesis protocol), candidates of iteration 2"],
], compact=True)
if not d.SITE:
    style.lien("Progress on the workplan goals", "workplan")
