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
.ac-indicateurs { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: .9rem; }
.ac-indicateur { border: 1px solid var(--ac-trait); border-radius: 12px; padding: 1rem 1.15rem 1.05rem;
                 background: var(--ac-fond); }
.ac-indicateur-nom { font-size: .72rem; font-weight: 650; letter-spacing: .07em; text-transform: uppercase;
                     color: var(--ac-discret); display: flex; align-items: center; gap: .45rem; }
.ac-indicateur-valeur { font-size: 2.1rem; font-weight: 650; line-height: 1.15; margin-top: .45rem;
                        font-variant-numeric: tabular-nums; letter-spacing: -.01em; }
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
    """cartes : liste de dictionnaires {nom, valeur, detail, ton (facultatif)}."""
    code = '<div class="ac-indicateurs">'
    for c in cartes:
        point = pastille(c["ton"]) if c.get("ton") else ""
        code += (f'<div class="ac-indicateur"><div class="ac-indicateur-nom">{point}{escape(c["nom"])}</div>'
                 f'<div class="ac-indicateur-valeur">{escape(str(c["valeur"]))}</div>'
                 f'<div class="ac-indicateur-detail">{escape(c.get("detail") or "")}</div></div>')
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
