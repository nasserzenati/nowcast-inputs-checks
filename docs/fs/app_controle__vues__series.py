"""Page « Series » : une série à la fois (fiche, valeurs et versions, arrivées et révisions, contributions)."""
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import donnees as d
import style

cat = d.lire_catalogue()
audit, date_audit = d.lire_audit()

# ---------- choix de la série (l'adresse series?id=... ouvre directement une série) ----------
ids = sorted(cat.index, key=lambda i: (cat.at[i, "nowcasts"] == "aucun", cat.at[i, "series"]))
demande = st.query_params.get("id")
defaut = demande if demande in ids else st.session_state.get("serie_id")


try:  # short code of each series (x_world, ipi_kr...), so that the list can be searched by code too (14.12.2026)
    _codes = d.lire_dictionnaire()["unctad_code_2024"].to_dict()
except Exception:  # noqa: BLE001
    _codes = {}


def libelle(i):
    suffixe = "  (no longer feeds any nowcast)" if cat.at[i, "nowcasts"] == "aucun" else ""
    code = f"  \u00b7  {_codes[i]}" if _codes.get(i) else ""
    return cat.at[i, "series"] + code + suffixe


sid = st.selectbox("Series", ids, index=ids.index(defaut) if defaut in ids else 0, format_func=libelle,
                   help="Type a name or a short code (x_world, ipi_kr...) to search the list.")
st.session_state["serie_id"] = sid
if demande != sid:
    st.query_params["id"] = sid
s_cat = cat.loc[sid]
inactive = s_cat["nowcasts"] == "aucun"
couleur_serie = d.GRIS if inactive else d.COULEURS[0]


def de_l_audit(nom_colonne):
    if audit is None or sid not in audit.index or nom_colonne not in audit.columns:
        return None
    v = audit.at[sid, nom_colonne]
    return None if pd.isna(v) else v


# ---------- en-tête ----------
statut_audit = de_l_audit("statut")
TON_CATALOGUE = {"verified": "ok", "probable": "eleve", "alternative": "eleve"}
etiquettes = []
if statut_audit:
    etiquettes.append(style.etiquette(d.NOM_STATUT_AUDIT.get(statut_audit, statut_audit).capitalize(),
                                      d.TON_STATUT_AUDIT.get(statut_audit, "neutre")))
etiquettes.append(style.etiquette(f"Catalogue: {s_cat['status']}", TON_CATALOGUE.get(s_cat["status"], "neutre")))
etiquettes.append(style.etiquette("Feeds no nowcast" if inactive else "Feeds: " + s_cat["nowcasts"].replace("+", ", "),
                                  "neutre" if inactive else "normal"))
style.entete(s_cat["grouping"], s_cat["series"], f"From {d.fournisseur(sid)}  ·  {s_cat['frequency']}",
             etiquettes=etiquettes, attenue=inactive)
if inactive:
    style.note("This series no longer feeds any nowcast. It is still collected, but not checked.")

# ---------- alertes de la semaine sur cette série (14.12.2026 : l'alerte mène ici, la page dit pourquoi) ----------
_code = _codes.get(sid)
_rapports = sorted((d.RACINE / "controle_production" / "rapports").glob("alerts_20??-??-??_public.csv"))
if _code and _rapports:
    try:
        _al = pd.read_csv(_rapports[-1], sep=";", dtype=str, keep_default_na=False)
        _al = _al[_al.series == _code]
    except Exception:  # noqa: BLE001
        _al = pd.DataFrame()
    _semaine = _rapports[-1].stem[7:17]
    if len(_al):
        style.note(f"<b>Weekly checks of {d.fmt_date(_semaine)}: {len(_al)} alert{'s' if len(_al) > 1 else ''} on this series.</b><br>"
                   + "<br>".join(f"&bull; <b>{escape(r.check)}</b>: {escape(r.detail)}" for _, r in _al.iterrows()))
    else:
        style.petit(f"No alert on this series in the weekly checks of {d.fmt_date(_semaine)}.")
style.lien_page("\u2190 Back to the weekly checks", "pipeline" if (style.ICI / "vues" / "pipeline.py").exists() and not d.SITE else "controles_publics")

# ---------- fiche ----------
poids, rang = de_l_audit("part_total_pct"), de_l_audit("rang_total")
texte_poids = None
if poids is not None:
    texte_poids = f"{poids:.1f} %" + (f"  (rank {int(rang)} of {len(audit)})" if rang is not None else "")
