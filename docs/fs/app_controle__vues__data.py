"""Page « Data » : accès aux jeux de données, à leurs changements et aux téléchargements.

Trois jeux de données : les séries d'entrée (base de versions), les fichiers de nowcasts publiés
et la liste officielle des séries (Metadata). Les téléchargements sont générés dans le navigateur :
la page n'écrit aucun fichier.
"""
from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import donnees as d
import style

JEUX = {"series": "Input series", "nowcasts": "Published nowcasts", "metadata": "Official list (Metadata)"}
NOM_NATURE = {"nouvelle": "new", "révisée": "revised", "marque changée": "flag changed", "disparue": "removed"}
NB_PERIODES = 36  # périodes montrées par défaut dans la carte des révisions
aujourd_hui = date.today()

style.entete("Datasets", "Data", "Browse the collected series, the published nowcast files and the official list of "
                                 "input series, see what changed between versions, and download them.")

demande_jeu = st.query_params.get("set")
jeu = st.segmented_control("Dataset", list(JEUX), format_func=JEUX.get, label_visibility="collapsed",
                           default=demande_jeu if demande_jeu in JEUX else "series") or "series"
if demande_jeu != jeu:
    st.query_params["set"] = jeu


def nombre(n):
    """Entier pour un tableau : le zéro est écrit en gris."""
    return str(int(n)) if n else '<span class="ac-secondaire">0</span>'


# =====================================================================================================
# A. Séries d'entrée
# =====================================================================================================
def jeu_series():
    cat = d.lire_catalogue()
    ids = sorted(cat.index, key=lambda i: (cat.at[i, "nowcasts"] == "aucun", cat.at[i, "series"]))
    try:  # short codes, searchable in the list (14.12.2026)
        _codes = d.lire_dictionnaire()["unctad_code_2024"].to_dict()
    except Exception:  # noqa: BLE001
        _codes = {}
    demande = st.query_params.get("id")
    defaut = demande if demande in ids else st.session_state.get("serie_id")

    c1, c2 = st.columns([5, 2], vertical_alignment="bottom")
    toutes = c2.checkbox("All series", key="data_toutes", help="One line per series instead of one series in detail.")
    sid = c1.selectbox(
        "Series", ids, index=ids.index(defaut) if defaut in ids else 0, disabled=toutes,
        format_func=lambda i: cat.at[i, "series"] + (f"  \u00b7  {_codes[i]}" if _codes.get(i) else "")
        + ("  (no longer feeds any nowcast)" if cat.at[i, "nowcasts"] == "aucun" else ""),
        help="Type a name or a short code (x_world, ipi_kr...) to search the list.")
    st.session_state["serie_id"] = sid
    if demande != sid:
        st.query_params["id"] = sid

    if toutes:
        toutes_les_series()
        return

    s = d.versions_serie(sid)
    if s.empty:
        st.warning("This series has no value in the version base.")
        return
    versions = sorted(s["debut_validite"].unique())
    style.petit(f"{cat.at[sid, 'series']}  ·  from {d.fournisseur(sid)}  ·  {len(versions)} version"
                f"{'s' if len(versions) != 1 else ''} in the base, from {d.fmt_date(versions[0])} to {d.fmt_date(versions[-1])}.")
    style.lien("Open the page of this series", f"series?id={sid}")

    onglet_changements, onglet_comparaison, onglet_donnees = st.tabs(
        ["Changes by version", "Compare two versions", "Values and downloads"])
    with onglet_changements:
        changements(s, versions)
    with onglet_comparaison:
        comparaison(s, versions)
    with onglet_donnees:
        donnees_et_telechargements(sid, s, versions)


