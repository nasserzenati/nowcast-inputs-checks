"""Page « Calendar » : publications des sources, arrivée dans la collecte, utilisation dans les nowcasts."""
from datetime import date
from html import escape
from urllib.parse import quote

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import donnees as d
import style

aujourd_hui = date.today()
cal, date_fichier = d.lire_calendrier(aujourd_hui.isoformat())

if cal is None:
    style.entete("Release calendar", "Calendar", "No calendar file found")
    st.warning("The file tableau_de_bord/calendrier_publications.csv is missing.")
    st.stop()

style.entete("Release calendar", "Calendar",
             f"{len(cal)} releases of {cal['serie'].nunique()} series, from {d.fmt_date(cal['date_source'].min())} "
             f"to {d.fmt_date(cal['date_source'].max())}  ·  file rebuilt on {date_fichier.strftime('%d.%m.%Y at %H:%M')}")

a_venir = cal[cal["statut"] == "a_venir"].sort_values("date_source")
retard = cal[cal["statut"].isin(["en_retard", "date_passee"])]
datees = cal[cal["statut"] == "collectee"]
publiees = cal[cal["statut"] != "a_venir"]
integrees = publiees[publiees["integration_cnuced"] != ""]

# ---------- indicateurs ----------
style.indicateurs([
    {"nom": "Upcoming releases", "valeur": len(a_venir),
     "detail": f"next on {d.fmt_date(a_venir['date_source'].iloc[0])}" if len(a_venir) else "none announced"},
    {"nom": "Overdue", "valeur": len(retard), "ton": "eleve" if len(retard) else "ok",
     "detail": "published by the source, not yet collected" if len(retard) else "nothing overdue"},
    {"nom": "Collected with a date", "valeur": len(datees),
     "detail": f"of which {int(datees['borne_haute'].sum())} upper bounds"},
    {"nom": "Used in the nowcasts", "valeur": f"{len(integrees)} of {len(publiees)}",
     "detail": "past releases already in a published nowcast"},
])


def nom_serie(r, lien=True):
    """Nom de la série, avec un lien vers sa page quand elle correspond à une série du catalogue."""
    if lien and isinstance(r["id"], str):
        return f'<a href="series?id={quote(r["id"])}" target="_self">{escape(r["serie_en"])}</a>'
    return escape(r["serie_en"])


def lien_source(r):
    if not r["url"].startswith(("http://", "https://")):
        return escape(r["source_origine_en"])
    return (f'{escape(r["source_origine_en"])}<a class="ac-note-cellule" href="{escape(r["url"], quote=True)}" '
            'target="_blank" rel="noopener noreferrer">source page</a>')


# ---------- frise ----------
style.section("Timeline", "For each release: the date given by the source, the day the collection first saw it "
                          "and the first week the nowcasts used it.")
filtre = st.pills("Status", list(d.STATUT_CALENDRIER), selection_mode="multi", label_visibility="collapsed",
                  format_func=lambda s: f"{d.STATUT_CALENDRIER[s][0]} ({int((cal['statut'] == s).sum())})")
vue = cal[cal["statut"].isin(filtre)] if filtre else cal

BLEU, VERT, VIOLET, ORANGE = d.COULEURS[0], d.COULEURS[2], d.COULEURS[6], style.COULEUR_TON["eleve"]
series_ordre = sorted(cal["serie_en"].unique(), reverse=True)

