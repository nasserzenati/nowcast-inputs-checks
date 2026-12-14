"""Page « Workplan » : où j'en suis sur chaque objectif du plan de stage, et ce qu'il manque.

Lit avancement_workplan.csv (une ligne par livrable). Les statuts se mettent à jour dans le fichier
ou dans le tableau modifiable en bas de page.
"""
from datetime import date
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

import style

CHEMIN = Path(__file__).resolve().parent.parent / "avancement_workplan.csv"
STATUTS = ["Done", "In progress", "Not started"]
TON = {"Done": "ok", "In progress": "normal", "Not started": "neutre"}
OBJECTIFS = {
    "1": ("Data collection pipelines", "Evaluate and improve the data collection pipelines", date(2026, 12, 20)),
    "2": ("Models and uncertainty", "Evaluate and improve the models, including uncertainty bands", date(2027, 2, 20)),
    "3": ("New geographies and series", "Feasibility of expanding the nowcasts", date(2027, 4, 20)),
}
PAGES = {"this_week": "Collection report", "series": "Series", "nowcasts": "Nowcasts", "audit": "Series audit",
         "collection": "Collection health", "data": "Data"}

if not CHEMIN.exists():
    style.entete("Internship", "Workplan", "No progress file")
    st.warning("The file app_controle/avancement_workplan.csv is missing.")
    st.stop()

t = pd.read_csv(CHEMIN, sep=";", dtype=str, keep_default_na=False)
aujourd_hui = date.today()
fait = (t["statut"] == "Done").sum()
en_cours = (t["statut"] == "In progress").sum()
style.entete("Internship", "Workplan",
             f"{len(t)} deliverables  ·  {fait} done, {en_cours} in progress, {len(t) - fait - en_cours} not started")

# ---------- une carte par objectif ----------
cartes = []
for num, (nom, _, echeance) in OBJECTIFS.items():
    lignes = t[t["objectif"] == num]
    jours = (echeance - aujourd_hui).days
    n_fait, n_cours = (lignes["statut"] == "Done").sum(), (lignes["statut"] == "In progress").sum()
    ton = "ok" if n_fait == len(lignes) else "normal" if n_fait + n_cours else "neutre"
    cartes.append({"nom": f"Goal {num}. {nom}", "valeur": f"{n_fait + 0.5 * n_cours:g} / {len(lignes)}", "ton": ton,
                   "detail": f"{n_fait} done, {n_cours} in progress  ·  deadline {echeance.strftime('%d.%m.%Y')}"
                             f" ({jours} days)" if jours >= 0 else f"deadline {echeance.strftime('%d.%m.%Y')} passed"})
style.indicateurs(cartes)
style.petit("Score: a deliverable done counts 1, in progress counts 0.5. Deadlines as written in the workplan, for a start on "
            "20.10.2026; the internship started on 02.12.2026.")
style.note("<b>Open points.</b> Whether the deadlines shift with the later start. Restating my assignments after the "
           "first meetings, to share with the Internship Coordinator. A rebuild of the model from scratch in Python "
           "(suggested by Daniel on 02.12.2026, not immediate): scope and timing to agree.")

# ---------- un tableau par objectif ----------
for num, (nom, titre, echeance) in OBJECTIFS.items():
    lignes = t[t["objectif"] == num]
    style.section(f"Goal {num}. {titre}", f"Deadline {echeance.strftime('%d.%m.%Y')}.")
    cellules = []
    for r in lignes.itertuples():
        preuve = (f'<a href="{escape(r.page)}" target="_self">{escape(PAGES.get(r.page, r.page))}</a>'
                  if r.page else "")
        cellules.append([escape(r.livrable), style.etiquette(r.statut, TON.get(r.statut, "neutre")),
                         escape(r.fait) or "–", escape(r.manque) or "–", escape(r.prochaine_etape) or "–", preuve])
    style.tableau([("Deliverable", ""), ("Status", "ac-serre"), ("Done", ""), ("Missing", ""), ("Next step", ""),
                   ("In the app", "ac-serre")], cellules)

# ---------- mise à jour ----------
with st.expander("Update the progress"):
    modifie = st.data_editor(
        t, hide_index=True, **style.LARGE, num_rows="dynamic", key="workplan_editeur",
        column_config={"objectif": st.column_config.SelectboxColumn("Goal", options=list(OBJECTIFS), required=True),
                       "livrable": "Deliverable",
                       "statut": st.column_config.SelectboxColumn("Status", options=STATUTS, required=True),
                       "fait": "Done", "manque": "Missing", "prochaine_etape": "Next step",
                       "page": st.column_config.SelectboxColumn("Page", options=[""] + list(PAGES))})
    if st.button("Save", type="primary"):
        modifie.fillna("").to_csv(CHEMIN, sep=";", index=False, encoding="utf-8")
        st.success("Saved in avancement_workplan.csv.")
        st.rerun()
