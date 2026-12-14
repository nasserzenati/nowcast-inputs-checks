"""Page « Series audit » : les 65 séries d'entrée, triées par poids, filtrables par statut et par nowcast."""
from html import escape
from urllib.parse import quote

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import donnees as d
import style

NB_BARRES = 15  # séries montrées dans le graphique des poids
NOWCASTS_LISTE = {"volumes": "Volumes", "values": "Values", "services": "Services", "aucun": "None"}
POIDS_PAR_NOWCAST = [("poids_volume_pp", "merch_vol"), ("poids_valeur_pp", "merch_val"),
                     ("poids_services_pp", "serv"), ("poids_pib_pp", "gdp")]

audit, date_audit = d.lire_audit()
if audit is None:
    style.entete("Input series", "Series audit", "No audit file found")
    st.warning("No file audit_series_<date>.csv in collecte_entrees/.")
    st.stop()

audit = audit.reset_index()
# La liste officielle la plus récente du fichier : colonne nowcasts_au_<date>.
colonnes_liste = sorted(c for c in audit.columns if c.startswith("nowcasts_au_"))
col_liste = colonnes_liste[-1]
date_liste = col_liste.replace("nowcasts_au_", "")
col_incoherence = next((c for c in audit.columns if c.startswith("incoherence_liste_fichiers_")), None)
col_hors_semaine = next((c for c in audit.columns if c.startswith("poids_hors_semaine_")), None)

style.entete("Input series", "Series audit",
             f"{len(audit)} input series as of {d.fmt_date(date_audit)}  ·  official list of {d.fmt_date(date_liste)}")

# ---------- indicateurs : une carte par statut ----------
DETAIL_STATUT = {"active": "feed a nowcast and bring news", "reconnectée": "first contribution on 03.11.2026",
                 "alternative": "replacement source, not UNCTAD's original", "plus utilisée": "no tick left in the official list"}
cartes = []
for statut in ["active", "reconnectée", "alternative", "plus utilisée"]:
    lignes = audit[audit["statut"] == statut]
    cartes.append({"nom": d.NOM_STATUT_AUDIT[statut], "valeur": len(lignes), "ton": d.TON_STATUT_AUDIT[statut],
                   "detail": f"{lignes['part_total_pct'].sum():.1f} % of the weight  ·  {DETAIL_STATUT[statut]}"})
style.indicateurs(cartes)

# ---------- filtres ----------
style.section("The series", "Sorted by weight: the share of each series in the nowcast movements since June.")
f1, f2, f3 = st.columns([4, 3, 2])
statuts = [s for s in d.NOM_STATUT_AUDIT if (audit["statut"] == s).any()]
choix_statut = f1.pills("Status", statuts, selection_mode="multi",
                        format_func=lambda s: f"{d.NOM_STATUT_AUDIT[s].capitalize()} ({int((audit['statut'] == s).sum())})")
alimente = audit[col_liste].str.split("+")
choix_nowcast = f2.pills(f"Nowcast fed on {d.fmt_date(date_liste)}", list(NOWCASTS_LISTE), selection_mode="multi",
                         format_func=lambda n: f"{NOWCASTS_LISTE[n]} ({int(alimente.map(lambda l: n in l).sum())})")
recherche = f3.text_input("Search", placeholder="Series name")

vue = audit
if choix_statut:
    vue = vue[vue["statut"].isin(choix_statut)]
if choix_nowcast:
    vue = vue[vue[col_liste].str.split("+").map(lambda l: any(n in l for n in choix_nowcast))]
if recherche.strip():
    vue = vue[vue["serie"].str.contains(recherche.strip(), case=False, regex=False)]
vue = vue.sort_values(["part_total_pct", "serie"], ascending=[False, True]).reset_index(drop=True)

if vue.empty:
    style.note("No series matches these filters.")
    st.stop()

# ---------- graphique : poids par série et par nowcast ----------
haut = vue[vue["poids_total_pp"] > 0].head(NB_BARRES)
if not haut.empty:
    with st.container(border=True):
        st.markdown(f"**Weight since June, by nowcast** (percentage points, {len(haut)} largest of the selection)")
        fig = go.Figure()
        ordre = haut["serie"].tolist()[::-1]
        for i, (colonne, nowcast) in enumerate(POIDS_PAR_NOWCAST):
            if colonne in haut.columns and haut[colonne].sum() > 0:
                fig.add_bar(y=haut["serie"], x=haut[colonne], orientation="h", name=d.NOM_NOWCAST[nowcast],
                            marker_color=d.COULEURS[i], hovertemplate="%{x:.4f} pp")
        style.habiller_graphique(fig, 90 + 27 * len(haut), marge_haut=40)
        fig.update_layout(barmode="stack", hovermode="y unified", bargap=0.32)
        fig.update_yaxes(categoryorder="array", categoryarray=ordre, showgrid=False, ticklabelstandoff=8)
        fig.update_xaxes(showgrid=True, gridcolor="rgba(128,128,128,0.16)", ticksuffix=" pp")
        st.plotly_chart(fig, **style.LARGE, config=style.CONFIG_PLOTLY)