with st.container(border=True):
    fig = go.Figure()
    # Trait gris entre le premier et le dernier événement d'une publication.
    xs, ys = [], []
    for r in vue.itertuples():
        dates = [x for x in (r.date_source_d, r.arrivee_collecte_d, r.integration_cnuced_d) if pd.notna(x)]
        if len(dates) > 1:
            xs += [min(dates), max(dates), None]
            ys += [r.serie_en, r.serie_en, None]
    fig.add_scatter(x=xs, y=ys, mode="lines", line=dict(color="rgba(128,128,128,0.45)", width=1.5),
                    hoverinfo="skip", showlegend=False)

    def points(lignes, colonne, nom, symbole, couleur, taille=10, creux=False, contour=None):
        if lignes.empty:
            return
        bord = contour or (couleur if creux else "rgba(255,255,255,0.9)")
        fig.add_scatter(
            x=lignes[colonne], y=lignes["serie_en"], mode="markers", name=nom,
            marker=dict(symbol=symbole + ("-open" if creux else ""), size=taille, color=couleur,
                        line=dict(color=bord, width=2.5 if contour else (2 if creux else 1))),
            customdata=lignes[["periode"]], hovertemplate="%{y}<br>period %{customdata[0]}<br>" + nom + ": %{x|%d.%m.%Y}<extra></extra>")

    points(vue[vue["statut"].isin(["collectee", "avant_collecte"])], "date_source_d", "Source release", "circle", BLEU)
    points(vue[vue["statut"] == "a_venir"], "date_source_d", "Announced release (upcoming)", "circle", BLEU, creux=True)
    points(vue[vue["statut"].isin(["en_retard", "date_passee"])], "date_source_d", "Overdue: not yet collected",
           "circle", ORANGE, taille=13)
    # Vue par la collecte le jour même où les nowcasts l'ont utilisée : un seul losange bordé de vert
    # (sinon le carré vert se cache derrière le losange).
    meme_jour = vue["arrivee_collecte_d"].notna() & (vue["arrivee_collecte_d"] == vue["integration_cnuced_d"])
    points(vue[vue["arrivee_collecte_d"].notna() & ~meme_jour], "arrivee_collecte_d", "Seen by the collection", "square",
           VERT, taille=9)
    points(vue[vue["integration_cnuced_d"].notna() & ~meme_jour], "integration_cnuced_d", "First used in the nowcasts",
           "diamond", VIOLET, taille=9)
    points(vue[meme_jour], "integration_cnuced_d", "Seen by the collection and used the same day", "diamond", VIOLET,
           taille=11, contour=VERT)

    style.habiller_graphique(fig, 90 + 30 * len(series_ordre), marge_haut=46)
    fig.update_layout(hovermode="closest")
    fig.update_yaxes(categoryorder="array", categoryarray=series_ordre, showgrid=True, ticklabelstandoff=8)
    fig.update_xaxes(tickformat="%d.%m", dtick="M1", showgrid=True, gridcolor="rgba(128,128,128,0.12)")
    fig.add_vline(x=pd.Timestamp(aujourd_hui), line=dict(color="rgba(128,128,128,0.9)", width=1, dash="dot"))
    fig.add_annotation(x=pd.Timestamp(aujourd_hui), y=1, yref="paper", yanchor="bottom", showarrow=False,
                       text=f"today {aujourd_hui.strftime('%d.%m')}", font=dict(size=11))
    st.plotly_chart(fig, **style.LARGE, config=style.CONFIG_PLOTLY)
style.petit("Hover a mark to read its date. A release already there at the first run of the collection (24.10.2026) has no green square: "
            "the day it arrived is unknown. For OECD series up to 10.11.2026, the green square is an upper bound. "
            "A diamond with a green border: the collection saw the release the same day the nowcasts first used it.")

