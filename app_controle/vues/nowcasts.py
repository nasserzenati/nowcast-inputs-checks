"""Page « Nowcasts » : les nowcasts publiés, semaine par semaine, et les contributions par série."""
from html import escape
from urllib.parse import quote

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import donnees as d
import style

NB_SERIES = 8  # séries affichées une par une ; les autres sont regroupées en « Other »

versions = d.versions_nowcasts()

# ---------- en-tête : titre à gauche, choix de la version publiée à droite ----------
gauche, droite = st.columns([5, 2], vertical_alignment="bottom")
version = droite.selectbox("Published version", versions, format_func=d.fmt_date, key="version_nowcasts") if versions else None
with gauche:
    style.entete("Published nowcasts", "Nowcasts",
                 f"UNCTAD weekly nowcasts of world trade, as published on {d.fmt_date(version)}" if version
                 else "No published nowcast file in the archive", filet=False)
style.filet()
if not version:
    st.stop()

couples = d.cibles_version(version)
nowcasts = list(dict.fromkeys(n for n, _ in couples))
bruts = {(n, c): d.lire_nowcast_brut(version, n, c) for n, c in couples}
manquants = [f"{version}_{n}_{c}.csv" for (n, c), b in bruts.items() if b is None]
if manquants:
    st.warning("Published file missing from the archive: " + ", ".join(manquants))


def nom(n):
    return d.NOM_NOWCAST.get(n, n)