def changements(s, versions):
    """Tableau d'une ligne par version, puis carte des révisions (périodes × versions)."""
    cv = d.changements_par_version(s)
    lignes = []
    for r in cv.itertuples():
        note = (f'<span class="ac-note-cellule">first version, {d.fmt_entier(r.initiales)} values</span>'
                if r.initiales else "")
        lignes.append([
            d.fmt_date(r.version) + note, nombre(r.nouvelles), nombre(r.revisees), nombre(r.marques), nombre(r.disparues),
            escape(r.plus_ancienne_revisee),
            "" if pd.isna(r.plus_grande_revision_pct) else f"{d.fmt_signe(r.plus_grande_revision_pct, 2)} %",
            escape(d.traduire_fiabilite(r.fiabilite).replace(" ; ", "; ")),
        ])
    style.tableau([("Version", "ac-serre"), ("New", "ac-nombre"), ("Revised", "ac-nombre"), ("Flags", "ac-nombre"),
                   ("Removed", "ac-nombre"), ("Oldest revised", "ac-serre"), ("Largest revision", "ac-nombre"),
                   ("Date reliability", "ac-secondaire")], lignes, compact=True)
    style.petit("One line per version: a day on which the collection saw a value of the series appear or change. "
                "New: new periods. Revised: revised values. Flags: flags changed. Removed: values that stopped being in force "
                "without being replaced. Oldest revised: the oldest period revised in that version. "
                "Largest revision: in % of the previous value.")

    ev = d.evenements_serie(s)
    if ev.empty:
        style.note("No change recorded for this series since its first version.")
        return

    style.section("Revision map", "Periods in lines, versions in columns. The colour gives the revision in % of the previous value.")
    choix = st.segmented_control("Periods shown", [f"{NB_PERIODES} latest periods", "All"], default=f"{NB_PERIODES} latest periods",
                                 label_visibility="collapsed")
    periodes = s[["periode", "date_periode"]].drop_duplicates().sort_values("date_periode")["periode"].tolist()
    if choix != "All":
        periodes = periodes[-NB_PERIODES:]
    colonnes = sorted(ev["debut_validite"].unique())
    etiquette_version = {v: d.fmt_date(v) for v in colonnes}
    visibles = ev[ev["periode"].isin(periodes)]

    z = (visibles[visibles["nature"] == "révisée"].pivot(index="periode", columns="debut_validite", values="ecart_pct")
         .reindex(index=periodes, columns=colonnes))
    borne = z.abs().max().max()
    fig = go.Figure()
    if pd.notna(borne) and borne > 0:
        fig.add_heatmap(
            z=z.values, x=[etiquette_version[v] for v in colonnes], y=periodes, zmid=0, zmin=-borne, zmax=borne,
            colorscale=[[0, "#D95926"], [0.5, "#A9AEB5"], [1, "#009EDB"]], xgap=3, ygap=2,
            hoverongaps=False, colorbar=dict(title=dict(text="Revision"), ticksuffix=" %", thickness=12, len=0.6),
            text=z.map(lambda v: "" if pd.isna(v) else f"{v:+.2f}").values,
            texttemplate="%{text}" if len(periodes) <= 60 else None,
            hovertemplate="period %{y}<br>version of %{x}<br>revision %{z:+.3f} %<extra></extra>")
    for nature, nom, symbole, couleur in [("nouvelle", "New period", "square", d.COULEURS[2]),
                                          ("marque changée", "Flag changed", "diamond-open", d.GRIS),
                                          ("disparue", "Period removed", "x", style.COULEUR_TON["critique"])]:
        e = visibles[visibles["nature"] == nature]
        if not e.empty:
            fig.add_scatter(x=e["debut_validite"].map(etiquette_version), y=e["periode"], mode="markers", name=nom,
                            marker=dict(symbol=symbole, size=12 if len(periodes) <= 60 else 7, color=couleur),
                            hovertemplate="period %{y}<br>version of %{x}<br>" + nom.lower() + "<extra></extra>")
    if not fig.data:
        style.note("No change in the periods shown. Choose 'All' to see the older periods.")
        return
    with st.container(border=True):
        style.habiller_graphique(fig, 110 + len(periodes) * (18 if len(periodes) <= 60 else 8), marge_haut=34)
        fig.update_layout(hovermode="closest", legend=dict(y=0, yanchor="top"))
        fig.update_xaxes(type="category", side="top", categoryorder="array",
                         categoryarray=[etiquette_version[v] for v in colonnes], showline=False, ticks="")
        fig.update_yaxes(type="category", categoryorder="array", categoryarray=periodes, showgrid=False,
                         dtick=1 if len(periodes) <= 60 else None)
        st.plotly_chart(fig, **style.LARGE, config=style.CONFIG_PLOTLY)
    sans_pct = int(((visibles["nature"] == "révisée") & visibles["ecart_pct"].isna()).sum())
    style.petit("Blue: revised upwards. Orange: revised downwards. Grey: a revision close to zero. "
                "An empty cell means the value did not change in that version."
                + (f" {sans_pct} revised value(s) have no % because the previous value was 0." if sans_pct else ""))


