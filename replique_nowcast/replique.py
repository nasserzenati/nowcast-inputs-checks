"""Réplique publique du nowcast de la CNUCED (commerce mondial de marchandises en valeur), avec nowcast_lstm.

Usage (environnement conda « nowcast ») :
    cd ~/Desktop/CNUCED_TM
    python replique_nowcast/replique.py                       # données en vigueur le 2026-11-10
    python replique_nowcast/replique.py --date 2026-11-03 --n_models 10

Ce que fait le script, en suivant le code public de la CNUCED (dépôt nowcast_data_update, src/transform_data.r) :
1. Cible : exportations mondiales de marchandises (OMC, trimestrielles, « Merchandise exports, World »), désaisonnalisées,
   en croissance trimestrielle. C'est la cible « x_world » du catalogue public de la CNUCED.
2. Variables : les séries cochées « values » dans la liste officielle (Metadata) en vigueur à la date, telles que notre
   collecte les connaissait ce jour-là (base_versions.csv). Les séries muettes chez la CNUCED (pas une contribution depuis
   juin : séries de remplacement, EZ19, Thaïlande) sont écartées, sauf avec --garder_muettes.
3. Désaisonnalisation des séries brutes : la CNUCED utilise X-13 (paquet R « seasonal ») ; ici, STL (statsmodels), une
   approximation. Transformation : growthr = x(t) / x(t-1) - 1 ; 50_chg = variation de (x / 2 + 50), divisée par 100.
4. Modèle : nowcast_lstm (Hopp, 2024), entraîné sur toutes les périodes dont la cible est connue, puis nowcast des
   trimestres suivants avec les données disponibles à la date.
Sorties dans replique_nowcast/resultats/ : donnees_<date>.csv (les données exactes données au modèle) et
nowcast_<date>.csv (nowcast de la réplique et nowcast publié par la CNUCED la même semaine).
Les hyperparamètres de la CNUCED ne sont pas publics : ceux du script sont des valeurs de départ, notées dans la sortie.
"""
import argparse
import glob
import os
import sys

import numpy as np
import pandas as pd
import torch
from statsmodels.tsa.seasonal import STL

from nowcast_lstm.LSTM import LSTM

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
COLLECTE = os.path.join(RACINE, "collecte_entrees")
ARCHIVE = os.path.join(RACINE, "nowcasts_unctad_archive")
SORTIE = os.path.join(ICI, "resultats")
CIBLE_ID = "merchandise_exports_world"
COLONNE_META = {"merch_val": "values", "merch_vol": "volumes", "serv": "services"}


def periode_vers_date(p):
    if "Q" in p:
        return pd.Timestamp(int(p[:4]), 3 * int(p[-1]), 1)  # fin de trimestre, comme la CNUCED
    return pd.Timestamp(p + "-01")


def desaisonnaliser(s, periode):
    """STL robuste, multiplicative (en log) quand la série est toujours positive."""
    s = s.dropna()
    if len(s) < 2 * periode + 1:
        return s
    positive = (s > 0).all()
    y = np.log(s) if positive else s
    res = STL(y.to_numpy(), period=periode, robust=True).fit()
    adj = y.to_numpy() - res.seasonal
    return pd.Series(np.exp(adj) if positive else adj, index=s.index)


_CACHE_X13 = {}
_SCRIPT_R = r"""
args <- commandArgs(TRUE)
suppressMessages(library(seasonal))
d <- read.csv(args[1])
y <- ts(d$v, start = c(as.integer(args[3]), as.integer(args[4])), frequency = as.integer(args[2]))
m <- tryCatch(seas(y), error = function(e) NULL)
out <- if (is.null(m)) rep(NA, length(y)) else as.numeric(final(m))
write.csv(data.frame(v = out), args[5], row.names = FALSE)
"""