# ---------- tableau ----------
def texte(valeur):
    return "" if pd.isna(valeur) else str(valeur)


def fraicheur(valeur, derniere_periode):
    """Fraîcheur par rapport au délai annoncé par la CNUCED, en étiquette, avec la dernière période collectée."""
    v = texte(valeur)
    derniere = f'<span class="ac-note-cellule">latest period {escape(texte(derniere_periode))}</span>' if texte(derniere_periode) else ""
    if not v:
        return '<span class="ac-secondaire">not available</span>' + derniere
    ton = ("ok" if v.startswith("à jour") else "normal" if v.startswith("en avance")
           else "eleve" if v.startswith("en retard") else "neutre")
    court, _, precision = d.traduire_audit(v).partition(" (")
    code = style.etiquette(court.capitalize(), ton) + derniere
    if precision:
        code += f'<span class="ac-note-cellule">{escape(precision.rstrip(")"))}</span>'
    return code


maximum = audit["part_total_pct"].max()
lignes, grisees = [], []
for numero, r in vue.iterrows():
    if r["statut"] == "plus utilisée":
        grisees.append(numero)
    nowcasts = "none" if r[col_liste] == "aucun" else r[col_liste].replace("+", ", ")
    notes = [d.traduire_audit(texte(r.get("changement_liste")))] if texte(r.get("changement_liste")) not in ("", "aucun") else []
    if col_incoherence and texte(r[col_incoherence]) not in ("", "aucune"):
        notes.append(d.traduire_audit(texte(r[col_incoherence])))
    cellule_nowcasts = escape(nowcasts) + "".join(f'<span class="ac-note-cellule">{escape(n)}</span>' for n in notes)
    part = r["part_total_pct"]
    cellule_poids = (f"{part:.1f}" + style.barre(part / maximum if maximum else 0)) if part > 0 else '<span class="ac-secondaire">0.0</span>'
    lignes.append([
        str(int(r["rang_total"])) if part > 0 else "",
        f'<a href="series?id={quote(r["id"])}" target="_self">{escape(r["serie"])}</a>',
        style.etiquette(d.NOM_STATUT_AUDIT.get(r["statut"], r["statut"]).capitalize(), d.TON_STATUT_AUDIT.get(r["statut"], "neutre")),
        cellule_nowcasts,
        cellule_poids,
        str(int(r["semaines_avec_news"])) if pd.notna(r["semaines_avec_news"]) else "",
        fraicheur(r["retard_par_rapport_au_delai_cnuced"], r["derniere_periode_collectee"]),
    ])
style.tableau([("Rank", "ac-nombre"), ("Series", "ac-large"), ("Status", "ac-serre"), ("Nowcasts fed", ""),
               ("Weight (%)", "ac-nombre"), ("News", "ac-nombre"), ("Freshness", "")],
              lignes, lignes_attenuees=grisees, compact=True)
style.petit(f"{len(vue)} of {len(audit)} series shown. Series that no longer feed any nowcast are greyed. "
            "Rank and weight are those of the audit, computed over all series. News: number of week and file pairs in which "
            "the series has a contribution. Freshness: latest period collected, compared with the publication lag of "
            "UNCTAD's 2024 catalogue. Click a series name to open its page.")

# ---------- réserves ----------
reserve_semaine = ""
if col_hors_semaine:
    jour = col_hors_semaine.replace("poids_hors_semaine_", "").replace("_pp", "")
    reserve_semaine = (f" The week of {d.fmt_date(jour)} alone accounts for "
                       f"{(audit['poids_total_pp'] - audit[col_hors_semaine]).sum():.2f} pp of the "
                       f"{audit['poids_total_pp'].sum():.2f} pp total (reconnection of the CPB series and Singapore).")
style.note(
    "<b>How to read the weight.</b> It is the sum of the absolute contributions of the series since 01.06.2026, without "
    "the impact of revisions. It adds points from different nowcasts and from two target quarters: it is a ranking, "
    "not an economic quantity, and it measures the effect of the data published since June, not the importance of the "
    "series in the model." + reserve_semaine
    + " Observed delays rest on a collection that started on 24.10.2026, and OECD arrival dates up to 10.11.2026 are upper bounds."
)

with st.expander(f"Full audit file ({audit.shape[1]} columns, as written by the audit, in French)"):
    st.dataframe(audit.sort_values("rang_total"), hide_index=True, **style.LARGE)
    st.caption(f"Columns are explained in collecte_entrees/audit_series_{date_audit}.md.")