def comparaison(s, versions):
    """Périodes qui diffèrent entre deux versions choisies."""
    if len(versions) < 2:
        style.note(f"Only one version of this series so far ({d.fmt_date(versions[0])}): nothing to compare yet.")
        return
    c1, c2 = st.columns(2)
    avant = c1.selectbox("From the version of", versions, index=len(versions) - 2, format_func=d.fmt_date)
    apres = c2.selectbox("To the version of", versions, index=len(versions) - 1, format_func=d.fmt_date)
    if avant == apres:
        style.note("Choose two different versions.")
        return
    if avant > apres:
        avant, apres = apres, avant
    diff = d.comparer_versions(s, avant, apres)
    if diff.empty:
        style.note(f"No difference between the versions of {d.fmt_date(avant)} and {d.fmt_date(apres)}.")
        return
    compte = diff["nature"].value_counts()
    style.petit(f"{len(diff)} period{'s' if len(diff) != 1 else ''} differ between {d.fmt_date(avant)} and {d.fmt_date(apres)}: "
                + ", ".join(f"{n} {nature}" for nature, n in compte.items()) + ".")
    quatre = st.column_config.NumberColumn(format="%.4f")
    st.dataframe(
        pd.DataFrame({"Period": diff["periode"], "Value before": diff["valeur_avant"], "Value after": diff["valeur_apres"],
                      "Change": diff["ecart"], "Change (%)": diff["ecart_pct"], "Type": diff["nature"]}),
        hide_index=True, **style.LARGE, height=min(38 + 35 * len(diff), 492),
        column_config={"Value before": quatre, "Value after": quatre, "Change": quatre,
                       "Change (%)": st.column_config.NumberColumn(format="%.3f")})


def donnees_et_telechargements(sid, s, versions):
    """Valeurs en vigueur à une date, et téléchargements."""
    premier = pd.Timestamp(versions[0]).date()
    jour = st.columns([1, 3])[0].date_input("Values in force on", value=aujourd_hui, min_value=premier, max_value=aujourd_hui,
                                            format="DD.MM.YYYY")
    etat = d.etat_serie(s, jour.isoformat()).sort_values("date_periode", ascending=False)
    tableau = pd.DataFrame({
        "Period": etat["periode"], "Value": etat["valeur"], "Flag": etat["marque"],
        "Provisional": etat["provisoire"].map({"oui": "yes", "non": "no"}).fillna(""),
        "Value first seen on": pd.to_datetime(etat["debut_validite"]).dt.date,
    })
    st.dataframe(tableau, hide_index=True, **style.LARGE, height=422,
                 column_config={"Value": st.column_config.NumberColumn(format="%.4f"),
                                "Value first seen on": st.column_config.DateColumn(format="DD.MM.YYYY")})
    style.petit(f"{d.fmt_entier(len(etat))} values in force on {jour.strftime('%d.%m.%Y')}. 'Value first seen on' is the day the "
                f"collection first saw this value; for values already there when the collection started ({d.fmt_date(versions[0])}), "
                "the real publication date is unknown.")
    b1, b2, _ = st.columns([2, 2, 3])
    b1.download_button("Download this view (CSV)", d.texte_etat_serie(sid, jour.isoformat()).encode("utf-8"),
                       file_name=f"{sid}_{jour.isoformat()}.csv", mime="text/csv", **style.LARGE)
    b2.download_button("Download the full history (CSV)", d.texte_base_serie(sid).encode("utf-8"),
                       file_name=f"{sid}_versions.csv", mime="text/csv", **style.LARGE, type="primary")
    style.petit("Both files contain lines of base_versions.csv exactly as they are written there (separator ';'): "
                "the view keeps the values in force on the chosen day, the full history keeps every line of the series.")


