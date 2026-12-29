"""Page « Collection health » : le journal de la collecte quotidienne, jour par jour et série par série."""
from html import escape
from urllib.parse import quote

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import donnees as d
import style

journal, notes = d.lire_journal()
if journal is None or journal.empty:
    style.entete("Daily collection", "Collection health", "No collection journal found")
    st.warning("The file collecte_entrees/archive/journal.csv is missing or empty.")
    st.stop()

# Ordre d'affichage des statuts, et ordre de priorité pour le bilan d'une journée.
ORDRE = ["échec", "suspecte", "à faire à la main", "modifiée", "ok", "inchangée"]
PRIORITE_BILAN = ["modifiée", "ok", "inchangée", "échec", "suspecte", "à faire à la main"]


def nom_statut(s):
    return d.STATUT_JOURNAL.get(s, (s, "neutre", d.GRIS))[0]


def bilan_du_jour(statuts):
    """Bilan d'une série pour une journée : ce qui s'est passé de mieux parmi ses passages du jour."""
    presents = set(statuts)
    return next((s for s in PRIORITE_BILAN if s in presents), statuts.iloc[-1])


jours = sorted(journal["date"].unique())
dernier_jour = jours[-1]
bilan = journal.groupby(["date", "serie"])["statut"].agg(bilan_du_jour).reset_index()
par_jour = bilan.groupby(["date", "statut"]).size().unstack(fill_value=0).reindex(columns=ORDRE, fill_value=0)
passages_par_jour = journal.groupby("date")["passage"].max()
calendrier_complet = pd.date_range(jours[0], dernier_jour).strftime("%Y-%m-%d")
jours_absents = [j for j in calendrier_complet if j not in set(jours)]
RATES = ["échec", "suspecte"]  # nothing usable came: a failure, or a series shorter than the version in force
jours_avec_echec = [j for j in jours if par_jour.loc[j, RATES].sum() > 0]

style.entete("Daily collection", "Collection health",
             f"{len(jours)} days in the journal, from {d.fmt_date(jours[0])} to {d.fmt_date(dernier_jour)}  ·  "
             f"{journal['serie'].nunique()} series")

# ---------- indicateurs ----------
aujourd = par_jour.loc[dernier_jour]
nb_passages = int(passages_par_jour[dernier_jour])
style.indicateurs([
    {"nom": "Latest collection", "valeur": d.fmt_date(dernier_jour),
     "detail": f"{nb_passages} pass{'es' if nb_passages != 1 else ''}, {int(aujourd.sum())} series"},
    {"nom": "Failed on that day", "valeur": int(aujourd[RATES].sum()), "ton": "critique" if aujourd[RATES].sum() else "ok",
     "detail": "series still failing after the last pass" if aujourd[RATES].sum() else "no series left in failure"},
    {"nom": "Changed on that day", "valeur": int(aujourd["modifiée"] + aujourd["ok"]),
     "detail": f"{int(aujourd['modifiée'])} changed, {int(aujourd['ok'])} first versions"},
    {"nom": "Days with failures", "valeur": f"{len(jours_avec_echec)} of {len(jours)}",
     "ton": "eleve" if jours_avec_echec else "ok",
     "detail": (", ".join(pd.Timestamp(j).strftime("%d.%m") for j in jours_avec_echec[:4])
                + (" ..." if len(jours_avec_echec) > 4 else "")) if jours_avec_echec else "none"},
])
if jours_absents:
    st.warning("No line in the journal for: " + ", ".join(d.fmt_date(j) for j in jours_absents)
               + ". A day without a line means the collection did not run.")

# ---------- graphique : bilan de chaque journée ----------
style.section("Outcome of each day", "One bar per day: what happened to each series, taking the best of its passes that day "
                                     "(a series that failed and then succeeded on a retry counts as collected).")
with st.container(border=True):
    fig = go.Figure()
    for s in reversed(ORDRE):
        if par_jour[s].sum() > 0:
            fig.add_bar(x=pd.to_datetime(par_jour.index), y=par_jour[s], name=nom_statut(s),
                        marker_color=d.STATUT_JOURNAL[s][2], hovertemplate="%{y} series")
    style.habiller_graphique(fig, 340)
    fig.update_layout(barmode="stack", bargap=0.22)
    fig.update_xaxes(tickformat="%d.%m", hoverformat="%d.%m.%Y", dtick=2 * 86400000, tick0=pd.Timestamp(dernier_jour))
    fig.update_yaxes(title_text="series")
    st.plotly_chart(fig, **style.LARGE, config=style.CONFIG_PLOTLY)

# ---------- tableau : chaque jour et chaque passage ----------
style.section("Days and passes", "The most recent first. Days on which series were still failing after the last pass are highlighted.")
compte = journal.groupby(["date", "passage", "statut"]).size().unstack(fill_value=0).reindex(columns=ORDRE, fill_value=0)
essayees = journal.groupby(["date", "passage"])["serie"].nunique()


def nombre(n):
    return str(int(n)) if n else '<span class="ac-secondaire">0</span>'


