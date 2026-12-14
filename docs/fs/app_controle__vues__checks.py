"""Page « Checks overview » : le catalogue de tous les contrôles d'entrées et de sorties, leur état et le plan (03.12.2026).

Lit controle_production/catalogue_controles.csv (une ligne par contrôle). Pour mettre à jour l'état ou le plan,
on modifie ce fichier : la page suit.
"""
from html import escape

import pandas as pd
import streamlit as st

import donnees as d
import style

CHEMIN = d.RACINE / "controle_production" / "catalogue_controles.csv"
STATUTS = {"Tested": ("ok", "Built, replayed on the history and checked with injected errors"),
           "Done": ("ok", "Built and replayed on the history"),
           "Partial": ("eleve", "Caught only indirectly, or by hand"),
           "To do": ("critique", "Needed, not built yet"),
           "Proposed": ("neutre", "New idea, to confirm"),
           "Not adopted": ("neutre", "Tested: the evidence speaks against running it every week"),
           "Merged": ("neutre", "Now part of another check")}
PHASES = ["Week 1", "Week 2", "Later"]
DATES = {"Week 1": "7 to 11 December 2026", "Week 2": "14 to 18 December 2026", "Later": "January 2027 onwards"}
NIVEAUX = {"0": "Level 0: structure of the file", "1": "Level 1: within the dataset",
           "2": "Level 2: against earlier versions of the same source", "3": "Level 3: mirror checks between sources",
           "4": "Level 4: against other datasets of the same organisation",
           "5": "Level 5: against data from other organisations"}


@st.cache_data(show_spinner=False)
def lire(chemin, _mtime):
    return pd.read_csv(chemin, sep=";", dtype=str, keep_default_na=False)


if not CHEMIN.exists():
    style.entete("Quality checks", "Checks overview", "No catalogue found")
    st.warning("No file controle_production/catalogue_controles.csv.")
    st.stop()

c = lire(str(CHEMIN), CHEMIN.stat().st_mtime)
style.entete("Quality checks", "Checks overview",
             f"{len(c)} checks on the nowcast inputs, the nowcast outputs and their operation")

n = c.status.value_counts()
style.indicateurs([
    {"nom": "Built and tested", "valeur": int(n.get("Tested", 0)), "ton": "ok",
     "detail": f"plus {int(n.get('Done', 0))} built and replayed"},
    {"nom": "Partial", "valeur": int(n.get("Partial", 0)), "ton": "eleve", "detail": "caught indirectly or by hand"},
    {"nom": "To do", "valeur": int(n.get("To do", 0)), "ton": "critique", "detail": "needed, not built yet"},
    {"nom": "Proposed", "valeur": int(n.get("Proposed", 0)), "ton": "neutre", "detail": "new ideas to confirm"},
])

# ---------- plan ----------
style.section("Plan", "What is left, by week. Goal 1 is due on 20 December 2026.")
lignes = []
for ph in PHASES:
    sub = c[c.phase == ph]
    for k, (_, r) in enumerate(sub.iterrows()):  # the week is written on the first line of its group only
        lignes.append([f"<b>{escape(ph)}</b><br><span class='ac-petit'>{escape(DATES[ph])}</span>" if k == 0 else "",
                       escape(r.id), escape(r.check), escape(r.side), style.etiquette(r.status, STATUTS[r.status][0])])
style.tableau([("When", "ac-serre"), ("Id", "ac-serre"), ("Check", "ac-large"), ("Side", ""), ("Now", "ac-serre")],
              lignes, compact=True)

# ---------- catalogue ----------
style.section("All checks", "Grouped by side and by quality dimension. Levels follow the validation levels of the "
              "European Statistical System (0 = file structure ... 5 = other organisations).")
g1, g2 = st.columns([2, 3])
cote = g1.segmented_control("Side", ["Inputs", "Outputs", "Operation"], selection_mode="multi",
                            default=["Inputs", "Outputs", "Operation"], label_visibility="collapsed")
statuts = g2.pills("Status", list(STATUTS), selection_mode="multi", default=list(STATUTS), label_visibility="collapsed")
vue = c[c.side.isin(cote or []) & c.status.isin(statuts or [])]
for side in ["Inputs", "Outputs", "Operation"]:
    s = vue[vue.side == side]
    if not len(s):
        continue
    st.markdown(f"**{side}**")
    lignes = [[escape(r.id), escape(r.area), escape(r.check) + (f"<br><span class='ac-petit'>Example: {escape(r.example)}</span>" if r.example else ""),
               escape(r.level), style.etiquette(r.status, STATUTS[r.status][0]), escape(r.result),
               f"<code>{escape(r.script)}</code>" if r.script else "", escape(r.phase)]
              for _, r in s.iterrows()]
    style.tableau([("Id", "ac-serre"), ("Area", "ac-serre"), ("Check", "ac-large"), ("Level", "ac-nombre"),
                   ("Status", "ac-serre"), ("Result", ""), ("Script", ""), ("Phase", "ac-serre")], lignes, compact=True)

style.note("<b>Status.</b> " + " ".join(f"<b>{k}</b>: {v[1]}." for k, v in STATUTS.items()))
style.note("<b>Validation levels</b> (European Statistical System). " + " ".join(f"{v}." for v in NIVEAUX.values()))
style.petit("Source of the levels: ESS validation levels, cros.ec.europa.eu/book-page/validation-levels. "
            "To update this page, edit controle_production/catalogue_controles.csv.")
