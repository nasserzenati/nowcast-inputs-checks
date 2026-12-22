"""Télécharge depuis ALFRED (Fed de Saint-Louis) tout l'historique des versions des séries FRED.

ALFRED garde chaque valeur publiée avec sa période de validité : du jour où elle a été publiée
(realtime_start) au jour où une nouvelle publication l'a remplacée (realtime_end). C'est le même
principe que notre base de versions, mais sur des années.

Usage (dans le Terminal, il faut internet) :
    cd ~/Desktop/CNUCED_TM/collecte_entrees
    python3 alfred/telecharger_alfred.py                 # les séries FRED du catalogue
    python3 alfred/telecharger_alfred.py INDPRO BOPTEXP  # en plus, d'autres codes FRED

La clé est lue dans collecte_entrees/.cle_fred (ou la variable FRED_API_KEY). Elle n'est jamais affichée
ni écrite ailleurs. Sorties, dans alfred/donnees/ :
  <code>_versions.csv   : code; periode; valeur; debut_validite; fin_validite (vide = toujours en vigueur)
  <code>_dates.csv      : toutes les dates de publication (vintage dates) de la série
  <code>_infos.json     : titre, unités, fréquence, ajustement saisonnier, dernière mise à jour
Le script peut être relancé : il réécrit les fichiers de la série.
"""
import json
import os
import sys
import time

import pandas as pd
import requests

ICI = os.path.dirname(os.path.abspath(__file__))
COLLECTE = os.path.dirname(ICI)
SORTIE = os.path.join(ICI, "donnees")
API = "https://api.stlouisfed.org/fred/"
PAUSE = 0.6  # ALFRED accepte 120 requêtes par minute


def cle():
    k = os.environ.get("FRED_API_KEY", "").strip()
    if not k:
        with open(os.path.join(COLLECTE, ".cle_fred"), encoding="utf-8") as f:
            k = f.read().strip()
    if len(k) != 32:
        sys.exit("Clé FRED introuvable ou invalide (attendu : 32 caractères dans collecte_entrees/.cle_fred).")
    return k


def appel(chemin, params, k):
    """Un appel à l'API, avec 3 essais. Les messages d'erreur ne contiennent jamais la clé."""
    p = dict(params, api_key=k, file_type="json")
    for essai in range(3):
        try:
            r = requests.get(API + chemin, params=p, timeout=(20, 120))
            if r.status_code == 200:
                time.sleep(PAUSE)
                return r.json()
            msg = f"HTTP {r.status_code}"
            try:
                msg += " : " + r.json().get("error_message", "")[:200]
            except ValueError:
                pass
        except requests.RequestException as e:
            msg = type(e).__name__  # pas str(e) : il contiendrait l'adresse, donc la clé
        print(f"    essai {essai + 1} échoué ({msg})")
        time.sleep(3 * (essai + 1))
    raise RuntimeError(f"{chemin} : échec après 3 essais ({msg})")


def telecharger(code, k):
    infos = appel("series", {"series_id": code}, k)["seriess"][0]
    dates = []
    offset = 0
    while True:
        rep = appel("series/vintagedates", {"series_id": code, "limit": 10000, "offset": offset}, k)
        dates += rep["vintage_dates"]
        offset += len(rep["vintage_dates"])
        if offset >= rep["count"] or not rep["vintage_dates"]:
            break
    obs = []
    offset = 0
    while True:
        rep = appel("series/observations", {"series_id": code, "realtime_start": "1776-07-04",
                                            "realtime_end": "9999-12-31", "limit": 100000, "offset": offset}, k)
        obs += rep["observations"]
        offset += len(rep["observations"])
        if offset >= rep["count"] or not rep["observations"]:
            break
    d = pd.DataFrame(obs)
    v = pd.DataFrame({
        "code": code,
        "periode": d["date"].str[:7] if infos["frequency_short"] in ("M", "Q", "A") else d["date"],
        "valeur": pd.to_numeric(d["value"], errors="coerce"),  # ALFRED écrit "." pour une valeur absente
        "debut_validite": d["realtime_start"],
        "fin_validite": d["realtime_end"].where(d["realtime_end"] != "9999-12-31", ""),
    })
    if infos["frequency_short"] == "Q":
        m = pd.to_numeric(d["date"].str[5:7])
        v["periode"] = d["date"].str[:4] + "-Q" + ((m - 1) // 3 + 1).astype(str)
    v = v.sort_values(["periode", "debut_validite"]).reset_index(drop=True)
    os.makedirs(SORTIE, exist_ok=True)
    v.to_csv(os.path.join(SORTIE, f"{code}_versions.csv"), sep=";", index=False)
    pd.DataFrame({"date_publication": dates}).to_csv(os.path.join(SORTIE, f"{code}_dates.csv"), sep=";", index=False)
    garder = ["id", "title", "frequency", "units", "seasonal_adjustment", "observation_start",
              "observation_end", "last_updated", "notes"]
    with open(os.path.join(SORTIE, f"{code}_infos.json"), "w", encoding="utf-8") as f:
        json.dump({c: infos.get(c) for c in garder}, f, ensure_ascii=False, indent=1)
    return len(v), len(dates), v.periode.nunique(), (dates[0] if dates else ""), (dates[-1] if dates else "")


def main():
    k = cle()
    cat = pd.read_csv(os.path.join(COLLECTE, "catalogue_series.csv"), sep=";", dtype=str, keep_default_na=False)
    codes = list(cat.loc[cat.method == "fred", "code"]) + [c.strip().upper() for c in sys.argv[1:]]
    codes = list(dict.fromkeys(codes))
    print(f"{len(codes)} séries : {', '.join(codes)}")
    bilan = []
    for code in codes:
        print(f"- {code} ...")
        try:
            n, nd, np_, d0, d1 = telecharger(code, k)
            print(f"    {n} valeurs datées, {np_} périodes, {nd} publications du {d0} au {d1}")
            bilan.append((code, "ok", n, nd, d0, d1))
        except Exception as e:  # noqa: BLE001 — on continue avec les autres séries
            print(f"    ÉCHEC : {e}")
            bilan.append((code, "échec", 0, 0, "", ""))
    pd.DataFrame(bilan, columns=["code", "statut", "valeurs", "publications", "premiere", "derniere"]).to_csv(
        os.path.join(SORTIE, "bilan_telechargement.csv"), sep=";", index=False)
    print("Fichiers dans alfred/donnees/")


if __name__ == "__main__":
    main()