def desaisonnaliser_x13(s, periode):
    """X-13ARIMA-SEATS avec les réglages par défaut de seas() (paquet R seasonal, comme la CNUCED). Rscript requis ;
    si R ou seasonal manque, ou si X-13 échoue sur la série, on revient à STL (avec un message)."""
    import subprocess
    import tempfile
    s = s.dropna()
    if len(s) < 3 * periode:
        return s
    debut = s.index[0]
    cle = (periode, debut, tuple(np.round(s.to_numpy(), 10)))
    if cle in _CACHE_X13:
        return pd.Series(_CACHE_X13[cle], index=s.index)
    sous_periode = debut.month if periode == 12 else (debut.month - 1) // 3 + 1
    with tempfile.TemporaryDirectory() as tmp:
        ent, sor, scr = (os.path.join(tmp, n) for n in ("in.csv", "out.csv", "x13.R"))
        pd.DataFrame({"v": s.to_numpy()}).to_csv(ent, index=False)
        open(scr, "w").write(_SCRIPT_R)
        try:
            subprocess.run(["Rscript", scr, ent, str(periode), str(debut.year), str(sous_periode), sor],
                           check=True, capture_output=True, text=True, timeout=120)
            v = pd.read_csv(sor)["v"].to_numpy(dtype=float)
        except (OSError, subprocess.SubprocessError) as e:
            print(f"X-13 indisponible ({type(e).__name__}) : STL utilisé à la place")
            return desaisonnaliser(s, periode)
    if np.isnan(v).all():
        print("X-13 a échoué sur une série : STL utilisé à la place")
        return desaisonnaliser(s, periode)
    _CACHE_X13[cle] = v
    return pd.Series(v, index=s.index)


def transformer(s, tr):
    if tr == "50_chg":
        return (s / 2 + 50).diff() / 100
    return s / s.shift(1) - 1


TYPES_ERREURS = ("echelle", "signe", "figee", "revision")


def injecter(s, typ, tr, k_revision=3.0):
    """Injecte une erreur dans la série brute (niveaux, triée), sur ses dernières périodes. Renvoie la série modifiée.
    echelle  : dernière valeur x10 (erreur d'unité)
    signe    : la dernière variation change de signe (x_t -> 2 x_(t-1) - x_t ; vaut pour une croissance comme pour une différence)
    figee    : les 3 dernières valeurs recopient la valeur d'avant (série qui ne bouge plus)
    revision : la dernière variation est décalée de k écarts robustes (médiane/MAD) de la série"""
    s = s.dropna().astype(float).copy()
    if len(s) < 5:
        return s
    v = np.array(s.to_numpy(), dtype=float, copy=True)  # copie modifiable (pandas 3 renvoie une vue en lecture seule)
    if typ == "echelle":
        v[-1] = v[-1] * 10
    elif typ == "signe":
        v[-1] = 2 * v[-2] - v[-1]
    elif typ == "figee":
        v[-3:] = v[-4]
    elif typ == "revision":
        if tr == "50_chg":
            d = np.diff(v[:-1])
            sc = 1.4826 * np.median(np.abs(d - np.median(d)))
            v[-1] = v[-1] + k_revision * sc
        else:
            g = v[1:-1] / v[:-2] - 1
            sc = 1.4826 * np.median(np.abs(g - np.median(g)))
            v[-1] = v[-2] * (v[-1] / v[-2] + k_revision * sc)
    else:
        raise ValueError(f"type d'erreur inconnu : {typ}")
    return pd.Series(v, index=s.index)


def parser():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="2026-11-10", help="données en vigueur ce jour-là (date d'une publication CNUCED)")
    ap.add_argument("--nowcast", default="merch_val", choices=["merch_val"], help="seul merch_val a une cible publique ici")
    ap.add_argument("--n_models", type=int, default=10)
    ap.add_argument("--episodes", type=int, default=100)
    ap.add_argument("--n_timesteps", type=int, default=12)
    ap.add_argument("--remplissage", default="mean", choices=["mean", "ARMA"], help="bords irréguliers : moyenne ou ARMA")
    ap.add_argument("--graine", type=int, default=1)
    ap.add_argument("--garder_muettes", action="store_true")
    ap.add_argument("--deconnecter", default="", help="ids séparés par des virgules, ou « cpb_singapour » : séries "
                    "rendues muettes à partir de --depuis, pour simuler une série déconnectée (erreur injectée)")
    ap.add_argument("--depuis", default="2026-04", help="première période effacée pour les séries déconnectées (AAAA-MM)")
    ap.add_argument("--injecter", default="", help="erreur injectée « type:id » (type = echelle, signe, figee, revision)")
    ap.add_argument("--k_revision", type=float, default=3.0, help="taille de la révision injectée, en écarts robustes")
    ap.add_argument("--fichier", default="", help="chemin du fichier de résultat (sinon nom automatique dans resultats/)")
    ap.add_argument("--desaison", default="x13", choices=["stl", "x13"],  # x13 par défaut depuis le 19.11.2026
                    help="désaisonnalisation des séries brutes : stl (Python) ou x13 (R seasonal, comme la CNUCED)")
    return ap


