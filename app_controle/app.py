"""Point d'entrée : streamlit run app.py

Déclare les onglets (un fichier par page dans vues/) et le cadre commun.
"""
from datetime import datetime

import streamlit as st

import donnees as d
import style

st.set_page_config(page_title="Nowcast inputs – data quality monitor", page_icon=str(style.ICI / "assets" / "icone.png"),
                   layout="wide")
style.appliquer()
st.logo(str(style.LOGO), size="large", icon_image=str(style.LOGO_REDUIT))

PUBLIC = d.SITE or not (style.ICI / "vues" / "pipeline.py").exists()  # the public copy has no production page
pages = [
    st.Page("vues/controles_publics.py", title="Weekly checks", icon=":material/health_and_safety:", default=True)
    if PUBLIC else
    st.Page("vues/pipeline.py", title="Pipeline health", icon=":material/health_and_safety:", default=True),
    st.Page("vues/checks.py", title="Checks overview", icon=":material/rule:"),
    st.Page("vues/this_week.py", title="Collection report", icon=":material/event_note:", url_path="this_week"),
    st.Page("vues/briefing.py", title="My work so far", icon=":material/co_present:"),
    st.Page("vues/series.py", title="Series", icon=":material/show_chart:"),
    st.Page("vues/nowcasts.py", title="Nowcasts", icon=":material/stacked_bar_chart:"),
    st.Page("vues/data.py", title="Data", icon=":material/database:"),
    st.Page("vues/calendar.py", title="Calendar", icon=":material/calendar_month:"),
    st.Page("vues/audit.py", title="Series audit", icon=":material/fact_check:"),
    st.Page("vues/collection.py", title="Collection health", icon=":material/monitor_heart:"),
]
if not PUBLIC:  # page of the working copy only
    pages.append(st.Page("vues/workplan.py", title="Workplan", icon=":material/checklist:"))
page = st.navigation(pages)

# Public page: an address such as …/series?id=x is not a file on GitHub Pages; its 404.html sends the browser back to
# the root with ?__page=series&id=x, and the app opens that page here (14.12.2026).
if d.SITE and "__page" in st.query_params:
    cible = st.query_params.pop("__page").strip("/").split("/")[-1]
    autres = {k: st.query_params[k] for k in st.query_params}
    if (style.ICI / "vues" / f"{cible}.py").exists():
        st.switch_page(f"vues/{cible}.py", query_params=autres or None)

if not d.SITE:
    d.verifier_fraicheur()  # vide le cache si un fichier a été réécrit hors de l'application

# Fichiers dérivés à jour à l'ouverture (une fois par session) : archive des nowcasts, base de versions,
# rapport de la semaine, calendrier, audit et dictionnaire, si l'un d'eux est plus ancien que ses données.
if not PUBLIC and "actualisation_verifiee" not in st.session_state:
    st.session_state["actualisation_verifiee"] = True
    raisons = d.a_actualiser()
    if raisons:
        with st.spinner("Updating the data files\u2026 (" + "; ".join(raisons) + ")"):
            st.session_state["actualisation"] = d.tout_actualiser()
        if all(code == 0 for _, code, _ in st.session_state["actualisation"]):
            st.toast("Data files updated: " + "; ".join(raisons) + ".")
        d.verifier_fraicheur()
echecs = [(nom, sortie) for nom, code, sortie in st.session_state.get("actualisation", []) if code != 0]
if echecs:
    st.error(f"The update stopped at step \u201c{echecs[0][0]}\u201d. The pages show the files as they were before.")
    st.code(echecs[0][1] or "(no output)", language=None)

with st.sidebar:
    e = d.etat_des_donnees()
    audit_fichiers = sorted(d.COLLECTE.glob("audit_series_20??-??-??.csv"))
    calendrier = d.TABLEAU / "calendrier_publications.csv"
    style.etat_lateral("Published data" if d.SITE else "Data on this Mac", [
        ("Latest weekly report", d.fmt_date(e["dernier_rapport"]) if e["dernier_rapport"] else "none"),
        ("Latest nowcast release", d.fmt_date(e["derniere_publication"]) if e["derniere_publication"] else "none"),
        ("Latest collected version", d.fmt_date(e["derniere_version"]) if e["derniere_version"] else "none"),
        ("Series collected", d.fmt_entier(e["series"])),
        ("Rows in the version base", d.fmt_entier(e["lignes"])),
        *([] if d.SITE else [("Calendar refreshed", datetime.fromtimestamp(calendrier.stat().st_mtime).strftime("%d.%m.%Y")
                              if calendrier.exists() else "never")]),
        ("Series audit", d.fmt_date(audit_fichiers[-1].stem.replace("audit_series_", "")) if audit_fichiers else "none"),
    ])
    if not d.SITE and st.button("Refresh all data", icon=":material/refresh:", **style.LARGE,
                 help="Rebuilds the archive index, the version base, the latest weekly report, the calendar, "
                      "the series audit and the data dictionary from the files on this Mac. About 10 seconds."):
        with st.spinner("Updating the data files\u2026"):
            st.session_state["actualisation"] = d.tout_actualiser()
        d.verifier_fraicheur()
        st.rerun()
    style.petit("Prototype for UNCTAD's weekly trade nowcasts. Public data only. "
                + ("Updated each week from the public collection; code and data: "
                   "github.com/nasserzenati/nowcast-inputs-checks." if d.SITE else
                   "The app only reads the files; the version base, the weekly report and the calendar are rebuilt "
                   "by the existing scripts."))

page.run()
