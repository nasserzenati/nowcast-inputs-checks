"""Habillage de l'application : feuille de style et petits composants d'affichage.

Aucune lecture de données ici. Les couleurs de fond, de bordure et de texte secondaire
sont dérivées de la couleur du texte (color-mix avec currentColor) : la même feuille de
style reste lisible en mode clair et en mode sombre.
"""
from html import escape
from pathlib import Path

import streamlit as st

# Pleine largeur : `width="stretch"` depuis Streamlit 1.50, `use_container_width` avant (option retirée ensuite).
_VERSION = tuple(int(x) for x in st.__version__.split(".")[:2])
LARGE = {"width": "stretch"} if _VERSION >= (1, 50) else {"use_container_width": True}

ICI = Path(__file__).resolve().parent
LOGO = ICI / "assets" / "logo.svg"
LOGO_REDUIT = ICI / "assets" / "logo_reduit.svg"

BLEU_ONU = "#009EDB"
COULEUR_TON = {"critique": "#D03B3B", "eleve": "#E67E22", "normal": BLEU_ONU, "ok": "#199E70", "neutre": "#8A8F98"}

CSS = """
<style>
:root {
  --ac-accent: #009EDB;
  --ac-accent-texte: color-mix(in srgb, #009EDB 70%, currentColor);
  --ac-trait: color-mix(in srgb, currentColor 13%, transparent);
  --ac-trait-fort: color-mix(in srgb, currentColor 24%, transparent);
  --ac-fond: color-mix(in srgb, currentColor 3.5%, transparent);
  --ac-discret: color-mix(in srgb, currentColor 62%, transparent);
}

/* Cadre général */
[data-testid="stMainBlockContainer"] { max-width: 1280px; padding-top: 2.4rem; padding-bottom: 4rem; }
@media (max-width: 1100px) { [data-testid="stMainBlockContainer"] { padding-top: 4.4rem; } }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { border-right: 1px solid var(--ac-trait); }
[data-testid="stSidebarNavLink"] { border-radius: 8px; }
[data-testid="stSidebarHeader"] { padding-top: 1.1rem; padding-bottom: .6rem; height: auto; }
[data-testid="stSidebarHeader"] img { height: 2.6rem; max-width: 100%; }
[data-testid="stSidebarNavLink"] span { font-weight: 500; }

/* En-tête de page */
.ac-entete { margin: 0 0 .4rem 0; }
.ac-surtitre { font-size: .74rem; font-weight: 700; letter-spacing: .09em; text-transform: uppercase;
               color: var(--ac-accent-texte); margin-bottom: .35rem; }
.ac-titre { font-size: 1.9rem; font-weight: 700; letter-spacing: -.015em; line-height: 1.2; margin: 0; }
.ac-sous-titre { font-size: .95rem; color: var(--ac-discret); margin-top: .35rem; }
.ac-filet { height: 1px; background: var(--ac-trait); margin: 1.1rem 0 1.4rem 0; position: relative; }
.ac-filet::before { content: ""; position: absolute; left: 0; top: -1px; width: 56px; height: 3px;
                    background: var(--ac-accent); border-radius: 2px; }

/* Titre de section */
.ac-section { margin: 2.1rem 0 .8rem 0; }
.ac-section-titre { font-size: 1.12rem; font-weight: 650; letter-spacing: -.005em; margin: 0; }
.ac-section-aide { font-size: .86rem; color: var(--ac-discret); margin-top: .2rem; }

/* Indicateurs */
.ac-indicateurs { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: .9rem; align-items: start; }
.ac-indicateur { border: 1px solid var(--ac-trait); border-radius: 12px; padding: 1rem 1.15rem 1.05rem;
                 background: var(--ac-fond); }
.ac-indicateur-nom { font-size: .72rem; font-weight: 650; letter-spacing: .07em; text-transform: uppercase;
                     color: var(--ac-discret); display: flex; align-items: center; gap: .45rem; }
.ac-indicateur-valeur { font-size: 2.1rem; font-weight: 650; line-height: 1.15; margin-top: .45rem;
                        font-variant-numeric: tabular-nums; letter-spacing: -.01em; }
.ac-ind-ouvrable > summary { list-style: none; cursor: pointer; }
.ac-ind-ouvrable > summary::-webkit-details-marker { display: none; }
.ac-ind-ouvrable:hover { border-color: var(--ac-accent-texte); }
.ac-ind-voir { font-size: .78rem; font-weight: 600; color: var(--ac-accent-texte); margin-top: .45rem; }
.ac-ind-ouvrable[open] .ac-sem-chevron { transform: rotate(90deg); }
.ac-ind-liste { margin-top: .5rem; border-top: 1px solid var(--ac-trait); padding-top: .3rem; font-size: .86rem; }
.ac-indicateur-detail { font-size: .85rem; color: var(--ac-discret); margin-top: .2rem; }

/* Cartes des nowcasts : une carte par nowcast, une ligne par cible */
.ac-cartes { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: .9rem; }
.ac-carte { border: 1px solid var(--ac-trait); border-radius: 12px; padding: 1rem 1.15rem .85rem; background: var(--ac-fond); }
.ac-carte-nom { font-size: .72rem; font-weight: 650; letter-spacing: .07em; text-transform: uppercase; color: var(--ac-discret);
                margin-bottom: .45rem; }
.ac-carte-ligne { display: grid; grid-template-columns: 4.4rem auto 1fr; align-items: baseline; gap: .6rem; padding: .28rem 0;
                  border-top: 1px solid var(--ac-trait); font-variant-numeric: tabular-nums; }
.ac-carte-ligne:first-of-type { border-top: none; }
.ac-carte-cible { font-size: .86rem; color: var(--ac-discret); }
.ac-carte-valeur { font-size: 1.5rem; font-weight: 650; letter-spacing: -.01em; white-space: nowrap; }
.ac-carte-variation { font-size: .86rem; color: var(--ac-discret); text-align: right; }

/* Résumé de la semaine : une carte par nowcast (14.12.2026) */
.ac-res-grille { display: grid; grid-template-columns: repeat(auto-fit, minmax(290px, 1fr)); gap: .9rem; }
.ac-res { border: 1px solid var(--ac-trait); border-radius: 12px; padding: 1rem 1.15rem .9rem; background: var(--ac-fond); }
.ac-res-nom { font-size: .72rem; font-weight: 650; letter-spacing: .07em; text-transform: uppercase; color: var(--ac-discret); }
.ac-res-tete { display: flex; align-items: baseline; gap: .7rem; margin: .35rem 0 .15rem; flex-wrap: wrap; }
.ac-res-niveau { font-size: 1.9rem; font-weight: 650; letter-spacing: -.01em; font-variant-numeric: tabular-nums; }
.ac-res-ecart { font-size: .9rem; font-weight: 600; padding: .12rem .5rem; border-radius: 999px; white-space: nowrap; }
.ac-res-haut { color: #0F7A55; background: rgba(25,158,112,.12); }
.ac-res-bas { color: #B02E2E; background: rgba(208,59,59,.11); }
.ac-res-plat { color: var(--ac-discret); background: rgba(138,143,152,.14); }
.ac-res-avant { font-size: .82rem; color: var(--ac-discret); }
.ac-res-nom a.ac-res-lien { color: inherit; text-decoration: none; }
.ac-res-nom a.ac-res-lien:hover { color: var(--ac-accent-texte); text-decoration: underline; text-underline-offset: 3px; }
.ac-res-titre { font-size: .72rem; font-weight: 650; letter-spacing: .06em; text-transform: uppercase; color: var(--ac-discret);
                margin: .7rem 0 .3rem; }
.ac-res-ligne { display: grid; grid-template-columns: 1fr 3.6rem 4.2rem; align-items: center; gap: .5rem; padding: .22rem 0;
                border-top: 1px solid var(--ac-trait); font-size: .88rem; }
.ac-res-ligne:first-of-type { border-top: none; }
.ac-res-serie { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ac-res-pp { text-align: right; font-variant-numeric: tabular-nums; font-weight: 600; }
.ac-res-barre { height: 6px; border-radius: 3px; }
.ac-res-pied { font-size: .8rem; color: var(--ac-discret); margin-top: .55rem; }

/* Alertes en rangées cliquables (14.12.2026) */
.ac-rangee-tete { display: grid; grid-template-columns: 1.35fr 2.3fr 4.6fr; gap: 1rem; font-size: .72rem; font-weight: 650;
                  letter-spacing: .06em; text-transform: uppercase; color: var(--ac-discret); padding: .2rem 0 .3rem;
                  border-bottom: 1px solid var(--ac-trait); }
.ac-sem-cadre { border: 1px solid var(--ac-trait); border-radius: 12px; overflow: hidden; font-size: .9rem; }
.ac-sem-ligne { display: grid; grid-template-columns: 1.1rem 1.6fr 1fr 1fr 1fr 1.1fr; gap: .8rem; align-items: center;
  padding: .55rem .75rem; border-bottom: 1px solid var(--ac-trait); list-style: none; }
.ac-sem-ligne::-webkit-details-marker { display: none; }
.ac-sem-tete { font-size: .71rem; font-weight: 650; letter-spacing: .06em; text-transform: uppercase; color: var(--ac-discret);
  background: var(--ac-fond); }
.ac-sem-ligne > span:not(:first-child):not(:nth-child(2)) { text-align: right; font-variant-numeric: tabular-nums; }
.ac-sem-cadre details:last-child > summary, .ac-sem-cadre > .ac-sem-ligne:last-child { border-bottom: none; }
.ac-sem-cadre details > summary { cursor: pointer; }
.ac-sem-cadre details > summary:hover { background: var(--ac-fond); }
.ac-sem-chevron { color: var(--ac-discret); transition: transform .15s; display: inline-block; }
.ac-sem-cadre details[open] .ac-sem-chevron { transform: rotate(90deg); }
.ac-sem-cadre details[open] > summary { background: var(--ac-fond); }
.ac-sem-corps { padding: .4rem 1rem .8rem 2.65rem; border-bottom: 1px solid var(--ac-trait); }
.ac-sem-cadre details:last-child .ac-sem-corps { border-bottom: none; border-top: 1px solid var(--ac-trait); }
.ac-sem-groupe { font-size: .71rem; font-weight: 650; letter-spacing: .06em; text-transform: uppercase; color: var(--ac-discret);
  margin: .6rem 0 .25rem; }
.ac-sem-item { padding: .3rem 0; border-bottom: 1px dashed var(--ac-trait); line-height: 1.4; }
.ac-sem-item:last-child { border-bottom: none; }
.ac-sem-item a { color: var(--ac-accent-texte); font-weight: 600; text-decoration: none; }
.ac-sem-item a:hover { text-decoration: underline; text-underline-offset: 3px; }
.ac-rangee-trait { border-bottom: 1px solid var(--ac-trait); margin: -.4rem 0 .2rem; }
.ac-rangee-nom { font-weight: 600; }

/* Puce de légende */
.ac-puce { width: 11px; height: 11px; border-radius: 3px; display: inline-block; margin-right: .6rem; vertical-align: -1px; }

/* Pastille et étiquette */
.ac-pastille { width: 8px; height: 8px; border-radius: 50%; display: inline-block; flex: none; }
.ac-etiquette { display: inline-flex; align-items: center; gap: .42rem; font-size: .78rem; font-weight: 600;
                padding: .14rem .6rem .14rem .5rem; border-radius: 999px; border: 1px solid var(--ac-trait-fort);
                white-space: nowrap; line-height: 1.5; }
.ac-etiquettes { display: flex; flex-wrap: wrap; gap: .45rem; margin-top: .6rem; }

/* Tableau */
.ac-tableau-cadre { border: 1px solid var(--ac-trait); border-radius: 12px; overflow-x: auto; }
[data-testid="stMarkdownContainer"] table.ac-tableau { width: 100%; border-collapse: collapse; font-size: .9rem; margin: 0; }
[data-testid="stMarkdownContainer"] table.ac-tableau th,
[data-testid="stMarkdownContainer"] table.ac-tableau td { border: none; border-bottom: 1px solid var(--ac-trait);
    padding: .62rem .9rem; text-align: left; vertical-align: middle; }
[data-testid="stMarkdownContainer"] table.ac-tableau th { font-size: .71rem; font-weight: 650; letter-spacing: .06em;
    text-transform: uppercase; color: var(--ac-discret); background: var(--ac-fond); white-space: nowrap; }
[data-testid="stMarkdownContainer"] table.ac-tableau tr:last-child td { border-bottom: none; }
[data-testid="stMarkdownContainer"] table.ac-tableau tbody tr:hover td { background: var(--ac-fond); }
[data-testid="stMarkdownContainer"] table.ac-tableau tr.ac-ligne-evidence td { background: color-mix(in srgb, #E67E22 11%, transparent); }
[data-testid="stMarkdownContainer"] table.ac-tableau tr.ac-ligne-evidence td:first-child { box-shadow: inset 3px 0 0 #E67E22; }
[data-testid="stMarkdownContainer"] table.ac-tableau tr.ac-ligne-attenuee td,
[data-testid="stMarkdownContainer"] table.ac-tableau tr.ac-ligne-attenuee a { color: var(--ac-discret); font-weight: 500; }
[data-testid="stMarkdownContainer"] table.ac-tableau.ac-compact th,
[data-testid="stMarkdownContainer"] table.ac-tableau.ac-compact td { padding: .55rem .65rem; }
.ac-barre-fond { height: 4px; border-radius: 2px; background: var(--ac-trait); margin-top: 5px; min-width: 4.5rem; }
.ac-barre { height: 4px; border-radius: 2px; background: var(--ac-accent); margin-left: auto; }
[data-testid="stMarkdownContainer"] table.ac-tableau .ac-note-cellule { display: block; font-size: .78rem; color: var(--ac-discret); }
[data-testid="stMarkdownContainer"] table.ac-tableau .ac-nombre { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
[data-testid="stMarkdownContainer"] table.ac-tableau .ac-serre { white-space: nowrap; }
[data-testid="stMarkdownContainer"] table.ac-tableau .ac-secondaire { color: var(--ac-discret); }
[data-testid="stMarkdownContainer"] table.ac-tableau a { color: var(--ac-accent-texte); font-weight: 600; text-decoration: none; }
[data-testid="stMarkdownContainer"] table.ac-tableau a:hover { text-decoration: underline; text-underline-offset: 3px; }
[data-testid="stMarkdownContainer"] table.ac-tableau .ac-large { min-width: 15rem; }
[data-testid="stMarkdownContainer"] table.ac-tableau .ac-detail { min-width: 16rem; }

/* Tableaux Markdown du rapport */
[data-testid="stExpander"] table { font-size: .86rem; font-variant-numeric: tabular-nums; }
[data-testid="stExpander"] details { border-radius: 10px; }

/* Fiche */
.ac-fiche { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 1.05rem 1.6rem;
            border: 1px solid var(--ac-trait); border-radius: 12px; padding: 1.15rem 1.25rem; background: var(--ac-fond); }
.ac-fiche-nom { font-size: .71rem; font-weight: 650; letter-spacing: .06em; text-transform: uppercase; color: var(--ac-discret); }
.ac-fiche-valeur { font-size: .98rem; font-weight: 500; margin-top: .18rem; font-variant-numeric: tabular-nums; }
.ac-attenue .ac-fiche-valeur, .ac-attenue.ac-titre { color: var(--ac-discret); }

/* Note */
.ac-note { border-left: 3px solid var(--ac-accent); background: color-mix(in srgb, #009EDB 7%, transparent);
           padding: .7rem 1rem; border-radius: 0 10px 10px 0; font-size: .87rem; line-height: 1.55; margin: .9rem 0 .2rem 0; }
.ac-note b { font-weight: 650; }
.ac-petit { font-size: .84rem; color: var(--ac-discret); margin-top: .55rem; line-height: 1.5; }

/* Lien isolé vers une autre page */
.ac-lien { margin: .45rem 0 .2rem 0; font-size: .9rem; }
.ac-lien a { color: var(--ac-accent-texte); font-weight: 600; text-decoration: none; }
.ac-lien a:hover { text-decoration: underline; text-underline-offset: 3px; }
[data-testid="stMarkdownContainer"] table.ac-tableau a.ac-lien-discret { font-weight: 500; font-size: .84rem; }

/* Pied de la barre latérale */
.ac-etat { font-size: .8rem; line-height: 1.5; color: var(--ac-discret); border-top: 1px solid var(--ac-trait);
           padding-top: .9rem; margin-top: .4rem; }
.ac-etat-ligne { display: flex; justify-content: space-between; gap: .8rem; padding: .12rem 0; }
.ac-etat-ligne span:last-child { font-variant-numeric: tabular-nums; white-space: nowrap; font-weight: 600; }
.ac-etat-titre { font-size: .69rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; margin-bottom: .35rem; }
</style>
"""

