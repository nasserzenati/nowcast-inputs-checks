"""Diagnostic : pourquoi la collecte voit l'OCDE « inchangée » alors que l'OCDE a publié ?

Teste la même série (détail en volume, Allemagne) de 4 façons et affiche la dernière période.
Usage :  python3 diagnostic_oecd_cache.py [id_de_série]      (ne modifie rien)
"""
import csv, io, os, sys, time, hashlib
import requests

ICI = os.path.dirname(os.path.abspath(__file__))
cat = {r["id"]: r for r in csv.DictReader(open(os.path.join(ICI, "catalogue_series.csv"), encoding="utf-8"), delimiter=";")}
cible = cat[sys.argv[1] if len(sys.argv) > 1 else "retail_trade_index_volume_germany"]
pays_cible = cible["code"].split(".", 1)[0]
flow, rest = cible["dataflow"], cible["code"].split(".", 1)[1]
pays = sorted({r["code"].split(".", 1)[0] for r in cat.values()
               if r["method"] == "oecd" and r["dataflow"] == flow and r["code"].split(".", 1)[1] == rest})
groupe = "+".join(pays) + "." + rest
base = f"https://sdmx.oecd.org/public/rest/data/{flow}"
H = {"Accept": "application/vnd.sdmx.data+csv"}

essais = [
    ("1. comme la collecte (groupe, URL identique chaque jour)", f"{base}/{groupe}?startPeriod=2000-01", H),
    ("2. même URL + en-tête « pas de cache »", f"{base}/{groupe}?startPeriod=2000-01",
     {**H, "Cache-Control": "no-cache", "Pragma": "no-cache"}),
    ("3. groupe, début de période différent", f"{base}/{groupe}?startPeriod=2000-02", H),
    ("4. pays seul", f"{base}/{cible['code']}?startPeriod=2000-01", H),
]
print(f"Groupe interrogé par la collecte : {groupe}\n")
for nom, url, h in essais:
    try:
        r = requests.get(url, headers=h, timeout=90)
        rows = [x for x in csv.DictReader(io.StringIO(r.text)) if x.get("REF_AREA") == pays_cible and x.get("OBS_VALUE")]
        last = max(x["TIME_PERIOD"] for x in rows) if rows else "aucune donnée"
        age = r.headers.get("Age", "-"); cache = r.headers.get("X-Cache", r.headers.get("CF-Cache-Status", "-"))
        print(f"{nom}\n   HTTP {r.status_code}, dernière période  : {last}, empreinte {hashlib.sha256(r.content).hexdigest()[:12]}, cache : {cache}, âge : {age}\n")
    except Exception as e:
        print(f"{nom}\n   ERREUR {type(e).__name__}: {str(e)[:80]}\n")
    time.sleep(3)