delai = de_l_audit("delai_annonce_cnuced_mois")
delai_reel = de_l_audit("delai_reel_median_jours")
texte_delai_reel = None
if delai_reel is not None:
    texte_delai_reel = str(delai_reel).replace("bornes hautes seulement", "upper bounds only")
    texte_delai_reel = texte_delai_reel.replace(" (", " days (", 1) if "(" in texte_delai_reel else f"{texte_delai_reel} days"

style.fiche([
    ("Weight since June", texte_poids),
    ("Latest period collected", de_l_audit("derniere_periode_collectee")),
    ("Publication lag (UNCTAD)", None if delai is None else f"{int(delai)} month" + ("s" if int(delai) != 1 else "")),
    ("Observed arrival delay", texte_delai_reel),
    ("Collection method", s_cat["method"]),
    ("UNCTAD transformation", de_l_audit("transformation_cnuced")),
], attenue=inactive)
if date_audit:
    style.petit("Weight: share of the series in nowcast movements since June. Observed arrival delay: median. "
                f"Nowcasts fed: official list of 10.11.2026. Audit figures: series audit of {d.fmt_date(date_audit)}.")
if s_cat["notes"]:
    with st.expander("Catalogue notes"):
        st.markdown(s_cat["notes"])

# ---------- origine ----------
o = d.origine_serie(sid)
style.section("Where this series comes from",
              "The source UNCTAD names for this series, and where this tool actually collects it.")
champs = [("Source named by UNCTAD", o["source_cnuced"]), ("UNCTAD code (2024 catalogue)", o["code_cnuced"]),
          ("Collected from", o["fournisseur"])]
if o["jeu"]:
    champs.append(("Dataset", o["jeu"]))
if o["code"]:
    champs.append(("Series code", o["code"]))
champs.append(("Same as UNCTAD?", o["correspondance"]))
_cat = d.lire_catalogue()
if sid in _cat.index and _cat.at[sid, "backup_source"] if "backup_source" in _cat.columns else False:
    _st = {"validé": "validated", "à retester": "to test again", "à creuser": "to investigate", "complément": "complement only", "proche": "close (different basis or not seasonally adjusted)"}.get(
        _cat.at[sid, "backup_status"], _cat.at[sid, "backup_status"])
    champs.append(("Backup source", f"{_cat.at[sid, 'backup_source']} ({_cat.at[sid, 'backup_code']}) · {_st}"))
style.fiche(champs, attenue=inactive)
style.liens_externes([("Provider website", o["site"]), ("Data file used by the collection", o["fichier"])])
if o["reserves"]:
    style.note("<b>Caveat.</b> " + escape(o["reserves"]))

# ---------- valeurs et versions ----------
s = d.versions_serie(sid)
if s.empty:
    st.warning("This series has no value in the version base.")
    st.stop()

versions = sorted(s["debut_validite"].unique())
passees = versions[:-1]
# Couleur fixe par version passée (elle ne change pas quand on en coche ou décoche une autre).
couleur_version = {v: d.COULEURS[1 + i % 4] for i, v in enumerate(passees)}

if passees:
    aide_versions = (f"{len(versions)} versions in the base: " + ", ".join(d.fmt_date(v) for v in versions)
                     + ". A version is the state of the base on a day a value of the series appeared or changed.")
else:
    aide_versions = f"Only one version so far ({d.fmt_date(versions[0])}): nothing to overlay yet."
style.section("Values", aide_versions)
style.lien("See all versions and download", f"data?set=series&id={sid}")

