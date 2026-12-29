"""Alerte dès qu'une série de la collecte est en panne (ajouté le 21.12.2026, après 3 jours de pannes FRED/OMC
vues seulement dans logs/collecte.log).

Lancé à la fin de chaque passage de collecter.py (9h30, 13h30, 21h30), ou à la main :
    python3 alerte_pannes.py            # calcule l'état, écrit ALERTE_COLLECTE.md, notifie si panne
    python3 alerte_pannes.py --test     # envoie une notification de test, sans rien écrire

Une série est « en panne » si son dernier essai du jour est un échec, une réponse vide ou une série
raccourcie (statut « suspecte » : elle s'arrête plus tôt que la version enregistrée, qui reste en vigueur). On donne pour chacune la
date de son dernier succès, donc depuis quand elle est en panne. Si aucune collecte n'a eu lieu aujourd'hui après
13h30, c'est aussi une panne (Mac éteint, réseau absent, script planté).

Ce que fait l'alerte, à chaque passage où il y a au moins une panne :
1. notification macOS (Centre de notifications) ;
2. fenêtre à fermer à la main quand une série entre en panne (pas à chaque passage, pour ne pas lasser) ;
3. fichier ALERTE_COLLECTE.md dans ce dossier (effacé dès que tout refonctionne) ;
4. bloc « ALERTE » en tête de la sortie du passage dans logs/collecte.log ;
5. bloc en tête du rapport hebdomadaire (rapport_controle.py appelle etat_pannes()).
Aucune donnée n'est envoyée hors du Mac.
"""
import argparse
import csv
import datetime as dt
import json
import os
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
JOURNAL = os.path.join(ICI, "archive", "journal.csv")
FICHIER = os.path.join(ICI, "ALERTE_COLLECTE.md")
ETAT = os.path.join(ICI, "logs", "alerte_etat.json")  # séries déjà signalées par une fenêtre
SUCCES = ("ok", "inchangée", "modifiée")
PANNE = ("échec", "vide", "suspecte")  # suspecte : série raccourcie, pas utilisée (22.12.2026)


def etat_pannes(aujourd_hui=None, journal=JOURNAL, heure=None):
    """Renvoie (pannes, collecte_absente). pannes : liste de dicts serie, methode, detail, dernier_succes, jours."""
    aujourd_hui = aujourd_hui or dt.date.today().isoformat()
    heure = heure if heure is not None else dt.datetime.now().strftime("%H:%M")
    lignes = []
    if os.path.exists(journal):
        with open(journal, encoding="utf-8") as f:
            lignes = [r for r in csv.DictReader(f, delimiter=";")]
    dernier_succes, dernier_jour = {}, {}
    for r in lignes:
        if r["statut"] in SUCCES:
            dernier_succes[r["serie"]] = max(dernier_succes.get(r["serie"], ""), r["date"])
        if r["date"] == aujourd_hui:
            dernier_jour[r["serie"]] = r  # le journal est dans l'ordre : le dernier essai du jour gagne
    pannes = []
    for sid, r in sorted(dernier_jour.items()):
        if r["statut"] in PANNE:
            ds = dernier_succes.get(sid, "")
            jours = (dt.date.fromisoformat(aujourd_hui) - dt.date.fromisoformat(ds)).days if ds else None
            pannes.append({"serie": sid, "methode": r["methode"], "statut": r["statut"], "detail": r["detail"][:160], "dernier_succes": ds or "jamais", "jours": jours})
    absente = not dernier_jour and heure >= "13:30"
    return pannes, absente


def texte_alerte(pannes, absente, aujourd_hui):
    if absente:
        return [f"Aucune collecte enregistrée le {aujourd_hui} (Mac éteint, réseau absent ou script planté ?) : voir logs/collecte.log."]
    out = []
    for p in pannes:
        depuis = f"dernier succès le {p['dernier_succes']}" + (f", soit {p['jours']} jour(s)" if p["jours"] else "")
        quoi = "SÉRIE RACCOURCIE, à vérifier à la source (si c'est voulu : collecter.py --accepter), " if p.get("statut") == "suspecte" else ""
        out.append(f"{p['serie']} ({p['methode']}) : {quoi}{depuis} — {p['detail']}")
    return out


