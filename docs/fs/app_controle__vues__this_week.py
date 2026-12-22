"""Page « Collection report » (ex « This week », renommée le 14.12.2026) : le rapport hebdomadaire de la collecte
publique (collecte_entrees/rapport_controle.py). Les contrôles du moteur sont sur la page « Weekly checks »."""
import re
from datetime import date
from html import escape
from urllib.parse import quote

import streamlit as st

import donnees as d
import style

TON_GRAVITE = {3: "critique", 2: "eleve", 1: "normal"}

semaines = d.semaines_disponibles()

# ---------- en-tête : titre à gauche, choix de la semaine à droite ----------
gauche, droite = st.columns([5, 2], vertical_alignment="bottom")
semaine = droite.selectbox("Week ending", semaines, format_func=d.fmt_date) if semaines else None

if semaine:
    texte = d.lire_rapport(semaine)
    r = d.resume_rapport(texte)
    sous_titre = f"Week of {r['semaine']}" if r["semaine"] else f"Week ending {d.fmt_date(semaine)}"
    if r["series_controlees"] is not None:
        sous_titre += f"  ·  {r['series_controlees']} series checked"
else:
    sous_titre = "No weekly report yet"
with gauche:
    style.entete("Public collection", "Collection report", sous_titre, filet=False)
style.filet()
style.note("<b>What this page is.</b> The weekly report of the daily public collection itself: new periods, revised "
           "values, releases expected and not yet collected, and series silent in the published nowcasts. The checks of "
           "the data that feed the nowcasts (the same rules as on UNCTAD's pipeline) are on the page "
           "« Weekly checks »; alerts can differ because the two look at different things.")

if not semaine:
    st.warning("No weekly report found in collecte_entrees/rapports/. Run the report below to create one.")
else:
    # ---------- indicateurs ----------
    def detail(n, modele):
        return modele.format(d.fmt_entier(n)) if n is not None else "not stated in the report"

    prioritaires = r["alertes_prioritaires"]
    style.indicateurs([
        {"nom": "New periods", "valeur": d.fmt_entier(r["nouvelles_periodes"]),
         "detail": detail(r["series_nouvelles"], "in {} series")},
        {"nom": "Revised values", "valeur": d.fmt_entier(r["valeurs_revisees"]),
         "detail": detail(r["series_revisees"], "in {} series")},
        {"nom": "Alerts", "valeur": d.fmt_entier(r["alertes"]),
         "detail": detail(prioritaires, "of which {} high priority"),
         "ton": "eleve" if prioritaires else ("normal" if r["alertes"] else "ok")},
        {"nom": "Expected releases", "valeur": d.fmt_entier(r["publications_attendues"]),
         "detail": "announced or due, not yet collected"},
    ])

    # ---------- alertes ----------
    style.section("Alerts to check",
                  "In the order of the report: by type, then by the series' share of nowcast movements since June.")
    alertes = d.lire_alertes(semaine)
    if alertes is None:
        st.warning(f"The alert file alertes_{semaine}.csv is missing.")
    elif alertes.empty:
        style.note("No alert this week.")
    else:
        if r["alertes"] is not None and r["alertes"] != len(alertes):
            st.warning(f"The report announces {r['alertes']} alerts but the alert file contains {len(alertes)}.")

        comptes = alertes["check"].value_counts(sort=False)
        choix = st.pills("Filter by check", list(comptes.index), selection_mode="multi",
                         format_func=lambda c: f"{c} ({comptes[c]})", label_visibility="collapsed")
        vue = alertes[alertes["check"].isin(choix)] if choix else alertes

        lignes = []
        for a in vue.itertuples():
            poids = "" if a.weight_pct != a.weight_pct else f"{a.weight_pct:.1f}"
            lignes.append([
                style.etiquette(a.severity, TON_GRAVITE.get(a.gravite, "neutre")),
                f'<a href="series?id={quote(a.id)}" target="_self">{escape(a.series)}</a>',
                escape(a.period),
                escape(a.check),
                poids,
                escape(str(a.detail)),
                f'<a class="ac-lien-discret" href="data?set=series&id={quote(a.id)}" target="_self">versions</a>',
            ])
        style.tableau([("Severity", "ac-serre"), ("Series", "ac-large"), ("Period", "ac-serre"), ("Check", "ac-serre"),
                       ("Weight (%)", "ac-nombre"), ("Detail", "ac-secondaire ac-detail"), ("Data", "ac-serre")], lignes)
        style.petit(f"{len(vue)} of {len(alertes)} alerts shown. Click a series name to open its page, "
                    "or 'versions' to see every version of its data and download them.")

    style.note(
        "<b>How to read this page.</b> Alerts are questions to check, not confirmed errors. "
        "Thresholds are provisional. Only series that currently feed a nowcast are checked. "
        "Arrival dates of OECD series are upper bounds up to 10.11.2026 (stale cache, fixed since), "
        "and the OECD API was unreachable on 26 and 27.10.2026."
    )

    # ---------- reste du rapport ----------
    sections = d.sections_rapport(texte)
    autres = {t: c for t, c in sections.items() if not t.startswith(("1.", "2."))}
    if autres:
        style.section("Rest of the report", "The other sections of the weekly report, as written by the script.")
        for titre, contenu in autres.items():
            with st.expander(re.sub(r"^\d+\.\s*", "", titre)):
                st.markdown(contenu)

# ---------- lancement des scripts ----------
if d.SITE:  # public page: nothing to rebuild here
    st.stop()
style.section("Run", "Rebuild the weekly report or the version base from the files already collected.")
with st.container(border=True):
    c1, c2, c3 = st.columns([2, 2, 2], vertical_alignment="bottom")
    jour = c1.date_input("Report date (last day of the week)", value=date.today(), format="DD.MM.YYYY")
    if c2.button("Run this week's report", type="primary", **style.LARGE):
        with st.spinner("Running rapport_controle.py ..."):
            code, sortie = d.lancer_script("rapport_controle.py", "--date", jour.isoformat())
        st.session_state["sortie_script"] = ("rapport_controle.py", code, sortie)
        st.rerun()
    if c3.button("Rebuild version base", **style.LARGE):
        with st.spinner("Running construire_base_versions.py ..."):
            code, sortie = d.lancer_script("construire_base_versions.py")
        st.session_state["sortie_script"] = ("construire_base_versions.py", code, sortie)
        st.rerun()
    style.petit(
        "The report script first rebuilds the version base, then writes the report and the alert file for that date "
        "(an existing report for the same date is replaced). The daily collection is not started from here."
    )

    if "sortie_script" in st.session_state:
        nom, code, sortie = st.session_state["sortie_script"]
        if code == 0:
            st.success(f"{nom} finished.")
        else:
            st.error(f"{nom} failed (exit code {code}).")
        st.code(sortie or "(no output)", language=None)