with st.container(border=True):
    g1, g2, g3 = st.columns([3, 3, 2])
    fenetre = g1.segmented_control("History shown", ["2 years", "5 years", "10 years", "All"], default="5 years")
    if passees:
        choisies = g2.multiselect("Overlay past versions (state of the base on)", passees, default=passees[-1:],
                                  format_func=d.fmt_date, max_selections=4)
        mode = g3.segmented_control("Display", ["Values", "Revisions"], default="Values")
    else:
        choisies, mode = [], "Values"

    actuel = d.etat_serie(s, versions[-1])
    fin = actuel["date_periode"].max()
    debut = None if fenetre in (None, "All") else fin - pd.DateOffset(years=int(fenetre.split()[0]))

    def dans_fenetre(e):
        return e if debut is None else e[e["date_periode"] >= debut]

    trimestriel = s["periode"].str.contains("Q").any()
    format_survol = "Q%q %Y" if trimestriel else "%b %Y"

    if mode == "Revisions" and choisies:
        fig = go.Figure()
        for v in sorted(choisies):
            e = dans_fenetre(d.etat_serie(s, v)).merge(actuel[["periode", "valeur"]], on="periode",
                                                       suffixes=("_avant", ""))
            e["ecart"] = e["valeur"] - e["valeur_avant"]
            e = e[e["ecart"] != 0]
            fig.add_bar(x=e["date_periode"], y=e["ecart"], name=f"Current vs version of {d.fmt_date(v)}",
                        marker_color=couleur_version[v], hovertemplate="%{y:+,.4~f}")
        if all(len(t.x) == 0 for t in fig.data):
            style.note("No value was revised between the selected versions and the current one, in the period shown.")
        else:
            style.habiller_graphique(fig, 380)
            fig.update_layout(barmode="group", yaxis_title="Current value minus past version")
            fig.update_xaxes(hoverformat=format_survol)
            st.plotly_chart(fig, **style.LARGE, config=style.CONFIG_PLOTLY)
            style.petit("Difference in the unit of the series. Periods that did not exist in the past version "
                        "(new periods) are not shown here: see the table below.")
    else:
        fig = go.Figure()
        for v in sorted(choisies):
            e = dans_fenetre(d.etat_serie(s, v))
            fig.add_scatter(x=e["date_periode"], y=e["valeur"], mode="lines", name=f"Version of {d.fmt_date(v)}",
                            line=dict(color=couleur_version[v], width=1.5, dash="dot"), hovertemplate="%{y:,.4~f}")
        e = dans_fenetre(actuel)
        fig.add_scatter(x=e["date_periode"], y=e["valeur"], mode="lines+markers" if len(e) <= 60 else "lines",
                        name=f"Current values (version of {d.fmt_date(versions[-1])})",
                        line=dict(color=couleur_serie, width=2.2), marker=dict(size=5), hovertemplate="%{y:,.4~f}")
        style.habiller_graphique(fig, 380)
        fig.update_xaxes(hoverformat=format_survol)
        st.plotly_chart(fig, **style.LARGE, config=style.CONFIG_PLOTLY)

# ---------- arrivées et révisions ----------
evenements = d.arrivees_et_revisions(s)
nb_initiales = int((s["type"] == "initiale").sum())
debut_collecte = s.loc[s["type"] == "initiale", "debut_validite"].min() if nb_initiales else None
compte = evenements["type"].value_counts()
nb_n, nb_r = int(compte.get("nouvelle", 0)), int(compte.get("révisée", 0))
style.section("Arrivals and revisions",
              f"{nb_n} new period{'s' if nb_n != 1 else ''} and {d.fmt_entier(nb_r)} revised value{'s' if nb_r != 1 else ''} "
              "since the collection started. 'Seen on' is the day the collection first saw the value, "
              "not the day the source published it.")

if evenements.empty:
    style.note("No new period and no revision recorded for this series since the collection started.")
else:
    filtre = st.segmented_control("Show", ["All", "New periods", "Revisions"], default="All",
                                  label_visibility="collapsed")
    vue = evenements
    if filtre == "New periods":
        vue = evenements[evenements["type"] == "nouvelle"]
    elif filtre == "Revisions":
        vue = evenements[evenements["type"] != "nouvelle"]

    tableau = pd.DataFrame({
        "Seen on": pd.to_datetime(vue["debut_validite"]).dt.date,
        "Period": vue["periode"],
        "Type": vue["type"].map(d.NOM_TYPE).fillna(vue["type"]),
        "Previous value": vue["valeur_avant"],
        "Value": vue["valeur"],
        "Change": vue["ecart"],
        "Flag": vue["marque"],
        "Provisional": vue["provisoire"].map({"oui": "yes", "non": "no"}).fillna(""),
        "Date reliability": vue["fiabilite_date"].map(d.traduire_fiabilite),
    })
    for colonne in ("Flag", "Provisional"):
        if (tableau[colonne] == "").all():
            tableau = tableau.drop(columns=colonne)
    nombre = st.column_config.NumberColumn(format="%.4f")
    st.dataframe(tableau, hide_index=True, **style.LARGE,
                 height=min(38 + 35 * len(tableau), 422),
                 column_config={"Seen on": st.column_config.DateColumn(format="DD.MM.YYYY"),
                                "Previous value": nombre, "Value": nombre, "Change": nombre})