def construire(a):
    """Données du modèle (variables transformées + cible) en vigueur à a.date, avec l'éventuelle erreur injectée."""
    base_toute = pd.read_csv(os.path.join(COLLECTE, "base_versions.csv"), sep=";", dtype=str, keep_default_na=False)
    base_toute["valeur"] = pd.to_numeric(base_toute["valeur"], errors="coerce")
    en_vigueur = lambda b, d: b[(b.debut_validite <= d) & ((b.fin_validite == "") | (b.fin_validite > d))]
    base = en_vigueur(base_toute, a.date)

    # Trimestres que la CNUCED nowcaste à cette date : la cible doit être connue jusqu'au trimestre d'avant.
    # Avant le 10.11.2026, notre collecte prenait l'OMC chez DBnomics, en retard d'au moins un trimestre : on complète
    # alors la cible avec sa version actuelle (léger avantage pour la réplique : révisions postérieures incluses).
    co = pd.read_csv(os.path.join(ARCHIVE, "derived", "contributions_long.csv"))
    pub = co[(co.vintage == a.date) & (co.week == a.date) & (co.nowcast == a.nowcast)].groupby("target")["nowcast_pct"].first()
    complement = ""
    if len(pub):
        premier = min(pub.index)
        y, q = int(premier[:4]), int(premier[-1])
        avant = f"{y - 1}-Q4" if q == 1 else f"{y}-Q{q - 1}"
        connus = set(base.loc[base.id == CIBLE_ID, "periode"])
        if avant not in connus:
            actuelle = en_vigueur(base_toute, "9999-12-31")
            ajout = actuelle[(actuelle.id == CIBLE_ID) & (~actuelle.periode.isin(connus)) & (actuelle.periode <= avant)]
            base = pd.concat([base, ajout])
            complement = f"cible complétée avec la version actuelle pour {', '.join(sorted(ajout.periode))}"
        base = base[~((base.id == CIBLE_ID) & (base.periode > avant))]
    cat = pd.read_csv(os.path.join(COLLECTE, "catalogue_series.csv"), sep=";", dtype=str, keep_default_na=False)
    cor = pd.read_csv(os.path.join(COLLECTE, "correspondance_series_cnuced.csv"), sep=";", dtype=str).set_index("id")
    audits = sorted(glob.glob(os.path.join(COLLECTE, "audit_series_*.csv")))
    muettes = set()
    if audits and not a.garder_muettes:
        aud = pd.read_csv(audits[-1], sep=";").set_index("id")
        muettes = set(aud.index[aud["statut_detail"].astype(str).str.contains("silencieuse")])

    metas = sorted(f for f in glob.glob(os.path.join(ARCHIVE, "metadata", "*_input_series.csv"))
                   if os.path.basename(f)[:10] <= a.date)
    meta = pd.read_csv(metas[-1], sep=";")
    cle = cat.grouping + " - " + cat.series
    ids_meta = set(cat.loc[cle.isin(meta.loc[meta[COLONNE_META[a.nowcast]] == 1].pipe(lambda m: m.grouping + " - " + m.series)), "id"])
    variables = sorted(ids_meta - muettes - {CIBLE_ID})

    deco = set()
    if a.deconnecter:
        for x in a.deconnecter.split(","):
            if x == "cpb_singapour":
                deco |= {i for i in variables if cat.set_index("id").at[i, "method"] in ("cpb", "singstat")}
            elif x:
                deco.add(x.strip())

    inj_type, inj_id = (a.injecter.split(":", 1) + [""])[:2] if a.injecter else ("", "")
    if a.injecter and (inj_type not in TYPES_ERREURS or inj_id not in variables):
        print(f"Injection impossible : type « {inj_type} » ou série « {inj_id} » absente des variables du modèle")
        sys.exit(2)

    def serie(sid):
        s = base[base.id == sid].set_index("periode")["valeur"]
        s.index = s.index.map(periode_vers_date)
        for p, v in getattr(a, "remplacements", {}).get(sid, {}).items():  # valeurs remplacées (score d'influence)
            s.loc[periode_vers_date(p)] = v
        s = s.sort_index()
        if sid in deco:
            s = s[s.index < pd.Timestamp(a.depuis + "-01")]
        if sid == inj_id:
            tr = cor.at[sid, "transformation_cnuced"] if sid in cor.index else "growthr"
            s = injecter(s, inj_type, tr, a.k_revision)
        return s

    def preparer(sid):
        s = serie(sid)
        trimestrielle = sid in set(base.loc[base.periode.str.contains("Q"), "id"])
        cvs = cor.at[sid, "cvs_a_la_source"] if sid in cor.index else "y"
        if cvs == "n":
            per_ = 4 if trimestrielle else 12
            s = desaisonnaliser_x13(s, per_) if getattr(a, "desaison", "stl") == "x13" else desaisonnaliser(s, per_)
        tr = cor.at[sid, "transformation_cnuced"] if sid in cor.index else "growthr"
        return transformer(s, tr)  # sur la série elle-même : pas de 1 trimestre pour une série trimestrielle

    cible = preparer(CIBLE_ID).rename("target")
    dernier_trimestre = cible.dropna().index.max()
    fin = dernier_trimestre + pd.DateOffset(months=6)  # les deux trimestres suivants
    grille = pd.DataFrame({"date": pd.date_range("2002-01-01", fin, freq="MS")}).set_index("date")
    colonnes = {sid: preparer(sid) for sid in variables}
    data = grille.join(pd.DataFrame(colonnes)).join(cible)
    data = data[data.index >= "2005-01-01"].reset_index()  # la cible commence en 2005
    return {"data": data, "dernier_trimestre": dernier_trimestre, "pub": pub, "variables": variables, "complement": complement, "deco": deco, "ids_meta": ids_meta, "muettes": muettes, "inj_type": inj_type, "inj_id": inj_id}