CONFIG_PLOTLY = {"displayModeBar": False}


def appliquer():
    """À appeler une fois par exécution, depuis app.py."""
    st.markdown(CSS, unsafe_allow_html=True)


def _html(code):
    st.markdown(code, unsafe_allow_html=True)


def pastille(ton):
    return f'<span class="ac-pastille" style="background:{COULEUR_TON.get(ton, COULEUR_TON["neutre"])}"></span>'


def etiquette(texte, ton="neutre"):
    """Étiquette arrondie : pastille de couleur + texte (la couleur n'est jamais seule à porter le sens)."""
    return f'<span class="ac-etiquette">{pastille(ton)}{escape(str(texte))}</span>'


def entete(surtitre, titre, sous_titre=None, etiquettes=None, attenue=False, filet=True):
    code = f'<div class="ac-entete"><div class="ac-surtitre">{escape(surtitre)}</div>'
    code += f'<div class="ac-titre{" ac-attenue" if attenue else ""}">{escape(titre)}</div>'
    if sous_titre:
        code += f'<div class="ac-sous-titre">{escape(sous_titre)}</div>'
    if etiquettes:
        code += f'<div class="ac-etiquettes">{"".join(etiquettes)}</div>'
    code += "</div>"
    if filet:
        code += '<div class="ac-filet"></div>'
    _html(code)