def graduations(semaines_axe, maximum):
    """Graduations de l'axe des dates posées sur les semaines publiées (les mardis), au plus `maximum`."""
    premiere, derniere = semaines_axe.min(), semaines_axe.max()
    nb = (derniere - premiere).days // 7 + 1
    pas = max(1, -(-nb // maximum))
    return dict(tickmode="linear", tick0=derniere, dtick=pas * 7 * 86400000)


# ---------- dernière valeur de chaque nowcast ----------
cartes = []
for n in nowcasts:
    lignes = []
    for _, c in [x for x in couples if x[0] == n]:
        b = bruts[(n, c)]
        if b is None or b.empty:
            lignes.append((d.nom_cible(c), "n/a", "file missing"))
            continue
        variation = b["nowcast"].diff().iloc[-1] if len(b) > 1 else None
        lignes.append((d.nom_cible(c), f"{b['nowcast'].iloc[-1]:.2f}\u00a0%".replace("-", "\u2212"),
                       f"{d.fmt_signe(variation)} pp" if variation is not None else "first week"))
    cartes.append({"nom": nom(n), "lignes": lignes})
style.cartes_nowcast(cartes)
dernieres = [b["week"].max() for b in bruts.values() if b is not None and not b.empty]
if dernieres:
    style.petit(f"Nowcast in % for each target period, latest week published ({max(dernieres).strftime('%d.%m.%Y')}), "
                "and change from the previous week in percentage points. "
                + ("GDP is not part of this published version." if "gdp" not in nowcasts else ""))

# ---------- évolution semaine par semaine ----------
style.section("Weekly path", "Each nowcast week by week, one line per target period. "
                             "The past is never rewritten: each published file contains the whole history of its target.")
couleur_cible = d.couleurs_cibles()
colonnes = st.columns(len(nowcasts))
for colonne, n in zip(colonnes, nowcasts):
    with colonne.container(border=True):
        st.markdown(f"**{nom(n)}**")
        fig = go.Figure()
        for _, c in [x for x in couples if x[0] == n]:
            b = bruts[(n, c)]
            if b is None:
                continue
            fig.add_scatter(x=b["week"], y=b["nowcast"], mode="lines+markers", name=d.nom_cible(c),
                            line=dict(color=couleur_cible[c], width=2.2), marker=dict(size=5),
                            hovertemplate="%{y:.4f} %")
        style.habiller_graphique(fig, 290)
        semaines = [bruts[x]["week"] for x in couples if x[0] == n and bruts[x] is not None]
        if semaines:  # no published file of this nowcast in the archive (a fresh copy without raw/): no axis to set
            fig.update_xaxes(hoverformat="week of %d.%m.%Y", tickformat="%d.%m", **graduations(pd.concat(semaines), 5))
        fig.update_yaxes(ticksuffix=" %")
        st.plotly_chart(fig, **style.LARGE, config=style.CONFIG_PLOTLY, key=f"evolution_{n}")

# ---------- contributions par série ----------
style.section("Contributions by series",
              f"What moved the nowcast each week, in percentage points. The {NB_SERIES} series with the largest total "
              "contribution are shown one by one, the others are grouped, and the impact of revisions is kept apart.")
c1, c2 = st.columns([3, 2])
# opened from a card of Weekly checks (nowcasts?n=…&c=…): start on that nowcast and period
_n, _c = st.query_params.get("n"), st.query_params.get("c")
choix_n = c1.segmented_control("Nowcast", nowcasts, format_func=nom,
                               default=_n if _n in nowcasts else nowcasts[0]) or nowcasts[0]
cibles = [c for n, c in couples if n == choix_n]
_c = next((c for c in cibles if str(c) == _c), None)
choix_c = c2.segmented_control("Target period", cibles, format_func=d.nom_cible,
                               default=_c if _c is not None else cibles[-1]) or cibles[-1]

brut = bruts.get((choix_n, choix_c))
contrib = d.contributions_version(version, choix_n, choix_c)
if brut is None or contrib.empty:
    style.note("No contribution available for this nowcast and target in the selected version.")
    st.stop()

semaines = brut["week"]
revisions = contrib[contrib["series"] == d.REVISIONS]
series = contrib[contrib["series"] != d.REVISIONS]
total_abs = series.groupby("series")["contribution_pp"].agg(lambda x: x.abs().sum())
classement = total_abs.reset_index().sort_values(["contribution_pp", "series"], ascending=[False, True])["series"].tolist()
principales, autres = classement[:NB_SERIES], classement[NB_SERIES:]
couleur_serie = {cle: d.COULEURS[i] for i, cle in enumerate(principales)}


def court(cle):
    """« Grouping - Series » -> « Series »."""
    return cle.split(" - ", 1)[1] if " - " in cle else cle


def par_semaine(lignes):
    return lignes.groupby("week")["contribution_pp"].sum().reindex(semaines)


variation = brut.set_index("week")["nowcast"].diff()
somme = par_semaine(contrib)

with st.container(border=True):
    fig = go.Figure()
    for cle in principales:
        fig.add_bar(x=semaines, y=par_semaine(series[series["series"] == cle]), name=court(cle),
                    marker_color=couleur_serie[cle], hovertemplate="%{y:+.4f} pp")
    if autres:
        fig.add_bar(x=semaines, y=par_semaine(series[series["series"].isin(autres)]),
                    name=f"Other series ({len(autres)})", marker_color=d.GRIS, hovertemplate="%{y:+.4f} pp")
    if not revisions.empty:
        fig.add_bar(x=semaines, y=par_semaine(revisions), name=d.REVISIONS,
                    marker=dict(color=d.GRIS_FONCE, pattern=dict(shape="/", fillmode="overlay", fgcolor="rgba(255,255,255,0.6)",
                                                              size=6, solidity=0.3)),
                    hovertemplate="%{y:+.4f} pp")
    fig.add_scatter(x=semaines, y=variation, mode="markers", name="Weekly change of the nowcast",
                    marker=dict(symbol="diamond", size=9, color="#1F2430", line=dict(color="#FFFFFF", width=1.5)),
                    hovertemplate="%{y:+.4f} pp")
    style.habiller_graphique(fig, 420, legende=False, marge_haut=12)
    fig.update_layout(barmode="relative", bargap=0.3)
    fig.update_xaxes(hoverformat="week of %d.%m.%Y", tickformat="%d.%m", **graduations(semaines, 12))
    fig.update_yaxes(title_text="pp")
    st.plotly_chart(fig, **style.LARGE, config=style.CONFIG_PLOTLY, key="contributions")

    # Légende sous forme de tableau : couleur, série (lien vers sa page), totaux sur la période affichée.
    ids = d.id_par_cle()

    def ligne(puce, libelle, lignes_serie):
        if lignes_serie.empty:
            return [puce + libelle, "", "", ""]
        return [puce + libelle, d.fmt_signe(lignes_serie["contribution_pp"].sum(), 4),
                f"{lignes_serie['contribution_pp'].abs().sum():.4f}", str(lignes_serie["week"].nunique())]

    lignes = []
    for cle in principales:
        lien = (f'<a href="series?id={quote(ids[cle])}" target="_self">{escape(court(cle))}</a>' if cle in ids
                else escape(court(cle)))
        lignes.append(ligne(style.puce(couleur_serie[cle]), lien, series[series["series"] == cle]))
    if autres:
        lignes.append(ligne(style.puce(d.GRIS), f"Other series ({len(autres)})", series[series["series"].isin(autres)]))
    if not revisions.empty:
        lignes.append(ligne(style.puce(d.GRIS_FONCE, hachure=True), escape(d.REVISIONS), revisions))
    style.tableau([("Series", ""), ("Net contribution (pp)", "ac-nombre"), ("Total in absolute value (pp)", "ac-nombre"),
                   ("Weeks with news", "ac-nombre")], lignes)

# Contrôle : somme des contributions = variation du nowcast, chaque semaine qui a une semaine précédente.
ecart = (variation - somme.fillna(0)).abs().dropna()
if len(ecart) and ecart.max() < 1e-6:
    style.petit(f"Check: for each of the {len(ecart)} weeks that have a previous week, the sum of the contributions "
                f"(series and revisions) equals the weekly change of the nowcast (largest gap {ecart.max():.0e} pp). "
                "The diamonds mark the weekly change. The first week has contributions but no previous value in the file.")
elif len(ecart):
    st.warning(f"The sum of the contributions differs from the weekly change of the nowcast by up to {ecart.max():.6f} pp "
               f"(week of {ecart.idxmax().strftime('%d.%m.%Y')}).")
style.petit("Colours follow the ranking of the series in this chart: they can change with the nowcast, the target "
            "or the published version. Click a series name to open its page.")

with st.expander("Table of weekly values"):
    table = pd.DataFrame({
        "Week": semaines.dt.date.values,
        "Nowcast (%)": brut["nowcast"].values,
        "Weekly change (pp)": variation.values,
        "Sum of contributions (pp)": somme.values,
        "Of which revisions (pp)": par_semaine(revisions).values,
        "Series with news": series.groupby("week")["series"].nunique().reindex(semaines).values,
        "Actual (%)": brut["actual"].values,
    }).sort_values("Week", ascending=False)
    if table["Actual (%)"].isna().all():
        table = table.drop(columns="Actual (%)")
    quatre = st.column_config.NumberColumn(format="%.4f")
    st.dataframe(table, hide_index=True, **style.LARGE,
                 column_config={"Week": st.column_config.DateColumn(format="DD.MM.YYYY"),
                                "Series with news": st.column_config.NumberColumn(format="%d"),
                                **{c: quatre for c in table.columns if c.endswith(("(%)", "(pp)"))}})
    if "Actual (%)" not in table.columns:
        st.caption("The 'Actual' column of the published file is still empty: the official figure is not published yet.")