if nb_initiales:
    style.petit(f"The {d.fmt_entier(nb_initiales)} values already present when the collection of this series "
                f"started ({d.fmt_date(debut_collecte)}) are not listed: their real publication date is unknown.")
reserves = "On 26 and 27.10.2026 most sources could not be reached (mainly the OECD API), so new data could only be seen on 28.10."
if s_cat["method"] == "oecd":
    reserves = ("<b>OECD series.</b> Arrival dates up to 10.11.2026 are upper bounds (stale cache, fixed since). "
                "Most revisions dated 28.10 and 10.11.2026 are the history catching up after the cache problem, "
                "not revisions published on those days. " + reserves)
style.note(reserves)

# ---------- contributions aux nowcasts ----------
tout = d.lire_contributions()
contrib = d.contributions_serie(f"{s_cat['grouping']} - {s_cat['series']}")
style.section("Contributions to the nowcasts",
              "Contribution of this series to the weekly change of each nowcast, in percentage points. "
              "A week without a bar means the series brought no news that week.")

if contrib.empty:
    style.note("No contribution is recorded for this series in the published nowcast files "
               f"(versions from {d.fmt_date(tout['vintage'].min())} to {d.fmt_date(tout['vintage'].max())}).")
else:
    # Couleur fixe par cible, dans l'ordre de première publication (stable quand l'archive grandit).
    couleur_cible = d.couleurs_cibles()

    nowcasts = [n for n in d.ORDRE_NOWCAST if n in set(contrib["nowcast"])]
    with st.container(border=True):
        fig = make_subplots(rows=len(nowcasts), cols=1, shared_xaxes=True,
                            vertical_spacing=0.12 if len(nowcasts) > 1 else 0,
                            subplot_titles=[d.NOM_NOWCAST.get(n, n) for n in nowcasts])
        deja = set()
        for ligne, n in enumerate(nowcasts, start=1):
            for cible, g in contrib[contrib["nowcast"] == n].groupby("target"):
                # Une position par semaine publiée, pour des barres d'une semaine de large.
                semaines = pd.to_datetime(tout.loc[(tout["nowcast"] == n) & (tout["target"] == cible)
                                                   & (tout["vintage"] == g["vintage"].iloc[0]), "week"].unique())
                g = g.set_index("week").reindex(sorted(semaines)).rename_axis("week").reset_index()
                fig.add_bar(x=g["week"], y=g["contribution_pp"], name=f"Target {d.nom_cible(cible)}",
                            marker_color=couleur_cible[cible], legendgroup=cible, showlegend=cible not in deja,
                            hovertemplate="%{y:+.4f} pp", row=ligne, col=1)
                deja.add(cible)
            fig.update_yaxes(title_text="pp", row=ligne, col=1)
        style.habiller_graphique(fig, 110 + 230 * len(nowcasts), marge_haut=64)
        fig.update_layout(barmode="group", bargap=0.15,
                          legend=dict(y=1.0 + 0.14 / len(nowcasts)))
        fig.update_xaxes(hoverformat="week of %d.%m.%Y", tickformat="%d.%m")
        fig.update_annotations(font_size=13, xanchor="left", x=0)
        st.plotly_chart(fig, **style.LARGE, config=style.CONFIG_PLOTLY)

    utilisees = contrib.groupby(["nowcast", "target"])["vintage"].first()
    if utilisees.nunique() == 1:
        style.petit(f"Latest published version of each target: {d.fmt_date(utilisees.iloc[0])}.")
    else:
        style.petit("Latest published version of each target: " + "; ".join(
            f"{d.NOM_NOWCAST.get(n, n)} {d.nom_cible(c)}: {d.fmt_date(v)}" for (n, c), v in utilisees.items()) + ".")

    with st.expander("Table of contributions"):
        table = contrib.assign(colonne=contrib["nowcast"].map(d.NOM_NOWCAST).fillna(contrib["nowcast"]) + " "
                               + contrib["target"].map(d.nom_cible))
        table = table.pivot(index="week", columns="colonne", values="contribution_pp").sort_index(ascending=False)
        table.index = table.index.date
        table.index.name = "Week"
        st.dataframe(table, **style.LARGE,
                     column_config={"Week": st.column_config.DateColumn(format="DD.MM.YYYY"),
                                    **{c: st.column_config.NumberColumn(format="%.4f") for c in table.columns}})