def filet():
    _html('<div class="ac-filet"></div>')


def section(titre, aide=None):
    code = f'<div class="ac-section"><div class="ac-section-titre">{escape(titre)}</div>'
    if aide:
        code += f'<div class="ac-section-aide">{escape(aide)}</div>'
    _html(code + "</div>")


def indicateurs(cartes):
    """cartes : liste de dictionnaires {nom, valeur, detail, ton (facultatif), items (facultatif)}.

    A card with items opens on a click to list them (Selma, 15.12.2026: see the series behind a figure)."""
    code = '<div class="ac-indicateurs">'
    for c in cartes:
        point = pastille(c["ton"]) if c.get("ton") else ""
        tete = (f'<div class="ac-indicateur-nom">{point}{escape(c["nom"])}</div>'
                f'<div class="ac-indicateur-valeur">{escape(str(c["valeur"]))}</div>'
                f'<div class="ac-indicateur-detail">{escape(c.get("detail") or "")}</div>')
        if c.get("items"):
            liste = "".join(f'<div class="ac-sem-item">{i}</div>' for i in c["items"])
            code += (f'<details class="ac-indicateur ac-ind-ouvrable"><summary>{tete}'
                     f'<div class="ac-ind-voir">Show the series <span class="ac-sem-chevron">\u25B8</span></div></summary>'
                     f'<div class="ac-ind-liste">{liste}</div></details>')
        else:
            code += f'<div class="ac-indicateur">{tete}</div>'
    _html(code + "</div>")