def notifier(titre, message, fenetre=False):
    """Notification macOS ; fenêtre à fermer à la main si fenetre=True (lancée sans attendre). Silencieux hors macOS."""
    def q(s):
        return '"' + s.replace("\\", "\\\\").replace('"', "'") + '"'
    try:
        subprocess.run(["osascript", "-e", f"display notification {q(message[:230])} with title {q(titre)} sound name \"Basso\""],
                       timeout=20, check=False, capture_output=True)
        if fenetre:
            subprocess.Popen(["osascript", "-e", f"display alert {q(titre)} message {q(message[:900])} as critical giving up after 86400"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def _etat_lire(etat):
    try:
        return json.load(open(etat, encoding="utf-8")) if os.path.exists(etat) else {}
    except ValueError:
        return {}


def signaler(nom, titre, lignes, etat=ETAT, dossier=ICI, envoyer=True):
    """Alerte d'un autre traitement (cibles du DFM, mise à jour du mardi...), même canal que la collecte : bloc ALERTE
    dans la sortie, fichier ALERTE_<nom>.md dans ce dossier, notification à chaque appel, fenêtre si l'alerte est
    nouvelle (pas déjà signalée depuis le dernier retour à la normale). lever(nom) efface l'alerte."""
    maintenant = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(os.path.join(dossier, f"ALERTE_{nom}.md"), "w", encoding="utf-8") as f:
        f.write(f"# ALERTE – {titre}\n\nÉtat au {maintenant} (effacé dès que le traitement réussit).\n\n")
        f.write("\n".join(f"- {x}" for x in lignes) + "\n")
    print("!" * 100)
    print(f"!!! ALERTE {maintenant} — {titre}")
    for x in lignes:
        print(f"!!!   {x}")
    print("!" * 100)
    deja = _etat_lire(etat)
    cle = f"__{nom}__"
    if envoyer:
        notifier(titre, "; ".join(lignes)[:180] + f" Détails : collecte_entrees/ALERTE_{nom}.md", fenetre=cle not in deja)
    deja.setdefault(cle, maintenant)
    os.makedirs(os.path.dirname(etat), exist_ok=True)
    json.dump(deja, open(etat, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def lever(nom, etat=ETAT, dossier=ICI):
    p = os.path.join(dossier, f"ALERTE_{nom}.md")
    if os.path.exists(p):
        os.remove(p)
        print(f"Alerte « {nom} » levée (ALERTE_{nom}.md effacé).")
    deja = _etat_lire(etat)
    if deja.pop(f"__{nom}__", None) is not None:
        json.dump(deja, open(etat, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def alerter(aujourd_hui=None, heure=None, journal=JOURNAL, fichier=FICHIER, etat=ETAT, envoyer=True):
    """Calcule l'état, met à jour le fichier d'alerte, notifie. Renvoie le nombre de pannes (collecte absente = 1)."""
    aujourd_hui = aujourd_hui or dt.date.today().isoformat()
    pannes, absente = etat_pannes(aujourd_hui, journal, heure)
    n = 1 if absente else len(pannes)
    deja = _etat_lire(etat)
    autres = {k: v for k, v in deja.items() if k.startswith("__") and k != "__collecte_absente__"}  # alertes de signaler()
    if not n:
        if os.path.exists(fichier):
            os.remove(fichier)
            print("Alerte levée : toutes les séries collectées aujourd'hui ont réussi (ALERTE_COLLECTE.md effacé).")
        if deja != autres:
            os.makedirs(os.path.dirname(etat), exist_ok=True)
            json.dump(autres, open(etat, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        return 0
    lignes = texte_alerte(pannes, absente, aujourd_hui)
    maintenant = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    titre = "Collecte CNUCED : collecte absente" if absente else f"Collecte CNUCED : {n} série(s) en panne"
    with open(fichier, "w", encoding="utf-8") as f:
        f.write(f"# ALERTE – {titre}\n\nÉtat au {maintenant} (mis à jour à chaque passage, effacé dès que tout refonctionne).\n\n")
        f.write("\n".join(f"- {x}" for x in lignes) + "\n\n")
        f.write("Les dernières versions valides restent dans l'archive ; aucune série n'est remplacée par une autre.\n")
    print("!" * 100)
    print(f"!!! ALERTE {maintenant} — {titre}")
    for x in lignes:
        print(f"!!!   {x}")
    print("!" * 100)
    cles = ["__collecte_absente__"] if absente else [p["serie"] for p in pannes]
    nouvelles = [c for c in cles if c not in deja]
    if envoyer:
        court = "Collecte du jour absente." if absente else ", ".join(sorted({p["methode"].upper() for p in pannes})) + " : " + \
            "; ".join(p["serie"] for p in pannes)
        notifier(titre, court + " Détails : collecte_entrees/ALERTE_COLLECTE.md", fenetre=bool(nouvelles))
    os.makedirs(os.path.dirname(etat), exist_ok=True)
    json.dump({**autres, **{c: deja.get(c, maintenant) for c in cles}}, open(etat, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return n


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true", help="envoie une notification et une fenêtre de test, sans rien écrire")
    a = ap.parse_args()
    if a.test:
        ok = notifier("Collecte CNUCED : test de l'alerte", "Ceci est un test. Une vraie alerte donnerait ici les séries en panne.", fenetre=True)
        sys.exit(0 if ok else 1)
    alerter()