def toutes_les_series():
    """Une ligne par série, triée par date du dernier changement."""
    vue = d.vue_ensemble_series(aujourd_hui.isoformat())
    style.section("All series", "One line per series, the most recently changed first.")
    lignes, grisees = [], []
    for numero, r in enumerate(vue.itertuples()):
        if r.inactive:
            grisees.append(numero)
        lignes.append([f'<a href="data?set=series&id={quote(r.id)}" target="_self">{escape(r.nom)}</a>',
                       escape(d.fournisseur(r.id) if r.id in d.lire_catalogue().index else ""),
                       escape(r.derniere_periode), d.fmt_date(r.derniere_version), str(r.versions),
                       nombre(r.nouvelles), nombre(r.revisees), nombre(r.nouvelles_7j), nombre(r.revisees_7j)])
    style.tableau([("Series", ""), ("Collected from", ""), ("Latest period", "ac-serre"), ("Latest version", "ac-serre"), ("Versions", "ac-nombre"),
                   ("New periods", "ac-nombre"), ("Revisions", "ac-nombre"), ("New, last 7 days", "ac-nombre"),
                   ("Revisions, last 7 days", "ac-nombre")], lignes, lignes_attenuees=grisees, compact=True)
    style.petit(f"{len(vue)} series. New periods and revisions are counted since the collection started (24.10.2026), then over "
                f"the 7 days up to {aujourd_hui.strftime('%d.%m.%Y')}. Series that no longer feed any nowcast are greyed. "
                "Click a series name to see its versions.")
    base = d.COLLECTE / "base_versions.csv"
    st.download_button("Download base_versions.csv (all series)", base.read_bytes(), file_name="base_versions.csv",
                       mime="text/csv", type="primary")
    style.note("<b>OECD series.</b> Most revisions dated 28.10 and 10.11.2026 are the history catching up after the stale-cache "
               "problem (fixed on 10.11.2026), not revisions published on those days.")