def tableau(colonnes, lignes, lignes_en_evidence=(), lignes_attenuees=(), compact=False):
    """colonnes : liste de (titre, classe CSS ou ""). lignes : liste de listes de cellules déjà en HTML.

    lignes_en_evidence : numéros des lignes à surligner (publications en retard, par exemple).
    lignes_attenuees : numéros des lignes à griser (séries qui n'alimentent plus aucun nowcast).
    """
    code = f'<div class="ac-tableau-cadre"><table class="ac-tableau{" ac-compact" if compact else ""}"><thead><tr>'
    code += "".join(f'<th class="{classe}">{escape(titre)}</th>' for titre, classe in colonnes)
    code += "</tr></thead><tbody>"
    for numero, ligne in enumerate(lignes):
        classe = "ac-ligne-evidence" if numero in lignes_en_evidence else "ac-ligne-attenuee" if numero in lignes_attenuees else ""
        code += (f'<tr class="{classe}">' if classe else "<tr>") + "".join(f'<td class="{classe}">{cellule}</td>'
                                 for cellule, (_, classe) in zip(ligne, colonnes)) + "</tr>"
    _html(code + "</tbody></table></div>")


def semaines_depliables(colonnes, semaines):
    """Weeks as rows that open on a click to show their items (Selma, 15.12.2026: see the alerts of a week in place).

    colonnes: column titles after the chevron. semaines: list of {cellules: [HTML], groupes: [(title, [item HTML])]};
    a week with no item is a plain row that does not open."""
    code = '<div class="ac-sem-cadre"><div class="ac-sem-ligne ac-sem-tete"><span></span>'
    code += "".join(f"<span>{escape(c)}</span>" for c in colonnes) + "</div>"
    for s in semaines:
        cellules = "".join(f"<span>{c}</span>" for c in s["cellules"])
        groupes = [(g, items) for g, items in s["groupes"] if items]
        if not groupes:
            code += f'<div class="ac-sem-ligne"><span></span>{cellules}</div>'
            continue
        corps = "".join(f'<div class="ac-sem-groupe">{escape(g)}</div>' + "".join(f'<div class="ac-sem-item">{i}</div>' for i in items)
                        for g, items in groupes)
        code += (f'<details><summary class="ac-sem-ligne"><span class="ac-sem-chevron">\u25B8</span>{cellules}</summary>'
                 f'<div class="ac-sem-corps">{corps}</div></details>')
    _html(code + "</div>")