# ---------- séries sans calendrier saisi ----------
def autres_series():
    """Les séries du catalogue absentes du calendrier saisi à la main, avec ce que la collecte en sait."""
    cat = d.lire_catalogue()
    audit, date_audit = d.lire_audit()
    couvertes = set(cal["id"].dropna()) | set(cat.index[(cat["method"] == "cpb") & (cat["grouping"] == "Export volumes")])
    autres = [i for i in cat.index if i not in couvertes]
    base = d.lire_base_versions()
    vues_nouvelles = base[base["type"] == "nouvelle"].groupby("id")["debut_validite"].max()
    fichier_sources = d.TABLEAU / "calendrier_sources.csv"
    sources = (pd.read_csv(fichier_sources, sep=";", dtype=str, keep_default_na=False).set_index("serie")
               if fichier_sources.exists() else pd.DataFrame(columns=["calendrier", "url"]))

    def calendrier_officiel(i):
        nom = cat.at[i, "series"]
        if nom not in sources.index:
            return '<span class="ac-secondaire">not looked up yet</span>'
        texte, url = sources.at[nom, "calendrier"], sources.at[nom, "url"]
        if url.startswith(("http://", "https://")):
            return (f'{escape(texte)}<a class="ac-note-cellule" href="{escape(url, quote=True)}" target="_blank" '
                    'rel="noopener noreferrer">page</a>')
        return escape(texte)

    def de_l_audit(i, col):
        if audit is None or i not in audit.index or col not in audit.columns or pd.isna(audit.at[i, col]):
            return ""
        return audit.at[i, col]

    def poids(i):
        v = de_l_audit(i, "part_total_pct")
        return float(v) if v != "" else 0.0

    autres.sort(key=lambda i: (cat.at[i, "nowcasts"] == "aucun", -poids(i), cat.at[i, "series"]))
    lignes, grisees = [], []
    for numero, i in enumerate(autres):
        inactive = cat.at[i, "nowcasts"] == "aucun"
        if inactive:
            grisees.append(numero)
        fr = str(de_l_audit(i, "retard_par_rapport_au_delai_cnuced"))
        ton = ("ok" if fr.startswith("à jour") else "normal" if fr.startswith("en avance")
               else "eleve" if fr.startswith("en retard") else "neutre")
        court = d.traduire_audit(fr).partition(" (")[0].capitalize() if fr else "not available"
        delai = de_l_audit(i, "delai_annonce_cnuced_mois")
        lignes.append([
            f'<a href="series?id={quote(i)}" target="_self">{escape(cat.at[i, "series"])}</a>',
            escape(d.fournisseur(i)), escape(cat.at[i, "frequency"]),
            escape(str(de_l_audit(i, "derniere_periode_collectee"))),
            d.fmt_date(vues_nouvelles[i]) if i in vues_nouvelles.index else '<span class="ac-secondaire">before 24.10</span>',
            f"{int(float(delai))} m" if delai != "" else "",
            style.etiquette(court, ton) if fr else '<span class="ac-secondaire">not available</span>',
            f"{poids(i):.1f}" if not inactive else "",
            calendrier_officiel(i),
        ])
    titre = f"The {len(autres)} other series, without release dates in the calendar"
    with st.expander(titre):
        style.tableau([("Series", ""), ("Collected from", "ac-secondaire"), ("Frequency", "ac-serre"),
                       ("Latest period", "ac-serre"), ("Last new value seen", "ac-serre"), ("UNCTAD lag", "ac-nombre"),
                       ("Freshness", "ac-serre"), ("Weight (%)", "ac-nombre"), ("Official calendar", "")], lignes,
                      lignes_attenuees=grisees, compact=True)
        style.petit("Sorted by weight (share of nowcast movements since June). Last new value seen: the latest day the "
                    "collection got a new period. Freshness compares the latest period with UNCTAD's announced lag (series "
                    f"audit of {d.fmt_date(date_audit) if date_audit else 'n/a'}). Series that no longer feed any nowcast "
                    "are greyed.")


autres_series()

# ---------- à venir ----------
style.section("Upcoming releases", "Dates announced by the sources, the nearest first.")
vue_avenir = vue[vue["statut"] == "a_venir"].sort_values("date_source")
if vue_avenir.empty:
    style.note("No upcoming release in the calendar file" + (" for this filter." if filtre else "."))
else:
    lignes = []
    for _, r in vue_avenir.iterrows():
        jours = (r["date_source_d"].date() - aujourd_hui).days
        lignes.append([d.fmt_date(r["date_source"]), "today" if jours == 0 else f"in {jours} day{'s' if jours != 1 else ''}",
                       nom_serie(r), escape(r["periode"]), lien_source(r), escape(r["voie_collecte_en"])])
    style.tableau([("Announced date", "ac-serre"), ("", "ac-serre ac-secondaire"), ("Series", ""), ("Period", "ac-serre"),
                   ("Source", ""), ("Collected via", "ac-serre")], lignes)

