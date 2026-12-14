"""Liste les tables SingStat qui parlent d'exportations de marchandises (titre, fréquence, ajustement)."""
import requests
H = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
for kw in ["merchandise exports", "total merchandise exports", "merchandise trade"]:
    u = "https://tablebuilder.singstat.gov.sg/api/table/resourceid"
    try:
        r = requests.get(u, params={"keyword": kw, "searchOption": "all"}, headers=H, timeout=60)
        print(f"\n== recherche « {kw} » : HTTP {r.status_code}")
        recs = r.json().get("Data", {}).get("records", [])
        for x in recs[:40]:
            print(x.get("id"), "|", x.get("title"), "|", x.get("frequency"), "|", x.get("datasetLastUpdated"))
    except Exception as e:
        print(kw, "->", type(e).__name__, str(e)[:200])