def cartes_nowcast(cartes):
    """cartes : liste de {nom, lignes: [(cible, valeur, variation)]}."""
    code = '<div class="ac-cartes">'
    for c in cartes:
        code += f'<div class="ac-carte"><div class="ac-carte-nom">{escape(c["nom"])}</div>'
        for cible, valeur, variation in c["lignes"]:
            code += (f'<div class="ac-carte-ligne"><span class="ac-carte-cible">{escape(cible)}</span>'
                     f'<span class="ac-carte-valeur">{escape(valeur)}</span>'
                     f'<span class="ac-carte-variation">{escape(variation)}</span></div>')
        code += "</div>"
    _html(code + "</div>")


def cartes_resume(details, liens=None):
    """Résumé de la semaine : details = liste de resume.detail() (niveau, écart, 3 moteurs, reste, révisions)."""
    signe = lambda x: f"{x:+.2f}".replace("-", "\u2212")
    pct = lambda x: f"{x:.2f}\u00a0%".replace("-", "\u2212")
    code = '<div class="ac-res-grille">'
    for r in details:
        e = r["ecart"]
        if e is None:
            puce = '<span class="ac-res-ecart ac-res-plat">first week</span>'
            avant = ""
        else:
            cls, fl = ("ac-res-haut", "\u25B2") if e >= 0.005 else ("ac-res-bas", "\u25BC") if e <= -0.005 else ("ac-res-plat", "\u25CF")
            puce = f'<span class="ac-res-ecart {cls}">{fl} {signe(e)} pt</span>'
            avant = f'<span class="ac-res-avant">from {pct(r["avant"])}</span>'
        titre = f'{escape(r["nom"])} \u00b7 {escape(r["periode"])}'
        if r.get("nowcast") and r.get("cible"):  # the title opens this nowcast on the Nowcasts page (Selma, 15.12.2026)
            from urllib.parse import urlencode
            titre = (f'<a class="ac-res-lien" href="nowcasts?{escape(urlencode({"n": r["nowcast"], "c": r["cible"]}), quote=True)}" '
                     f'target="_self">{titre} \u2192</a>')
        code += (f'<div class="ac-res"><div class="ac-res-nom">{titre}</div>'
                 f'<div class="ac-res-tete"><span class="ac-res-niveau">{pct(r["apres"])}</span>{puce}{avant}</div>')
        if r["moteurs"]:
            m = max(abs(v) for _, v in r["moteurs"]) or 1
            code += '<div class="ac-res-titre">Driven by</div>'
            for s, v in r["moteurs"]:
                couleur = COULEUR_TON["ok"] if v >= 0 else COULEUR_TON["critique"]
                nom_s = (f'<a href="series?id={escape(liens[s], quote=True)}" target="_self">{escape(s)}</a>'
                         if liens and s in liens else escape(s))
                code += (f'<div class="ac-res-ligne"><span class="ac-res-serie" title="{escape(s)}">{nom_s}</span>'
                         f'<span class="ac-res-pp">{signe(v)}</span><span><div class="ac-res-barre" '
                         f'style="width:{max(8, int(100 * abs(v) / m))}%;background:{couleur}"></div></span></div>')
        pied = []
        n, tot = r["reste"]
        if n:
            pied.append(f"{n} other series {signe(tot)}" if abs(tot) >= 0.005 else f"{n} other series: almost no effect")
        if abs(r["revisions"]) >= 0.005:
            pied.append(f"revisions of past data {signe(r['revisions'])}")
        if not r["moteurs"] and r["ecart"] is not None:
            pied.append("no new data this week")
        if pied:
            sep = " \u00b7 "
            code += f'<div class="ac-res-pied">{escape(sep.join(pied))}</div>'
        code += "</div>"
    _html(code + "</div>")