# ---------- passées ----------
style.section("Past releases", "The most recent first. Overdue releases are highlighted.")
vue_passees = vue[vue["statut"] != "a_venir"].sort_values(["date_source", "serie_en"], ascending=[False, True])
if vue_passees.empty:
    style.note("No past release for this filter.")
else:
    lignes, evidence = [], []
    for numero, (_, r) in enumerate(vue_passees.iterrows()):
        libelle, ton = d.STATUT_CALENDRIER[r["statut"]]
        if r["statut"] in ("en_retard", "date_passee"):
            evidence.append(numero)
            arrivee = "not yet collected" if r["statut"] == "en_retard" else "announced date passed, file not updated"
            delai = f"{(aujourd_hui - r['date_source_d'].date()).days} d so far"
        elif r["statut"] == "collectee":
            arrivee = d.fmt_date(r["arrivee_collecte"])
            delai = ("≤ " if r["borne_haute"] else "") + f"{int(r['delai_collecte_j'])} d"
        else:
            arrivee = f'<span class="ac-secondaire">{escape(r["note_collecte_en"])}</span>'
            delai = ""
        if r["integration_cnuced"]:
            integration, delai_nowcast = d.fmt_date(r["integration_cnuced"]), f"{int(r['delai_cnuced_j'])} d"
        else:
            integration, delai_nowcast = '<span class="ac-secondaire">not yet</span>', ""
        lignes.append([d.fmt_date(r["date_source"]), nom_serie(r), escape(r["periode"]), style.etiquette(libelle, ton),
                       arrivee, delai, integration, delai_nowcast])
    style.tableau([("Source date", "ac-serre"), ("Series", ""), ("Period", "ac-serre"), ("Status", "ac-serre"),
                   ("Collected", "ac-serre"), ("Delay", "ac-nombre"), ("In the nowcasts", "ac-serre"),
                   ("Delay", "ac-nombre")], lignes, lignes_en_evidence=evidence)
    style.petit("Collected: the day the collection first saw the release. In the nowcasts: the first published week, on or "
                "after the source date, in which the series brought news. Delays are in days from the source date; "
                "'≤' marks an upper bound (OECD cache, fixed on 10.11.2026). 'Already collected' releases were there at "
                "the first run of the collection, so their arrival day is unknown.")

# ---------- relance du script du calendrier ----------
if d.SITE:  # public page: nothing to rebuild here
    st.stop()
style.section("Refresh", "Rebuild the calendar file from the files already on this Mac. No internet connection is needed.")
with st.container(border=True):
    if st.columns([2, 5])[0].button("Refresh calendar", type="primary", **style.LARGE):
        with st.spinner("Running tableau_de_bord.py ..."):
            st.session_state["sortie_calendrier"] = d.lancer_script("tableau_de_bord.py")
        st.rerun()
    style.petit(
        "Runs tableau_de_bord/tableau_de_bord.py: it reads the collection journal and the published nowcasts again, then "
        "rewrites calendrier_publications and impact_series_depuis_juin (CSV and JSON). The announced dates themselves "
        "come from calendrier_officiel.csv, which is filled in by hand: the button does not look for new dates."
    )
    if "sortie_calendrier" in st.session_state:
        code, sortie = st.session_state["sortie_calendrier"]
        if code == 0:
            st.success(f"tableau_de_bord.py finished. The calendar file is now dated {date_fichier.strftime('%d.%m.%Y at %H:%M')}.")
        else:
            st.error(f"tableau_de_bord.py failed (exit code {code}). The calendar file is still the one of "
                     f"{date_fichier.strftime('%d.%m.%Y at %H:%M')}.")
        st.code(sortie or "(no output)", language=None)

style.note(
    "<b>How to read this page.</b> The calendar is entered by hand from the sources' release calendars and covers "
    f"{cal['serie'].nunique()} series, not all 65. The page reads the file as it was last rebuilt "
    f"({date_fichier.strftime('%d.%m.%Y at %H:%M')}) by tableau_de_bord.py (button 'Refresh calendar' above). "
    "Arrival dates of OECD series are upper bounds up to 10.11.2026 (stale cache, fixed since), "
    "and the OECD API was unreachable on 26 and 27.10.2026."
)