def main():
    a = parser().parse_args()
    torch.manual_seed(a.graine)
    np.random.seed(a.graine)
    d = construire(a)
    data, dernier_trimestre, pub, variables, complement, deco, ids_meta, muettes, inj_type, inj_id = (d[k] for k in ("data", "dernier_trimestre", "pub", "variables", "complement", "deco", "ids_meta", "muettes", "inj_type", "inj_id"))
    os.makedirs(SORTIE, exist_ok=True)
    data.to_csv(os.path.join(SORTIE, f"donnees_{a.date}.csv"), sep=";", index=False)

    entrainement = data[data.date <= dernier_trimestre].copy()
    remplissage = "ARMA" if a.remplissage == "ARMA" else np.nanmean
    modele = LSTM(entrainement, "target", n_timesteps=a.n_timesteps, n_models=a.n_models, train_episodes=a.episodes,
                  fill_na_func=np.nanmean, fill_ragged_edges_func=remplissage)
    modele.train(quiet=True)
    pred = modele.predict(data, only_actuals_obs=False)
    pred["date"] = pd.to_datetime(pred["date"])
    trimestres = [dernier_trimestre + pd.DateOffset(months=3), dernier_trimestre + pd.DateOffset(months=6)]

    lignes = []
    for d in trimestres:
        t = f"{d.year}Q{(d.month - 1) // 3 + 1}"
        p = pred.loc[pred.date == d, "predictions"]
        lignes.append({"date_donnees": a.date, "nowcast": a.nowcast, "trimestre": t,
                       "replique_pct": 100 * p.iloc[0] if len(p) else np.nan,
                       "cnuced_publie_pct": pub.get(t, np.nan)})
    res = pd.DataFrame(lignes)
    # qualité dans l'échantillon (indicative, le modèle a vu ces trimestres)
    vus = pred.dropna(subset=["actuals"])
    rmse = 100 * np.sqrt(((vus.predictions - vus.actuals) ** 2).mean())
    params = (f"variables={len(variables)}, muettes_ecartees={len(ids_meta & muettes)}, n_timesteps={a.n_timesteps}, "
              f"n_models={a.n_models}, episodes={a.episodes}, remplissage={a.remplissage}, graine={a.graine}"
              + (f", {complement}" if complement else "")
              + (f", déconnectées depuis {a.depuis} : {len(deco)} séries ({', '.join(sorted(deco))})" if deco else "")
              + (f", erreur injectée {a.injecter}" if a.injecter else "")
              + (", désaisonnalisation X-13" if a.desaison == "x13" else ""))
    res["parametres"] = params
    res["rmse_entrainement_pp"] = rmse
    suffixe = f"_sans_{a.deconnecter.replace(',', '+')}_{a.depuis}" if deco else ""
    if a.desaison == "x13":
        suffixe += "_x13"
    if a.injecter:
        suffixe += f"_err_{inj_type}_{inj_id}"
    res.to_csv(a.fichier or os.path.join(SORTIE, f"nowcast_{a.date}{suffixe}.csv"), sep=";", index=False)
    print(f"Cible connue jusqu'au trimestre se terminant le {dernier_trimestre:%m.%Y} ; {params}")
    print(f"Erreur quadratique moyenne sur l'entraînement : {rmse:.2f} pp (indicative)")
    print(res[["trimestre", "replique_pct", "cnuced_publie_pct"]].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