def barre(part):
    """Petite barre horizontale sous un nombre (part entre 0 et 1), alignée à droite comme le nombre."""
    return f'<div class="ac-barre-fond"><div class="ac-barre" style="width:{max(0, min(1, part)) * 100:.1f}%"></div></div>'


def puce(couleur, hachure=False):
    """Carré de couleur pour une légende ; hachuré pour « Impact of revisions »."""
    fond = (f"repeating-linear-gradient(135deg, {couleur} 0 3px, color-mix(in srgb, {couleur} 55%, white) 3px 5px)"
            if hachure else couleur)
    return f'<span class="ac-puce" style="background:{fond}"></span>'


def fiche(champs, attenue=False):
    """champs : liste de (nom, valeur). Une valeur vide est écrite « not available »."""
    code = f'<div class="ac-fiche{" ac-attenue" if attenue else ""}">'
    for nom, valeur in champs:
        texte = "not available" if valeur in (None, "") else str(valeur)
        code += (f'<div><div class="ac-fiche-nom">{escape(nom)}</div>'
                 f'<div class="ac-fiche-valeur">{escape(texte)}</div></div>')
    _html(code + "</div>")


def note(texte_html):
    """Encadré discret pour les réserves. Le texte peut contenir <b>."""
    _html(f'<div class="ac-note">{texte_html}</div>')