lignes, evidence = [], []
for jour in reversed(jours):
    total = int(passages_par_jour[jour])
    for p in range(1, total + 1):
        if jour in jours_avec_echec:
            evidence.append(len(lignes))
        c = compte.loc[(jour, p)]
        lignes.append([d.fmt_date(jour) if p == 1 else "", f"{p} of {total}" if total > 1 else "1",
                       str(int(essayees[(jour, p)])), nombre(c["ok"]), nombre(c["inchangée"]), nombre(c["modifiée"]),
                       nombre(c["échec"]), nombre(c["suspecte"]), nombre(c["à faire à la main"])])
style.tableau([("Day", "ac-serre"), ("Pass", "ac-serre"), ("Series tried", "ac-nombre"), ("First version", "ac-nombre"),
               ("Unchanged", "ac-nombre"), ("Changed", "ac-nombre"), ("Failed", "ac-nombre"), ("Shortened", "ac-nombre"), ("Manual", "ac-nombre")],
              lignes, lignes_en_evidence=evidence, compact=True)
style.petit("A pass after the first one retries the series that failed, or reruns some sources by hand. "
            "First version: the series was collected for the first time, with nothing to compare it with. "
            "Shortened: the series received stops earlier than the version in force, so it was not used. "
            "Manual: no automatic source for the series on that day.")
if notes is not None and not notes.empty:
    for n in notes.itertuples():
        style.petit(f"Note written in the journal on {d.fmt_date(n.date)} (in French): {n.detail}")

# ---------- dernier passage de chaque série ----------
style.section("Latest run of each series", "The last line of the journal for each series, the failures first.")
derniere = journal.sort_values("ordre").groupby("serie").tail(1).copy()
reussies = journal[journal["statut"].isin(d.STATUTS_REUSSIS)].groupby("serie")["date"].max()
changees = journal[journal["statut"].isin(["modifiée", "ok"])].groupby("serie")["date"].max()
derniere["dernier_succes"] = derniere["serie"].map(reussies)
derniere["dernier_changement"] = derniere["serie"].map(changees)
derniere["rang"] = derniere["statut"].map({s: i for i, s in enumerate(ORDRE)}).fillna(len(ORDRE))

statuts_presents = [s for s in ORDRE if (derniere["statut"] == s).any()]
choix = st.pills("Status of the latest run", statuts_presents, selection_mode="multi", label_visibility="collapsed",
                 format_func=lambda s: f"{nom_statut(s)} ({int((derniere['statut'] == s).sum())})")
vue = derniere[derniere["statut"].isin(choix)] if choix else derniere
vue = vue.sort_values(["rang", "nom"])

lignes = []
for r in vue.itertuples():
    libelle, ton, _ = d.STATUT_JOURNAL.get(r.statut, (r.statut, "neutre", d.GRIS))
    detail = escape(r.detail[:140] + (" ..." if len(r.detail) > 140 else "")) if r.detail else ""
    lignes.append([
        f'<a href="series?id={quote(r.serie)}" target="_self">{escape(r.nom)}</a>',
        escape(r.methode),
        d.fmt_date(r.date),
        style.etiquette(libelle, ton) + (f'<span class="ac-note-cellule">{detail}</span>' if detail else ""),
        escape(r.derniere_periode) if r.derniere_periode else '<span class="ac-secondaire">n/a</span>',
        d.fmt_date(r.dernier_changement) if isinstance(r.dernier_changement, str) else '<span class="ac-secondaire">none</span>',
        d.fmt_date(r.dernier_succes) if isinstance(r.dernier_succes, str) else '<span class="ac-secondaire">never</span>',
    ])
style.tableau([("Series", "ac-large"), ("Method", "ac-serre"), ("Latest run", "ac-serre"), ("Status", ""),
               ("Latest period", "ac-serre"), ("Last change", "ac-serre"), ("Last success", "ac-serre")],
              lignes, compact=True)
style.petit(f"{len(vue)} of {len(derniere)} series shown. Last change: last day on which the collection saw a new or revised value "
            "(or a first version). Last success: last day on which the source answered. Click a series name to open its page.")

# ---------- erreurs ----------
echecs = journal[journal["statut"].isin(RATES)]
if not echecs.empty:
    with st.expander(f"Error messages ({len(echecs)} failed attempts)"):
        erreurs = (echecs.assign(message=echecs["detail"].str.slice(0, 160))
                   .groupby(["date", "methode", "message"]).agg(series=("serie", "nunique"), tentatives=("serie", "size"))
                   .reset_index().sort_values(["date", "series"], ascending=[False, False]))
        st.dataframe(
            pd.DataFrame({"Day": pd.to_datetime(erreurs["date"]).dt.date, "Method": erreurs["methode"],
                          "Series": erreurs["series"], "Attempts": erreurs["tentatives"], "Message": erreurs["message"]}),
            hide_index=True, **style.LARGE,
            column_config={"Day": st.column_config.DateColumn(format="DD.MM.YYYY"),
                           "Message": st.column_config.TextColumn(width="large")})

style.note(
    "<b>How to read this page.</b> The journal gives the day of each run, not the time: passes are told apart by the order "
    "of the lines (a new pass starts when a series appears again on the same day). "
    "On 26 and 27.10.2026 most sources could not be reached, so nothing new could be seen on those days. "
    "For OECD series, 'Unchanged' up to 10.11.2026 can hide a publication: the OECD API was returning a stale cached answer "
    "(fixed on 10.11.2026). The collection runs by itself and is never started from this app."
)