# =====================================================================================================
# B. Nowcasts publiés
# =====================================================================================================
def jeu_nowcasts():
    fichiers = d.fichiers_publies()
    if fichiers.empty:
        st.warning("No published file found in nowcasts_unctad_archive/raw/.")
        return
    nowcasts = [n for n in d.ORDRE_NOWCAST if n in set(fichiers["nowcast"])] + sorted(set(fichiers["nowcast"]) - set(d.ORDRE_NOWCAST))
    c1, c2, c3 = st.columns(3)
    nowcast = c1.selectbox("Nowcast", nowcasts, format_func=lambda n: d.NOM_NOWCAST.get(n, n), key="data_nowcast")
    cibles = sorted(fichiers.loc[fichiers["nowcast"] == nowcast, "cible"].unique())
    cible = c2.selectbox("Target period", cibles, index=len(cibles) - 1, format_func=d.nom_cible, key="data_cible")
    dispo = fichiers[(fichiers["nowcast"] == nowcast) & (fichiers["cible"] == cible)].sort_values("version", ascending=False)
    version = c3.selectbox("Published version", dispo["version"].tolist(), format_func=d.fmt_date, key="data_version")
    chemin = Path(dispo.loc[dispo["version"] == version, "chemin"].iloc[0])
    publie = d.lire_fichier_publie(str(chemin))

    # ---------- le fichier tel que publié ----------
    style.section("The file as published",
                  f"{chemin.name}: {len(publie)} weeks in lines, the nowcast in % and one column per input series "
                  "(contribution in percentage points).")
    affiche = publie.copy()
    affiche.index = affiche.index.date
    affiche.index.name = "Week"
    st.dataframe(affiche.sort_index(ascending=False), **style.LARGE, height=min(38 + 35 * len(affiche), 457),
                 column_config={"Week": st.column_config.DateColumn(format="DD.MM.YYYY"),
                                **{c: st.column_config.NumberColumn(format="%.4f") for c in affiche.columns}})
    st.download_button("Download the original file", chemin.read_bytes(), file_name=chemin.name, mime="text/csv", type="primary")
    style.petit("The downloaded file is the published file, byte for byte (separator ';', decimal comma, footer lines starting with '#').")

    # ---------- changements entre deux publications ----------
    autres = dispo[dispo["version"] != version]
    style.section("Changes between two publications", "What the newer file adds to the older one, and whether the past was rewritten.")
    if autres.empty:
        style.note("Only one publication of this nowcast and target in the archive: nothing to compare yet.")
        return
    anterieures = autres[autres["version"] < version]["version"].tolist()
    liste = autres["version"].tolist()
    autre = st.columns([1, 2])[0].selectbox("Compare with the publication of", liste, format_func=d.fmt_date,
                                            index=liste.index(anterieures[0]) if anterieures else 0, key="data_autre")
    v_ancien, v_nouveau = sorted([version, autre])
    ancien = d.lire_fichier_publie(dispo.loc[dispo["version"] == v_ancien, "chemin"].iloc[0])
    nouveau = d.lire_fichier_publie(dispo.loc[dispo["version"] == v_nouveau, "chemin"].iloc[0])
    c = d.comparer_publications(ancien, nouveau)

    ajoutees = ", ".join(w.strftime("%d.%m.%Y") for w in c["semaines_ajoutees"][:6]) + (" ..." if len(c["semaines_ajoutees"]) > 6 else "")
    nb_colonnes = len(c["series_apparues"]) + len(c["series_disparues"])
    ecart = None if c["derniere_semaine_commune"] is None else c["nowcast_nouveau"] - c["nowcast_ancien"]
    style.indicateurs([
        {"nom": "Weeks added", "valeur": len(c["semaines_ajoutees"]), "detail": ajoutees or "none"},
        {"nom": "Series columns changed", "valeur": nb_colonnes, "ton": "eleve" if nb_colonnes else None,
         "detail": f"{len(c['series_apparues'])} appeared, {len(c['series_disparues'])} disappeared" if nb_colonnes else "same columns in both files"},
        {"nom": "Past unchanged", "valeur": "Yes" if c["passe_inchange"] else "No", "ton": "ok" if c["passe_inchange"] else "critique",
         "detail": (f"{c['semaines_communes']} common weeks, {c['colonnes_communes']} columns, identical values" if c["passe_inchange"]
                    else f"{c['cellules_differentes']} values differ in the common weeks")},
        {"nom": "Nowcast, last common week", "valeur": "n/a" if ecart is None else f"{d.fmt_signe(ecart, 4)} pp",
         "detail": "no common week" if ecart is None else
         f"{c['nowcast_ancien']:.4f} % then {c['nowcast_nouveau']:.4f} %, week of {c['derniere_semaine_commune'].strftime('%d.%m.%Y')}"},
    ])
    style.petit(f"Older file: publication of {d.fmt_date(v_ancien)}. Newer file: publication of {d.fmt_date(v_nouveau)}.")
    if c["semaines_retirees"]:
        st.warning("Weeks present in the older file and missing from the newer one: "
                   + ", ".join(w.strftime("%d.%m.%Y") for w in c["semaines_retirees"]))
    for titre, series in (("Series that appeared in the columns", c["series_apparues"]),
                          ("Series that disappeared from the columns", c["series_disparues"])):
        if series:
            style.petit(titre + ": " + "; ".join(series) + ".")
    controles = d.lire_controles()
    cle = f"raw/{v_nouveau}/{Path(dispo.loc[dispo['version'] == v_nouveau, 'chemin'].iloc[0]).name}"
    if controles is not None and cle in controles.index:
        k = controles.loc[cle]
        resultat = {"True": "past unchanged", "False": "past CHANGED", "": "first file of this target, nothing to compare"}.get(
            k["passe_inchange"], k["passe_inchange"])
        style.note(f"<b>Recorded in derived/controles.csv</b> for the file of {d.fmt_date(v_nouveau)}, compared with the publication "
                   f"just before it: {escape(resultat)}; sum of contributions equal to the change of the nowcast: "
                   f"{'yes' if k['somme_ok'] == 'True' else 'no'}; columns matching the official list: "
                   f"{'yes' if k['colonnes_conformes'] == 'True' else 'no'}.")
    else:
        style.petit("No line for this file in derived/controles.csv.")