def petit(texte):
    _html(f'<div class="ac-petit">{escape(texte)}</div>')


def lien_page(texte, page, params=None, conteneur=None):
    """A link to another page of the app that switches page without reloading the app (st.page_link), with the
    query of the page (series?id=...); falls back to an HTML link on an older Streamlit (14.12.2026)."""
    c = conteneur or st
    try:
        c.page_link(f"vues/{page}.py", label=texte, query_params=params or None)
    except TypeError:
        from urllib.parse import urlencode
        adresse = page + ("?" + urlencode(params) if params else "")
        c.markdown(f'<a href="{escape(adresse, quote=True)}" target="_self">{escape(texte)}</a>', unsafe_allow_html=True)


def rangees_alertes(lignes):
    """Alerts as rows: badge (HTML), series (a link to its page when it has one, else text), checks, detail.
    lignes: list of dicts {badge, nom, code, page, params, checks, detail}. A row is clickable: Daniel Hopp's feedback of
    14.12.2026 (an alert takes you to the series' history)."""
    _html('<div class="ac-rangee-tete"><span>Priority</span><span>Series</span><span>What was seen</span></div>')
    for r in lignes:
        c1, c2, c3 = st.columns([1.35, 2.3, 4.6], vertical_alignment="top", gap="small")
        c1.markdown(r["badge"], unsafe_allow_html=True)
        if r.get("page"):
            lien_page(r["nom"], r["page"], r.get("params"), c2)
        else:
            c2.markdown(f"<span class='ac-rangee-nom'>{escape(r['nom'])}</span>", unsafe_allow_html=True)
        c2.markdown(f"<span class='ac-petit'>{escape(r['code'])}</span>", unsafe_allow_html=True)
        c3.markdown(f"<b>{escape(r['checks'])}</b><br><span class='ac-petit'>{escape(r['detail'])}</span>",
                    unsafe_allow_html=True)
        _html('<div class="ac-rangee-trait"></div>')


def lien(texte, adresse):
    """Lien isolé vers une autre page de l'application (même onglet du navigateur).

    Sur la page publique (navigateur, stlite), un lien HTML recharge toute l'application : st.page_link change de page
    sans rechargement (14.12.2026)."""
    import sys
    if sys.platform == "emscripten" or (ICI / ".site").exists():
        from urllib.parse import parse_qsl
        page, _, requete = adresse.partition("?")
        try:  # query_params exists from Streamlit 1.5x (stlite 1.65); an older local Streamlit falls back to the HTML link
            st.page_link(f"vues/{page}.py", label=f"{texte} \u2192", query_params=dict(parse_qsl(requete)) or None)
            return
        except TypeError:
            pass
    _html(f'<div class="ac-lien"><a href="{escape(adresse, quote=True)}" target="_self">{escape(texte)} &rarr;</a></div>')


def liens_externes(liens):
    """Liens vers des sites extérieurs (nouvel onglet). liens : liste de (texte, adresse) ; adresse vide = ignoré."""
    code = "".join(f'<div class="ac-lien"><a href="{escape(adresse, quote=True)}" target="_blank" rel="noopener noreferrer">'
                   f'{escape(texte)} &#8599;</a></div>' for texte, adresse in liens if adresse)
    if code:
        _html(code)


def etat_lateral(titre, lignes):
    """Pied de la barre latérale : liste de (libellé, valeur)."""
    code = f'<div class="ac-etat"><div class="ac-etat-titre">{escape(titre)}</div>'
    for nom, valeur in lignes:
        code += f'<div class="ac-etat-ligne"><span>{escape(nom)}</span><span>{escape(str(valeur))}</span></div>'
    _html(code + "</div>")


def habiller_graphique(fig, hauteur, legende=True, marge_haut=36):
    """Mise en page commune des graphiques Plotly."""
    fig.update_layout(
        height=hauteur, margin=dict(l=8, r=8, t=marge_haut, b=8), hovermode="x unified", separators=". ",
        showlegend=legende, font=dict(size=13),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title_text=""),
        hoverlabel=dict(namelength=-1), bargap=0.25,
    )
    fig.update_layout(legend_traceorder="normal")
    fig.update_xaxes(showgrid=False, ticks="outside", ticklen=4, tickcolor="rgba(128,128,128,0.35)",
                     linecolor="rgba(128,128,128,0.35)", showline=True)
    fig.update_yaxes(gridcolor="rgba(128,128,128,0.16)", zerolinecolor="rgba(128,128,128,0.55)", zerolinewidth=1)
    return fig