# =====================================================================================================
# C. Liste officielle des séries (Metadata)
# =====================================================================================================
def jeu_metadata():
    listes = d.listes_officielles()
    dates = list(listes)
    if not dates:
        st.warning("No file <date>_input_series.csv in nowcasts_unctad_archive/metadata/.")
        return
    ids = d.id_par_cle()

    def lien(grouping, series):
        sid = ids.get(f"{grouping} - {series}")
        return f'<a href="series?id={quote(sid)}" target="_self">{escape(series)}</a>' if sid else escape(series)

    if len(dates) < 2:
        style.note(f"Only one official list in the archive ({d.fmt_date(dates[0])}): nothing to compare yet.")
        apres = dates[0]
    else:
        c1, c2, _ = st.columns([1, 1, 2])
        avant = c1.selectbox("From the list of", dates, index=len(dates) - 2, format_func=d.fmt_date, key="data_liste_avant")
        apres = c2.selectbox("To the list of", dates, index=len(dates) - 1, format_func=d.fmt_date, key="data_liste_apres")
        if avant == apres:
            style.note("Choose two different lists.")
        else:
            if avant > apres:
                avant, apres = apres, avant
            c = d.comparer_listes(listes[avant], listes[apres])
            style.section("What changed", f"Ticks of the Metadata tab on {d.fmt_date(avant)} and on {d.fmt_date(apres)}: "
                                          "a tick means the series feeds that nowcast.")
            cartes, videes = [], []
            for colonne, (n_avant, n_apres) in c["comptes"].items():
                if n_apres is None or (n_avant and n_apres == 0):
                    videes.append(colonne)
                    detail = "column removed" if n_apres is None else "no tick left: column emptied"
                elif n_avant is None:
                    detail = "new column"
                else:
                    detail = "no change" if n_avant == n_apres else f"{n_apres - n_avant:+d} tick{'s' if abs(n_apres - n_avant) != 1 else ''}"
                cartes.append({"nom": {"gdp": "GDP"}.get(colonne, colonne.capitalize()),
                               "valeur": f"{'n/a' if n_avant is None else n_avant} → {'n/a' if n_apres is None else n_apres}",
                               "detail": detail, "ton": "eleve" if colonne in videes else None})
            style.indicateurs(cartes)
            style.petit(f"Number of ticked series in each column, on {d.fmt_date(avant)} then on {d.fmt_date(apres)}.")

            for titre, series in (("Series added to the list", c["series_ajoutees"]), ("Series removed from the list", c["series_retirees"])):
                if len(series):
                    style.petit(titre + ": " + "; ".join(series["series"]) + ".")
            if not len(c["series_ajoutees"]) and not len(c["series_retirees"]):
                style.petit(f"Same {len(listes[apres])} series in both lists.")

            def tableau_coches(lignes_coches):
                lignes = [[lien(r.grouping, r.series), escape(r.grouping), {"gdp": "GDP"}.get(r.colonne, r.colonne.capitalize()),
                           "ticked" if r.avant == "1" else "not ticked", "ticked" if r.apres == "1" else "not ticked"]
                          for r in lignes_coches.itertuples()]
                style.tableau([("Series", ""), ("Grouping", "ac-secondaire"), ("Nowcast", "ac-serre"),
                               (d.fmt_date(avant), "ac-serre"), (d.fmt_date(apres), "ac-serre")], lignes, compact=True)

            coches = c["coches"]
            ailleurs = coches[~coches["colonne"].isin(videes)]
            style.section("Ticks that changed", "Outside the columns that were emptied or removed.")
            if ailleurs.empty:
                style.note("No tick changed in the other columns.")
            else:
                tableau_coches(ailleurs)
            for colonne in videes:
                vides = coches[coches["colonne"] == colonne]
                nom = {"gdp": "GDP"}.get(colonne, colonne.capitalize())
                if c["comptes"][colonne][1] is None:
                    retirees = listes[avant][listes[avant][colonne] == "1"]
                    with st.expander(f"The {len(retirees)} series that were ticked for {nom} on {d.fmt_date(avant)} (column removed)"):
                        style.tableau([("Series", ""), ("Grouping", "ac-secondaire")],
                                      [[lien(r.grouping, r.series), escape(r.grouping)] for r in retirees.itertuples()], compact=True)
                elif len(vides):
                    with st.expander(f"The {len(vides)} series that lost their {nom} tick"):
                        tableau_coches(vides)

    style.section(f"The list of {d.fmt_date(apres)}", "As captured from the Metadata tab of the UNCTADstat nowcast page.")
    st.dataframe(listes[apres], hide_index=True, **style.LARGE, height=422)
    chemin = d.NOWCASTS / "metadata" / f"{apres}_input_series.csv"
    st.download_button("Download this list (CSV)", chemin.read_bytes(), file_name=chemin.name, mime="text/csv", type="primary")


{"series": jeu_series, "nowcasts": jeu_nowcasts, "metadata": jeu_metadata}[jeu]()
