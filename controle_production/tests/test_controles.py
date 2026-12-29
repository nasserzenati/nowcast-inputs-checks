"""Unit tests of the input and output checks on a small synthetic production folder (03.12.2026).

Run from controle_production/:  python3 -m unittest discover -s tests -v
No production data needed: tests/fabrique.py builds a tiny folder with the same layout.
Each test puts one known problem into the synthetic data and checks that the right alert comes out, and that a clean
week gives no alert. The reports and the follow-up state go to temporary folders.
"""
import contextlib, io, os, shutil, sys, tempfile, unittest

import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
sys.path.insert(0, os.path.dirname(ICI))
import fabrique  # noqa: E402
import controle_hebdo as ch  # noqa: E402
import controle_sorties as cs  # noqa: E402
import comparer_sources as cmp  # noqa: E402
import propositions as pr  # noqa: E402
import suivi_alertes as suivi  # noqa: E402
import copie_corrigee  # noqa: E402

S = fabrique.SEMAINES
DERNIERE, AVANT, NOUVEAU = S[-1], S[-2], fabrique.NOUVEAU_MOIS  # NOUVEAU: the week the 2024-12 values arrive


def lancer_entrees(nc, tmp, semaine=DERNIERE, suivi=False, journal=None):
    ch.ICI, ch.ETAT = tmp, os.path.join(tmp, "etat")
    argv = ["controle_hebdo.py", "--nowcasts", nc, "--date", semaine]
    if suivi:
        argv += ["--suivi", "--suivi-dir", os.path.join(tmp, "suivi"), "--journal", journal or os.path.join(tmp, "journal.csv")]
    sys.argv = argv
    with contextlib.redirect_stdout(io.StringIO()):
        ch.main()
    return pd.read_csv(os.path.join(tmp, "rapports", f"alerts_{semaine}.csv"), sep=";", dtype=str, keep_default_na=False)


def lancer_sorties(nc, tmp, semaine=DERNIERE, today=None):
    """With semaine=None: production mode (no --date), with the follow-up in a temporary folder."""
    cs.ICI = tmp
    argv = ["controle_sorties.py", "--source", "production", "--nowcasts", nc]
    argv += ["--date", semaine] if semaine else ["--today", today, "--suivi-dir", os.path.join(tmp, "suivi"),
                                                 "--journal", os.path.join(tmp, "journal.csv")]
    sys.argv = argv
    with contextlib.redirect_stdout(io.StringIO()):
        cs.main()
    nom = semaine or sorted(f for f in os.listdir(os.path.join(tmp, "rapports")) if f.startswith("outputs_alerts_"))[-1][15:25]
    return pd.read_csv(os.path.join(tmp, "rapports", f"outputs_alerts_{nom}_production.csv"), sep=";", dtype=str,
                       keep_default_na=False)


def lancer_production(nc, tmp, today):
    """Input checks as in production: no --date (latest database), follow-up on, in temporary folders."""
    ch.ICI, ch.ETAT = tmp, os.path.join(tmp, "etat")
    sys.argv = ["controle_hebdo.py", "--nowcasts", nc, "--today", today, "--suivi-dir", os.path.join(tmp, "suivi"),
                "--journal", os.path.join(tmp, "journal.csv")]
    with contextlib.redirect_stdout(io.StringIO()):
        ch.main()
    nom = sorted(f for f in os.listdir(os.path.join(tmp, "rapports")) if f.startswith("alerts_"))[-1]
    return pd.read_csv(os.path.join(tmp, "rapports", nom), sep=";", dtype=str, keep_default_na=False)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="test_controles_")
        self.ici, self.etat, self.ici_s = ch.ICI, ch.ETAT, cs.ICI

    def tearDown(self):
        ch.ICI, ch.ETAT, cs.ICI = self.ici, self.etat, self.ici_s
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fabriquer(self, modifier=None):
        return fabrique.fabriquer(self.tmp, modifier)

    def checks(self, al, serie=None):
        return set(al.check if serie is None else al[al.series == serie].check)


def derniere_valeur(d, col):
    return d.index[d[col].notna()][-1]


class Entrees(Base):
    def test_semaines_propres_sans_alerte(self):
        nc = self.fabriquer()
        for s in (NOUVEAU, DERNIERE):
            al = lancer_entrees(nc, self.tmp, s)
            self.assertEqual(len(al), 0, f"{s}: {al.to_string()}")

    def test_erreur_unite(self):
        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                d.loc[derniere_valeur(d, "lvl"), "lvl"] *= 10
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        self.assertIn("possible scale error", self.checks(al, "lvl"))

    def test_valeur_impossible(self):
        def m(s, nom, d):
            if s == NOUVEAU and nom == "database":  # raw only: also covers series without an adjusted version
                d.loc[derniere_valeur(d, "lvl"), "lvl"] = -5.0
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        self.assertIn("impossible value", self.checks(al, "lvl"))
        self.assertNotIn("impossible value", self.checks(al, "bal"))  # balances can be negative

    def test_liste_de_controle(self):
        def m(s, nom, d):  # a change of 3 typical changes: under the alert threshold, first on the checking list
            if s == NOUVEAU and nom in ("database", "database_sa"):
                d.loc[derniere_valeur(d, "lvl"), "lvl"] *= 1.03
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        self.assertNotIn("unusual new value", self.checks(al, "lvl"))
        liste = pd.read_csv(os.path.join(self.tmp, "rapports", f"checklist_{NOUVEAU}.csv"), sep=";")
        self.assertEqual(liste.series.iloc[0], "lvl")
        self.assertTrue(liste.weight.between(0, 100).all() and liste.weight.max() > 0)  # weights from the model output
        with open(os.path.join(self.tmp, "rapports", f"check_{NOUVEAU}.md")) as f:
            self.assertIn("## Checking list", f.read())

    def test_revision_qui_change_le_signe(self):
        def m(s, nom, d):  # 2024-10: +3% in last week's database, revised to -3% this week (typical change about 1%)
            if s in (AVANT, DERNIERE) and nom in ("database", "database_sa"):
                i = d.index[d.date == pd.Timestamp("2024-10-01")][0]
                d.loc[i, "lvl"] = d.loc[i - 1, "lvl"] * (1.03 if s == AVANT else 0.97)
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp)
        x = al[(al.series == "lvl") & (al.check == "sign of change reversed")]
        self.assertIn("2024-10", set(x.month), al.to_string())  # (2024-11 too: its change is measured from 2024-10)

    def test_valeur_inhabituelle(self):
        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                d.loc[derniere_valeur(d, "lvl"), "lvl"] *= 1.3
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        self.assertIn("unusual new value", self.checks(al, "lvl"))

    def test_date_en_double_sans_plantage(self):
        def m(s, nom, d):
            return pd.concat([d, d.iloc[[100]]]).sort_values("date") if s == DERNIERE and nom == "database" else d
        al = lancer_entrees(self.fabriquer(m), self.tmp)
        self.assertIn("duplicated dates", self.checks(al))
        self.assertNotIn("check could not run", self.checks(al))

    def test_serie_vide(self):
        def m(s, nom, d):
            if s == DERNIERE and nom in ("database", "database_sa", "database_tf"):
                d["bal"] = np.nan
            return d
        self.assertIn("series empty", self.checks(lancer_entrees(self.fabriquer(m), self.tmp), "bal"))

    def test_valeur_datee_dans_le_futur(self):
        def m(s, nom, d):
            if s == DERNIERE and nom == "database":
                d = pd.concat([d, pd.DataFrame({"date": [pd.Timestamp("2025-09-01")], "lvl": [150.0]})])
            return d
        self.assertIn("value dated in the future", self.checks(lancer_entrees(self.fabriquer(m), self.tmp), "lvl"))

    def test_base_identique_a_la_semaine_precedente(self):
        nc = self.fabriquer()
        o = os.path.join(nc, "nowcast_data_update", "output")
        shutil.copy(os.path.join(o, f"{AVANT}_database.csv"), os.path.join(o, f"{DERNIERE}_database.csv"))
        self.assertIn("nothing new this week", self.checks(lancer_entrees(nc, self.tmp)))

    def test_cascade_dans_le_rapport(self):
        """In a run: download failures of lvl, bal and qtr (threshold 2 series here) give one line on ALL, counted as 3
        series in the summary; with a "known issue" verdict on lvl, lvl stays apart and bal and qtr are grouped."""
        def m(s, nom, d):
            if s == DERNIERE and nom == "log":
                d.loc[d.code.isin(["lvl", "bal", "qtr"]), "status"] = "Error in download: HTTP 503"
            return d
        avant = (ch.C["cascade_min_series"], ch.C["cascade_min_share"])
        ch.C["cascade_min_series"], ch.C["cascade_min_share"] = 2, 0.5
        try:
            nc = self.fabriquer(m)
            al = lancer_entrees(nc, self.tmp)
            x = al[al.check == "download failure"]
            self.assertEqual((sorted(x.series), set(x.cascade)), (["bal", "lvl", "qtr"], {"yes"}))  # the file: per series
            self.assertIn("HTTP 503", x.detail.iloc[0])
            with open(os.path.join(self.tmp, "rapports", f"check_{DERNIERE}.md")) as f:
                md = f.read()
            self.assertIn("- Download failure: 3 series", md)
            self.assertIn("(ALL: download failure)", md)  # the report: one line
            self.assertNotIn("(lvl)", md)
            j = os.path.join(self.tmp, "journal.csv")
            with open(j, "w") as f:
                f.write(f"date;side;check;target;month;verdict;comment\n{DERNIERE};inputs;download failure;lvl;;known issue;x\n")
            al = lancer_entrees(nc, self.tmp, suivi=True, journal=j)
            x = al[al.check == "download failure"]
            self.assertEqual(dict(zip(x.series, x.cascade)), {"lvl": "", "bal": "yes", "qtr": "yes"})
            with open(os.path.join(self.tmp, "rapports", f"check_{DERNIERE}.md")) as f:
                md = f.read()
            self.assertIn("(lvl)", md)  # the known issue stays apart
            self.assertIn("bal, qtr", md)
        finally:
            ch.C["cascade_min_series"], ch.C["cascade_min_share"] = avant

    def test_cascade_resolue_regroupee(self):
        """Failures of three series one week, resolved the next: the "resolved" lines are grouped too."""
        def m(s, nom, d):
            if s == S[-2] and nom == "log":
                d.loc[d.code.isin(["lvl", "bal", "qtr"]), "status"] = "Error in download: HTTP 503"
            return d
        avant = (ch.C["cascade_min_series"], ch.C["cascade_min_share"])
        ch.C["cascade_min_series"], ch.C["cascade_min_share"] = 2, 0.5
        try:
            nc = self.fabriquer(m)
            a1 = lancer_entrees(nc, self.tmp, S[-2], suivi=True)
            a2 = lancer_entrees(nc, self.tmp, DERNIERE, suivi=True)
            self.assertEqual(list(a1.columns), list(a2.columns))  # same columns every week
            with open(os.path.join(self.tmp, "rapports", f"check_{DERNIERE}.md")) as f:
                md = f.read()
            self.assertIn("| ALL: download failure (bal, lvl, qtr) | download failure |", md)
            self.assertIn("Resolved or closed since the last run (3 alerts)", md)
        finally:
            ch.C["cascade_min_series"], ch.C["cascade_min_share"] = avant

    def test_serie_vide_dans_l_ajuste_seulement_si_le_brut_a_des_valeurs(self):
        def m(s, nom, d):
            if s == DERNIERE and nom in ("database", "database_sa"):
                d["bal"] = np.nan
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp)
        x = al[(al.series == "bal") & (al.check == "series empty")]
        self.assertEqual(x.part.tolist(), [""])  # the raw file only

    def test_log_ancien(self):
        def m(s, nom, d):
            if s == DERNIERE and nom == "log":
                d["status"] = f"Took 0.1 minutes on {S[0]}"
            return d
        self.assertIn("log not from this week", self.checks(lancer_entrees(self.fabriquer(m), self.tmp)))

    def test_serie_absente_du_log(self):
        def m(s, nom, d):
            return d[d.code != "bal"] if s == DERNIERE and nom == "log" else d
        self.assertIn("missing from the log", self.checks(lancer_entrees(self.fabriquer(m), self.tmp), "bal"))

    def test_catalogue_modifie(self):
        nc = self.fabriquer()
        os.makedirs(os.path.join(self.tmp, "etat"))
        cat_p = os.path.join(nc, "nowcast_data_update", "helper", "catalog.csv")
        shutil.copy(cat_p, os.path.join(self.tmp, "etat", "catalogue_reference.csv"))
        cat = pd.read_csv(cat_p)
        cat.loc[cat.code == "lvl", "publication_lag"] = 4
        cat.to_csv(cat_p, index=False)
        self.assertIn("catalogue changed", self.checks(lancer_entrees(nc, self.tmp), "lvl"))

    def test_catalogue_reenregistre_en_nombres_et_champ_retire(self):
        """1 saved as 1.0 (Excel) is not a change; a field removed from the catalogue is reported once."""
        nc = self.fabriquer()
        os.makedirs(os.path.join(self.tmp, "etat"))
        cat_p = os.path.join(nc, "nowcast_data_update", "helper", "catalog.csv")
        shutil.copy(cat_p, os.path.join(self.tmp, "etat", "catalogue_reference.csv"))
        cat = pd.read_csv(cat_p)
        cat["publication_lag"] = cat.publication_lag.astype(float)
        cat.to_csv(cat_p, index=False)
        self.assertNotIn("catalogue changed", self.checks(lancer_entrees(nc, self.tmp)))
        cat.drop(columns=["units"]).to_csv(cat_p, index=False)
        al = lancer_entrees(nc, self.tmp)
        x = al[al.check == "catalogue changed"]
        self.assertEqual(x.series.tolist(), ["ALL"])
        self.assertIn("units", x.detail.iloc[0])
        self.assertTrue(ch.meme_champ("1", 1.0) and ch.meme_champ(np.nan, "") and not ch.meme_champ("m", "q"))
        self.assertFalse(ch.meme_champ("", "m") or ch.meme_champ("m", np.nan))  # a field emptied is a change

    def test_colonne_en_double(self):
        def m(s, nom, d):
            if s == DERNIERE and nom == "database_sa":
                d = pd.concat([d, d[["lvl"]]], axis=1)
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp)
        x = al[al.check == "duplicated column"]
        self.assertEqual((x.series.tolist(), x.part.tolist()), (["lvl"], ["seasonally adjusted"]))

    def test_texte_et_colonne_vide_dans_les_fichiers_ajuste_et_transforme(self):
        def m(s, nom, d):
            if s == DERNIERE and nom == "database_tf":
                d["lvl"] = d["lvl"].astype(object)
                d.loc[derniere_valeur(d, "lvl"), "lvl"] = "n.a."
            if s == DERNIERE and nom == "database_sa":
                d["bal"] = np.nan
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp)
        self.assertIn(("non-numeric value", "transformed"), set(zip(al[al.series == "lvl"].check, al[al.series == "lvl"].part)))
        self.assertIn(("series empty", "seasonally adjusted"), set(zip(al[al.series == "bal"].check, al[al.series == "bal"].part)))

    def test_cascade_regroupee(self):
        """One check on at least half of the inputs (and 5): one line on ALL listing them; not for the checks whose
        alerts feed the corrected copy or the follow-up; below the share, unchanged."""
        def al(n, check="late data", status="ongoing"):
            return pd.DataFrame({"series": [f"s{i:02d}" for i in range(n)], "check": check, "severity": 2,
                                 "detail": "x", "status": status, "first_seen": "2026-11-03", "month": ""})
        g = ch.regrouper_cascades(al(40).assign(status=["new"] + ["ongoing"] * 39), 65)
        self.assertEqual(g.series.tolist(), ["ALL: late data"] * 2)  # one line per status
        self.assertEqual(dict(zip(g.status, g.series_count)), {"new": 1, "ongoing": 39})
        self.assertIn("39 inputs (40 with this check in all) of 65", g[g.status == "ongoing"].detail.iloc[0])
        self.assertIn("s39", g[g.status == "ongoing"].detail.iloc[0])
        self.assertEqual(len(ch.regrouper_cascades(al(40, "unusual new value"), 65)), 40)  # value checks never
        self.assertEqual(len(ch.regrouper_cascades(al(32), 65)), 32)
        self.assertEqual(len(ch.regrouper_cascades(al(40, "possible scale error"), 65)), 40)
        self.assertEqual(len(ch.regrouper_cascades(al(4), 4)), 4)  # at least 5 series
        g = ch.regrouper_cascades(al(40).assign(severity=[3, 3] + [2] * 38), 65)  # a chronic severity 3 stays apart
        self.assertEqual(sorted(g.series.tolist())[:3], ["ALL: late data", "s00", "s01"])
        self.assertIn("38 inputs", g[g.series == "ALL: late data"].detail.iloc[0])
        self.assertEqual(ch.nombre_de_series(g, "late data"), 40)
        # titles count each series once across grouped lines; "Since" is the earliest first_seen
        two = pd.concat([al(40), al(40, "silent in the nowcasts")], ignore_index=True)
        two["first_seen"] = ["2026-10-01"] + ["2026-11-03"] * 79
        two["name"] = two.series
        rg = ch.regrouper_cascades(two, 65)
        self.assertEqual(set(rg.first_seen), {"2026-10-01", "2026-11-03"})
        self.assertEqual(rg[rg.series == "ALL: late data"].first_seen.iloc[0], "2026-10-01")
        md = "\n".join(ch.rapport_suivi(rg.assign(models=""), pd.DataFrame()))
        self.assertIn("Still open (40 series)", md)
        g = ch.regrouper_cascades(al(40, status="resolved"), 65, ouvertes=False)
        self.assertEqual(g.series.tolist(), ["ALL: late data"])

    def test_fichier_transforme_tronque(self):
        def m(s, nom, d):
            return d.iloc[:-6] if s == DERNIERE and nom == "database_tf" else d
        self.assertIn("rows lost", self.checks(lancer_entrees(self.fabriquer(m), self.tmp)))

    def test_fichier_abime_ne_fait_pas_planter(self):
        nc = self.fabriquer()
        p = os.path.join(nc, "nowcast_data_update", "output", f"{DERNIERE}_database_sa.csv")
        with open(p) as f:
            lignes = f.read().splitlines()
        with open(p, "w") as f:
            f.write("\n".join(lignes[:50] + [lignes[0]] + ["garbage,x,y"] + lignes[50:]) + "\n")
        al = lancer_entrees(nc, self.tmp)  # must not raise
        self.assertTrue(len(al) > 0)


class EntreesAutres(Base):
    """Checks that had no test before the code review of 03.12.2026, and the problems that review found."""

    def test_donnees_en_retard(self):
        def m(s, nom, d):
            if s == DERNIERE and nom in ("database", "database_sa", "database_tf"):
                d.loc[d.date >= pd.Timestamp("2024-09-01"), "lvl"] = np.nan
            return d
        self.assertIn("late data", self.checks(lancer_entrees(self.fabriquer(m), self.tmp), "lvl"))

    def test_forte_revision(self):
        def m(s, nom, d):
            if s == DERNIERE and nom in ("database", "database_sa"):
                d.loc[d.date == pd.Timestamp("2022-06-01"), "lvl"] *= 1.5
            return d
        self.assertIn("large revision", self.checks(lancer_entrees(self.fabriquer(m), self.tmp), "lvl"))

    def test_log_absent(self):
        nc = self.fabriquer()
        os.remove(os.path.join(nc, "nowcast_data_update", "output", f"{DERNIERE}_log.csv"))
        self.assertIn("log missing", self.checks(lancer_entrees(nc, self.tmp)))

    def test_entete_abime_sans_plantage(self):
        nc = self.fabriquer()
        for f in ("database", "database_sa"):
            p = os.path.join(nc, "nowcast_data_update", "output", f"{DERNIERE}_{f}.csv")
            d = pd.read_csv(p).rename(columns={"date": "Date"})
            d.to_csv(p, index=False)
        al = lancer_entrees(nc, self.tmp)  # must not raise, and must say what it could not do
        self.assertTrue({"file unreadable", "check could not run"} & self.checks(al), al.to_string())

    def test_serie_qui_revient_apres_un_trou(self):
        def m(s, nom, d):
            if s == AVANT and nom in ("database", "database_sa"):
                d["bal"] = np.nan
            if s == DERNIERE and nom in ("database", "database_sa"):
                d.loc[derniere_valeur(d, "bal"), "bal"] += 60
            return d
        self.assertIn("unusual new value", self.checks(lancer_entrees(self.fabriquer(m), self.tmp), "bal"))

    def test_mode_production_sans_nouvelle_base(self):
        al = lancer_production(self.fabriquer(), self.tmp, today="2025-03-20")
        self.assertIn("no new database", self.checks(al))

    def test_mode_production_base_incomplete(self):
        nc = self.fabriquer()
        os.remove(os.path.join(nc, "nowcast_data_update", "output", f"{DERNIERE}_database_sa.csv"))
        al = lancer_production(nc, self.tmp, today=DERNIERE)
        self.assertIn("database incomplete", self.checks(al))


class Suivi(Base):
    def erreur(self, semaines):
        def m(s, nom, d):
            if s in semaines and nom in ("database", "database_sa"):
                d.loc[d.date == pd.Timestamp("2024-12-01"), "lvl"] *= 10
            return d
        return m

    def test_erreur_persistante_reste_ouverte(self):
        nc = self.fabriquer(self.erreur(S[4:]))  # 2024-12 arrives in week 5 and stays wrong
        for s in S[4:]:
            al = lancer_entrees(nc, self.tmp, s, suivi=True)
            x = al[(al.series == "lvl") & (al.check == "possible scale error")]
            self.assertEqual(len(x), 1, f"{s}: {al.to_string()}")
            self.assertEqual(x.status.iloc[0], "new" if s == S[4] else "ongoing")

    def test_ligne_reportee_garde_son_nom(self):
        """An alert carried from the state (raised on arrival, not raised again) keeps the series name in the report
        (section "Still open")."""
        def m(s, nom, d):
            if s in S[4:] and nom in ("database", "database_sa"):
                d.loc[d.date == pd.Timestamp("2024-12-01"), "lvl"] *= 1.6
            return d
        nc = self.fabriquer(m)
        a1 = lancer_entrees(nc, self.tmp, S[4], suivi=True)
        x1 = a1[(a1.series == "lvl") & (a1.status == "new")]
        self.assertTrue(len(x1), a1.to_string())
        a2 = lancer_entrees(nc, self.tmp, S[5], suivi=True)
        x2 = a2[(a2.series == "lvl") & (a2.check.isin(x1.check)) & (a2.status == "ongoing")]
        self.assertTrue(len(x2), a2.to_string())
        self.assertTrue((x2.name != "").all() and (x2.source != "").all() and (x2.models != "").all()
                        and (x2.date == S[5]).all(), x2.to_string())
        with open(os.path.join(self.tmp, "rapports", f"check_{S[5]}.md")) as f:
            self.assertNotIn("|  (lvl) |", f.read())

    def test_ligne_reportee_de_toute_la_base_garde_son_nom(self):
        """A whole-database alert (target ALL) carried from the state is named like a fresh one (review lot 3)."""
        def m(s, nom, d):
            if s == S[4] and nom == "database_sa":
                d.loc[d.date == pd.Timestamp("2023-06-01"), [c for c in d.columns if c != "date"]] = np.nan
            return d
        nc = self.fabriquer(m)
        a1 = lancer_entrees(nc, self.tmp, S[4], suivi=True)
        self.assertIn("rows lost", self.checks(a1, "ALL"), a1.to_string())
        a2 = lancer_entrees(nc, self.tmp, S[5], suivi=True)
        x = a2[(a2.series == "ALL") & (a2.check == "rows lost")]
        self.assertEqual(x.status.tolist(), ["ongoing"], a2.to_string())
        self.assertEqual(x.name.tolist(), ["whole database"])

    def test_erreur_corrigee_resolue(self):
        nc = self.fabriquer(self.erreur([S[4]]))  # wrong in week 5 only
        lancer_entrees(nc, self.tmp, S[4], suivi=True)
        al = lancer_entrees(nc, self.tmp, S[5], suivi=True)
        self.assertNotIn("possible scale error", self.checks(al, "lvl"))
        with open(os.path.join(self.tmp, "rapports", f"check_{S[5]}.md")) as f:
            rapport = f.read()
        self.assertIn("| lvl | possible scale error |", rapport)
        self.assertIn("resolved", rapport)

    def test_journal_de_revue(self):
        nc = self.fabriquer(self.erreur(S[4:]))
        j = os.path.join(self.tmp, "journal.csv")
        with open(j, "w") as f:
            f.write("date;side;check;target;month;verdict;comment\n"
                    f"{S[4]};inputs;possible scale error;lvl;2024-12;error;unit error confirmed\n")
        lancer_entrees(nc, self.tmp, S[4], suivi=True, journal=j)
        al = lancer_entrees(nc, self.tmp, S[5], suivi=True, journal=j)
        self.assertEqual(al[(al.series == "lvl") & (al.check == "possible scale error")].status.iloc[0], "confirmed error")
        with open(j, "a") as f:
            f.write(f"{S[5]};inputs;possible scale error;lvl;2024-12;false alarm;reviewed again\n")
        al = lancer_entrees(nc, self.tmp, S[6], suivi=True, journal=j)
        self.assertNotIn("possible scale error", self.checks(al, "lvl"))

    def test_petite_revision_ne_ferme_pas_une_erreur(self):
        def m(s, nom, d):
            if s in S[4:] and nom in ("database", "database_sa"):
                d.loc[d.date == pd.Timestamp("2024-12-01"), "lvl"] *= 10 * (1 + (1e-5 if s >= S[5] else 0))
            return d
        nc = self.fabriquer(m)
        lancer_entrees(nc, self.tmp, S[4], suivi=True)
        al = lancer_entrees(nc, self.tmp, S[5], suivi=True)
        self.assertEqual(al[(al.series == "lvl") & (al.check == "possible scale error")].status.tolist(), ["ongoing"])

    def test_dernier_mois_qui_recule_reste_ouvert_puis_se_resout(self):
        def m(s, nom, d):
            if s in (S[5], S[6]) and nom in ("database", "database_sa", "database_tf"):
                d.loc[d.date == pd.Timestamp("2024-12-01"), ["lvl", "bal"]] = np.nan
            return d
        nc = self.fabriquer(m)
        for s in S[4:7]:
            al = lancer_entrees(nc, self.tmp, s, suivi=True)
        x = al[(al.series == "lvl") & (al.check == "latest month went back")]
        self.assertEqual(x.status.tolist(), ["ongoing"], al.to_string())
        lancer_entrees(nc, self.tmp, S[7], suivi=True)
        with open(os.path.join(self.tmp, "rapports", f"check_{S[7]}.md")) as f:
            self.assertIn("| lvl | latest month went back |", f.read())

    def test_controle_impossible_garde_les_alertes_ouvertes(self):
        def m(s, nom, d):
            return d[d.code != "bal"] if s == S[4] and nom == "log" else d
        nc = self.fabriquer(m)
        lancer_entrees(nc, self.tmp, S[4], suivi=True)
        p = os.path.join(nc, "nowcast_data_update", "output", f"{S[5]}_log.csv")
        with open(p, "w") as f:
            f.write("not,a\nlog")  # the log check cannot run this week
        al = lancer_entrees(nc, self.tmp, S[5], suivi=True)
        self.assertIn("check could not run", self.checks(al))
        self.assertEqual(al[(al.series == "bal") & (al.check == "missing from the log")].status.tolist(), ["ongoing"])

    def test_verdict_limite_a_son_episode(self):
        # bal missing from the log in week 3, back in week 4, missing again in week 7: two episodes
        nc = self.fabriquer(lambda s, nom, d: d[d.code != "bal"] if s in (S[2], S[6]) and nom == "log" else d)
        j = os.path.join(self.tmp, "journal.csv")
        with open(j, "w") as f:
            f.write(f"date;side;check;target;month;verdict;comment\n{S[2]};inputs;missing from the log;bal;;false alarm;x\n")
        for s in S[2:7]:
            al = lancer_entrees(nc, self.tmp, s, suivi=True, journal=j)
            if s == S[2]:
                self.assertNotIn("missing from the log", self.checks(al, "bal"))  # first episode closed by the verdict
        self.assertEqual(al[(al.series == "bal") & (al.check == "missing from the log")].status.tolist(), ["new"])

    def test_journal_mal_forme_signale_sans_plantage(self):
        nc = self.fabriquer(Suivi.erreur(self, S[4:]))
        j = os.path.join(self.tmp, "journal.csv")
        with open(j, "w") as f:
            f.write(f"date;side;check;target;month;verdict;comment\n{S[4]};inputs;possible scale error;lvl;2024-12;error;a; b\n")
        al = lancer_entrees(nc, self.tmp, S[4], suivi=True, journal=j)
        self.assertIn("review log unreadable", self.checks(al))
        self.assertIn("possible scale error", self.checks(al, "lvl"))  # the checks and the follow-up still ran

    def test_relancer_la_meme_semaine_ne_change_rien(self):
        nc = self.fabriquer(self.erreur(S[4:]))
        lancer_entrees(nc, self.tmp, S[4], suivi=True)
        a1 = lancer_entrees(nc, self.tmp, S[5], suivi=True)
        a2 = lancer_entrees(nc, self.tmp, S[5], suivi=True)
        self.assertTrue(a1.equals(a2))


class Propositions(Base):
    """Correction proposals (IN-42): shown next to the alert, never written into the data or the follow-up."""
    def erreur_echelle(self, vrai):
        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                i = derniere_valeur(d, "lvl")
                vrai[nom] = d.loc[i, "lvl"]
                d.loc[i, "lvl"] *= 1000
            return d
        return m

    def test_echelle_propose_la_valeur_d_origine(self):
        vrai = {}
        nc = self.fabriquer(self.erreur_echelle(vrai))
        sortie = os.path.join(nc, "nowcast_data_update", "output")
        fichiers = sorted(os.listdir(sortie))
        avant = {}
        for f in fichiers:
            with open(os.path.join(sortie, f), "rb") as g:
                avant[f] = g.read()
        al = lancer_entrees(nc, self.tmp, NOUVEAU)
        x = al[(al.series == "lvl") & (al.check == "possible scale error")].iloc[0]
        self.assertEqual((x.proposal_method, x.proposal_confidence), ("scale", "recommended"))
        self.assertAlmostEqual(float(x.proposal), vrai["database_sa"], delta=1e-12 * abs(vrai["database_sa"]))
        self.assertEqual(x.proposal_base, "adjusted")
        self.assertGreater(float(x.proposal_gap_typical_changes), 100)
        self.assertEqual(sorted(os.listdir(sortie)), fichiers)
        for f in fichiers:  # nothing is replaced in any database, raw or adjusted
            with open(os.path.join(sortie, f), "rb") as g:
                self.assertEqual(g.read(), avant[f], f)
        with open(os.path.join(self.tmp, "rapports", f"check_{NOUVEAU}.md")) as g:
            self.assertIn("## Proposed values (a person decides; nothing is replaced)", g.read())

    def test_suivi_sans_colonnes_de_proposition(self):
        """With the follow-up on: proposals in the report, none in the follow-up state or the review log."""
        nc = self.fabriquer(self.erreur_echelle({}))
        journal = os.path.join(self.tmp, "journal.csv")
        al = lancer_entrees(nc, self.tmp, NOUVEAU, suivi=True, journal=journal)
        self.assertEqual(al[(al.series == "lvl") & (al.check == "possible scale error")].proposal_method.tolist(), ["scale"])
        al = lancer_entrees(nc, self.tmp, DERNIERE, suivi=True, journal=journal)  # the alert carried over a week later
        self.assertIn("proposal", al.columns)
        etats = [os.path.join(r, f) for r, _, fs in os.walk(os.path.join(self.tmp, "suivi")) for f in fs]
        self.assertTrue(etats)
        for f in etats + ([journal] if os.path.exists(journal) else []):
            with open(f) as g:
                self.assertNotIn("proposal", g.readline(), f)

    def test_valeur_impossible_estimation_grossiere(self):
        def m(s, nom, d):
            if s == NOUVEAU and nom == "database":
                d.loc[derniere_valeur(d, "lvl"), "lvl"] = -5.0
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        x = al[(al.series == "lvl") & (al.check == "impossible value")].iloc[0]
        self.assertEqual(x.proposal_method, "trend")
        self.assertTrue(x.proposal_confidence.startswith("rough estimate"))
        self.assertEqual(x.proposal_base, "raw")
        self.assertGreater(float(x.proposal), 0)

    def test_ordre_et_checks_sans_valeur(self):
        idx = pd.date_range("2022-01-01", periods=30, freq="MS")
        s = pd.Series(100 + np.arange(30.0), index=idx)
        m = idx[-1]
        s[m] = 129000.0
        source = pd.Series(129.0, index=[m])
        self.assertEqual(pr.proposer(s, m, True, check="possible scale error", source=source)[0], "scale")
        self.assertEqual(pr.proposer(s, m, True, check="unusual new value", source=source), ("source", 129.0))
        self.assertEqual(pr.proposer(s, m, True, check="unusual new value")[0], "trend")
        self.assertEqual(pr.proposer(s, m, True, check="late data"), (None, None))
        self.assertEqual(pr.confiance("history rescaled", "last_week")[:14], "previous level")
        z = s.copy()
        z[idx[-2]] = 0.0  # a zero previous value: the trend starts from the median of the 12 months before, never from 0
        tr = pr.candidates(z, m, True)["trend"]
        self.assertTrue(110 < tr < 130, tr)

    def test_douze_mois_alignes_sur_le_calendrier(self):
        """Quarterly series growing 2% a year: the 12-month trend uses 4 quarters, not 12 positions."""
        idx = pd.date_range("2010-01-01", periods=60, freq="QS")
        s = pd.Series(100 * 1.02 ** (np.arange(60) / 4), index=idx)
        m = idx[-1]
        t = pr.candidates(s, m, True, annuel=True)["trend"]
        self.assertAlmostEqual(t, s[m], delta=0.001 * s[m])
        self.assertAlmostEqual(pr.variation_12_mois(s, True).dropna().median(), 0.02, places=6)

    def serie(self):
        idx = pd.date_range("2015-01-01", periods=120, freq="MS")
        rng = np.random.default_rng(0)
        return pd.DataFrame({"x": 100 * np.cumprod(1 + rng.normal(0.002, 0.01, 120))}, index=idx)

    def proposer(self, check, base, semaine, public, mois=-5):
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        i = list(semaine.values())[0][0].index[mois] if base == "" else semaine[base][0].index[mois]
        al = pd.DataFrame([{"check": check, "series": "x", "month": f"{i:%Y-%m}", "base": base, "severity": 2}])
        return ch.ajouter_propositions(al, cat, semaine, public).iloc[0]

    def test_la_source_confirme(self):
        s = self.serie()
        s_old = s.copy()
        s.iloc[-5, 0] *= 1.08  # a large revision, genuine: the source has it too
        sem = {"raw": (s, s_old), "sa": (None, None)}
        r = self.proposer("large revision", "raw", sem, (s * 1.0005, {"x": "same source and code"}))
        self.assertEqual((r.proposal_method, r.proposal_confidence), ("keep", "confirmed by the source"))
        self.assertAlmostEqual(float(r.proposal), s.iloc[-5, 0], places=4)
        r = self.proposer("large revision", "raw", sem, (s_old, {"x": "same source and code"}))
        self.assertEqual(r.proposal_method, "source")
        r = self.proposer("large revision", "raw", sem, None)
        self.assertEqual(r.proposal_method, "last_week")
        r = self.proposer("large revision", "raw", sem, (s_old, {"x": "alternative source"}))
        self.assertEqual(r.proposal_method, "last_week")  # another source's value is never proposed

    def test_echelle_confirmee_par_la_source(self):
        s = self.serie()
        s.iloc[-1, 0] *= 1000  # same x1000 at the source: a change of unit at the source, not an error of ours
        r = self.proposer("possible scale error", "raw", {"raw": (s, None)}, (s.copy(), {"x": "same source and code"}),
                          mois=-1)
        self.assertEqual(r.proposal_method, "keep")

    def test_valeur_brute_jamais_a_la_place_d_une_valeur_ajustee(self):
        s = self.serie()
        sa = s.mul(1 + 0.02 * np.sin(np.arange(len(s)) * 2 * np.pi / 12), axis=0)  # adjusted by production: differs
        sa.iloc[-3, 0] *= 1.1
        sem = {"sa": (sa, sa), "raw": (s, s)}
        r = self.proposer("unusual new value", "sa", sem, (s, {"x": "same source and code"}), mois=-3)
        self.assertNotEqual(r.proposal_method, "source")
        self.assertNotEqual(r.proposal_method, "keep")
        self.assertTrue(pd.notna(r.source_value))  # shown for information only
        sem = {"sa": (s, s), "raw": (s, s)}  # adjusted at the source: raw = adjusted, the source's value applies
        s2 = s.copy()
        s2.iloc[-3, 0] *= 1.1
        r = self.proposer("unusual new value", "sa", {"sa": (s2, s), "raw": (s2, s)}, (s, {"x": "same source and code"}),
                          mois=-3)
        self.assertEqual(r.proposal_method, "source")

    def test_alerte_sans_base_sans_proposition(self):
        s = self.serie()
        r = self.proposer("unusual combination of signals", "", {"raw": (s, s), "sa": (s, s)},
                          (s * 1.3, {"x": "same source and code"}))
        self.assertEqual(r.proposal, "")


class CopieCorrigee(Base):
    """Corrected copy (IN-43): scale errors undone, impossible values left empty, written beside the reports; the
    originals and every other cell unchanged."""
    def lire_txt(self, f):
        with open(f, newline="") as g:
            return g.read()

    def cellules(self, f):
        return pd.read_csv(f, dtype=str, keep_default_na=False).set_index("date")

    def test_echelle_corrigee_dans_les_deux_bases(self):
        vrai = {}

        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                i = derniere_valeur(d, "lvl")
                vrai[nom] = (i, d.loc[i, "lvl"])
                d.loc[i, "lvl"] *= 1000
            return d
        nc = self.fabriquer(m)
        sortie = os.path.join(nc, "nowcast_data_update", "output")
        originaux = {f: self.lire_txt(os.path.join(sortie, f)) for f in os.listdir(sortie)}
        al = lancer_entrees(nc, self.tmp, NOUVEAU)
        self.assertEqual({f: self.lire_txt(os.path.join(sortie, f)) for f in os.listdir(sortie)}, originaux)
        dossier = os.path.join(self.tmp, "rapports", "corrected")
        j = pd.read_csv(os.path.join(dossier, f"{NOUVEAU}_corrections.csv"), sep=";", dtype=str)
        self.assertEqual(sorted(j.file), sorted([f"{NOUVEAU}_database_corrected.csv", f"{NOUVEAU}_database_sa_corrected.csv"]))
        self.assertEqual(set(j.action), {"value fixed"})
        for nom, suff in [("database", ""), ("database_sa", "_sa")]:
            orig = self.cellules(os.path.join(sortie, f"{NOUVEAU}_database{suff}.csv"))
            copie = self.cellules(os.path.join(dossier, f"{NOUVEAU}_database{suff}_corrected.csv"))
            self.assertEqual(list(orig.columns), list(copie.columns))
            self.assertEqual(list(orig.index), list(copie.index))
            diff = (orig != copie)
            self.assertEqual(int(diff.values.sum()), 1, nom)  # one cell changed, all the others identical as text
            ligne = diff.index[diff.any(axis=1)][0]
            self.assertTrue(diff.at[ligne, "lvl"])
            self.assertAlmostEqual(float(copie.at[ligne, "lvl"]), vrai[nom][1], delta=1e-12 * abs(vrai[nom][1]))
        x = al[(al.series == "lvl") & (al.check == "possible scale error")]
        self.assertEqual(x.corrected_copy.tolist(), ["value fixed"])
        with open(os.path.join(self.tmp, "rapports", f"check_{NOUVEAU}.md")) as g:
            self.assertIn("## Corrected copy (1 value, 2 cells; the model still reads the original)", g.read())

    def test_valeur_impossible_laissee_vide(self):
        def m(s, nom, d):
            if s == NOUVEAU and nom == "database":
                d.loc[derniere_valeur(d, "lvl"), "lvl"] = -5.0
            return d
        nc = self.fabriquer(m)
        al = lancer_entrees(nc, self.tmp, NOUVEAU)
        dossier = os.path.join(self.tmp, "rapports", "corrected")
        j = pd.read_csv(os.path.join(dossier, f"{NOUVEAU}_corrections.csv"), sep=";", dtype=str, keep_default_na=False)
        self.assertEqual(set(j.action), {"left empty"})
        self.assertIn(f"{NOUVEAU}_database_corrected.csv", set(j.file))
        brut = j[j.file == f"{NOUVEAU}_database_corrected.csv"].iloc[0]
        self.assertEqual(float(brut.original), -5.0)
        self.assertIn(brut.corrected, ("", "NA"))
        sa = j[j.file == f"{NOUVEAU}_database_sa_corrected.csv"]
        self.assertEqual(len(sa), 1)  # the adjusted value of that month, computed from the impossible raw value
        self.assertIn(sa.iloc[0].corrected, ("", "NA"))
        self.assertIn("left empty", set(al.corrected_copy))

    def test_deux_zeros_tous_deux_laisses_vides(self):
        """Two unpublished months coded as 0 (the new month and the next, empty until then): both flagged as
        impossible values, both left empty in the copy."""
        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                i = derniere_valeur(d, "lvl")
                d.loc[[i, i + 1], "lvl"] = 0.0
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        self.assertEqual(int((al[al.series == "lvl"].check == "impossible value").sum()), 2)
        j = pd.read_csv(os.path.join(self.tmp, "rapports", "corrected", f"{NOUVEAU}_corrections.csv"), sep=";", dtype=str,
                        keep_default_na=False)
        brut = j[j.file == f"{NOUVEAU}_database_corrected.csv"]
        self.assertEqual(len(brut), 2)
        self.assertEqual(set(brut.action), {"left empty"})

    def test_signe_inverse_jamais_corrige_en_valeur_impossible(self):
        """A value x(-10) (sign flip with a scale error, or a sentinel like -999): never "undone" into another negative
        value; the impossible value wins and the month is left empty in both files."""
        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                i = derniere_valeur(d, "lvl")
                d.loc[i, "lvl"] *= -10
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        x = al[al.series == "lvl"]
        self.assertIn("impossible value", set(x.check))
        self.assertNotIn("scale", set(x.proposal_method))
        j = pd.read_csv(os.path.join(self.tmp, "rapports", "corrected", f"{NOUVEAU}_corrections.csv"), sep=";", dtype=str,
                        keep_default_na=False)
        self.assertEqual(set(j.action), {"left empty"})
        self.assertEqual(len(j), 2)
        self.assertEqual(set(x[x.check == "impossible value"].corrected_copy), {"left empty"})
        self.assertEqual(set(x[x.check != "impossible value"].corrected_copy), {"left empty (by the impossible value alert)"})
        idx = pd.date_range("2020-01-01", periods=30, freq="MS")
        s = pd.Series(104.0 + np.arange(30), index=idx)
        s[idx[-1]] = -999.0
        self.assertNotIn("scale", pr.candidates(s, idx[-1], True))

    def ecrire_deux(self, brut, sa, valeur_alerte, base="raw", dossier="c"):
        f = {}
        for nom, d in (("raw", brut), ("sa", sa)):
            f[nom] = os.path.join(self.tmp, f"{nom}.csv")
            pd.DataFrame({"date": d.index.strftime("%Y-%m-%d"), "x": d.values}).to_csv(f[nom], index=False)
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        al = pd.DataFrame([{"series": "x", "month": f"{brut.index[-1]:%Y-%m}", "check": "possible scale error",
                            "value": repr(float(valeur_alerte)), "proposal": repr(float(valeur_alerte) / 1000),
                            "proposal_method": "scale", "proposal_confidence": "recommended",
                            "proposal_base": "adjusted" if base == "sa" else "raw", "proposal_note": ""}])
        return copie_corrigee.ecrire(al, f, os.path.join(self.tmp, dossier), "2025-07-01", "", cat)

    def test_autre_fichier_seulement_s_il_a_la_meme_erreur(self):
        idx = pd.date_range("2023-01-01", periods=30, freq="MS")
        brut = pd.Series(100 + np.arange(30.0), index=idx)
        sa = brut.copy()
        brut.iloc[-1] *= 1000  # the error only in the raw file
        j, _ = self.ecrire_deux(brut, sa, brut.iloc[-1])
        self.assertEqual(j.file.tolist(), ["2025-07-01_database_corrected.csv"])

    def test_rien_si_la_cellule_de_l_alerte_a_change(self):
        idx = pd.date_range("2023-01-01", periods=30, freq="MS")
        brut = pd.Series(100 + np.arange(30.0), index=idx)
        brut.iloc[-1] *= 1000
        sa = brut.copy()
        j, al = self.ecrire_deux(brut, sa, 4242.0)  # the raw file no longer holds the flagged value
        self.assertEqual(len(j), 0)  # neither file changed, not even the adjusted one that still has the error
        self.assertEqual(set(al.corrected_copy), {""})

    def test_relance_retire_l_ancienne_copie(self):
        idx = pd.date_range("2023-01-01", periods=30, freq="MS")
        brut = pd.Series(100 + np.arange(30.0), index=idx)
        brut.iloc[-1] *= 1000
        j, _ = self.ecrire_deux(brut, brut.copy(), brut.iloc[-1])
        dossier = os.path.join(self.tmp, "c")
        self.assertEqual(len(j), 2)
        self.assertTrue(os.listdir(dossier))
        signale = float(brut.iloc[-1])
        brut.iloc[-1] /= 1000  # fixed at the source, rerun of the same date (alert carried over): nothing to correct
        j, _ = self.ecrire_deux(brut, brut.copy(), signale)
        self.assertEqual(len(j), 0)
        self.assertEqual([f for f in os.listdir(dossier) if f.startswith("2025-07-01")], [])

    def test_modifier_guillemets_doublons_bom(self):
        texte = '\ufeff"date","a","b"\n"2024-01-01","1.5","7"\n"2024-02-01","1500","8"\n"2024-02-01","1500","9"\n'
        nouveau, faits = copie_corrigee.modifier(texte, {("a", pd.Timestamp("2024-02-01")): 1.5}, "NA")
        self.assertEqual(nouveau, '\ufeff"date","a","b"\n"2024-01-01","1.5","7"\n"2024-02-01","1.5","8"\n'
                                  '"2024-02-01","1500","9"\n')  # only the field, only the first row of that date
        self.assertEqual(faits, [("a", pd.Timestamp("2024-02-01"), "1500", "1.5")])
        self.assertEqual(copie_corrigee.comme("5.961821205e+14", 5.961821205e11), "596182120500")

    def test_valeur_impossible_serie_vide_la_semaine_d_avant(self):
        def m(s, nom, d):
            if s == AVANT and nom in ("database", "database_sa"):
                d["lvl"] = np.nan  # empty last week
            if s == DERNIERE and nom in ("database", "database_sa"):
                d.loc[derniere_valeur(d, "lvl"), "lvl"] = 0.0
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, DERNIERE)
        self.assertIn("impossible value", self.checks(al, "lvl"))

    def test_valeur_impossible_seulement_en_niveau(self):
        def m(s, nom, d):
            if nom in ("database", "database_sa"):
                d["bal"] = d["bal"].abs() + 1  # a balance that has always been positive
                if s == NOUVEAU:
                    d.loc[derniere_valeur(d, "bal"), "bal"] = -3.0
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        self.assertNotIn("impossible value", self.checks(al, "bal"))

    def test_ecart_a_la_source_sans_proposition(self):
        idx = pd.date_range("2022-01-01", periods=30, freq="MS")
        s = pd.Series(100 + np.arange(30.0), index=idx)
        self.assertEqual(pr.proposer(s, idx[-1], True, check="value differs from the source"), (None, None))

    def test_actions_la_valeur_impossible_l_emporte(self):
        """Second line of defence: even if a scale proposal existed for an impossible value, the month is left
        empty and no value at or below zero is ever written."""
        base = {"series": "x", "month": "2024-12", "proposal_note": "", "proposal_confidence": "recommended"}
        al = pd.DataFrame([dict(base, check="possible scale error", proposal="-181.348", proposal_method="scale"),
                           dict(base, check="impossible value", proposal="170", proposal_method="trend",
                                proposal_confidence="rough estimate")])
        self.assertEqual(copie_corrigee.actions(al)[("x", "2024-12")][0], "left empty")
        self.assertEqual(copie_corrigee.actions(al.iloc[[0]]), {})

    def test_serie_sans_version_ajustee(self):
        """Scale error and impossible value on the same raw base (series without an adjusted version): the proposal
        goes to one alert, the month is still left empty."""
        idx = pd.date_range("2015-01-01", periods=60, freq="MS")
        s = pd.DataFrame({"x": 100 + np.arange(60.0)}, index=idx)
        s_old = s.iloc[:-1]
        s.iloc[-1, 0] = -10 * s.iloc[-2, 0]
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        mois, v = f"{idx[-1]:%Y-%m}", repr(float(s.iloc[-1, 0]))
        al = pd.DataFrame([{"check": "possible scale error", "series": "x", "month": mois, "base": "raw", "severity": 3, "value": v},
                           {"check": "impossible value", "series": "x", "month": mois, "base": "raw", "severity": 3, "value": v}])
        r = ch.ajouter_propositions(al, cat, {"raw": (s, s_old), "sa": (None, None)}, None)
        self.assertEqual((r.proposal != "").sum(), 1)
        self.assertEqual(copie_corrigee.actions(r, cat)[("x", mois)][0], "left empty")
        self.assertEqual(copie_corrigee.actions(r, pd.DataFrame({"transformation": ["linear"]}, index=["x"])), {})

    def test_relance_sans_alerte_ou_copie_coupee(self):
        """A rerun of the same date with clean data, or with the copy switched off, removes the earlier copy."""
        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                d.loc[derniere_valeur(d, "lvl"), "lvl"] *= 1000
            return d
        dossier = os.path.join(self.tmp, "rapports", "corrected")
        lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        self.assertTrue(os.listdir(dossier))
        al = lancer_entrees(fabrique.fabriquer(os.path.join(self.tmp, "propre"), None), self.tmp, NOUVEAU)
        self.assertEqual(len(al), 0)
        self.assertEqual(os.listdir(dossier), [])
        lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        self.assertTrue(os.listdir(dossier))
        ancien = ch.C.get("corrected_copy", True)
        ch.C["corrected_copy"] = False
        try:
            al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        finally:
            ch.C["corrected_copy"] = ancien
        self.assertEqual(os.listdir(dossier), [])
        self.assertIn("corrected_copy", al.columns)
        with open(os.path.join(self.tmp, "rapports", f"check_{NOUVEAU}.md")) as g:
            self.assertIn("Not written: switched off", g.read())

    def test_serie_qui_revient_avec_son_historique(self):
        """A series empty last week that comes back with its whole history: its past zeros are not judged."""
        def m(s, nom, d):
            if s == AVANT and nom in ("database", "database_sa"):
                d["lvl"] = np.nan
            if s == DERNIERE and nom in ("database", "database_sa"):
                d.loc[d.index[60], "lvl"] = 0.0  # an old month, five years back
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, DERNIERE)
        self.assertNotIn("impossible value", self.checks(al, "lvl"))

    def test_colonnes_en_double(self):
        texte = "date,a,a\n2024-01-01,1500,7\n"
        nouveau, _ = copie_corrigee.modifier(texte, {("a", pd.Timestamp("2024-01-01")): 1.5}, "NA")
        self.assertEqual(nouveau, "date,a,a\n2024-01-01,1.5,7\n")

    def test_valeur_revisee_impossible(self):
        """A month already published revised to the sentinel -999 (blind case C10): flagged as an impossible value,
        left empty in both files of the copy."""
        vieux = {}

        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                i = derniere_valeur(d, "lvl") - 5
                vieux[nom] = (i, d.loc[i, "lvl"])
                d.loc[i, "lvl"] = -999.0
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        x = al[(al.series == "lvl") & (al.check == "impossible value")]
        self.assertEqual(len(x), 1)
        self.assertIn("revised from", x.iloc[0].detail)
        j = pd.read_csv(os.path.join(self.tmp, "rapports", "corrected", f"{NOUVEAU}_corrections.csv"), sep=";", dtype=str,
                        keep_default_na=False)
        self.assertEqual(sorted(j.file), sorted([f"{NOUVEAU}_database_corrected.csv", f"{NOUVEAU}_database_sa_corrected.csv"]))
        self.assertEqual(set(j.action), {"left empty"})
        self.assertEqual(set(j.original.astype(float)), {-999.0})

    def test_valeurs_impossibles_regle(self):
        idx = pd.date_range("2015-01-01", periods=60, freq="MS")
        avant = pd.Series(100 + np.arange(60.0), index=idx)
        x = avant.copy()
        x.iloc[30] = 0.0  # revised to zero
        r = ch.valeurs_impossibles(x, avant, 36)
        self.assertEqual([(m, rev) for m, _, _, _, rev in r], [(idx[30], avant.iloc[30])])
        avant2 = avant.copy()
        avant2.iloc[10] = -1.0  # not always positive last week: nothing
        self.assertEqual(ch.valeurs_impossibles(x.where(x.index != idx[10], -1.0), avant2, 36), [])
        self.assertEqual(ch.valeurs_impossibles(avant.copy(), avant, 36), [])  # nothing revised: nothing

    def test_serie_absente_la_semaine_d_avant(self):
        """A series absent last week never stops the check for the others (it used to raise a TypeError)."""
        def m(s, nom, d):
            if s == AVANT and nom in ("database", "database_sa"):
                d = d.drop(columns="lvl")
            if s == DERNIERE and nom in ("database", "database_sa"):
                d.loc[derniere_valeur(d, "qtr") - 6, "qtr"] = 0.0  # another series revised to 0
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, DERNIERE)
        self.assertIn("impossible value", self.checks(al, "qtr"))
        self.assertFalse(any("impossible values" in str(d) for d in al[al.check == "check could not run"].detail))

    def test_historique_entier_sous_zero(self):
        """The whole history shifted below zero: one alert for the series, no month, no proposal, nothing in the copy."""
        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                d["lvl"] = d["lvl"] - 1000
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        x = al[(al.series == "lvl") & (al.check == "impossible value")]
        self.assertEqual(len(x), 1)
        self.assertEqual(x.iloc[0].month, "")
        self.assertIn("past months revised to zero or below at once", x.iloc[0].detail)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "rapports", "corrected", f"{NOUVEAU}_corrections.csv")))
        self.assertEqual(x.iloc[0].proposal, "")

    def test_revision_impossible_propose_la_semaine_d_avant(self):
        idx = pd.date_range("2015-01-01", periods=60, freq="MS")
        avant = pd.DataFrame({"x": 100 + np.arange(60.0)}, index=idx)
        s = avant.copy()
        s.iloc[40, 0] = -999.0
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        al = pd.DataFrame([{"check": "impossible value", "series": "x", "month": f"{idx[40]:%Y-%m}", "base": "raw",
                            "severity": 3, "value": "-999.0", "detail": "x: -999, revised from 140"}])
        r = ch.ajouter_propositions(al, cat, {"raw": (s, avant), "sa": (None, None)}, None).iloc[0]
        self.assertEqual((r.proposal_method, float(r.proposal)), ("last_week", 140.0))
        al.loc[0, "detail"] = "x: -999"  # a new impossible value: the trend, and never a value at or below zero
        s2 = s.copy()
        s2.iloc[39, 0] = -5.0
        al.loc[0, "base"] = "sa"  # previous value -5, itself impossible: the trend starts from the median before it
        r = ch.ajouter_propositions(al, cat, {"sa": (s2, None), "raw": (None, None)}, None).iloc[0]
        self.assertEqual(r.proposal_method, "trend")
        self.assertTrue(120 < float(r.proposal) < 145, r.proposal)

    def test_valeurs_impossibles_cas_limites(self):
        idx = pd.date_range("2015-01-01", periods=60, freq="MS")
        avant = pd.Series(100 + np.arange(60.0), index=idx)
        x = avant.copy()
        x.iloc[30] = 0.0
        self.assertEqual(len(ch.valeurs_impossibles(x, avant.iloc[-36:], 36)), 1)
        self.assertEqual([r for r in ch.valeurs_impossibles(x, avant.iloc[-35:].copy(), 36) if r[4] is not None], [])
        self.assertEqual(len([r for r in ch.valeurs_impossibles(x, avant.iloc[-36:].copy(), 36) if r[4] is not None]), 1)
        y = avant.copy()
        y.iloc[20] = 55.0  # positive to positive: not impossible
        self.assertEqual(ch.valeurs_impossibles(y, avant, 36), [])
        z = pd.concat([x, pd.Series([0.0], index=[idx[-1] + pd.DateOffset(months=1)])])  # one revised, one new
        self.assertEqual(sorted(r[4] is None for r in ch.valeurs_impossibles(z, avant, 36)), [False, True])
        self.assertEqual(ch.valeurs_impossibles(x, pd.Series(dtype=float, index=pd.DatetimeIndex([])), 36), [])

    def test_seule_la_valeur_brute_revisee(self):
        """Only the raw value revised to -999, the adjusted cell unchanged since last week: the adjusted copy keeps it."""
        idx = pd.date_range("2023-01-01", periods=40, freq="MS")
        brut = pd.Series(100 + np.arange(40.0), index=idx)
        f = {}
        for nom, d in (("raw", brut.where(brut.index != idx[30], -999.0)), ("sa", brut), ("raw_old", brut), ("sa_old", brut)):
            f[nom] = os.path.join(self.tmp, f"{nom}.csv")
            pd.DataFrame({"date": d.index.strftime("%Y-%m-%d"), "x": d.values}).to_csv(f[nom], index=False)
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        al = pd.DataFrame([{"series": "x", "month": f"{idx[30]:%Y-%m}", "check": "impossible value", "value": "-999.0",
                            "proposal": "130.0", "proposal_method": "last_week", "proposal_confidence": "x",
                            "proposal_base": "raw", "proposal_note": ""}])
        j, _ = copie_corrigee.ecrire(al, {"raw": f["raw"], "sa": f["sa"]}, os.path.join(self.tmp, "c"), "2025-07-01", "",
                                     cat, precedents={"raw": f["raw_old"], "sa": f["sa_old"]})
        self.assertEqual(j.file.tolist(), ["2025-07-01_database_corrected.csv"])

    def test_garde_par_serie(self):
        """One series failing in the impossible-value check: "check could not run" for it, the others still checked."""
        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                d.loc[derniere_valeur(d, "lvl"), "lvl"] = 0.0
            return d
        nc = self.fabriquer(m)
        vraie = ch.valeurs_impossibles

        def panne(x, avant, n):
            if len(x) and x.name == "qtr":
                raise ValueError("test")
            return vraie(x, avant, n)
        ch.valeurs_impossibles = panne
        try:
            al = lancer_entrees(nc, self.tmp, NOUVEAU)
        finally:
            ch.valeurs_impossibles = vraie
        self.assertIn("impossible value", self.checks(al, "lvl"))
        self.assertIn("check could not run", self.checks(al, "qtr"))

    # --- second review of lot 1 (07.12.2026): each test below fails on a mutation that survived before ---
    def calme(self, n=84, seed=1):
        idx = pd.date_range("2018-01-01", periods=n, freq="MS")
        rng = np.random.default_rng(seed)
        return pd.Series(100 * np.cumprod(1 + rng.normal(0.002, 0.01, n)), index=idx)

    def test_vraie_chute_a_la_limite_etiquetee_mais_pas_corrigee(self):
        """A genuine fall to 0.095 or 0.105 of the previous month in a calm series is labelled a scale error (within the
        floor of 0.05) but the corrected copy leaves it to a person (not within the series' own tolerance)."""
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        for f in (0.095, 0.105):
            s = self.calme()
            s.iloc[-1] = s.iloc[-2] * f
            self.assertTrue(pr.rapport_echelle(s, s.index[-1])[2], f)
            self.assertFalse(pr.echelle_sure(s, s.index[-1], f), f)
            fi = os.path.join(self.tmp, "db.csv")
            pd.DataFrame({"date": s.index.strftime("%Y-%m-%d"), "x": s.values}).to_csv(fi, index=False)
            al = pd.DataFrame([{"series": "x", "month": f"{s.index[-1]:%Y-%m}", "check": "possible scale error",
                                "value": repr(float(s.iloc[-1])), "proposal": repr(float(s.iloc[-1]) * 10),
                                "proposal_method": "scale", "proposal_confidence": "recommended", "proposal_base": "raw",
                                "proposal_note": ""}])
            j, al2 = copie_corrigee.ecrire(al, {"raw": fi}, os.path.join(self.tmp, "c"), "2025-07-01", "", cat)
            self.assertEqual(len(j), 0, f)
            self.assertIn("not applied", al2.corrected_copy.iloc[0])
        s = self.calme()
        s.iloc[-1] = s.iloc[-1] / 10  # a real /10 is still fixed
        self.assertTrue(pr.echelle_sure(s, s.index[-1], s.iloc[-1] / s.iloc[-2]))

    def test_tolerance_de_la_serie_formule(self):
        """median + 3 robust sd of the log10 changes, between the floor and the ceiling; ceiling with < 12 changes."""
        idx = pd.date_range("2018-01-01", periods=40, freq="MS")
        l = np.tile([0.058, 0.060, 0.062], 13)  # median 0.06, robust sd 0.002 * 1.4826
        s = pd.Series(10 ** np.concatenate([[2.0], 2 + np.cumsum(l)]), index=idx)
        self.assertAlmostEqual(pr.tolerance_echelle(s, idx[-1] + pd.DateOffset(months=1)), 0.06 + 3 * 0.002 * 1.4826, 4)
        self.assertAlmostEqual(pr.tolerance_propre(s, idx[-1] + pd.DateOffset(months=1)), 0.06 + 3 * 0.002 * 1.4826, 4)
        court = s.iloc[:8]
        self.assertEqual(pr.tolerance_echelle(court, idx[8]), pr.ECHELLE["plafond"])
        self.assertTrue(np.isnan(pr.tolerance_propre(court, idx[8])))

    def test_echelle_confirmee_par_la_mediane(self):
        """Ratio x10 to the previous month but x30 to the median of the 12 before: not a scale error. With fewer than 3
        values before (no median), the previous month decides."""
        idx = pd.date_range("2020-01-01", periods=26, freq="MS")
        s = pd.Series(100.0, index=idx)
        s.iloc[-2], s.iloc[-1] = 300.0, 3000.0
        self.assertFalse(pr.rapport_echelle(s, idx[-1])[2])
        s.iloc[-2], s.iloc[-1] = 100.0, 1000.0  # x10 to both
        self.assertTrue(pr.rapport_echelle(s, idx[-1])[2])
        court = pd.Series([100.0, 101.0, 101000.0], index=idx[:3])
        self.assertTrue(pr.rapport_echelle(court, idx[2])[2])

    def test_reference_echelle(self):
        """The median replaces the previous month when that month is a factor 10**0.5 or more away from it and the new
        value is closer to the median; a level that moved for good keeps the previous month."""
        idx = pd.date_range("2020-01-01", periods=26, freq="MS")
        s = pd.Series(100.0, index=idx)
        s.iloc[-2], s.iloc[-1] = 500.0, 101.0  # previous month x5: out of line, the new month back near the median
        self.assertEqual(pr.reference_echelle(s, idx[-1]), 100.0)
        s.iloc[-2] = 200.0  # x2: not out of line
        self.assertEqual(pr.reference_echelle(s, idx[-1]), 200.0)
        s.iloc[-2], s.iloc[-1] = 1000.0, 1010.0  # level x10 for good: the previous month
        self.assertEqual(pr.reference_echelle(s, idx[-1]), 1000.0)

    def test_valeur_infinie(self):
        """R writes Inf: an impossible value, not a crash of the series' checks; a previous value too close to 0 neither."""
        idx = pd.date_range("2020-01-01", periods=26, freq="MS")
        s = pd.Series(100.0, index=idx)
        s.iloc[-1] = np.inf
        self.assertFalse(pr.rapport_echelle(s, idx[-1])[2])
        s.iloc[-1], s.iloc[-2] = 100.0, 1e-320
        self.assertFalse(pr.rapport_echelle(s, idx[-1])[2])

        def m(s_, nom, d):
            if s_ == NOUVEAU and nom in ("database", "database_sa"):
                d.loc[derniere_valeur(d, "lvl"), "lvl"] = np.inf
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        self.assertIn("impossible value", self.checks(al, "lvl"))
        self.assertNotIn("check could not run", self.checks(al, "lvl"))

    def test_z_du_bon_mois_apres_une_erreur_et_d_un_vrai_changement_de_niveau(self):
        """The correct month after a x1000 error is not an unusual value (change measured from the median); a level
        that moved x10 for good is not flagged again the month after."""
        semaine_avant = S[S.index(NOUVEAU) - 1]
        for facteur, encore in ((1000.0, False), (10.0, True)):
            def m(s_, nom, d, facteur=facteur, encore=encore):
                if s_ is not None and s_ >= semaine_avant and nom in ("database", "database_sa"):
                    mois = pd.to_datetime(d.date).dt.strftime("%Y-%m")
                    d.loc[mois == "2024-11", "lvl"] *= facteur
                    if encore:
                        d.loc[mois >= "2024-12", "lvl"] *= facteur
                return d
            al = lancer_entrees(fabrique.fabriquer(os.path.join(self.tmp, f"z{facteur:g}"), m), self.tmp, NOUVEAU)
            x = al[(al.series == "lvl") & (al.month == "2024-12")]
            self.assertNotIn("unusual new value", set(x.check), (facteur, x.to_string()))

    def test_trois_mois_revises_ne_sont_pas_agreges(self):
        """Exactly impossible_revised_max_months (3) revised months: one alert each (aggregated only above)."""
        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                i = derniere_valeur(d, "lvl")
                d.loc[[i - 10, i - 40, i - 70], "lvl"] = 0.0
            return d
        avant = ch.C["impossible_revised_min_share"]
        ch.C["impossible_revised_min_share"] = 0
        try:
            al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        finally:
            ch.C["impossible_revised_min_share"] = avant
        x = al[(al.series == "lvl") & (al.check == "impossible value")]
        self.assertEqual(len(x), 3)

    def test_autre_fichier_avec_une_autre_erreur_d_echelle(self):
        """The other file is fixed only when it carries the same ratio: x10 there and x1000 in the raw file, not fixed."""
        idx = pd.date_range("2023-01-01", periods=30, freq="MS")
        brut = pd.Series(100 + np.arange(30.0), index=idx)
        sa = brut.copy()
        brut.iloc[-1] *= 1000
        sa.iloc[-1] *= 10
        j, _ = self.ecrire_deux(brut, sa, brut.iloc[-1])
        self.assertEqual(j.file.tolist(), ["2025-07-01_database_corrected.csv"])

    def test_brut_jamais_corrige_si_le_fichier_de_l_alerte_ne_l_est_pas(self):
        """Raw file noisy (seasonal), adjusted file calm, a genuine fall to 0.095 in both, alert on the adjusted file:
        the adjusted value is left (not within its tolerance), so the raw one is left too, even if it would pass."""
        idx = pd.date_range("2018-01-01", periods=84, freq="MS")
        rng = np.random.default_rng(3)
        sa = pd.Series(100 * np.cumprod(1 + rng.normal(0.002, 0.01, 84)), index=idx)
        bruit = 10 ** rng.normal(0, 0.06, 84)
        bruit[-1] = bruit[-2]
        sa.iloc[-1] = sa.iloc[-2] * 0.095
        brut = sa * bruit
        self.assertTrue(pr.echelle_sure(brut, idx[-1], brut.iloc[-1] / brut.iloc[-2]))  # the raw file alone would pass
        self.assertFalse(pr.echelle_sure(sa, idx[-1], sa.iloc[-1] / sa.iloc[-2]))
        f = {}
        for nom, d in (("raw", brut), ("sa", sa)):
            f[nom] = os.path.join(self.tmp, f"{nom}.csv")
            pd.DataFrame({"date": d.index.strftime("%Y-%m-%d"), "x": d.values}).to_csv(f[nom], index=False)
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        al = pd.DataFrame([{"series": "x", "month": f"{idx[-1]:%Y-%m}", "check": "possible scale error",
                            "value": repr(float(sa.iloc[-1])), "proposal": repr(float(sa.iloc[-1]) * 10),
                            "proposal_method": "scale", "proposal_confidence": "recommended",
                            "proposal_base": "adjusted", "proposal_note": ""}])
        j, al2 = copie_corrigee.ecrire(al, f, os.path.join(self.tmp, "c"), "2025-07-01", "", cat)
        self.assertEqual(len(j), 0)
        self.assertIn("not applied", al2.corrected_copy.iloc[0])

    def test_panne_de_la_foret_sur_sa_propre_cible(self):
        """In alert mode, a forest failure is reported on the target "forest", not "ALL" (it verifies no other alert)."""
        nc = self.fabriquer()
        vraie, mode = ch.foret_semaine, ch.C.get("forest_mode")

        def panne(*a, **k):
            raise ValueError("test")
        ch.foret_semaine, ch.C["forest_mode"] = panne, "alert"
        try:
            al = lancer_entrees(nc, self.tmp, DERNIERE)
        finally:
            ch.foret_semaine, ch.C["forest_mode"] = vraie, mode
        x = al[al.check == "check could not run"]
        self.assertEqual(x.series.tolist(), ["forest"])

    def test_inf_inchange_n_est_pas_une_revision(self):
        idx = pd.date_range("2020-01-01", periods=30, freq="MS")
        x = pd.Series(100.0 + np.arange(30), index=idx)
        x.iloc[20] = np.inf
        self.assertEqual(ch.valeurs_impossibles(x, x.copy(), 12), [])
        neuf = pd.concat([x, pd.Series([np.inf], index=[idx[-1] + pd.DateOffset(months=1)])])
        self.assertEqual(len(ch.valeurs_impossibles(neuf, x, 12)), 1)  # an old Inf does not blind the check
        x2 = x.copy(); x2.iloc[25] = -999.0
        self.assertEqual(len(ch.valeurs_impossibles(x2, x, 12)), 1)  # nor the revised months
        propre = x.copy(); propre.iloc[20] = 120.0
        self.assertEqual(len(ch.valeurs_impossibles(neuf, propre, 12)), 2)  # revised to Inf, and the new Inf

    def test_continuation_avec_la_tolerance_propre(self):
        """A following month 8% below the corrected one in a calm series (beyond its own tolerance, within the floor
        of 0.05): not divided along."""
        d = pd.DataFrame({"date": pd.date_range("2023-01-01", periods=30, freq="MS").strftime("%Y-%m-%d"),
                          "x": 100 + np.arange(30.0)})
        d.loc[27, "x"] *= 1000
        d.loc[28, "x"] = d.loc[27, "x"] * 0.92
        f = os.path.join(self.tmp, "db.csv")
        d.to_csv(f, index=False)
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        al = pd.DataFrame([{"series": "x", "month": d.date[27][:7], "check": "possible scale error",
                            "value": repr(float(d.x[27])), "proposal": repr(float(d.x[27]) / 1000),
                            "proposal_method": "scale", "proposal_confidence": "recommended", "proposal_base": "raw",
                            "proposal_note": ""}])
        j, _ = copie_corrigee.ecrire(al, {"raw": f}, os.path.join(self.tmp, "c"), "2025-07-01", "", cat)
        self.assertEqual(j.month.tolist(), [d.date[27][:7]])

    def test_tolerance_propre_plafonnee(self):
        idx = pd.date_range("2018-01-01", periods=60, freq="MS")
        s = pd.Series(10 ** np.random.default_rng(4).normal(2, 0.3, 60), index=idx)  # very volatile
        self.assertEqual(pr.tolerance_propre(s, idx[-1]), pr.ECHELLE["plafond"])

    def test_copie_n_eloigne_jamais_de_la_reference(self):
        """A "scale" alert whose fix would move the value further from its reference (previous month out of line,
        new value closer to the median) is refused even when the ratio passes the series' tolerance."""
        idx = pd.date_range("2018-01-01", periods=60, freq="MS")
        s = pd.Series(100 * 10 ** np.random.default_rng(5).normal(0, 0.02, 60), index=idx)
        s.iloc[-2], s.iloc[-1] = 1.0, 11.0
        self.assertTrue(pr.echelle_sure(s, idx[-1], 11.0))
        self.assertEqual(round(pr.reference_echelle(s, idx[-1])), round(pr.mediane_avant(s, idx[-2])))
        f = os.path.join(self.tmp, "db.csv")
        pd.DataFrame({"date": idx.strftime("%Y-%m-%d"), "x": s.values}).to_csv(f, index=False)
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        al = pd.DataFrame([{"series": "x", "month": f"{idx[-1]:%Y-%m}", "check": "possible scale error",
                            "value": "11.0", "proposal": "1.1", "proposal_method": "scale",
                            "proposal_confidence": "recommended", "proposal_base": "raw", "proposal_note": ""}])
        j, _ = copie_corrigee.ecrire(al, {"raw": f}, os.path.join(self.tmp, "c"), "2025-07-01", "", cat)
        self.assertEqual(len(j), 0)

    def test_serie_qui_revient_avec_tout_son_historique(self):
        """Last week only the last 24 months of lvl; this week its whole history and a new month up 30%: the new month
        is judged (unusual value), the months added back are not new values (no repeated value, no unusual value)."""
        semaine_avant = S[S.index(NOUVEAU) - 1]

        def m(s_, nom, d):
            if s_ is not None and nom in ("database", "database_sa"):
                if s_ == semaine_avant:
                    i = derniere_valeur(d, "lvl")
                    d.loc[d.index < i - 23, "lvl"] = np.nan
                elif s_ == NOUVEAU:
                    i = derniere_valeur(d, "lvl")
                    d.loc[i, "lvl"] = d.loc[i - 1, "lvl"] * 1.3
                    d.loc[i - 60, "lvl"] = d.loc[i - 61, "lvl"]  # an old repeated value, history only
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        x = al[al.series == "lvl"]
        self.assertIn("unusual new value", set(x.check), x.to_string())
        self.assertEqual(set(x[x.check.isin(["unusual new value", "repeated value"])].month), {"2024-12"})
        self.assertIn("values added to the history", set(x.check))  # shown once, to check

    def test_reference_d_une_erreur_revisee_en_une_autre(self):
        """Last week x1000, now x10: still a scale error, whose follow-up reference is the value at the right scale
        (not last week's x1000)."""
        def m(s_, nom, d):
            if s_ is not None and nom in ("database", "database_sa"):
                x = pd.to_datetime(d.date) == pd.Timestamp("2022-06-01")
                if s_ == S[S.index(NOUVEAU) - 1]:
                    d.loc[x, "lvl"] = d.loc[x, "lvl"] * 1000
                elif s_ == NOUVEAU:
                    d.loc[x, "lvl"] = d.loc[x, "lvl"] * 10
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        x = al[(al.series == "lvl") & (al.check == "possible scale error") & (al.month == "2022-06")]
        self.assertEqual(len(x), 1)
        self.assertAlmostEqual(float(x.ref.iloc[0]), float(x.value.iloc[0]) / 10, places=6)

    def test_proposition_d_un_bloc_revise(self):
        """Every month of a block revised x1000 (adjusted file) gets the value at the right scale as its proposal, not a
        trend from a wrong previous month; the new-month scale error's reference is the value at the right scale."""
        def m(s_, nom, d):
            if s_ == NOUVEAU and nom in ("database", "database_sa"):
                x = pd.to_datetime(d.date).isin(pd.to_datetime(["2022-06-01", "2022-07-01", "2022-08-01"]))
                d.loc[x, "lvl"] = d.loc[x, "lvl"] * 1000
                d.loc[derniere_valeur(d, "lvl"), "lvl"] = d.loc[derniere_valeur(d, "lvl"), "lvl"] * 1000
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        x = al[(al.series == "lvl") & (al.check == "possible scale error")]
        for _, r in x.iterrows():
            self.assertEqual(r.proposal_method, "scale", r.month)
            self.assertAlmostEqual(float(r.proposal), float(r.value) / 1000, places=6)
            self.assertAlmostEqual(float(r.ref), float(r.value) / 1000, places=6)
        self.assertIn("2024-12", set(x.month))  # the new month too

    def test_bloc_revise_apres_un_mois_deja_faux(self):
        """A month already wrong last week (x1000, unrevised) and the next month revised x1000 now: the revised month is
        judged against the median of the 12 months before: a scale error, not a large revision for information."""
        def m(s_, nom, d):
            if s_ is not None and nom in ("database", "database_sa"):
                x = pd.to_datetime(d.date)
                if s_ >= S[S.index(NOUVEAU) - 1]:
                    d.loc[x == pd.Timestamp("2022-06-01"), "lvl"] = d.loc[x == pd.Timestamp("2022-06-01"), "lvl"] * 1000
                if s_ == NOUVEAU:
                    d.loc[x == pd.Timestamp("2022-07-01"), "lvl"] = d.loc[x == pd.Timestamp("2022-07-01"), "lvl"] * 1000
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        x = al[(al.series == "lvl") & (al.month == "2022-07")]
        self.assertIn("possible scale error", set(x.check))

    def test_tolerance_du_rapport_revise(self):
        """A month revised x7 (not close to a power of 10): a large revision, not a scale error."""
        def m(s_, nom, d):
            if s_ == NOUVEAU and nom in ("database", "database_sa"):
                x = pd.to_datetime(d.date) == pd.Timestamp("2022-06-01")
                d.loc[x, "lvl"] = d.loc[x, "lvl"] * 7
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        x = al[(al.series == "lvl") & (al.month == "2022-06")]
        self.assertEqual(x.check.tolist(), ["large revision"])

    def test_vraie_chute_revisee_alignee_sur_le_mois_suivant(self):
        """A month revised to -90%, in line with the following month already low and unrevised: a large revision, not a
        scale error (a genuine fall revised in)."""
        def m(s_, nom, d):
            if s_ is not None and nom in ("database", "database_sa"):
                x = pd.to_datetime(d.date)
                if s_ >= S[S.index(NOUVEAU) - 1]:
                    d.loc[x >= pd.Timestamp("2022-07-01"), "lvl"] = d.loc[x >= pd.Timestamp("2022-07-01"), "lvl"] / 10
                if s_ == NOUVEAU:
                    d.loc[x == pd.Timestamp("2022-06-01"), "lvl"] = d.loc[x == pd.Timestamp("2022-06-01"), "lvl"] / 10
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        x = al[(al.series == "lvl") & (al.month == "2022-06")]
        self.assertNotIn("possible scale error", set(x.check))

    def test_bloc_de_mois_revises_a_la_mauvaise_echelle(self):
        """Three consecutive months revised x1000: three scale errors (the same error), not one and two large revisions;
        the follow-up reference is the value at the right scale; the copy leaves revised values to a person."""
        def m(s_, nom, d):
            if s_ == NOUVEAU and nom in ("database", "database_sa"):
                x = pd.to_datetime(d.date).isin(pd.to_datetime(["2022-06-01", "2022-07-01", "2022-08-01"]))
                d.loc[x, "lvl"] = d.loc[x, "lvl"] * 1000
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        x = al[(al.series == "lvl") & (al.check == "possible scale error")]
        self.assertEqual(x.month.tolist(), ["2022-06", "2022-07", "2022-08"])
        r = x.iloc[0]
        self.assertAlmostEqual(float(r.ref), float(r.value) / 1000, places=6)
        self.assertEqual(set(x.corrected_copy), {""})
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "rapports", "corrected", f"{NOUVEAU}_corrections.csv")))

    def test_valeur_ajoutee_a_la_mauvaise_echelle(self):
        """A filled hole at x1000 is labelled a scale error (month of the hole), not only "values added"."""
        semaine_avant = S[S.index(NOUVEAU) - 1]

        def m(s_, nom, d):
            if s_ is not None and nom in ("database", "database_sa"):
                x = pd.to_datetime(d.date) == pd.Timestamp("2022-06-01")
                if s_ == semaine_avant:
                    d.loc[x, "lvl"] = np.nan
                elif s_ == NOUVEAU:
                    d.loc[x, "lvl"] = d.loc[x, "lvl"] * 1000
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        x = al[(al.series == "lvl") & (al.check == "possible scale error")]
        self.assertEqual(x.month.tolist(), ["2022-06"])

    def test_mois_revise_a_la_mauvaise_echelle(self):
        """A past month revised to x1000 of last week's value is a possible scale error (severity 3), not a large
        revision for information."""
        def m(s_, nom, d):
            if s_ == NOUVEAU and nom in ("database", "database_sa"):
                x = pd.to_datetime(d.date) == pd.Timestamp("2022-06-01")
                d.loc[x, "lvl"] = d.loc[x, "lvl"] * 1000
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        x = al[(al.series == "lvl") & (al.month == "2022-06")]
        self.assertEqual(x.check.tolist(), ["possible scale error"])
        self.assertEqual(x.severity.tolist(), ["3"])
        self.assertIn("revised from", x.detail.iloc[0])

    def test_zeros_eparpilles(self):
        """4 scattered past months revised to 0 (more than 3, but a small share of the history): one alert each, with
        its month, and left empty in the copy; not the single alert of a shifted history."""
        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                i = derniere_valeur(d, "lvl")
                d.loc[[i - 10, i - 40, i - 70, i - 100], "lvl"] = 0.0
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        x = al[(al.series == "lvl") & (al.check == "impossible value")]
        self.assertEqual(len(x), 4)
        self.assertTrue((x.month != "").all())
        j = pd.read_csv(os.path.join(self.tmp, "rapports", "corrected", f"{NOUVEAU}_corrections.csv"), sep=";", dtype=str)
        self.assertEqual(len(j[j.file == f"{NOUVEAU}_database_corrected.csv"]), 4)

    def test_fichier_de_la_semaine_d_avant_illisible(self):
        idx = pd.date_range("2023-01-01", periods=40, freq="MS")
        brut = pd.Series(100 + np.arange(40.0), index=idx)
        f = {}
        for nom, d in (("raw", brut.where(brut.index != idx[30], -999.0)), ("sa", brut)):
            f[nom] = os.path.join(self.tmp, f"{nom}.csv")
            pd.DataFrame({"date": d.index.strftime("%Y-%m-%d"), "x": d.values}).to_csv(f[nom], index=False)
        abime = os.path.join(self.tmp, "abime.csv")
        with open(abime, "w") as g:
            g.write('date,x\n"2023-01-01,1\n,,,\n')
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        al = pd.DataFrame([{"series": "x", "month": f"{idx[30]:%Y-%m}", "check": "impossible value", "value": "-999.0",
                            "proposal": "130.0", "proposal_method": "last_week", "proposal_confidence": "x",
                            "proposal_base": "raw", "proposal_note": ""}])
        j, _ = copie_corrigee.ecrire(al, f, os.path.join(self.tmp, "c"), "2025-07-01", "", cat,
                                     precedents={"raw": abime, "sa": abime})
        self.assertIn("2025-07-01_database_corrected.csv", set(j.file))  # treated as missing: the raw cell still emptied

    def test_valeur_impossible_confirmee_par_la_source(self):
        """A value at or below zero that the source has too: keep, never left empty."""
        idx = pd.date_range("2015-01-01", periods=60, freq="MS")
        avant = pd.DataFrame({"x": 100 + np.arange(60.0)}, index=idx)
        s = avant.copy()
        s.iloc[40, 0] = 0.0
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        al = pd.DataFrame([{"check": "impossible value", "series": "x", "month": f"{idx[40]:%Y-%m}", "base": "raw",
                            "severity": 3, "value": "0.0", "detail": "x: 0, revised from 140"}])
        r = ch.ajouter_propositions(al, cat, {"raw": (s, avant), "sa": (None, None)}, (s.copy(), {"x": "same source and code"}))
        self.assertEqual(r.iloc[0].proposal_method, "keep")
        self.assertEqual(copie_corrigee.actions(r, cat), {})

    def test_repli_quand_la_methode_est_impossible(self):
        """The method first in the order gives a value at or below zero: the next one is shown, with its own label."""
        idx = pd.date_range("2015-01-01", periods=60, freq="MS")
        avant = pd.DataFrame({"x": 100 + np.arange(60.0)}, index=idx)
        s = avant.copy()
        s.iloc[40, 0] = -999.0
        source = s.copy()
        source.iloc[40, 0] = -3.0  # the source has another impossible value: not a replacement, not a confirmation
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        al = pd.DataFrame([{"check": "impossible value", "series": "x", "month": f"{idx[40]:%Y-%m}", "base": "raw",
                            "severity": 3, "value": "-999.0", "detail": "x: -999, revised from 140"}])
        r = ch.ajouter_propositions(al, cat, {"raw": (s, avant), "sa": (None, None)}, (source, {"x": "same source and code"})).iloc[0]
        self.assertEqual((r.proposal_method, float(r.proposal)), ("last_week", 140.0))
        self.assertEqual(r.proposal_confidence, pr.confiance("impossible value (revised)", "last_week"))

    def test_mois_correct_apres_une_erreur_d_echelle(self):
        """Two new months in one week, only the first x1000: the second (correct) month is neither flagged as a scale
        error nor multiplied by 1000 in the copy (07.12.2026, review)."""
        vrai = {}

        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                i = derniere_valeur(d, "lvl")
                vrai[nom] = d.loc[i, "lvl"]
                d.loc[i + 1, "lvl"] = d.loc[i, "lvl"] * 1.003  # a second new month, correct
                d.loc[i, "lvl"] *= 1000  # the first new month, x1000
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        x = al[(al.series == "lvl") & (al.check == "possible scale error")]
        self.assertEqual(len(x), 1)
        j = pd.read_csv(os.path.join(self.tmp, "rapports", "corrected", f"{NOUVEAU}_corrections.csv"), sep=";", dtype=str)
        self.assertEqual(sorted(set(j.month)), [x.iloc[0].month])
        for _, r in j.iterrows():
            self.assertLess(float(r.corrected), float(r.original))  # only the x1000 month, brought down
        autre = al[(al.series == "lvl") & (al.month != x.iloc[0].month) & (al.proposal != "")]
        for _, r in autre.iterrows():  # no proposal built on the wrong month (x1000) for the correct one
            self.assertLess(float(r.proposal), 10 * vrai["database"], r.to_dict())

    def test_erreur_restee_et_mois_suivant_correct(self):
        """The x1000 month stays in the database; the next month arrives correct: not a scale error."""
        idx = pd.date_range("2018-01-01", periods=84, freq="MS")
        s = pd.Series(100 * 1.002 ** np.arange(84), index=idx)
        s.iloc[-2] *= 1000
        r, k, ok = pr.rapport_echelle(s, idx[-1])
        self.assertFalse(ok)
        self.assertEqual(pr.candidates(s, idx[-1], True).get("scale"), None)
        self.assertTrue(pr.rapport_echelle(s, idx[-2])[2])  # the wrong month itself is still a scale error

    def test_vraie_chute_n_est_pas_une_erreur_d_echelle(self):
        """A genuine fall of 88% in a calm series (ratio 0.12, within the old 0.15 tolerance of /10): not a scale
        error, no "value fixed"; a real /10 still is."""
        idx = pd.date_range("2018-01-01", periods=84, freq="MS")
        rng = np.random.default_rng(1)
        s = pd.Series(100 * np.cumprod(1 + rng.normal(0.002, 0.01, 84)), index=idx)
        chute = s.copy()
        chute.iloc[-1] = chute.iloc[-2] * 0.12
        self.assertFalse(pr.rapport_echelle(chute, idx[-1])[2])
        dix = s.copy()
        dix.iloc[-1] = dix.iloc[-1] / 10
        self.assertTrue(pr.rapport_echelle(dix, idx[-1])[2])
        self.assertLessEqual(pr.tolerance_echelle(s, idx[-1]), 0.15)
        self.assertGreaterEqual(pr.tolerance_echelle(s, idx[-1]), 0.02)

    def test_copie_refuse_d_eloigner_la_valeur(self):
        """Second line of defence: a "scale" proposal that would move the value away from its reference is refused."""
        idx = pd.date_range("2023-01-01", periods=30, freq="MS")
        brut = pd.Series(100 + np.arange(30.0), index=idx)
        j, al = self.ecrire_deux(brut, brut.copy(), float(brut.iloc[-1]) * 1e6)  # prepare files
        f = {n: os.path.join(self.tmp, f"{n}.csv") for n in ("raw", "sa")}
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        al = pd.DataFrame([{"series": "x", "month": f"{idx[-1]:%Y-%m}", "check": "possible scale error",
                            "value": repr(float(brut.iloc[-1])), "proposal": repr(float(brut.iloc[-1]) * 1000),
                            "proposal_method": "scale", "proposal_confidence": "recommended", "proposal_base": "raw",
                            "proposal_note": ""}])
        j, _ = copie_corrigee.ecrire(al, f, os.path.join(self.tmp, "g"), "2025-07-01", "", cat)
        self.assertEqual(len(j), 0)

    def test_reference_du_catalogue_recreee(self):
        nc = self.fabriquer()
        lancer_entrees(nc, self.tmp, DERNIERE)  # first run: no reference copy yet
        with open(os.path.join(self.tmp, "rapports", f"check_{DERNIERE}.md")) as g:
            self.assertIn("no reference copy of the catalogue was found", g.read())
        lancer_entrees(nc, self.tmp, DERNIERE)
        with open(os.path.join(self.tmp, "rapports", f"check_{DERNIERE}.md")) as g:
            self.assertNotIn("no reference copy of the catalogue was found", g.read())

    def test_catalogue_ou_parametres_abimes(self):
        """Catalogue or model list unreadable or empty: a short report saying no check could run, never a crash."""
        for quoi, contenu in [("nowcast_data_update/helper/catalog.csv", ""),
                              ("update_unctad_nowcasts/parameters.csv", "target_variable,explanatory_variables\n")]:
            tmp = tempfile.mkdtemp(prefix="test_abime_")
            try:
                nc = fabrique.fabriquer(tmp)
                with open(os.path.join(nc, quoi), "w") as g:
                    g.write(contenu)
                al = lancer_entrees(nc, tmp, DERNIERE)
                self.assertEqual(al.check.tolist(), ["file unreadable"], quoi)
                self.assertIn("models", al.columns)  # same columns as every week (the dashboard groups on them)
                with open(os.path.join(tmp, "rapports", f"check_{DERNIERE}.md")) as g:
                    self.assertIn("No check could run", g.read())
            finally:
                shutil.rmtree(tmp, ignore_errors=True)

    def test_echelle_cas_difficiles(self):
        """A genuine permanent x10 shift is flagged once (its first month), not every month after; a Covid-like collapse
        with a slow recovery is never taken for a scale error; after two wrong months, the correct month is not taken
        for one (07.12.2026, second review)."""
        idx = pd.date_range("2015-01-01", periods=96, freq="MS")
        base = pd.Series(100 * 1.002 ** np.arange(96), index=idx)
        dix = base.copy()
        dix.iloc[80:] *= 10  # unit change at the source from month 80
        flags = [m for m in idx[60:] if pr.rapport_echelle(dix, m)[2]]
        self.assertEqual(flags, [idx[80]])
        covid = base.copy()
        covid.iloc[80:] = covid.iloc[80:] * np.r_[0.05, 0.07, 0.101, 0.2, 0.4, 0.7, np.ones(10)]
        self.assertEqual([m for m in idx[81:] if pr.rapport_echelle(covid, m)[2]], [])
        deux = base.copy()
        deux.iloc[[80, 81]] *= 1000
        self.assertTrue(pr.rapport_echelle(deux, idx[80])[2])
        self.assertFalse(pr.rapport_echelle(deux, idx[82])[2])  # the correct month after the two wrong ones
        self.assertNotIn("scale", pr.candidates(deux, idx[82], True))
        tr = pr.candidates(deux, idx[82], True).get("trend")
        self.assertTrue(tr is None or tr < 10 * base.iloc[82])  # never a proposal built on the wrong months

    def test_echelle_continuee_avec_la_tolerance_de_la_serie(self):
        """The "continued" months of a scale error in the copy use the series' tolerance: a month that moved more than
        it (here -25% after the correction) is not divided along."""
        d = pd.DataFrame({"date": pd.date_range("2023-01-01", periods=30, freq="MS").strftime("%Y-%m-%d"),
                          "x": 100 + np.arange(30.0)})
        d.loc[27, "x"] *= 1000
        d.loc[28, "x"] = d.loc[27, "x"] * 0.75  # still x1000 but 25% below: beyond the series tolerance, within 0.15
        f = os.path.join(self.tmp, "db.csv")
        d.to_csv(f, index=False)
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        al = pd.DataFrame([{"series": "x", "month": d.date[27][:7], "check": "possible scale error",
                            "value": repr(float(d.x[27])), "proposal": repr(float(d.x[27]) / 1000),
                            "proposal_method": "scale", "proposal_confidence": "recommended", "proposal_base": "raw",
                            "proposal_note": ""}])
        j, _ = copie_corrigee.ecrire(al, {"raw": f}, os.path.join(self.tmp, "c"), "2025-07-01", "", cat)
        self.assertEqual(j.month.tolist(), [d.date[27][:7]])

    def test_rien_a_corriger(self):
        def m(s, nom, d):  # an unusual value is flagged and proposed, never corrected
            if s == NOUVEAU and nom in ("database", "database_sa"):
                i = derniere_valeur(d, "lvl")
                d.loc[i, "lvl"] *= 1.6
            return d
        for nc in (self.fabriquer(), fabrique.fabriquer(os.path.join(self.tmp, "b"), m)):
            al = lancer_entrees(nc, self.tmp, NOUVEAU)
            self.assertFalse(os.path.exists(os.path.join(self.tmp, "rapports", "corrected", f"{NOUVEAU}_corrections.csv")))
            self.assertEqual(set(al.corrected_copy) - {""}, set())
            with open(os.path.join(self.tmp, "rapports", f"check_{NOUVEAU}.md")) as g:
                self.assertIn("No automatic correction this week", g.read())

    def test_erreur_d_echelle_qui_continue(self):
        """The last two months x1/1000: the check flags the first (the second looks normal next to it); the copy
        fixes both, and stops at the first month that is back to normal."""
        d = pd.DataFrame({"date": pd.date_range("2023-01-01", periods=30, freq="MS").strftime("%Y-%m-%d"),
                          "x": 100 + np.arange(30.0)})
        vrai = d.x.copy()
        d.loc[[27, 28], "x"] /= 1000
        f = os.path.join(self.tmp, "db.csv")
        d.to_csv(f, index=False)
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        al = pd.DataFrame([{"series": "x", "month": d.date[27][:7], "check": "possible scale error",
                            "value": f"{d.x[27]:.10g}", "proposal": f"{d.x[27] * 1000:.10g}", "proposal_method": "scale",
                            "proposal_confidence": "recommended", "proposal_base": "raw", "proposal_note": ""}])
        j, _ = copie_corrigee.ecrire(al, {"raw": f}, os.path.join(self.tmp, "c"), "2025-07-01", "", cat)
        self.assertEqual(j.month.tolist(), [d.date[27][:7], d.date[28][:7]])
        self.assertEqual(j.check.tolist(), ["possible scale error", "possible scale error (continued)"])
        self.assertTrue(np.allclose(j.corrected.astype(float), vrai[[27, 28]], rtol=1e-9))
        copie = pd.read_csv(os.path.join(self.tmp, "c", "2025-07-01_database_corrected.csv"))
        self.assertTrue(np.allclose(copie.x, vrai, rtol=1e-9))  # month 29 (normal) untouched

    def test_ne_change_pas_une_autre_valeur(self):
        """The file no longer holds the flagged value (it was read again, or changed): nothing is changed."""
        d = pd.DataFrame({"date": pd.date_range("2023-01-01", periods=30, freq="MS").strftime("%Y-%m-%d"),
                          "x": 100 + np.arange(30.0)})
        d.loc[29, "x"] = 129000.0
        f = os.path.join(self.tmp, "db.csv")
        d.to_csv(f, index=False)
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        al = pd.DataFrame([{"series": "x", "month": "2025-06", "check": "possible scale error", "value": "129000",
                            "proposal": "129", "proposal_method": "scale", "proposal_confidence": "recommended",
                            "proposal_base": "raw", "proposal_note": ""}])
        j, _ = copie_corrigee.ecrire(al, {"raw": f}, os.path.join(self.tmp, "c"), "2025-07-01", "", cat)
        self.assertEqual(len(j), 1)
        j, al2 = copie_corrigee.ecrire(al.assign(value="128000"), {"raw": f}, os.path.join(self.tmp, "c2"), "2025-07-01", "", cat)
        self.assertEqual(len(j), 0)
        self.assertEqual(set(al2.corrected_copy), {""})
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "c2", "2025-07-01_database_corrected.csv")))

    def test_modifier_garde_le_format(self):
        texte = '"date","a","b"\r\n2024-01-01,1.5,NA\r\n2024-02-01,1500,2\r\n2024-03-01,1.7,3\r\n'
        nouveau, faits = copie_corrigee.modifier(texte, {("a", pd.Timestamp("2024-02-01")): 1.5,
                                                          ("b", pd.Timestamp("2024-03-01")): np.nan}, "NA")
        self.assertEqual(nouveau, '"date","a","b"\r\n2024-01-01,1.5,NA\r\n2024-02-01,1.5,2\r\n2024-03-01,1.7,NA\r\n')
        self.assertEqual(len(faits), 2)

    def test_confirmee_par_la_source_non_corrigee(self):
        al = pd.DataFrame([{"series": "x", "month": "2024-12", "check": "possible scale error", "proposal": "5",
                            "proposal_method": "keep", "proposal_confidence": "confirmed by the source",
                            "proposal_note": ""},
                           {"series": "y", "month": "2024-12", "check": "impossible value", "proposal": "-5",
                            "proposal_method": "keep", "proposal_confidence": "confirmed by the source",
                            "proposal_note": ""}])
        self.assertEqual(copie_corrigee.actions(al), {})

    def serie(self):
        idx = pd.date_range("2015-01-01", periods=120, freq="MS")
        rng = np.random.default_rng(0)
        return pd.DataFrame({"x": 100 * np.cumprod(1 + rng.normal(0.002, 0.01, 120))}, index=idx)

    def test_valeur_changee_depuis_l_alerte(self):
        s = self.serie()
        s.iloc[-1, 0] *= 1000
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        base = {"check": "possible scale error", "series": "x", "month": f"{s.index[-1]:%Y-%m}", "base": "raw",
                "severity": 3}
        al = pd.DataFrame([dict(base, value=f"{s.iloc[-1, 0] / 1000:.10g}")])  # flagged a week ago, since corrected
        r = ch.ajouter_propositions(al, cat, {"raw": (s, None)}, None).iloc[0]
        self.assertEqual(r.proposal, "")
        self.assertTrue(r.proposal_note.startswith("value changed since it was flagged"))
        al = pd.DataFrame([dict(base, value=f"{s.iloc[-1, 0]:.10g}")])
        self.assertEqual(ch.ajouter_propositions(al, cat, {"raw": (s, None)}, None).iloc[0].proposal_method, "scale")

    def test_une_proposition_par_valeur(self):
        s = self.serie()
        s.iloc[-1, 0] *= 1000
        cat = pd.DataFrame({"transformation": ["growthr"]}, index=["x"])
        mois = f"{s.index[-1]:%Y-%m}"
        al = pd.DataFrame([{"check": "unusual new value", "series": "x", "month": mois, "base": "raw", "severity": 2},
                           {"check": "possible scale error", "series": "x", "month": mois, "base": "raw", "severity": 3}])
        r = ch.ajouter_propositions(al, cat, {"raw": (s, None)}, None)
        self.assertEqual((r.proposal != "").sum(), 1)
        self.assertEqual(r.loc[r.proposal != "", "check"].iloc[0], "possible scale error")
        self.assertEqual(r.loc[0, "proposal_note"], 'see the proposal for "possible scale error"')


class SuiviRevue(unittest.TestCase):
    """Follow-up and review log (07.12.2026, review): verdicts kept for persistent alerts, keys without the month for
    the source-gap checks, review log saved by Excel, malformed rows reported."""
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="suivi_revue_")
        self.journal = os.path.join(self.tmp, "journal.csv")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def alerte(self, check="newer data at the source", target="x_demo_ez", month="2026-09"):
        return pd.DataFrame([{"check": check, "target": target, "severity": 2, "detail": "gap", "month": month}])

    def suivre(self, al, run):
        return suivi.suivre(al, "sources", run, os.path.join(self.tmp, "etat"), self.journal)

    def ecrire_journal(self, lignes, bom=False):
        with open(self.journal, "w", encoding="utf-8-sig" if bom else "utf-8") as g:
            g.write("date;side;check;target;month;verdict;comment\n" + "".join(l + "\n" for l in lignes))

    def test_verdict_garde_pour_une_alerte_persistante(self):
        vue, _ = self.suivre(self.alerte(), "2026-11-03")
        self.assertEqual(vue.status.tolist(), ["new"])
        self.ecrire_journal(["2026-11-05;sources;newer data at the source;x_demo_ez;;false alarm;different series"])
        vue, fermees = self.suivre(self.alerte(), "2026-11-10")
        self.assertEqual(len(vue), 0)
        self.assertEqual(fermees.status.tolist(), ["closed after review"])
        for run in ("2026-11-17", "2026-11-24"):  # still firing: stays closed, listed only once
            vue, fermees = self.suivre(self.alerte(), run)
            self.assertEqual((len(vue), len(fermees)), (0, 0), run)
        vue, fermees = self.suivre(self.alerte().iloc[0:0], "2026-12-01")  # stops firing: nothing listed
        self.assertEqual((len(vue), len(fermees)), (0, 0))
        self.suivre(self.alerte().iloc[0:0], "2026-12-08")
        vue, _ = self.suivre(self.alerte(), "2026-12-15")  # back after a two-week pause: a new episode
        self.assertEqual(vue.status.tolist(), ["new"])

    def test_verdict_leve_quand_l_alerte_d_etat_s_aggrave(self):
        """A closing verdict on a state alert stops applying when its severity rises (late data 2 -> 3): new episode."""
        al = lambda g: pd.DataFrame([{"check": "late data", "target": "x", "severity": g, "detail": "late", "month": ""}])
        su = lambda a, run: suivi.suivre(a, "inputs", run, os.path.join(self.tmp, "etat"), self.journal)
        su(al(2), "2026-11-03")
        self.ecrire_journal(["2026-11-05;inputs;late data;x;;real change;discontinued"])
        for run in ("2026-11-10", "2026-11-17"):
            vue, _ = su(al(2), run)
            self.assertEqual(len(vue), 0, run)
        vue, _ = su(al(3), "2026-11-24")
        self.assertEqual(vue.status.tolist(), ["new"])
        self.assertIn("severity 2 when closed, now 3", vue.detail.iloc[0])
        vue, _ = su(al(3), "2026-12-01")  # the old verdict does not apply to the new episode
        self.assertEqual(vue.status.tolist(), ["ongoing"])

    def test_gravite_vue_par_le_relecteur(self):
        """The verdict is written after reading the report at severity 2 and read the run after, when severity is
        already 3: the rise is seen (reference = last run's severity)."""
        al = lambda g: pd.DataFrame([{"check": "late data", "target": "x", "severity": g, "detail": "late", "month": ""}])
        su = lambda a, run: suivi.suivre(a, "inputs", run, os.path.join(self.tmp, "etat"), self.journal)
        su(al(2), "2026-11-03")
        self.ecrire_journal(["2026-11-05;inputs;late data;x;;false alarm;x"])
        vue, _ = su(al(3), "2026-11-10")
        self.assertEqual(vue.status.tolist(), ["new"])

    def test_verdict_du_jour_de_la_reouverture(self):
        """Reopened at run R: a verdict dated R already in the log at that run is the old one and is left out; a verdict
        written the same day after reading the report counts."""
        al = lambda g: pd.DataFrame([{"check": "late data", "target": "x", "severity": g, "detail": "late", "month": ""}])
        su = lambda a, run: suivi.suivre(a, "inputs", run, os.path.join(self.tmp, "etat"), self.journal)
        v1 = "2026-11-05;inputs;late data;x;;false alarm;x"
        su(al(2), "2026-11-03")
        self.ecrire_journal([v1])
        su(al(2), "2026-11-10")
        self.ecrire_journal([v1, "2026-11-17;inputs;late data;x;;false alarm;written before the run"])
        vue, _ = su(al(3), "2026-11-17")  # reopened: the row of that day already there is the old verdict
        self.assertEqual(vue.status.tolist(), ["new"])
        self.assertIn("a new verdict is needed", vue.detail.iloc[0])
        vue, _ = su(al(3), "2026-11-24")
        self.assertEqual(vue.status.tolist(), ["ongoing"])
        self.ecrire_journal([v1, "2026-11-17;inputs;late data;x;;false alarm;written before the run",
                             "2026-11-17;inputs;late data;x;;false alarm;written after reading the report"])
        vue, _ = su(al(3), "2026-12-01")  # the row written after the report closes it
        self.assertEqual(len(vue), 0)

    def test_verdict_avec_mois_sur_alerte_sans_mois_signale(self):
        al = pd.DataFrame([{"check": "late data", "target": "x", "severity": 2, "detail": "late", "month": ""}])
        self.ecrire_journal(["2026-11-05;inputs;late data;x;2026-09;false alarm;x"])
        vue, _ = suivi.suivre(al, "inputs", "2026-11-10", os.path.join(self.tmp, "etat"), self.journal)
        self.assertIn("review log row not applied", set(vue.check))
        self.assertIn("x", vue.target.tolist())  # the alert itself stays open

    def test_verdict_avec_mois_sur_ecart_de_source_n_est_pas_signale(self):
        """A month on a source-gap verdict is fine (the verdict applies whatever its month): not reported."""
        self.ecrire_journal(["2026-11-05;sources;newer data at the source;x_demo_ez;2026-09;false alarm;x"])
        vue, _ = self.suivre(self.alerte(), "2026-11-10")
        self.assertNotIn("review log row not applied", set(vue.check) if len(vue) else set())

    def test_valeurs_ajoutees_signalees_une_seule_fois(self):
        al = pd.DataFrame([{"check": "values added to the history", "target": "x", "severity": 2, "detail": "d",
                            "month": "2020-01"}])
        su = lambda a, run: suivi.suivre(a, "inputs", run, os.path.join(self.tmp, "etat"), self.journal)
        vue, _ = su(al, "2026-11-03")
        self.assertEqual(vue.status.tolist(), ["new"])
        vue, fermees = su(al.iloc[0:0], "2026-11-10")
        self.assertEqual((len(vue), len(fermees)), (0, 0))  # for information: not carried over, not "resolved"

    def test_index_unique_apres_le_suivi(self):
        """Rows of this run and rows carried from the state: one label each (fixed on 08.12.2026: duplicated
        labels stopped the report at the proposals)."""
        su = lambda a, run: suivi.suivre(a, "inputs", run, os.path.join(self.tmp, "etat"), self.journal)
        a1 = pd.DataFrame([{"check": "possible scale error", "target": "x", "severity": 3, "detail": "d", "month": "2020-01",
                            "value": "1000", "ref": "1"}])
        su(a1, "2026-11-03")
        a2 = pd.DataFrame([{"check": "late data", "target": "y", "severity": 2, "detail": "late", "month": ""}])
        vue, _ = su(a2, "2026-11-10")  # y from this run (label 0), x from the state (label 0 too before)
        self.assertEqual(len(vue), 2)
        self.assertTrue(vue.index.is_unique)

    def test_detail_sans_accumulation(self):
        al = pd.DataFrame([{"check": "possible scale error", "target": "x", "severity": 3, "detail": "d", "month": "2020-01",
                            "value": "1000", "ref": "1"}])
        su = lambda a, run: suivi.suivre(a, "inputs", run, os.path.join(self.tmp, "etat"), self.journal)
        su(al, "2026-11-03")
        for run in ("2026-11-10", "2026-11-17", "2026-11-24"):
            vue, _ = su(al.iloc[0:0], run)
        self.assertEqual(vue.detail.iloc[0].count("still open since"), 1)
        al2 = pd.DataFrame([{"check": "late data", "target": "y", "severity": 2, "detail": "late", "month": ""}])
        panne = pd.DataFrame([{"check": "check could not run", "target": "ALL", "severity": 3, "detail": "x", "month": ""}])
        su(al2, "2026-12-01")
        for run in ("2026-12-08", "2026-12-15", "2026-12-22"):
            vue, _ = su(panne, run)
        self.assertEqual(vue[vue.target == "y"].detail.iloc[0].count("not verified this run"), 1)

    def test_episode_rouvert_non_verifie_reste_ouvert(self):
        """Reopened episode, not firing next run while a check could not run: kept "not verified", not closed by the old
        verdict of the reopening day."""
        al = lambda g: pd.DataFrame([{"check": "late data", "target": "x", "severity": g, "detail": "late", "month": ""}])
        su = lambda a, run: suivi.suivre(a, "inputs", run, os.path.join(self.tmp, "etat"), self.journal)
        su(al(2), "2026-11-03")
        self.ecrire_journal(["2026-11-05;inputs;late data;x;;false alarm;x"])
        su(al(2), "2026-11-10")
        self.ecrire_journal(["2026-11-05;inputs;late data;x;;false alarm;x", "2026-11-17;inputs;late data;x;;false alarm;old"])
        su(al(3), "2026-11-17")  # reopened
        panne = pd.DataFrame([{"check": "check could not run", "target": "ALL", "severity": 3, "detail": "x", "month": ""}])
        vue, fermees = su(panne, "2026-11-24")
        self.assertIn("not verified", " ".join(vue[vue.target == "x"].detail))
        self.assertNotIn("x", fermees.target.tolist() if len(fermees) else [])

    def test_journal_illisible_garde_la_gravite_de_reference(self):
        """Log unreadable the week severity rises: shown; the next readable run still reopens (reference kept)."""
        al = lambda g: pd.DataFrame([{"check": "late data", "target": "x", "severity": g, "detail": "late", "month": ""}])
        su = lambda a, run: suivi.suivre(a, "inputs", run, os.path.join(self.tmp, "etat"), self.journal)
        bon = ["2026-11-05;inputs;late data;x;;false alarm;x"]
        su(al(2), "2026-11-03")
        self.ecrire_journal(bon)
        su(al(2), "2026-11-10")
        self.ecrire_journal(bon + ["2026-11-12;inputs;late data;x;2024-13;oops;bad row"])
        vue, _ = su(al(3), "2026-11-17")
        self.assertIn("x", vue.target.tolist())
        self.ecrire_journal(bon)
        vue, _ = su(al(3), "2026-11-24")
        self.assertEqual(vue[vue.target == "x"].status.tolist(), ["new"])

    def test_panne_d_une_autre_serie_ne_garde_pas_l_alerte(self):
        """A check that could not run on another series does not keep a closed, silent alert of this one."""
        self.suivre(self.alerte(), "2026-11-03")
        self.ecrire_journal(["2026-11-05;sources;newer data at the source;x_demo_ez;;false alarm;different series"])
        self.suivre(self.alerte(), "2026-11-10")
        panne = pd.DataFrame([{"check": "check could not run", "target": "autre", "severity": 3, "detail": "x", "month": ""}])
        self.suivre(panne, "2026-11-17")
        self.suivre(panne, "2026-11-24")
        vue, _ = self.suivre(self.alerte(), "2026-12-01")
        self.assertEqual(vue.status.tolist(), ["new"])

    def test_verdict_d_etat_redemande_apres_semaines_max(self):
        """A state alert closed by a verdict that keeps firing is asked again after semaines_max (8) weeks."""
        self.suivre(self.alerte(), "2026-09-01")
        self.ecrire_journal(["2026-09-02;sources;newer data at the source;x_demo_ez;;false alarm;different series"])
        runs = pd.date_range("2026-09-08", periods=9, freq="7D").strftime("%Y-%m-%d").tolist()
        for run in runs[:-1]:  # 2026-09-08 .. 2026-10-27: closed
            vue, _ = self.suivre(self.alerte(), run)
            self.assertEqual(len(vue), 0, run)
        vue, _ = self.suivre(self.alerte(), runs[-1])  # 2026-11-03, 8 weeks after the verdict
        self.assertEqual(vue.status.tolist(), ["new"])
        self.assertIn("older than 8 weeks", vue.detail.iloc[0])

    def test_pause_comptee_en_executions(self):
        """The one-run pause is counted in runs: a missing weekly run (14 days) keeps the verdict; two silent runs 3
        days apart do not; a run where a check could not run does not count as a pause."""
        self.suivre(self.alerte(), "2026-11-03")
        self.ecrire_journal(["2026-11-05;sources;newer data at the source;x_demo_ez;;false alarm;different series"])
        self.suivre(self.alerte(), "2026-11-10")
        self.suivre(self.alerte().iloc[0:0], "2026-11-24")  # 14 days later, silent
        vue, _ = self.suivre(self.alerte(), "2026-12-08")  # back the run after: still closed
        self.assertEqual(len(vue), 0)
        self.suivre(self.alerte().iloc[0:0], "2026-12-11")
        self.suivre(self.alerte().iloc[0:0], "2026-12-14")
        vue, _ = self.suivre(self.alerte(), "2026-12-17")  # two silent runs: a new episode
        self.assertEqual(vue.status.tolist(), ["new"])
        # degraded run: kept
        self.ecrire_journal(["2026-11-05;sources;newer data at the source;x_demo_ez;;false alarm;different series",
                             "2026-12-18;sources;newer data at the source;x_demo_ez;;false alarm;different series"])
        self.suivre(self.alerte(), "2026-12-22")
        panne = pd.DataFrame([{"check": "check could not run", "target": "ALL", "severity": 3, "detail": "x", "month": ""}])
        self.suivre(panne, "2026-12-29")
        self.suivre(self.alerte().iloc[0:0], "2027-01-05")
        vue, _ = self.suivre(self.alerte(), "2027-01-12")
        self.assertNotIn("x_demo_ez", vue.target.tolist() if len(vue) else [])

    def test_verdict_garde_quand_le_controle_fait_une_pause(self):
        """A source gap that pauses for a single week (the public side got a new month): the verdict still applies when
        it fires again; after a longer pause, a new episode."""
        self.suivre(self.alerte(), "2026-11-03")
        self.ecrire_journal(["2026-11-05;sources;newer data at the source;x_demo_ez;;false alarm;different series"])
        self.suivre(self.alerte(), "2026-11-10")
        vue, fermees = self.suivre(self.alerte().iloc[0:0], "2026-11-17")  # pause
        self.assertEqual((len(vue), len(fermees)), (0, 0))
        vue, fermees = self.suivre(self.alerte(), "2026-11-24")  # back: still closed, silent
        self.assertEqual((len(vue), len(fermees)), (0, 0))
        for run in ("2026-12-01", "2026-12-08"):
            self.suivre(self.alerte().iloc[0:0], run)  # silent for two weeks: a later return is a new episode
        vue, _ = self.suivre(self.alerte(), "2026-12-15")
        self.assertEqual(vue.status.tolist(), ["new"])

    def test_mois_qui_avance(self):
        """Production moves from 2026-09 to 2026-12 while still behind the source: the same alert, still open."""
        self.suivre(self.alerte(month="2026-10"), "2026-11-24")
        vue, fermees = self.suivre(self.alerte(month="2027-01"), "2026-12-01")
        self.assertEqual(vue.status.tolist(), ["ongoing"])
        self.assertEqual(len(fermees), 0)
        self.ecrire_journal(["2026-12-02;sources;newer data at the source;x_demo_ez;2026-10;known issue;frozen"])
        vue, _ = self.suivre(self.alerte(month="2027-02"), "2026-12-08")  # a verdict given for another month applies
        self.assertEqual(vue.status.tolist(), ["known issue"])
        # other checks keep the month in the key
        self.suivre(self.alerte(check="value differs from the source", month="2026-08"), "2026-11-24")
        vue, _ = self.suivre(self.alerte(check="value differs from the source", month="2026-09"), "2026-12-01")
        self.assertEqual(vue.status.tolist(), ["new"])

    def test_journal_enregistre_par_excel(self):
        self.suivre(self.alerte(), "2026-11-03")
        self.ecrire_journal(["2026-11-05;sources;newer data at the source;x_demo_ez;;known issue;frozen"], bom=True)
        vue, _ = self.suivre(self.alerte(), "2026-11-10")
        self.assertEqual(vue.status.tolist(), ["known issue"])

    def test_journal_mal_forme(self):
        for ligne, mot in [("03.12.2026;sources;newer data at the source;x_demo_ez;;known issue;x", "date"),
                           ("2026-12-03;Sources;newer data at the source;x_demo_ez;;known issue;x", "side"),
                           ("2026-12-03;sources;newer data at the source;x_demo_ez;2024-6;known issue;x", "month")]:
            self.ecrire_journal([ligne])
            vue, _ = self.suivre(self.alerte(), "2026-11-03")
            x = vue[vue.check == "review log unreadable"]
            self.assertEqual(len(x), 1, ligne)
            self.assertIn(mot, x.iloc[0].detail)
            self.assertIn("newer data at the source", set(vue.check))  # the checks still go on


class Sorties(Base):
    def modifier_run(self, f):
        def m(s, nom, d):
            if nom != "output":
                return d
            d = d.copy()
            return f(d, d.date_forecast == DERNIERE)
        return m

    def test_run_propre_sans_alerte_de_structure(self):
        al = lancer_sorties(self.fabriquer(), self.tmp)
        self.assertEqual(len(al), 0, al.to_string())

    def test_lignes_en_double(self):
        al = lancer_sorties(self.fabriquer(self.modifier_run(lambda d, r: pd.concat([d, d[r & (d.target == "x_world")]]))), self.tmp)
        self.assertIn("duplicated rows", self.checks(al))

    def test_periode_impossible(self):
        def f(d, r):
            d.loc[r & (d.target == "gdp_world"), "target_period"] = "2025-09-01"
            return d
        self.assertIn("impossible period", self.checks(lancer_sorties(self.fabriquer(self.modifier_run(f)), self.tmp)))

    def test_entree_hors_du_modele(self):
        def f(d, r):
            ligne = d[r & (d.target == "x_vol_world2") & (d.series == "lvl")].assign(series="qtr", full_series_name="qtr")
            return pd.concat([d, ligne])
        self.assertIn("input not in this model", self.checks(lancer_sorties(self.fabriquer(self.modifier_run(f)), self.tmp)))

    def test_news_qui_ne_s_additionnent_pas(self):
        def f(d, r):
            d.loc[r & (d.target == "x_world") & (d.series == "nowcast"), "value"] += 0.01
            return d
        self.assertIn("news do not add up", self.checks(lancer_sorties(self.fabriquer(self.modifier_run(f)), self.tmp)))

    def test_run_manquant(self):
        al = lancer_sorties(self.fabriquer(self.modifier_run(lambda d, r: d[~r])), self.tmp)
        self.assertIn("run missing", self.checks(al))

    def test_une_seule_serie_avec_valeur_manquante(self):
        def f(d, r):
            x = r & (d.target == "x_world")
            d.loc[x & (d.series == "lvl"), "value"] = 0.018
            d.loc[x & (d.series == "bal"), "value"] = 0.002
            d.loc[x & (d.series == "qtr"), "value"] = np.nan
            return d
        al = lancer_sorties(self.fabriquer(self.modifier_run(f)), self.tmp)
        self.assertEqual(al[al.check == "one series"].series.tolist(), ["lvl"], al.to_string())

    def test_nowcast_absent_deux_runs_de_suite(self):
        nc = self.fabriquer(lambda s, nom, d: d[~((d.date_forecast >= AVANT) & (d.target == "gdp_world"))] if nom == "output" else d)
        for s in (AVANT, DERNIERE):
            self.assertIn("not published", self.checks(lancer_sorties(nc, self.tmp, s)), s)

    def test_pas_de_fausse_alerte_apres_un_run_saute(self):
        nc = self.fabriquer(lambda s, nom, d: d[~((d.date_forecast == AVANT) & (d.target == "x_servs_world"))] if nom == "output" else d)
        al = lancer_sorties(nc, self.tmp)
        self.assertNotIn("news do not add up", self.checks(al), al.to_string())

    def test_mode_production_sans_nouveau_run(self):
        self.assertIn("no new run", self.checks(lancer_sorties(self.fabriquer(), self.tmp, None, today="2025-03-20")))

    def test_entete_de_sortie_abime_sans_plantage(self):
        al = lancer_sorties(self.fabriquer(lambda s, nom, d: d.rename(columns={"value": "valeur"}) if nom == "output" else d), self.tmp)
        self.assertIn("check could not run", self.checks(al))

    def test_ligne_illisible_sans_plantage(self):
        def f(d, r):
            entete = pd.DataFrame([dict(zip(d.columns, d.columns))])
            return pd.concat([d.iloc[:20], entete, d.iloc[20:]])
        al = lancer_sorties(self.fabriquer(self.modifier_run(f)), self.tmp)
        self.assertIn("unreadable rows", self.checks(al))
        self.assertNotIn("check could not run", self.checks(al))


class SortiesAjouts(unittest.TestCase):
    """Output checks added on 14.12.2026: OUT-09, OUT-10, OUT-02, OUT-12, on small hand-made tables."""

    @staticmethod
    def table(runs=60, nowcast="merch_val", periode=lambda i: f"{2020 + i // 13}Q{(i // 13) % 4 + 1}", news=None):
        """Weekly runs from 2020-01-07; level moves by the news; news: f(i) -> {series: value}."""
        lignes, niveau = [], 2.0
        news = news or (lambda i: {"a": 0.1 * ((-1) ** i), "b": 0.05 * ((-1) ** (i // 2))})
        for i in range(runs):
            run = (pd.Timestamp("2020-01-07") + pd.Timedelta(weeks=i)).strftime("%Y-%m-%d")
            per, n = periode(i), news(i)
            niveau += sum(n.values())
            lignes.append((run, nowcast, per, "nowcast", "Nowcast", niveau))
            lignes += [(run, nowcast, per, s, f"Series {s}", v) for s, v in n.items()]
        return pd.DataFrame(lignes, columns=["run", "nowcast", "period", "series", "name", "value"])

    def sans_actuels(self):
        return pd.DataFrame(columns=["run", "nowcast", "period", "value"])

    def test_niveau_dans_la_plage_sans_alerte(self):
        d = self.table()
        w = cs.tableau_large(d)
        self.assertEqual(len(cs.hors_plage(w, self.sans_actuels(), w.run.max())), 0)

    def test_niveau_hors_plage(self):
        d = self.table()
        dernier = d.run.max()
        d.loc[(d.run == dernier) & (d.series == "nowcast"), "value"] = 25.0  # e.g. a x10 on the level
        w = cs.tableau_large(d)
        al = cs.hors_plage(w, self.sans_actuels(), dernier)
        self.assertEqual(al.check.tolist(), ["level out of range"], al.to_string())

    def test_plage_demande_assez_d_historique(self):
        d = self.table(runs=10)
        d.loc[(d.run == d.run.max()) & (d.series == "nowcast"), "value"] = 25.0
        w = cs.tableau_large(d)
        self.assertEqual(len(cs.hors_plage(w, self.sans_actuels(), d.run.max())), 0)

    def test_une_entree_domine_la_periode(self):
        d = self.table(runs=8, periode=lambda i: "2020Q1", news=lambda i: {"a": 0.3, "b": 0.05 * ((-1) ** i)})
        al = cs.domine_periode(d, d.run.max())
        self.assertEqual(al.series.tolist(), ["a"], al.to_string())

    def test_pas_de_domination_avec_des_news_reparties(self):
        d = self.table(runs=8, periode=lambda i: "2020Q1", news=lambda i: {"a": 0.2, "b": 0.2, "c": 0.2})
        self.assertEqual(len(cs.domine_periode(d, d.run.max())), 0)

    def test_domination_attend_assez_de_runs(self):
        d = self.table(runs=3, periode=lambda i: "2020Q1", news=lambda i: {"a": 0.5})
        self.assertEqual(len(cs.domine_periode(d, d.run.max())), 0)

    def test_entrees_muettes(self):
        # "a" carries most of the news, then stops for the last 20 runs
        d = self.table(runs=60, news=lambda i: {"a": 0.3, "b": 0.05} if i < 40 else {"b": 0.05})
        al = cs.entrees_muettes(d, d.run.max())
        self.assertEqual(al.check.tolist(), ["stale inputs"], al.to_string())
        self.assertIn("a", al.series.iloc[0].split(";"))

    def test_pas_d_entree_muette_quand_tout_bouge(self):
        d = self.table(runs=60)
        self.assertEqual(len(cs.entrees_muettes(d, d.run.max())), 0)

    def table_periodes(self, n_series_derniere):
        """Six quarterly periods of 6 weekly runs each; every period gets news from 8 inputs, the last one from fewer."""
        lignes, niveau = [], 2.0
        for p in range(6):
            n = 8 if p < 5 else n_series_derniere
            for k in range(6):
                run = (pd.Timestamp("2020-01-07") + pd.Timedelta(weeks=6 * p + k)).strftime("%Y-%m-%d")
                per = f"2020Q{p % 4 + 1}" if p < 4 else f"2021Q{p - 3}"
                lignes.append((run, "merch_val", per, "nowcast", "Nowcast", niveau))
                lignes += [(run, "merch_val", per, f"s{j}", f"S{j}", 0.01 * (1 + j)) for j in range(n)]
        return pd.DataFrame(lignes, columns=["run", "nowcast", "period", "series", "name", "value"])

    def test_information_habituelle_sans_alerte(self):
        d = self.table_periodes(8)
        self.assertEqual(len(cs.information_mince(d, d.run.max())), 0)

    def test_information_plus_mince_que_d_habitude(self):
        d = self.table_periodes(2)
        al = cs.information_mince(d, d.run.max())
        self.assertEqual(al.check.tolist(), ["information thinner than usual"], al.to_string())

    def test_public_identique_a_la_production(self):
        w = cs.tableau_large(self.table())
        self.assertEqual(len(cs.public_contre_production(w, w.copy(), w.run.max())), 0)

    def test_public_different_de_la_production(self):
        d = self.table()
        w = cs.tableau_large(d)
        p = d.copy()
        p.loc[(p.run == p.run.max()) & (p.series == "nowcast"), "value"] += 0.5
        al = cs.public_contre_production(w, cs.tableau_large(p), w.run.max())
        self.assertEqual(al.check.tolist(), ["public differs from production"], al.to_string())

    def test_run_absent_du_public_ignore(self):
        w = cs.tableau_large(self.table())
        self.assertEqual(len(cs.public_contre_production(w, w[w.run < w.run.max()], w.run.max())), 0)
        self.assertEqual(len(cs.public_contre_production(w, None, w.run.max())), 0)


class Sources(Base):
    """Same checks on another source (04.12.2026): the public collection exported in the production layout."""

    def lancer_public(self, nc, semaine, suivi=False, journal=None):
        ch.ICI, ch.ETAT = self.tmp, os.path.join(self.tmp, "etat")
        argv = ["controle_hebdo.py", "--source", "public", "--nowcasts", nc, "--date", semaine]
        if suivi:
            argv += ["--suivi", "--journal", journal or os.path.join(self.tmp, "journal.csv")]
        sys.argv = argv
        with contextlib.redirect_stdout(io.StringIO()):
            ch.main()
        return pd.read_csv(os.path.join(self.tmp, "rapports", f"alerts_{semaine}_public.csv"), sep=";", dtype=str,
                           keep_default_na=False)

    def sans_tf(self, modifier=None):
        """A source without transformed files, as the public collection."""
        nc = self.fabriquer(modifier)
        sortie = os.path.join(nc, "nowcast_data_update", "output")
        for f in os.listdir(sortie):
            if f.endswith("_database_tf.csv"):
                os.rename(os.path.join(sortie, f), os.path.join(self.tmp, f))
        return nc

    def test_source_publique_propre_sans_alerte(self):
        nc = self.sans_tf()
        for s in (NOUVEAU, DERNIERE):
            al = self.lancer_public(nc, s)
            self.assertEqual(len(al), 0, f"{s}: {al.to_string()}")  # no "file missing" for the transformed file
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "etat", "public", "catalogue_reference.csv")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "etat", "catalogue_reference.csv")))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "rapports", f"alerts_{DERNIERE}.csv")))

    def test_memes_controles_sur_la_source_publique(self):
        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                d.loc[derniere_valeur(d, "lvl"), "lvl"] *= 10
            return d
        al = self.lancer_public(self.sans_tf(m), NOUVEAU)
        self.assertIn("possible scale error", self.checks(al, "lvl"))

    def test_serie_non_desaisonnalisee_controlee_sur_douze_mois(self):
        def m(s, nom, d, erreur=False):  # no adjusted version of lvl (as the 6 public series not adjusted at the source)
            if nom == "database_sa" and s is not None:
                d = d.drop(columns="lvl")
            if erreur and s == NOUVEAU and nom == "database":
                d.loc[derniere_valeur(d, "lvl"), "lvl"] *= 10
            return d
        al = self.lancer_public(self.sans_tf(m), NOUVEAU)
        self.assertEqual(len(al), 0, al.to_string())
        al = self.lancer_public(self.sans_tf(lambda s, nom, d: m(s, nom, d, True)), NOUVEAU)
        self.assertIn("possible scale error", self.checks(al, "lvl"))
        self.assertEqual(al[al.series == "lvl"].base.iloc[0], "raw")

    def test_verdict_d_une_source_ne_ferme_pas_l_autre(self):
        def m(s, nom, d):
            if s in S[4:] and nom in ("database", "database_sa"):
                d.loc[d.date == pd.Timestamp("2024-12-01"), "lvl"] *= 10
            return d
        nc = self.sans_tf(m)
        j = os.path.join(self.tmp, "journal.csv")
        with open(j, "w") as f:  # a verdict on the production alert only
            f.write("date;side;check;target;month;verdict;comment\n"
                    f"{S[4]};inputs;possible scale error;lvl;2024-12;false alarm;production only\n")
        self.lancer_public(nc, S[4], suivi=True, journal=j)
        al = self.lancer_public(nc, S[5], suivi=True, journal=j)
        self.assertEqual(al[(al.series == "lvl") & (al.check == "possible scale error")].status.iloc[0], "ongoing")
        self.assertTrue(os.path.isdir(os.path.join(self.tmp, "etat", "public", "suivi_inputs")))
        with open(j, "a") as f:
            f.write(f"{S[5]};inputs public;possible scale error;lvl;2024-12;false alarm;public reviewed\n")
        al = self.lancer_public(nc, S[6], suivi=True, journal=j)
        self.assertNotIn("possible scale error", self.checks(al, "lvl"))


class Comparaison(Base):
    """Production compared with the public collection (comparer_sources.py), 04.12.2026."""

    def deux_sources(self, modif_prod=None, modif_pub=None):
        prod = fabrique.fabriquer(os.path.join(self.tmp, "prod"), modif_prod)
        pub = fabrique.fabriquer(os.path.join(self.tmp, "pub"), modif_pub)
        return prod, pub

    def comparer(self, prod, pub, semaine=DERNIERE):
        cmp.ICI = self.tmp
        sys.argv = ["comparer_sources.py", "--production", prod, "--public", pub, "--date", semaine]
        with contextlib.redirect_stdout(io.StringIO()):
            cmp.main()
        return pd.read_csv(os.path.join(self.tmp, "rapports", f"sources_alerts_{semaine}.csv"), sep=";", dtype=str,
                           keep_default_na=False)

    def tearDown(self):
        cmp.ICI = os.path.dirname(ICI)
        super().tearDown()

    def test_prevision_plus_longue_a_la_source(self):
        """Forecast series (fc_*): a longer public horizon is not newer data (07.12.2026, review)."""
        def plus_long(s, nom, d):
            if nom == "database":
                d.loc[d.index[-1], "fc_x"] = 1.0  # one more forecast month on the public side
            return d
        prod, pub = self.deux_sources(None, plus_long)
        al = self.comparer(prod, pub)
        self.assertNotIn("newer data at the source", set(al[al.series == "fc_x"].check))

    def test_une_serie_qui_echoue_n_arrete_pas_les_autres(self):
        def deux(s, nom, d):
            if nom == "database" and s == DERNIERE:
                i = derniere_valeur(d, "lvl") - 5
                d.loc[i, "lvl"] = d.loc[i, "lvl"] * 1.5  # a recent value that differs from the source
            return d
        prod, pub = self.deux_sources(deux, None)
        vraie = cmp.variations

        def panne(s, niveau):
            if s.name == "bal":
                raise ValueError("test")
            return vraie(s, niveau)
        cmp.variations = panne
        try:
            al = self.comparer(prod, pub)
        finally:
            cmp.variations = vraie
        self.assertIn("check could not run", set(al[al.series == "bal"].check))
        self.assertIn("value differs from the source", set(al[al.series == "lvl"].check))

    def test_catalogue_de_production_abime(self):
        prod, pub = self.deux_sources()
        with open(os.path.join(prod, "nowcast_data_update", "helper", "catalog.csv"), "w") as g:
            g.write("")
        al = self.comparer(prod, pub)
        self.assertIn("check could not run", set(al.check))

    def test_fichier_public_abime(self):
        """A damaged public database: a report with "check could not run", never a crash without a report."""
        prod, pub = self.deux_sources()
        f = os.path.join(pub, "nowcast_data_update", "output", f"{DERNIERE}_database.csv")
        with open(f, "w") as g:
            g.write("")
        al = self.comparer(prod, pub)
        self.assertIn("check could not run", set(al.check))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "rapports", f"sources_check_{DERNIERE}.md")))

    def test_sources_identiques_sans_alerte(self):
        al = self.comparer(*self.deux_sources())
        self.assertEqual(len(al), 0, al.to_string())

    def test_serie_datee_un_mois_trop_tot(self):
        def m(s, nom, d):  # one source puts each month one month early
            if nom in ("database", "database_sa", "database_tf") and s is not None:
                d["bal"] = d["bal"].shift(-1)
            return d
        al = self.comparer(*self.deux_sources(modif_prod=m))
        x = al[(al.series == "bal") & (al.check == "dated off by months")]
        self.assertEqual(len(x), 1, al.to_string())
        self.assertIn("1 month(s) early", x.detail.iloc[0])
        self.assertNotIn("value differs from the source", self.checks(al, "bal"))  # not repeated

    def test_valeur_differente_de_la_source(self):
        def m(s, nom, d):
            if nom in ("database", "database_sa") and s is not None:
                d.loc[d.date == pd.Timestamp("2024-06-01"), "lvl"] *= 1.05
            return d
        al = self.comparer(*self.deux_sources(modif_prod=m))
        x = al[(al.series == "lvl") & (al.check == "value differs from the source")]
        self.assertEqual(len(x), 1, al.to_string())
        self.assertEqual(x.month.iloc[0], "2024-06")

    def test_collecte_publique_en_retard(self):
        def m(s, nom, d):  # the public collection misses the last month of lvl
            if nom in ("database", "database_sa") and s == DERNIERE:
                d.loc[d.lvl.last_valid_index(), "lvl"] = np.nan
            return d
        al = self.comparer(*self.deux_sources(modif_pub=m))
        self.assertIn("older data in the public collection", self.checks(al, "lvl"))

    def test_ligne_reportee_semaine_degradee(self):
        """Source alerts followed while the inputs of the comparison are damaged (review lot 3), one damage per week:
        public catalogue empty (comparison cannot run: the alert is carried, named from the production catalogue);
        production catalogue without its name column (a report all the same); a model list with an empty target
        (no crash); a model list with its header only (nothing compared: carried "not verified", not resolved);
        production catalogue empty; the whole-database line is named as everywhere else."""
        def m(s, nom, d):
            if nom in ("database", "database_sa"):
                d.loc[d.date == pd.Timestamp("2024-06-01"), "lvl"] *= 1.05
            return d
        prod, pub = self.deux_sources(modif_prod=m)
        j = os.path.join(self.tmp, "j.csv")
        with open(j, "w") as g:
            g.write("date;side;check;target;month;verdict;comment\n")
        cmp.ICI = self.tmp

        def lancer(semaine):
            sys.argv = ["comparer_sources.py", "--production", prod, "--public", pub, "--date", semaine, "--suivi",
                        "--suivi-dir", os.path.join(self.tmp, "suivi"), "--journal", j]
            with contextlib.redirect_stdout(io.StringIO()):
                cmp.main()
            al = pd.read_csv(os.path.join(self.tmp, "rapports", f"sources_alerts_{semaine}.csv"), sep=";", dtype=str,
                             keep_default_na=False)
            x = al[(al.series == "lvl") & (al.check == "value differs from the source")]
            self.assertEqual(x.status.tolist(), ["ongoing"] if semaine != S[-6] else ["new"], al.to_string())
            self.assertEqual(x.date.iloc[0], semaine)
            return al, x.iloc[0]
        cat = lambda nc: os.path.join(nc, "nowcast_data_update", "helper", "catalog.csv")
        par = os.path.join(prod, "update_unctad_nowcasts", "parameters.csv")
        def lire(f):
            with open(f) as g:
                return g.read()

        def ecrire(f, c):
            with open(f, "w") as g:
                g.write(c)
        garde = {f: lire(f) for f in (cat(prod), cat(pub), par)}
        remettre = lambda: [ecrire(f, c) for f, c in garde.items()]
        lancer(S[-6])
        ecrire(cat(pub), "")
        al, x = lancer(S[-5])
        self.assertIn("not verified this run", x.detail)
        self.assertEqual((x["name"], x.source), ("Level series", "src1"))
        self.assertIn("x_world", x.models)
        remettre()
        pd.read_csv(cat(prod)).rename(columns={"name": "label"}).to_csv(cat(prod), index=False)
        al, x = lancer(S[-4])
        self.assertEqual((x["name"], x.source), ("lvl", "src1"))
        remettre()
        p = pd.read_csv(par)
        p.loc[len(p)] = [np.nan] * len(p.columns)
        p.to_csv(par, index=False)
        al, x = lancer(S[-3])
        self.assertNotIn("check could not run", self.checks(al, "ALL"), al.to_string())
        remettre()
        with open(par, "w") as g:
            g.write(garde[par].splitlines()[0] + "\n")
        al, x = lancer(S[-2])
        self.assertIn("not verified this run", x.detail)
        remettre()
        with open(cat(prod), "w") as g:
            g.write("")
        al, x = lancer(DERNIERE)
        self.assertIn("not verified this run", x.detail)
        self.assertEqual(set(al[al.series == "ALL"]["name"]), {"whole database"})

    def test_journal_illisible_dossier(self):
        """A review log that cannot be opened (here a folder) does not stop the follow-up (review lot 3)."""
        j = os.path.join(self.tmp, "journal_dossier")
        os.makedirs(j)
        al = pd.DataFrame([{"check": "late data", "target": "x", "severity": 2, "detail": "late", "month": ""}])
        vue, _ = suivi.suivre(al, "sources", "2026-11-03", os.path.join(self.tmp, "etat"), j)
        self.assertIn("review log unreadable", set(vue.check))

    def test_semaine_absente_des_deux_sources(self):
        prod, pub = self.deux_sources()
        jour = (pd.Timestamp(DERNIERE) + pd.Timedelta(days=7)).strftime("%Y-%m-%d")
        cmp.ICI = self.tmp
        sys.argv = ["comparer_sources.py", "--production", prod, "--public", pub, "--date", jour]
        with contextlib.redirect_stdout(io.StringIO()):
            cmp.main()
        al = pd.read_csv(os.path.join(self.tmp, "rapports", f"sources_alerts_{DERNIERE}.csv"), sep=";", dtype=str,
                         keep_default_na=False)
        self.assertIn("week missing", self.checks(al))

    def test_donnee_plus_recente_a_la_source(self):
        def sans(semaines):  # production misses the month that arrives in week NOUVEAU (2024-12) in these weeks
            def m(s, nom, d):
                if nom in ("database", "database_sa") and s in semaines:
                    d.loc[d.date == pd.Timestamp("2024-12-01"), "lvl"] = np.nan
                return d
            return m
        i = S.index(NOUVEAU)
        # the week the month arrives at the source: production had no weekly update to pick it up yet, no alert
        al = self.comparer(*self.deux_sources(modif_prod=sans([NOUVEAU])), NOUVEAU)
        self.assertNotIn("newer data at the source", self.checks(al, "lvl"))
        # one week later, still missing in production: alert
        al = self.comparer(*self.deux_sources(modif_prod=sans(S[i:i + 2])), S[i + 1])
        x = al[(al.series == "lvl") & (al.check == "newer data at the source")]
        self.assertEqual(len(x), 1, al.to_string())
        self.assertIn(f"since {NOUVEAU}", x.detail.iloc[0])

class Publications(unittest.TestCase):
    """Release later than usual and release calendar (publications_en_retard), on a synthetic weekly history."""

    def historique(self, jusqu_a, dernier_mois):
        """Weekly databases: month m arrives 20 days after its end, until `dernier_mois`."""
        hist = {}
        for w in pd.date_range("2023-01-03", jusqu_a, freq="W-TUE"):
            arrives = [m for m in pd.date_range("2022-01-01", dernier_mois, freq="MS")
                       if m + pd.offsets.MonthEnd(0) + pd.Timedelta(days=20) <= w]
            hist[w.strftime("%Y-%m-%d")] = {"lvl": arrives[-1] if arrives else np.nan}
        return hist

    def cat(self):
        return pd.DataFrame({"frequency": ["m"]}, index=["lvl"])

    def test_a_l_heure_sans_alerte(self):
        h = self.historique("2024-06-25", "2024-12-01")
        self.assertEqual(ch.publications_en_retard(h, "2024-06-25", self.cat(), ["lvl"]), [])

    def test_mois_en_retard_sur_l_habitude(self):
        h = self.historique("2024-06-25", "2024-03-01")  # April and May never arrive
        r = ch.publications_en_retard(h, "2024-06-25", self.cat(), ["lvl"])
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0][2], pd.Timestamp("2024-04-01"))
        self.assertEqual(r[0][3], 1)  # for information: often the source itself is late
        # one week after the usual delay plus the minimum margin: not yet
        h = self.historique("2024-05-28", "2024-03-01")
        self.assertEqual(ch.publications_en_retard(h, "2024-05-28", self.cat(), ["lvl"]), [])

    def test_date_annoncee_depassee(self):
        h = self.historique("2024-05-14", "2024-03-01")
        cal = pd.DataFrame({"code": ["lvl"], "period": [pd.Timestamp("2024-04-01")], "date": [pd.Timestamp("2024-05-10")]})
        r = ch.publications_en_retard(h, "2024-05-14", self.cat(), ["lvl"], cal)
        self.assertEqual(len(r), 1)
        self.assertIn("announced for 10.05.2024", r[0][1])
        self.assertEqual(r[0][3], 1)  # publisher unknown, or production reads a republisher: for information
        avant = ch.C["release_calendar_publishers"]
        ch.C["release_calendar_publishers"] = {"src1": ["stat.example.org"]}
        try:
            cat = self.cat().assign(source="src1")
            r = ch.publications_en_retard(h, "2024-05-14", cat, ["lvl"], cal.assign(publisher="stat.example.org"))
            self.assertEqual(r[0][3], 2)  # production reads the publisher of the announced date: to check
            r = ch.publications_en_retard(h, "2024-05-14", cat, ["lvl"], cal.assign(publisher="ec.europa.eu"))
            self.assertEqual(r[0][3], 1)
            self.assertIn("may republish later", r[0][1])
        finally:
            ch.C["release_calendar_publishers"] = avant
        # the day after the announced date only: not yet on the announced day itself
        self.assertEqual(ch.publications_en_retard(h, "2024-05-14", self.cat(), ["lvl"],
                                                   cal.assign(date=pd.Timestamp("2024-05-14"))), [])

    def test_editeur_du_calendrier_par_domaine(self):
        """The publisher matches by domain: case, www., port and sub-domains accepted; another domain ending with the
        same letters or a user part before the host refused."""
        h = self.historique("2024-05-14", "2024-03-01")
        cal = pd.DataFrame({"code": ["lvl"], "period": [pd.Timestamp("2024-04-01")], "date": [pd.Timestamp("2024-05-10")]})
        avant = ch.C["release_calendar_publishers"]
        ch.C["release_calendar_publishers"] = {"src1": ["cpb.nl"], "src2": ["www.cpb.nl"]}
        try:
            r = ch.publications_en_retard(h, "2024-05-14", self.cat().assign(source="src2"), ["lvl"],
                                          cal.assign(publisher="cpb.nl"))
            self.assertEqual(r[0][3], 2)  # the configuration may be written with www.
            cat = self.cat().assign(source="src1")
            for pub, g in (("cpb.nl", 2), ("WWW.CPB.NL", 2), ("https://cpb.nl./", 2), ("https://cpb.nl:443/x", 2), ("data.cpb.nl", 2),
                           ("evilcpb.nl", 1), ("cpb.nl.evil.org", 1), ("https://cpb.nl@evil.com/", 1), ("", 1)):
                r = ch.publications_en_retard(h, "2024-05-14", cat, ["lvl"], cal.assign(publisher=pub))
                self.assertEqual(r[0][3], g, pub)
        finally:
            ch.C["release_calendar_publishers"] = avant

    def test_dans_le_rapport_hebdomadaire(self):
        """The check "release later than usual" run by controle_hebdo.py, with a release calendar file."""
        tmp = tempfile.mkdtemp(prefix="test_cal_")
        try:
            nc = fabrique.fabriquer(tmp)
            cal = os.path.join(tmp, "calendrier.csv")
            with open(cal, "w") as f:  # January 2025 announced for 20.02.2025: not in the database of 25.02.2025
                f.write("code;period;date;status;source_url\nlvl;2025-01-01;2025-02-20;announced;https://www.stat.example.org/x\n")
            avant, pub = ch.C["release_calendar"], ch.C["release_calendar_publishers"]
            ch.C["release_calendar"] = cal
            ch.C["release_calendar_publishers"] = {"src1": ["stat.example.org"]}
            ici, etat = ch.ICI, ch.ETAT
            try:
                al = lancer_entrees(nc, tmp, DERNIERE)
            finally:
                ch.C["release_calendar"], ch.ICI, ch.ETAT = avant, ici, etat
                ch.C["release_calendar_publishers"] = pub
            x = al[(al.series == "lvl") & (al.check == "release later than usual")]
            self.assertEqual(len(x), 1, al.to_string())
            self.assertEqual(x.severity.iloc[0], "2")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_series_en_retard_ou_previsions_ignorees(self):
        h = self.historique("2024-06-25", "2024-03-01")
        self.assertEqual(ch.publications_en_retard(h, "2024-06-25", self.cat(), ["lvl"], exclure={"lvl"}), [])


class RevisionsAnnuelles(Base):
    """Whole-history revision in the series' usual annual revision month (IN-38, 04.12.2026)."""

    def revision(self, s, nom, d):
        if s == DERNIERE and nom in ("database", "database_sa"):
            d["lvl"] = d["lvl"] * np.linspace(1.2, 1.4, len(d))  # a benchmark revision: the whole history moves
        return d

    def fichier(self, mois):
        chemin = os.path.join(self.tmp, "revisions_annuelles.csv")
        with open(chemin, "w") as f:
            f.write(f"code;months;years;basis\nlvl;{mois};2021,2022,2023;test\n")
        self.avant = ch.C["revision_calendar"]
        ch.C["revision_calendar"] = chemin  # absolute: os.path.join keeps it as it is

    def tearDown(self):
        ch.C["revision_calendar"] = getattr(self, "avant", ch.C["revision_calendar"])
        super().tearDown()

    def test_dans_le_mois_habituel_pour_information(self):
        self.fichier(f"{pd.Timestamp(DERNIERE).month:02d}")
        al = lancer_entrees(self.fabriquer(self.revision), self.tmp, DERNIERE)
        self.assertIn("annual revision", self.checks(al, "lvl"))
        self.assertNotIn("history rescaled", self.checks(al, "lvl"))
        self.assertEqual(al[(al.series == "lvl") & (al.check == "annual revision")].severity.iloc[0], "1")

    def test_balance_x10_dans_le_mois_habituel_reste_a_verifier(self):
        chemin = os.path.join(self.tmp, "revisions_annuelles.csv")
        with open(chemin, "w") as f:
            f.write(f"code;months;years;basis\nbal;{pd.Timestamp(DERNIERE).month:02d};2021,2022,2023;test\n")
        self.avant = ch.C["revision_calendar"]
        ch.C["revision_calendar"] = chemin

        def m(s, nom, d):
            if s == DERNIERE and nom in ("database", "database_sa"):
                d["bal"] = d["bal"] * 10
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, DERNIERE)
        self.assertIn("history rescaled", self.checks(al, "bal"))
        self.assertNotIn("annual revision", self.checks(al, "bal"))

    def test_unite_x1000_dans_le_mois_habituel_reste_a_verifier(self):
        self.fichier(f"{pd.Timestamp(DERNIERE).month:02d}")

        def m(s, nom, d):
            if s == DERNIERE and nom in ("database", "database_sa"):
                d["lvl"] = d["lvl"] * 1000
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, DERNIERE)
        self.assertIn("history rescaled", self.checks(al, "lvl"))
        self.assertNotIn("annual revision", self.checks(al, "lvl"))
        self.assertNotIn("possible scale error", self.checks(al, "lvl"))  # one alert for the history, not one per month

    def test_hors_du_mois_habituel_a_verifier(self):
        self.fichier(f"{(pd.Timestamp(DERNIERE).month % 12) + 3:02d}")
        al = lancer_entrees(self.fabriquer(self.revision), self.tmp, DERNIERE)
        self.assertIn("history rescaled", self.checks(al, "lvl"))


class Completude(Base):
    """One test for each input check that had none (04.12.2026, after the audit)."""

    def test_echec_de_telechargement(self):
        def m(s, nom, d):
            if s == DERNIERE and nom == "log":
                d.loc[d.code == "lvl", "status"] = "Not run"
            return d
        self.assertIn("download failure", self.checks(lancer_entrees(self.fabriquer(m), self.tmp), "lvl"))

    def test_code_en_double_dans_le_catalogue(self):
        def m(s, nom, d):
            return pd.concat([d, d[d.code == "bal"]], ignore_index=True) if nom == "catalog" else d
        self.assertIn("duplicated catalogue code", self.checks(lancer_entrees(self.fabriquer(m), self.tmp), "bal"))

    def test_frequence_incoherente(self):
        def m(s, nom, d):
            if nom == "catalog":
                d.loc[d.code == "lvl", "frequency"] = "q"
            return d
        self.assertIn("frequency mismatch", self.checks(lancer_entrees(self.fabriquer(m), self.tmp), "lvl"))

    def test_valeur_non_numerique(self):
        def m(s, nom, d):
            if s == DERNIERE and nom == "database":
                d["lvl"] = d["lvl"].astype(object)
                d.loc[d.index[100], "lvl"] = "abc"  # ("n/a" is read as a missing value, on purpose)
            return d
        self.assertIn("non-numeric value", self.checks(lancer_entrees(self.fabriquer(m), self.tmp), "lvl"))

    def test_dates_illisibles(self):
        nc = self.fabriquer()
        f = os.path.join(nc, "nowcast_data_update", "output", f"{DERNIERE}_database.csv")
        with open(f) as x:
            lignes = x.read().split("\n")
        lignes[6] = lignes[6].replace(lignes[6][:10], lignes[6][:10].replace("-", "/"), 1)  # one date written 2010/06/01
        with open(f, "w") as x:
            x.write("\n".join(lignes))
        al = lancer_entrees(nc, self.tmp)
        self.assertIn("unreadable dates", self.checks(al))

    def test_valeurs_retirees_de_l_historique(self):
        def m(s, nom, d):
            if s == DERNIERE and nom in ("database", "database_sa"):
                d.loc[d.index[120:123], "lvl"] = np.nan
            return d
        self.assertIn("values removed from the history", self.checks(lancer_entrees(self.fabriquer(m), self.tmp), "lvl"))

    def test_fichier_transforme_rebase(self):
        def m(s, nom, d):
            if s == DERNIERE and nom == "database_tf":
                d["lvl"] = d["lvl"] * 100
            return d
        self.assertIn("transformed data rescaled", self.checks(lancer_entrees(self.fabriquer(m), self.tmp), "lvl"))

    def test_valeur_repetee(self):
        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                i = derniere_valeur(d, "lvl")
                d.loc[i, "lvl"] = d.loc[d.index[d.index.get_loc(i) - 1], "lvl"]
            return d
        self.assertIn("repeated value", self.checks(lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU), "lvl"))

    def test_dernier_mois_revise_a_la_valeur_precedente(self):
        """IN-21: a latest month already known, revised this week to the value of the month before."""
        def m(s, nom, d):
            if s == DERNIERE and nom in ("database", "database_sa"):
                i = derniere_valeur(d, "lvl")
                d.loc[i, "lvl"] = d.loc[d.index[d.index.get_loc(i) - 1], "lvl"]
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp)
        x = al[(al.series == "lvl") & (al.check == "repeated value")]
        self.assertEqual(len(x), 1, al.to_string())
        self.assertIn("revised to the value of the previous month", x.detail.iloc[0])

    def test_serie_absente_de_la_base(self):
        def m(s, nom, d):
            return d.drop(columns=["lvl"]) if s == DERNIERE and nom == "database" else d
        al = lancer_entrees(self.fabriquer(m), self.tmp)
        x = al[(al.series == "lvl") & (al.check == "late data")]
        self.assertEqual(x.detail.tolist(), ["series missing from the database"], al.to_string())
        self.assertEqual(x.severity.tolist(), ["3"])

    def test_classement_par_poids_dans_chaque_priorite(self):
        """IN-29: within a priority, the heavier series first; a more severe alert stays above whatever its weight."""
        al = pd.DataFrame([
            {"series": "leger", "name": "L", "models": "m", "check": "late data", "detail": "d", "severity": 2, "weight": "1.0"},
            {"series": "lourd", "name": "H", "models": "m", "check": "late data", "detail": "d", "severity": 2, "weight": "40"},
            {"series": "grave", "name": "G", "models": "m", "check": "possible scale error", "detail": "d", "severity": 3,
             "weight": ""},
            {"series": "lourd", "name": "H", "models": "m", "check": "unusual new value", "detail": "e", "severity": 2,
             "weight": "40"}])
        p = ch.par_serie(al)
        self.assertEqual(p.series.tolist(), ["grave", "lourd", "leger"])
        self.assertEqual(p[p.series == "lourd"].checks.iloc[0], "late data, unusual new value")

    def test_serie_muette(self):
        def m(s, nom, d):
            if nom == "output":
                d.loc[d.series == "lvl", "value"] = 0.0
            return d
        avant = ch.C["silent_weeks_monthly"]
        ch.C["silent_weeks_monthly"] = 5  # the synthetic output has only 8 weeks
        try:
            al = lancer_entrees(self.fabriquer(m), self.tmp)
        finally:
            ch.C["silent_weeks_monthly"] = avant
        self.assertIn("silent in the nowcasts", self.checks(al, "lvl"))

    def test_base_manquante_a_la_date_demandee(self):
        nc = self.fabriquer()
        ch.ICI, ch.ETAT = self.tmp, os.path.join(self.tmp, "etat")
        jour = (pd.Timestamp(DERNIERE) + pd.Timedelta(days=7)).strftime("%Y-%m-%d")
        sys.argv = ["controle_hebdo.py", "--nowcasts", nc, "--date", jour]
        with contextlib.redirect_stdout(io.StringIO()):
            ch.main()
        al = pd.read_csv(os.path.join(self.tmp, "rapports", f"alerts_{jour}.csv"), sep=";", dtype=str, keep_default_na=False)
        self.assertIn("database missing", self.checks(al))

    def test_groupe_revenu_a_une_version_ancienne(self):
        ancien = fabrique.base_semaine(fabrique.series_completes(), S[3])
        def m(s, nom, d):
            if s == DERNIERE and nom in ("database", "database_sa"):
                d = d.copy()
                for c in ("lvl", "bal"):  # download group 1 back to the database of 4 weeks ago
                    d[c] = d.date.map(dict(zip(ancien.date, ancien[c])))
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp)
        self.assertIn("group back to an older version", self.checks(al, "lvl"))

    def test_groupe_partiellement_a_jour(self):
        """Logic of groupe_partiel on a made-up history of latest months (the synthetic folder has one new month only):
        the 3 series of a download group get a new month every 4 weeks; the last time, c does not."""
        semaines = [d.strftime("%Y-%m-%d") for d in pd.date_range("2024-01-02", periods=29, freq="7D")]
        base = pd.Timestamp("2023-01-01")
        mois = {j: {v: base + pd.DateOffset(months=k // 4) for v in "abc"} for k, j in enumerate(semaines)}
        mois[semaines[-1]]["c"] = base + pd.DateOffset(months=27 // 4)  # left behind in the last week
        cat = pd.DataFrame({"download_group": [1, 1, 1], "frequency": ["m"] * 3}, index=list("abc"))
        al, vieux, avant = [], ch.derniers_mois, dict(ch.C)
        ch.derniers_mois = lambda f: mois[f]
        ch.C.update({"group_min_history_weeks": 4, "group_min_weeks": 2})
        ch._MOIS.clear()
        try:
            ch.groupe_partiel(cat, list("abc"), semaines[-1], {j: j for j in semaines}, semaines,
                              lambda check, v, *a, **k: al.append((check, v)))
        finally:
            ch.derniers_mois = vieux
            ch.C.clear()
            ch.C.update(avant)
            ch._MOIS.clear()
        self.assertEqual(al, [("group partly updated", "c")])


class CompletudeSorties(Base):
    """Output checks that had no test (04.12.2026)."""

    def sortie(self, f):
        def m(s, nom, d):
            return f(d.copy()) if nom == "output" else d
        return lancer_sorties(self.fabriquer(m), self.tmp)

    def test_valeur_manquante(self):
        def f(d):
            i = d.index[(d.date_forecast == DERNIERE) & (d.series == "lvl")][0]
            d["value"] = d.value.astype(object)
            d.loc[i, "value"] = "abc"
            return d
        self.assertIn("missing value", set(self.sortie(f).check))

    def test_dates_de_run_illisibles(self):
        def f(d):
            r = d[d.date_forecast == DERNIERE].iloc[[0]].copy()
            r["date_forecast"] = DERNIERE.replace("-", "/")
            return pd.concat([d, r], ignore_index=True)
        self.assertIn("unreadable dates", set(self.sortie(f).check))

    def test_periode_manquante(self):
        def f(d):  # in the last run the volume nowcast has another quarter but not 2025-03, which the others have
            x = (d.date_forecast == DERNIERE) & (d.target == "x_vol_world2")
            autre = d[x].copy()
            autre["target_period"] = "2025-06-01"
            return pd.concat([d[~x], autre], ignore_index=True)
        self.assertIn("period missing", set(self.sortie(f).check))

    def test_valeur_reelle_publiee(self):
        """The official figure is reported the first followed run whose file holds it (only a comparison
        with the previous run's file can tell); running the same run again gives the same result;
        a changed figure is "revised", a rounding difference is not; the first run ever and replays report nothing."""
        def avec(valeur, sans_derniere=False, sans=()):
            def m(s, nom, d):
                if nom != "output":
                    return d
                if sans_derniere:
                    d = d[d.date_forecast != DERNIERE]
                d = d[~d.date_forecast.isin(sans)]
                if valeur is None:
                    return d
                r = d[(d.date_forecast == d.date_forecast.min()) & (d.target == "x_world") & (d.series == "nowcast")].copy()
                r["series"], r["full_series_name"], r["value"] = "actual", "Actual", valeur
                return pd.concat([d, r], ignore_index=True)
            return m
        today = (pd.Timestamp(DERNIERE) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        k = iter(range(100))
        def passe(tmp, m):
            return lancer_sorties(fabrique.fabriquer(os.path.join(tmp, f"nc{next(k)}"), m), tmp, None, today)
        a = os.path.join(self.tmp, "a")
        self.assertNotIn("actual released", set(passe(a, avec(None, True)).check))  # first run: reference only
        for _ in range(2):  # the next run, twice: same result
            x = passe(a, avec(0.015))
            x = x[x.check == "actual released"]
            self.assertEqual(len(x), 1)
            self.assertIn("actual released: 1.50%", x.detail.iloc[0])
            self.assertIn(f"on {S[-2]}", x.detail.iloc[0])  # the last nowcast made before this run
        b = os.path.join(self.tmp, "b")
        passe(b, avec(0.015, True))
        self.assertIn("actual revised: 2.00% (was 1.50%)", " ".join(passe(b, avec(0.02)).detail))
        c = os.path.join(self.tmp, "c")
        passe(c, avec(0.015, True))
        self.assertNotIn("actual released", set(passe(c, avec(0.015001)).check))  # rounding
        e = os.path.join(self.tmp, "e")  # compared with the latest earlier run, not an older one
        passe(e, avec(0.015, sans=(S[-2], DERNIERE)))
        passe(e, avec(0.02, sans=(DERNIERE,)))
        self.assertNotIn("actual released", set(passe(e, avec(0.02)).check))
        rejeu = lancer_sorties(fabrique.fabriquer(os.path.join(self.tmp, "nc_r"), avec(0.015)), os.path.join(self.tmp, "r"))
        self.assertNotIn("actual released", set(rejeu.check))

    def test_grand_changement(self):
        def f(d):
            x = (d.date_forecast == DERNIERE) & (d.target == "x_world") & (d.series == "nowcast")
            d.loc[x, "value"] = d.loc[x, "value"] + 0.05  # +5 points of %
            return d
        avant = cs.C["min_history_changes"]
        cs.C["min_history_changes"] = 3  # the synthetic output has only 8 runs
        try:
            al = self.sortie(f)
        finally:
            cs.C["min_history_changes"] = avant
        self.assertIn("large change", set(al.check))

    def test_impact_des_revisions(self):
        """OUT-07: a large impact of revisions on the last run is reported with its size; a small one is not."""
        def f(taille):
            def g(d):
                x = (d.date_forecast == DERNIERE) & (d.target == "x_world") & (d.series == "revisions")
                d.loc[x, "value"] = taille
                return d
            return g
        al = self.sortie(f(0.03))
        x = al[al.check == "revisions"]
        self.assertEqual(len(x), 1, al.to_string())
        self.assertIn("impact of revisions +3.00 pt", x.detail.iloc[0])
        racine, self.tmp = self.tmp, os.path.join(self.tmp, "petite")
        os.makedirs(self.tmp)
        try:
            self.assertNotIn("revisions", set(self.sortie(f(0.005)).check))
        finally:
            self.tmp = racine

    def test_ligne_de_sortie_reportee_garde_nowcast_et_periode(self):
        """An output alert confirmed as an error in the review log and not firing the next run is carried from the
        state: its nowcast, period, series and date are rebuilt (review lot 3: the nowcast column held "<nowcast>
        <period>" and the period was empty; with only carried rows left the report stopped)."""
        def m(s, nom, d):
            if nom == "output":
                x = (d.date_forecast == S[-2]) & (d.target == "x_world") & (d.series == "lvl")
                d.loc[x, "value"] = 0.03  # one input moves the nowcast by 3 pt on that run only
            return d
        nc = self.fabriquer(m)
        j = os.path.join(self.tmp, "journal.csv")
        cs.ICI = self.tmp
        import warnings
        self.addCleanup(warnings.resetwarnings)
        warnings.simplefilter("error", FutureWarning)  # the rebuilt columns must not change dtype silently

        def lancer(jour):
            sys.argv = ["controle_sorties.py", "--source", "production", "--nowcasts", nc, "--date", jour, "--suivi",
                        "--suivi-dir", os.path.join(self.tmp, "suivi"), "--journal", j]
            with contextlib.redirect_stdout(io.StringIO()):
                cs.main()
            return pd.read_csv(os.path.join(self.tmp, "rapports", f"outputs_alerts_{jour}_production.csv"), sep=";",
                               dtype=str, keep_default_na=False)
        with open(j, "w") as g:
            g.write("date;side;check;target;month;verdict;comment\n")
        a1 = lancer(S[-2])
        r1 = a1[a1.check == "one series"]
        self.assertEqual(len(r1), 1, a1.to_string())
        r1 = r1.iloc[0]
        self.assertEqual(r1.series, "lvl")
        with open(j, "w") as g:
            g.write("date;side;check;target;month;verdict;comment\n"
                    + "".join(f"{S[-2]};outputs;{c};{r.nowcast} {r.period};;error;x\n" for _, r in a1.iterrows()
                              for c in [r.check]))
        a2 = lancer(DERNIERE)
        r2 = a2[a2.check == "one series"]
        self.assertEqual(r2.status.tolist(), ["confirmed error"], a2.to_string())
        self.assertEqual((r2.nowcast.iloc[0], r2.period.iloc[0], r2.series.iloc[0], r2.date.iloc[0]),
                         (r1.nowcast, r1.period, "lvl", DERNIERE))

    def test_nowcast_fige(self):
        def f(d):
            x = d.target == "x_servs_world"
            dernieres = d.date_forecast.isin(S[-4:]) & x
            fixe = d.loc[(d.date_forecast == S[-5]) & x & (d.series == "nowcast"), "value"].iloc[0]
            d.loc[dernieres & (d.series == "nowcast"), "value"] = fixe
            d.loc[dernieres & ~d.series.isin(["nowcast", "revisions"]), "value"] = 0.0
            return d
        self.assertIn("no movement", set(self.sortie(f).check))

    def test_fichiers_publics(self):
        """controle_sorties.py --source public on a small archive of published files: a nowcast missing from the
        files of the last week is reported."""
        arch = os.path.join(self.tmp, "nowcasts_unctad_archive", "derived")
        os.makedirs(arch)
        lignes = []
        for k, w in enumerate(S):
            for n in (["merch_val", "serv"] if w != S[-1] else ["merch_val"]):
                for v in ("Group - Series A", "Group - Series B"):
                    lignes.append({"vintage": w, "nowcast": n, "target": "2025-Q1", "week": w, "series": v,
                                   "contribution_pp": 0.01 * (k % 3 - 1), "nowcast_pct": 2.0 + 0.01 * k})
        pd.DataFrame(lignes).to_csv(os.path.join(arch, "contributions_long.csv"), index=False)
        cs.ICI, avant = self.tmp, cs.RACINE
        cs.RACINE = self.tmp
        try:
            sys.argv = ["controle_sorties.py", "--source", "public", "--date", S[-1]]
            with contextlib.redirect_stdout(io.StringIO()):
                cs.main()
        finally:
            cs.RACINE = avant
        al = pd.read_csv(os.path.join(self.tmp, "rapports", f"outputs_alerts_{S[-1]}_public.csv"), sep=";", dtype=str,
                         keep_default_na=False)
        self.assertIn("not published", set(al.check))
        # a verdict on the production output does not close the public one (side "outputs public")
        j = os.path.join(self.tmp, "journal.csv")
        with open(j, "w") as g:
            g.write(f"date;side;check;target;month;verdict;comment\n{S[-1]};outputs;not published;Services;;false alarm;x\n")
        cs.RACINE = self.tmp
        try:
            for jour in (S[-1], S[-1]):
                sys.argv = ["controle_sorties.py", "--source", "public", "--date", jour, "--suivi", "--suivi-dir",
                            os.path.join(self.tmp, "suivi"), "--journal", j]
                with contextlib.redirect_stdout(io.StringIO()):
                    cs.main()
        finally:
            cs.RACINE = avant
        al = pd.read_csv(os.path.join(self.tmp, "rapports", f"outputs_alerts_{S[-1]}_public.csv"), sep=";", dtype=str,
                         keep_default_na=False)
        self.assertIn("not published", set(al.check))

    def test_rejeu_n_ecrit_pas_les_chiffres_officiels(self):
        """--date on an earlier run with --suivi: the file already holds later figures, nothing is credited to it."""
        def m(s, nom, d):
            if nom != "output":
                return d
            r = d[(d.date_forecast == d.date_forecast.min()) & (d.target == "x_world") & (d.series == "nowcast")].copy()
            r["series"], r["full_series_name"], r["value"] = "actual", "Actual", 0.015
            return pd.concat([d, r], ignore_index=True)
        nc = fabrique.fabriquer(os.path.join(self.tmp, "ncr"), m)
        cs.ICI = self.tmp
        sys.argv = ["controle_sorties.py", "--source", "production", "--nowcasts", nc, "--date", S[-2], "--suivi",
                    "--suivi-dir", os.path.join(self.tmp, "suivi"), "--journal", os.path.join(self.tmp, "j.csv")]
        with contextlib.redirect_stdout(io.StringIO()):
            cs.main()
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "suivi", "production", "actual_seen", f"{S[-2]}.csv")))

    def test_memoire_des_absences(self):
        """A nowcast or period missing for months keeps firing (window of 52 runs, it was 8: it ended "resolved")."""
        self.assertGreaterEqual(cs.C["missing_memory_runs"], 52)


class Historique(unittest.TestCase):
    """The public history of the bench (banc_public/historique.py)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(os.path.dirname(ICI), "banc_public"))
        import historique
        try:
            cls.H = historique.Historique()
        except FileNotFoundError as e:  # reads the real public collection (archive/), not in a fresh clone
            raise unittest.SkipTest(f"public collection archive not found: {e}")

    def test_un_mois_n_apparait_qu_apres_sa_publication(self):
        H = self.H
        v = "bci_de"
        b1, b2 = H.base("2015-03-03"), H.base("2015-04-28")
        self.assertLess(b1[v].dropna().index.max(), b2[v].dropna().index.max())
        for m in b1[v].dropna().index[-3:]:
            self.assertLessEqual(H.R.at[m, v], pd.Timestamp("2015-03-03"))

    def test_alfred_vraies_versions_jour_de_fin_inclus(self):
        a = self.H.alfred["manuf_shipments_us"]
        r = a[a.fin < pd.Timestamp("2100-01-01")].iloc[0]  # a value replaced later: valid on its last day
        b = self.H.base(r.fin.strftime("%Y-%m-%d"))
        if r.date in b.index:
            self.assertEqual(b.at[r.date, "manuf_shipments_us"], r.valeur)

    def test_sans_alfred_valeurs_d_aujourd_hui(self):
        import historique
        H2 = historique.Historique(avec_alfred=False)
        self.assertEqual(H2.alfred, {})


class Transformations(Base):
    """IN-19: transformed data recomputed from the adjusted data, adjustment lost (14.12.2026)."""

    def test_semaine_propre_sans_alerte(self):
        al = lancer_entrees(self.fabriquer(), self.tmp, DERNIERE)
        self.assertNotIn("transformed data inconsistent", self.checks(al))
        self.assertNotIn("seasonal adjustment not applied", self.checks(al))

    def test_transformation_incoherente(self):
        def m(s, nom, d):
            if nom == "database_tf" and s == DERNIERE:
                d = d.copy()
                d["lvl"] = d["lvl"] * 100  # e.g. growth written in % instead of a fraction
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, DERNIERE)
        self.assertIn("transformed data inconsistent", self.checks(al, "lvl"))

    def test_desaisonnalisation_perdue(self):
        def cat_n(s, nom, d):
            if nom == "catalog":
                return d.assign(sa=["n", "y", "y", "y"])
            if nom == "database_sa":  # adjusted series differs from the raw one, except in the latest week
                d = d.copy()
                if s != DERNIERE:
                    d["lvl"] = d["lvl"] * 1.01
            return d
        al = lancer_entrees(self.fabriquer(cat_n), self.tmp, DERNIERE)
        self.assertIn("seasonal adjustment not applied", self.checks(al, "lvl"))


class Arretee(Base):
    """IN-06: a series a year or more behind is reported as probably discontinued (14.12.2026)."""

    def test_serie_arretee(self):
        def m(s, nom, d):
            if nom in ("database", "database_sa", "database_tf"):
                d = d.copy()
                d.loc[d.date > pd.Timestamp(s) - pd.DateOffset(months=16), "lvl"] = np.nan
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, DERNIERE)
        self.assertIn("probably discontinued", self.checks(al, "lvl"))
        self.assertIn("late data", self.checks(al, "lvl"))

    def test_simple_retard_pas_arretee(self):
        def m(s, nom, d):
            if nom in ("database", "database_sa", "database_tf"):
                d = d.copy()
                d.loc[d.date > pd.Timestamp(s) - pd.DateOffset(months=5), "lvl"] = np.nan
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp, DERNIERE)
        self.assertNotIn("probably discontinued", self.checks(al, "lvl"))


class ValeurVolumePrix(unittest.TestCase):
    """IN-27: value against volume x unit value (14.12.2026)."""

    def base(self, saut=0.0):
        rng = np.random.default_rng(3)
        mois = pd.date_range("2005-01-01", "2026-09-01", freq="MS")
        vol = 100 * np.exp(np.cumsum(0.003 + 0.01 * rng.standard_normal(len(mois))))
        uv = 100 * np.exp(np.cumsum(0.002 + 0.008 * rng.standard_normal(len(mois))))
        d = pd.DataFrame({"date": mois, "x_vol_world": vol, "x_uv_world": uv})
        q = (d.set_index("date").x_vol_world * d.set_index("date").x_uv_world).resample("QS").mean()
        val = q * np.exp(0.005 * rng.standard_normal(len(q)))
        val.iloc[-1] *= np.exp(saut)
        d["x_world"] = d.date.map(val.to_dict())  # quarterly value on the first month of each quarter
        return d

    def lancer(self, d):
        al = []
        ch.valeur_volume_prix(d, lambda c, v, det, g, **k: al.append((c, v, det)))
        return al

    def test_coherent_sans_alerte(self):
        self.assertEqual(self.lancer(self.base()), [])

    def test_valeur_qui_decroche(self):
        al = self.lancer(self.base(saut=0.15))  # the value jumps 15% more than volume x unit value
        self.assertEqual([a[0] for a in al], ["related series disagree"], al)


class Resume(unittest.TestCase):
    """Topline summary of the week per nowcast, by fixed rules (app_controle/resume.py, 14.12.2026)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(ICI)), "app_controle"))
        import resume
        cls.r = resume

    def table(self, semaine2):
        lignes = [("2026-12-01", "merch_val", "2026Q4", "2026-12-01", "Exports - Exports, A", 0.10, 5.00)]
        for s, v in semaine2.items():
            lignes.append(("2026-12-08", "merch_val", "2026Q4", "2026-12-08", s, v, 5.00 + sum(semaine2.values())))
        return pd.DataFrame(lignes, columns=["vintage", "nowcast", "target", "week", "series", "contribution_pp", "nowcast_pct"])

    def test_phrase_avec_trois_moteurs_et_le_reste(self):
        c = self.table({"G - A": 0.30, "G - B": -0.20, "G - C": 0.10, "G - D": 0.02, "G - E": 0.01, "Impact of revisions": -0.03})
        w, p = self.r.resumes(c, "2026-12-08")
        self.assertEqual(w, "2026-12-08")
        txt = p[0][2]["phrase"]
        self.assertIn("Merchandise trade, values, Q4 2026: revised up by 0.20 points, from 5.00% to 5.20%", txt)
        self.assertIn("driven by A (+0.30), B (\u22120.20)", txt)
        self.assertIn("and C (+0.10); 2 other series together +0.03", txt)
        self.assertIn("revisions of past data \u22120.03", txt)

    def test_inchange_et_premiere_semaine(self):
        c = self.table({"G - A": 0.001})
        txt = self.r.resumes(c, "2026-12-08")[1][0][2]["phrase"]
        self.assertIn("unchanged at 5.00%", txt)
        self.assertIn("first published nowcast, 5.00%", self.r.resumes(c, "2026-12-01")[1][0][2]["phrase"])

    def test_somme_sur_les_fichiers_publies(self):
        """Every summary of the archive adds up: change = drivers + rest + revisions (skipped without the archive)."""
        chemin = os.path.join(os.path.dirname(os.path.dirname(ICI)), "nowcasts_unctad_archive", "derived", "contributions_long.csv")
        if not os.path.exists(chemin):
            self.skipTest("no published files")
        c = pd.read_csv(chemin, dtype={"target": str})
        for w in sorted(c.week.astype(str).unique()):
            for _, _, x in self.r.resumes(c, w)[1]:
                if x["ecart"] is not None:
                    total = sum(v for _, v in x["moteurs"]) + x["reste"][1] + x["revisions"]
                    self.assertAlmostEqual(x["ecart"], total, places=5, msg=x["phrase"])

    def test_semaine_sans_publication(self):
        c = self.table({"G - A": 0.1})
        self.assertEqual(self.r.resumes(c, "2026-11-01"), (None, []))
        self.assertEqual(self.r.resumes(c, "2026-12-05")[0], "2026-12-01")  # latest on or before


class Alertes(unittest.TestCase):
    """Late and stopped series ranked by lateness on the public page (app_controle/alertes.py, 14.12.2026)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(ICI)), "app_controle"))
        import alertes
        cls.a = alertes

    def ligne(self, detail, checks="late data"):
        mois, jours = self.a.retard(detail)
        return pd.Series({"detail": detail, "checks": checks, "mois": mois, "jours": jours})

    def journal(self, lignes):
        return pd.DataFrame(lignes, columns=["date", "serie", "statut", "detail"])

    def test_echec_de_telechargement_jours_de_suite(self):
        j = self.journal([("2026-12-01", "a", "ok", ""), ("2026-12-02", "a", "échec", "HTTP 503"),
                          ("2026-12-03", "a", "échec", "HTTP 503"), ("2026-12-03", "b", "échec", "timeout"),
                          ("2026-12-03", "b", "ok", "")])  # b failed then succeeded the same day: fine
        e = self.a.echecs_collecte(j, "2026-12-03")
        self.assertEqual(e.serie.tolist(), ["a"])
        self.assertEqual(int(e.jours.iloc[0]), 2)
        self.assertEqual(e.dernier_succes.iloc[0], "2026-12-01")
        self.assertEqual(self.a.echecs_collecte(j, "2026-12-01").serie.tolist(), [])

    def test_retard_lu_dans_le_detail(self):
        self.assertEqual(self.a.retard("latest month 2021-05, 20 months behind its usual lag"), (20, 0))
        self.assertEqual(self.a.retard("2026-11 announced for 01.12.2026, not in the database (7 days later)"), (0, 7))

    def test_plus_visible_avec_le_retard(self):
        niveaux = [self.a.niveau_retard(self.ligne(f"{m} months behind")) for m in (2, 6, 12)]
        self.assertEqual([n[2] for n in niveaux], [2, 1, 0])
        self.assertTrue(niveaux[2][0].startswith("Stopped"))
        self.assertEqual(niveaux[2][1], "critique")
        arretee = self.a.niveau_retard(self.ligne("3 months behind", "late data, probably discontinued"))
        self.assertEqual(arretee[2], 0)


class Secours(unittest.TestCase):
    """IN-26: input series against their validated backup source (comparer_secours.py), 14.12.2026."""

    def setUp(self):
        import comparer_secours
        self.cs = comparer_secours
        self.tmp = tempfile.mkdtemp(prefix="test_secours_")
        self.cat = pd.DataFrame({"series": ["IPI, Testland"], "backup_status": ["validé"]}, index=pd.Index(["ipi_t"], name="id"))
        self.tests = pd.DataFrame({"id": ["ipi_t"], "source_secours": ["Eurostat sts_inpr_m"], "correlation": [0.99]})

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def ecrire(self, a, c):
        idx = pd.period_range("2015-01", periods=len(a), freq="M").astype(str)
        pd.DataFrame({"a": a, "c": c}, index=pd.Index(idx, name="periode")).to_csv(
            os.path.join(self.tmp, "ipi_t__eurostat_sts_inpr_m.csv"), sep=";")

    def series(self, n=120):
        rng = np.random.default_rng(4)
        a = 0.01 * rng.standard_normal(n)
        return a, a + 0.0005 * rng.standard_normal(n)  # the same series, small differences

    def test_meme_serie_sans_alerte(self):
        a, c = self.series()
        self.ecrire(a, c)
        self.assertEqual(len(self.cs.comparer("2026-12-14", self.cat, self.tests, self.tmp)), 0)

    def test_ecart_signale(self):
        a, c = self.series()
        a[-1] += 0.02  # two typical changes off at the latest common month
        self.ecrire(a, c)
        al = self.cs.comparer("2026-12-14", self.cat, self.tests, self.tmp)
        self.assertEqual(al.check.tolist(), ["differs from the backup source"], al.to_string())

    def test_arrondi_entre_deux_copies_non_signale(self):
        a = 0.01 * np.random.default_rng(5).standard_normal(120)
        c = a.copy()
        c[-1] += 0.0001  # identical copies, rounding at the last month: robust z huge, gap tiny
        self.ecrire(a, c)
        self.assertEqual(len(self.cs.comparer("2026-12-14", self.cat, self.tests, self.tmp)), 0)

    def test_secours_en_avance(self):
        a, c = self.series()
        a[-1] = np.nan  # the backup already has the latest month
        self.ecrire(a, c)
        al = self.cs.comparer("2026-12-14", self.cat, self.tests, self.tmp)
        self.assertEqual(al.check.tolist(), ["backup source ahead"], al.to_string())

    def test_copie_identique(self):
        """21.12.2026: a backup identical so far (robust sd of the gaps 0) is checked only with backup_identical_copies;
        a rounding-size gap is still not flagged."""
        a = 0.01 * np.random.default_rng(6).standard_normal(120)
        c = a.copy()
        a[-1] += 0.02  # two typical changes off at the latest month
        self.ecrire(a, c)
        regle = self.cs.K.get("backup_identical_copies", False)
        try:
            self.cs.K["backup_identical_copies"] = False
            self.assertEqual(len(self.cs.comparer("2026-12-14", self.cat, self.tests, self.tmp)), 0)  # as before the fix
            self.cs.K["backup_identical_copies"] = True
            al = self.cs.comparer("2026-12-14", self.cat, self.tests, self.tmp)
            self.assertEqual(al.check.tolist(), ["differs from the backup source"], al.to_string())
            self.assertIn("identical copy", al.detail.iloc[0])
            a[-1] = c[-1] + 0.0001  # rounding only
            self.ecrire(a, c)
            self.assertEqual(len(self.cs.comparer("2026-12-14", self.cat, self.tests, self.tmp)), 0)
        finally:
            self.cs.K["backup_identical_copies"] = regle

    def test_secours_non_valide_ignore(self):
        a, c = self.series()
        a[-1] += 0.05
        self.ecrire(a, c)
        cat = self.cat.assign(backup_status="proche")
        self.assertEqual(len(self.cs.comparer("2026-12-14", cat, self.tests, self.tmp)), 0)


class Iteration2(unittest.TestCase):
    """Candidates C1-C3 and the new error types of protocol v3 (banc_public/iteration2.py), on fabricated series."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(os.path.dirname(ICI), "banc_public"))
        import iteration2
        cls.it = iteration2

    @staticmethod
    def serie(n=180, graine=1, debut="2010-01-01"):
        rng = np.random.default_rng(graine)
        return pd.Series(100 * np.exp(np.cumsum(0.003 + 0.01 * rng.standard_normal(n))),
                         index=pd.date_range(debut, periods=n, freq="MS"))

    def versions(self, n_versions=30, graine=2):
        """Monthly versions: each adds a month and revises the last 3 months by a small noise."""
        rng, base = np.random.default_rng(graine), self.serie(150 + n_versions)
        out = []
        for i in range(n_versions):
            s = base.iloc[:150 + i].copy()
            s.iloc[-3:] *= 1 + 0.001 * rng.standard_normal(3)
            out.append((s.index[-1] + pd.DateOffset(months=1), s))
        return out

    # C1
    def test_c1_revision_ordinaire_sans_alerte(self):
        v = self.versions()
        passees = self.it.revisions_passees(v[:-1])
        r = self.it.c1(v[-2][1], v[-1][1], passees, v[-1][0])
        self.assertTrue(len(r) > 0)
        self.assertFalse(r.alert.any(), r.to_string())

    def test_c1_grosse_revision_signalee(self):
        v = self.versions()
        passees = self.it.revisions_passees(v[:-1])
        ancienne, nouvelle = v[-2][1], v[-1][1].copy()
        nouvelle.iloc[-2] *= 1.05  # a revision far larger than the past ones at that horizon
        r = self.it.c1(ancienne, nouvelle, passees, v[-1][0])
        self.assertTrue(r[r.horizon == 1].alert.any(), r.to_string())

    def test_c1_assoupli_pendant_le_mois_de_revision(self):
        v = self.versions()
        passees = self.it.revisions_passees(v[:-1])
        ancienne, nouvelle = v[-2][1], v[-1][1].copy()
        nouvelle.iloc[-2] *= 1.05
        jour = v[-1][0]
        normal = self.it.c1(ancienne, nouvelle, passees, jour)
        assoupli = self.it.c1(ancienne, nouvelle, passees, jour, mois_revision=[jour.month], seuil=normal.score.max() / 1.5)
        self.assertTrue(assoupli.annual_revision_month.all())
        self.assertFalse(assoupli.alert.any(), assoupli.to_string())
        sans = self.it.c1(ancienne, nouvelle, passees, jour, seuil=normal.score.max() / 1.5)
        self.assertTrue(sans.alert.any())  # same threshold outside the revision month: flagged

    def test_c1_sans_historique_pas_de_score(self):
        v = self.versions(n_versions=3)
        r = self.it.c1(v[-2][1], v[-1][1], self.it.revisions_passees(v[:-1]), v[-1][0])
        self.assertTrue(r.score.isna().all())

    # C2
    def test_c2_historique_non_revise(self):
        s = self.serie()
        self.assertIsNone(self.it.c2(s, s.copy()))

    def test_c2_rebasage_proportionnel_laisse_a_in24(self):
        s = self.serie()
        r = self.it.c2(s, s * 1.5)
        self.assertTrue(r["proportional"])
        self.assertFalse(r["alert"])

    def test_c2_rupture_non_proportionnelle(self):
        s = self.serie()
        n = s * (1 + 0.0005 * np.arange(len(s)))  # every month revised, more and more
        r = self.it.c2(s, n)
        self.assertFalse(r["proportional"])
        self.assertTrue(r["alert"], r)

    def test_c2_decalage_additif_pente_1_non_signale(self):
        s = self.serie()
        r = self.it.c2(s, s + 5)  # the limit reported: an additive shift keeps a slope of 1
        self.assertFalse(r["alert"])
        self.assertAlmostEqual(r["intercept"], 5, places=6)

    # C3
    def test_c3_valeur_isolee(self):
        s = self.serie()
        t = s.index[-3]
        s[t] *= 1.3
        r = self.it.c3(s, t)
        self.assertEqual(r[0]["type"], "undetermined")
        self.assertEqual(r[2]["type"], "isolated value", r)
        self.assertAlmostEqual(r[2]["proposal"], r[0]["proposal"])

    def test_c3_rupture_de_niveau(self):
        s = self.serie()
        t = s.index[-3]
        s[s.index >= t] *= 1.3
        r = self.it.c3(s, t)
        self.assertEqual(r[2]["type"], "level shift", r)
        self.assertAlmostEqual(r[2]["proposal"], s[t])  # kept: a person decides

    def test_c3_changement_temporaire(self):
        s = self.serie()
        t = s.index[-3]
        for k, m in enumerate(s.index[-3:]):
            s[m] += 30 * self.it.DELTA ** k
        self.assertEqual(self.it.c3(s, t)[2]["type"], "temporary change")

    def test_c3_fin_de_serie_un_seul_point(self):
        s = self.serie()
        r = self.it.c3(s, s.index[-1])
        self.assertEqual(list(r), [0])

    # new error types
    def base(self):
        b = pd.DataFrame({"a": self.serie(graine=1), "b": self.serie(graine=3), "c": self.serie(graine=4)})
        return b, b.iloc[:-1].reindex(b.index)

    def test_datation_decalee(self):
        b, p = self.base()
        x, _ = self.it.injecter_iteration2("shifted_1m", b, p, "a", b.index[-1], np.random.default_rng(1))
        s, d = b.a, x.a
        decale = d.dropna().index[d.dropna().values != s[d.dropna().index].values]
        self.assertTrue(len(decale) >= 11)
        for m in decale:  # each moved value is the next month's true value
            self.assertEqual(d[m], s[m + pd.DateOffset(months=1)])
        self.assertTrue(np.isnan(d.iloc[-1]))
        self.assertTrue(b.b.equals(x.b))

    def test_rupture_non_proportionnelle_injectee_vue_par_c2(self):
        b, p = self.base()
        x, _ = self.it.injecter_iteration2("break_nonprop", b, p, "a", b.index[-1], np.random.default_rng(1), facteur=1.1)
        change = x.a != b.a
        self.assertTrue(0 < change.mean() < 1)
        k = int(change.sum())  # window: the revised part and half as many months before it
        r = self.it.c2(b.a.iloc[-(k + k // 2):], x.a.iloc[-(k + k // 2):])
        self.assertFalse(r["proportional"])
        self.assertTrue(r["alert"], r)
        self.assertTrue(self.it.c2(b.a.iloc[-k:], x.a.iloc[-k:])["proportional"])  # inside the break: a rebasing

    def test_groupe_revenu_a_une_ancienne_version(self):
        b, p = self.base()
        x, _ = self.it.injecter_iteration2("group_older", b, p, "a", b.index[-1], np.random.default_rng(1), groupe=["a", "b"])
        for g in ("a", "b"):
            self.assertEqual(x[g].dropna().index.max(), b.index[-3])
        self.assertTrue(x.c.equals(b.c))

    def test_type_inconnu(self):
        b, p = self.base()
        with self.assertRaises(ValueError):
            self.it.injecter_iteration2("nope", b, p, "a", b.index[-1], np.random.default_rng(1))


class Isolation(unittest.TestCase):
    """Pieces of the Isolation Forest evaluation (banc_public/isolation.py)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(os.path.dirname(ICI), "banc_public"))
        import isolation
        cls.iso = isolation

    def test_mode_observation_sans_alerte(self):
        """forest_mode "shadow": the forest is computed and written apart, never as an alert of the week."""
        tmp = tempfile.mkdtemp(prefix="test_foret_")
        avant = dict(ch.C)
        ici, etat = ch.ICI, ch.ETAT
        try:
            ch.C.update({"forest_mode": "shadow", "forest_min_training_values": 3, "forest_training_years": 3})
            nc = fabrique.fabriquer(tmp)
            al = lancer_entrees(nc, tmp, DERNIERE)
            self.assertNotIn("unusual combination of signals", set(al.check))
            with open(os.path.join(tmp, "rapports", f"check_{DERNIERE}.md")) as f:
                self.assertIn("## Observation: Isolation Forest (not alerts)", f.read())
        finally:
            ch.C.clear()
            ch.C.update(avant)
            ch.ICI, ch.ETAT = ici, etat
            shutil.rmtree(tmp, ignore_errors=True)

    def test_un_point_extreme_a_un_percentile_eleve(self):
        rng = np.random.default_rng(0)
        train = pd.DataFrame(rng.standard_normal((500, len(self.iso.SIGNAUX))), columns=self.iso.SIGNAUX)
        x = pd.DataFrame([[0.0] * len(self.iso.SIGNAUX), [8.0] * len(self.iso.SIGNAUX)], columns=self.iso.SIGNAUX)
        _, pct = self.iso.foret(train, x, graines=(0,))
        self.assertLess(pct[0], 0.9)
        self.assertGreater(pct[1], 0.99)

    def test_derive_meme_valeurs_la_semaine_d_avant(self):
        idx = pd.date_range("2020-01-01", "2020-12-01", freq="MS")
        s = pd.Series(100.0, index=idx)
        m = idx[-1]
        cette = self.iso.injecter("drift_6m", s, m, 0.01, True, 1)
        avant = self.iso.injecter("drift_6m", s[s.index < m], m, 0.01, True, 1)
        self.assertTrue(np.allclose(cette[cette.index < m], avant))  # last week's values drift the same way
        self.assertAlmostEqual(cette[m], 100 * (1 + 1.5 * 6 * 0.01))


class Exportateur(unittest.TestCase):
    """Export of the public collection (sources/exporter_collecte_publique.py) on a tiny history of versions."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(os.path.dirname(ICI), "sources"))
        import exporter_collecte_publique as ex
        cls.ex = ex

    def test_valeurs_en_vigueur_a_la_date(self):
        b = pd.DataFrame([
            ["a", "2026-08", "100", "2026-10-24", "2026-11-05"],  # revised on 05.11
            ["a", "2026-08", "101", "2026-11-05", ""],
            ["a", "2026-09", "102", "2026-11-12", ""],              # new month seen on 12.11
            ["q", "2026-Q2", "7", "2026-10-24", ""]], columns=["id", "periode", "valeur", "debut_validite", "fin_validite"])
        code = {"a": "x_a", "q": "x_q"}
        d1 = self.ex.instantane(b, code, ["x_a", "x_q"], "2026-11-03")
        d2 = self.ex.instantane(b, code, ["x_a", "x_q"], "2026-11-17")
        self.assertEqual(d1.at["2026-08-01", "x_a"], 100)
        self.assertNotIn("2026-09-01", d1.index)
        self.assertEqual(d2.at["2026-08-01", "x_a"], 101)
        self.assertEqual(d2.at["2026-09-01", "x_a"], 102)
        self.assertEqual(d2.at["2026-06-01", "x_q"], 7)  # quarters dated at their last month, as in production

    def test_journal_de_collecte(self):
        j = pd.DataFrame([["2026-11-12", "a", "ok", ""], ["2026-11-16", "a", "échec", "HTTP 503"],
                          ["2026-11-16", "b", "inchangée", ""]], columns=["date", "serie", "statut", "detail"])
        lg = self.ex.journal_semaine(j, {"a": "x_a", "b": "x_b"}, "2026-11-17", {})
        st = dict(zip(lg.code, lg.status))
        self.assertTrue(st["x_a"].startswith("Failed on 2026-11-16"))  # the last attempt of the week counts
        self.assertEqual(st["x_b"], "Took 0 minutes on 2026-11-16")
        j2 = pd.DataFrame([["2026-11-16", "c", "à faire à la main", "no stable endpoint"]],
                          columns=["date", "serie", "statut", "detail"])
        st = dict(zip(*self.ex.journal_semaine(j2, {"c": "x_c"}, "2026-11-17", {})[["code", "status"]].T.values))
        self.assertTrue(st["x_c"].startswith("Not collected on 2026-11-16"))  # not a successful download


class SuitesAudit(Base):
    """Corrections of 22.12.2026, after the internal audit of the checks."""

    def valeur(self, facteurs, col="lvl", mois="2024-12-01"):
        """The value of one month multiplied by facteurs[week] in the raw and adjusted files of that week."""
        def m(s, nom, d):
            if s in facteurs and nom in ("database", "database_sa"):
                d.loc[d.date == pd.Timestamp(mois), col] *= facteurs[s]
            return d
        return m

    # ---- follow-up of a wrong value
    def suivre(self, facteurs, modifier=None):
        m0 = self.valeur(facteurs)
        nc = self.fabriquer((lambda s, nom, d: modifier(s, nom, m0(s, nom, d))) if modifier else m0)
        out = {}
        for s in S[4:]:
            al = lancer_entrees(nc, self.tmp, s, suivi=True)
            out[s] = al[(al.series == "lvl") & al.check.isin(["unusual new value", "possible scale error"])]
        return out

    def test_erreur_qui_s_aggrave_reste_ouverte(self):
        r = self.suivre({S[4]: 1.6, S[5]: 2.4, S[6]: 2.4, S[7]: 2.4})
        self.assertEqual(set(r[S[4]].status), {"new"}, r[S[4]].to_string())
        for s in S[5:]:  # 2.4 instead of 1.6: further away, the old rule closed the alert
            self.assertTrue(len(r[s]) and (r[s].first_seen == S[4]).any(), f"{s}: {r[s].to_string()}")

    def test_erreur_corrigee_se_ferme(self):
        r = self.suivre({S[4]: 1.6})  # right from the second week on
        self.assertTrue(len(r[S[4]]))
        self.assertEqual(len(r[S[5]]), 0, r[S[5]].to_string())

    def test_historique_change_d_echelle_ne_ferme_pas(self):
        def tout(s, nom, d):  # from week 6 on, the whole series in another base year: x 0.5
            if s in S[5:] and nom in ("database", "database_sa"):
                d["lvl"] *= 0.5
            return d
        r = self.suivre({s: 1.6 for s in S[4:]}, tout)
        for s in S[5:]:
            self.assertTrue(len(r[s]), f"{s}: the error is still there, the alert must be too")
        self.assertIn("whole history rescaled", " ".join(r[S[5]].detail))

    def test_regle_mi_chemin(self):
        """0 corrected into a value far on the other side of the reference is a correction, not a worse error."""
        for v, ref, a, attendu in [(160, 100, 240, False), (160, 100, 125, True), (160, 100, 135, False),
                                   (0, 100, 180, True), (0, 100, 60, True), (0, 100, -50, False)]:
            self.assertEqual(suivi.resolue("halfway", pd.Series({"value": v, "ref": ref}), a), attendu, (v, ref, a))

    # ---- known issue
    def test_probleme_connu_reste_connu_puis_revient_s_il_s_aggrave(self):
        def al(gr):
            return pd.DataFrame([{"check": "late data", "target": "lvl", "month": "", "value": "", "base": "", "ref": "",
                                  "part": "", "detail": "x", "severity": gr}])
        j = os.path.join(self.tmp, "j.csv")
        with open(j, "w") as f:
            f.write("date;side;check;target;month;verdict;comment\n2025-01-08;inputs;late data;lvl;;known issue;\n")
        etat = os.path.join(self.tmp, "suivi")
        statuts = []
        for run, gr in zip(S, [2, 2, 2, 3, 3]):
            vue, _ = suivi.suivre(al(gr), "inputs", run, etat, j, None, 8)
            statuts.append(vue.status.iloc[0])
        self.assertEqual(statuts, ["known issue", "known issue", "known issue", "new", "ongoing"])
        self.assertIn("worse since", pd.read_csv(os.path.join(etat, "suivi_inputs", f"{S[3]}.csv"), sep=";").detail.iloc[0])

    # ---- adjusted and transformed files
    def test_fichiers_traites_incomplets(self):
        def m(s, nom, d):
            if s == DERNIERE and nom == "database_tf":
                d = d.drop(columns="lvl")
            if s == DERNIERE and nom == "database_sa":
                d.loc[derniere_valeur(d, "bal"), "bal"] = np.nan
            return d
        al = lancer_entrees(self.fabriquer(m), self.tmp)
        x = al[al.check == "processed data incomplete"]
        self.assertEqual(set(zip(x.series, x.part)), {("lvl", "transformed"), ("bal", "seasonally adjusted")}, al.to_string())
        self.assertEqual(set(x.severity), {"3"})

    # ---- targets of the models
    def cible(self, modifier):
        def m(s, nom, d):
            if nom == "catalog":
                return pd.concat([d, d[d.code == "qtr"].assign(code="x_world", name="World exports", download_group=9)],
                                 ignore_index=True)
            if nom.startswith("database"):
                d = d.copy()
                d["x_world"] = d["qtr"] * 3 if nom != "database_tf" else d["qtr"]
                d = modifier(s, nom, d)
            return d
        return self.fabriquer(m)

    def test_cible_controlee_sans_etre_en_retard(self):
        self.assertEqual(ch.lire_cibles(self.cible(lambda s, n, d: d), ["lvl"])[0], "x_world")
        al = lancer_entrees(self.cible(lambda s, n, d: d), self.tmp)
        self.assertEqual(len(al), 0, al.to_string())  # no log row, no news: normal for a target

        def historique(s, nom, d):
            if s == DERNIERE and nom in ("database", "database_sa"):
                d["x_world"] *= 1.5
            return d
        al = lancer_entrees(self.cible(historique), self.tmp)
        x = al[al.series == "x_world"]
        self.assertIn("history rescaled", set(x.check), al.to_string())
        self.assertEqual(set(x.models), {"target"})
        self.assertEqual(set(al.series), {"x_world"})

    def test_cible_disparue(self):
        def m(s, nom, d):
            return d.drop(columns="x_world") if s == DERNIERE else d
        al = lancer_entrees(self.cible(m), self.tmp)
        self.assertEqual(set(zip(al.check, al.series)), {("target missing", "x_world")}, al.to_string())

    # ---- very large revision, off by default
    def test_tres_grande_revision(self):
        nc = self.fabriquer(self.valeur({s: 1.15 for s in S[6:]}, mois="2023-06-01"))
        self.assertIsNone(ch.C["large_revision_followed_from"])
        al = lancer_entrees(nc, self.tmp, S[6], suivi=True)
        self.assertIn("large revision", self.checks(al, "lvl"))
        self.assertNotIn("very large revision", self.checks(al, "lvl"))
        shutil.rmtree(os.path.join(self.tmp, "suivi"))
        try:
            ch.C["large_revision_followed_from"] = 8
            a1 = lancer_entrees(nc, self.tmp, S[6], suivi=True)
            a2 = lancer_entrees(nc, self.tmp, S[7], suivi=True)
        finally:
            ch.C["large_revision_followed_from"] = None
        for al, statut in [(a1, "new"), (a2, "ongoing")]:
            x = al[(al.series == "lvl") & (al.check == "very large revision")]
            self.assertEqual(x.status.tolist(), [statut], al.to_string())
            self.assertEqual(x.severity.astype(float).tolist(), [2.0])

    # ---- report in two parts
    def test_rapport_en_deux_parties(self):
        al = pd.DataFrame([["a", "late data", 3, "new"], ["b", "late data", 2, "ongoing"], ["b", "large revision", 1, "ongoing"],
                           ["c", "late data", 2, "known issue"], ["d", "release later than usual", 1, "new"],
                           ["e", "release later than usual", 1, "confirmed error"]],
                          columns=["series", "check", "severity", "status"])
        al = al.assign(name=al.series, models="", detail="x", first_seen=S[0], month="")
        self.assertEqual(suivi.a_traiter(al).tolist(), [True, True, True, False, False, True])
        md = "\n".join(ch.rapport_suivi(al, pd.DataFrame()))
        agir, savoir = md.split("## To know")
        self.assertIn("## To act on (3 series)", agir)
        self.assertNotIn("(c)", agir)
        self.assertTrue("(c)" in savoir and "(d)" in savoir and "(a)" not in savoir)
        self.assertEqual(suivi.compte_controles({"x": 2, "y": 0, "z": 0}), ["- X: 2 series", "- Nothing from the 2 other checks."])

    # ---- outputs
    def sorties(self, modifier, semaine=DERNIERE):
        nc = self.fabriquer(lambda s, nom, d: modifier(d) if nom == "output" else d)
        return lancer_sorties(nc, self.tmp, semaine)

    def test_periode_sans_nowcast_est_absente(self):
        """Only news rows left for a period (its nowcast row is gone): the period is missing."""
        def m(d):
            return d[~((d.date_forecast == DERNIERE) & (d.target == "x_world") & (d.series == "nowcast"))]
        al = self.sorties(m)
        self.assertIn("period missing", set(al[al.nowcast == "Merchandise, values"].check), al.to_string())

    def test_fin_normale_trimestre_et_annee(self):
        w = pd.DataFrame({"run": ["2026-11-03"] * 3, "nowcast": ["serv", "serv", "gdp"], "period": ["2026Q3", "2026Q4", "2025"]})
        self.assertFalse(cs.fin_normale(w, "serv", "2026Q3", "2026-11-03", "2026-11-10"))  # 41 days after the end
        self.assertTrue(cs.fin_normale(w, "serv", "2026Q3", "2026-11-03", "2026-11-24"))   # 55 days
        self.assertFalse(cs.fin_normale(w, "gdp", "2025", "2026-11-03", "2026-06-02"))
        self.assertTrue(cs.fin_normale(w, "gdp", "2025", "2026-11-03", "2026-11-24"))
        self.assertFalse(cs.fin_normale(w, "serv", "2026Q4", "2026-11-03", "2027-12-01"))  # not the oldest one

    def test_premier_passage_d_une_periode(self):
        """A new quarter opened this run: its single large news and its revisions are checked, its level change is not."""
        def m(d):
            n = [{"date_forecast": DERNIERE, "target_period": "2025-06-01", "target": "x_world", "series": s, "full_series_name": s,
                  "value": v} for s, v in [("nowcast", 0.05), ("revisions", 0.02), ("lvl", 0.03), ("bal", 0.0001)]]
            return pd.concat([d, pd.DataFrame(n)], ignore_index=True)
        al = self.sorties(m)
        x = al[(al.nowcast == "Merchandise, values") & (al.period == "2025Q2")]
        self.assertTrue({"one series", "revisions"} <= set(x.check), al.to_string())
        self.assertFalse({"large change", "news do not add up"} & set(x.check), al.to_string())

    def test_chiffre_officiel_aberrant(self):
        """A wrong official figure neither widens the range of the level check nor passes for information only."""
        runs = [f"2025-{m:02d}-{j:02d}" for m in range(1, 5) for j in (7, 14, 21, 28)] + ["2025-05-06"]
        w = pd.concat([pd.DataFrame({"nowcast": "serv", "period": p, "run": runs, "level": np.linspace(1, 3, len(runs)) + k})
                       for k, p in enumerate(["2025Q1", "2025Q2"])], ignore_index=True)
        w.loc[(w.run == runs[-1]) & (w.period == "2025Q2"), "level"] = 50.0
        actual = pd.DataFrame({"run": ["2025-01-07"] * 2, "nowcast": "serv", "period": ["2024Q4", "2024Q3"], "value": [2.0, 927.0]})
        self.assertEqual(cs.hors_plage(w, actual, runs[-1]).period.tolist(), ["2025Q2"])
        dossier = os.path.join(self.tmp, "vus")
        os.makedirs(dossier)
        actual.to_csv(os.path.join(dossier, "2025-04-28.csv"), sep=";", index=False)
        for v, gr in [(2.5, 1), (927.0, 2)]:
            nouveau = pd.DataFrame({"run": ["2025-05-06"], "nowcast": "serv", "period": ["2025Q1"], "value": [v]})
            base = actual[actual.value < 100]
            al, _ = cs.actuels_nouveaux(w[w.level < 50], pd.concat([base, nouveau]), runs[-1], dossier)
            self.assertEqual(al.severity.tolist(), [gr], al.to_string())

    # ---- evaluation bench
    def test_collecte_arretee_a_un_jour(self):
        sys.path.insert(0, os.path.join(os.path.dirname(ICI), "banc_public"))
        import historique
        b = pd.DataFrame({"id": "a", "valeur": ["1", "2", "3"], "debut_validite": ["2026-12-01", "2026-12-10", "2026-12-20"],
                          "fin_validite": ["2026-12-10", "2026-12-20", ""]})
        x = historique.arreter_collecte(b, "2026-12-15")
        self.assertEqual(x.valeur.tolist(), ["1", "2"])
        self.assertEqual(x.fin_validite.tolist(), ["2026-12-10", ""])  # the value replaced on 20.12 was still in force


class CollecteRaccourcie(unittest.TestCase):
    """A series received shorter than the version in force is not used (collecte_entrees/collecter.py, 22.12.2026)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(ICI)), "collecte_entrees"))
        try:
            import alerte_pannes
            import collecter
        except ImportError as e:
            raise unittest.SkipTest(f"collection script not importable: {e}")
        cls.c, cls.a = collecter, alerte_pannes

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="test_collecte_")
        self.garde = {k: getattr(self.c, k) for k in ("ROOT", "ARCH", "wait_network", "fetch_ons")}
        self.c.ROOT, self.c.ARCH, self.c.wait_network = self.tmp, os.path.join(self.tmp, "archive"), lambda: True
        with open(os.path.join(self.tmp, "catalogue_series.csv"), "w", encoding="utf-8") as f:
            f.write("id;series;method;url;code;notes\ns1;Series 1;ons;;;\n")
        d = os.path.join(self.c.ARCH, "2026-01-05", "series")
        os.makedirs(d)
        self.serie("2026-01").to_csv(os.path.join(d, "s1.csv"), sep=";", index=False)
        self.jour = os.path.join(self.c.ARCH, pd.Timestamp.today().strftime("%Y-%m-%d"))

    def tearDown(self):
        for k, v in self.garde.items():
            setattr(self.c, k, v)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def serie(self, fin, n=12):
        p = pd.period_range(end=fin, periods=n, freq="M").astype(str)
        return pd.DataFrame({"period": p, "value": np.arange(float(n))})

    def collecter(self, recu, *options):
        self.c.fetch_ons = lambda r: [(r["id"], b"raw", "csv", recu.copy())]
        sys.argv = ["collecter.py", *options]
        with contextlib.redirect_stdout(io.StringIO()):
            self.c.main()
        return pd.read_csv(os.path.join(self.c.ARCH, "journal.csv"), sep=";", dtype=str, keep_default_na=False)

    def test_raccourcie_puis_retablie(self):
        ici = os.path.join(self.jour, "series", "s1.csv")
        j = self.collecter(self.serie("2025-10"))
        self.assertEqual(j.statut.tolist(), ["suspecte"])
        self.assertIn("2025-10", j.detail.iloc[0])
        self.assertFalse(os.path.exists(ici))  # the version in force does not change
        self.assertTrue(os.path.exists(os.path.join(self.jour, "suspectes", "s1__serie.csv")))
        pannes, _ = self.a.etat_pannes(os.path.basename(self.jour), os.path.join(self.c.ARCH, "journal.csv"), "12:00")
        self.assertEqual([p["serie"] for p in pannes], ["s1"])
        self.assertIn("RACCOURCIE", self.a.texte_alerte(pannes, False, "")[0])
        j = self.collecter(self.serie("2026-02", 13))  # asked again at the next pass of the day: complete
        self.assertEqual(j.statut.tolist(), ["suspecte", "modifiée"])
        self.assertTrue(os.path.exists(ici))
        self.assertEqual(self.a.etat_pannes(os.path.basename(self.jour), os.path.join(self.c.ARCH, "journal.csv"), "12:00")[0], [])

    def test_vide(self):
        j = self.collecter(self.serie("2026-01").iloc[0:0])
        self.assertEqual(j.statut.tolist(), ["suspecte"])
        self.assertFalse(os.path.exists(os.path.join(self.jour, "series", "s1.csv")))

    def test_acceptee_a_la_main(self):
        self.collecter(self.serie("2025-10"))
        j = self.collecter(self.serie("2025-10"), "--accepter", "s1")
        self.assertEqual(j.statut.tolist(), ["suspecte", "modifiée"])
        self.assertTrue(os.path.exists(os.path.join(self.jour, "series", "s1.csv")))

    def test_meme_fin_ou_plus_tard(self):
        p = os.path.join(self.c.ARCH, "2026-01-05", "series", "s1.csv")
        self.assertEqual(self.c.raccourcie(self.serie("2026-01", 10), p), "")
        self.assertEqual(self.c.raccourcie(self.serie("2026-02"), p), "")
        self.assertEqual(self.c.raccourcie(self.serie("2025-01"), None), "")  # first version

    def test_echecs_et_journal_exporte(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(ICI)), "app_controle"))
        import alertes
        j = pd.DataFrame([["2026-12-01", "s1", "ok", ""], ["2026-12-02", "s1", "suspecte", "shorter"]],
                         columns=["date", "serie", "statut", "detail"])
        self.assertEqual(alertes.echecs_collecte(j, "2026-12-02").erreur.tolist(), ["shorter"])
        sys.path.insert(0, os.path.join(os.path.dirname(ICI), "sources"))
        import exporter_collecte_publique as ex
        lg = ex.journal_semaine(j, {"s1": "c1"}, "2026-12-02", {})
        self.assertTrue(lg.status.iloc[0].startswith("Failed on 2026-12-02"))


if __name__ == "__main__":
    unittest.main()


class ControlesDeBase(Base):
    """Basic checks and variant W of the timing windows (protocol v3, section 3 bis,
    15.12.2026). All three are off in production (config_controles.json) and turned on here one by one."""

    def setUp(self):
        super().setUp()
        self.c = {k: ch.C[k] for k in ("unusual_zero", "long_repeat", "windows_in_periods")}

    def tearDown(self):
        ch.C.update(self.c)
        super().tearDown()

    def test_off_en_production(self):
        import json
        with open(os.path.join(os.path.dirname(ICI), "config_controles.json")) as f:
            c = json.load(f)["inputs"]
        self.assertFalse(c["unusual_zero"] or c["long_repeat"] or c["windows_in_periods"])

    def test_suites(self):
        self.assertEqual(ch.suite_finale(pd.Series([1, 2, 2, 2])), 3)
        self.assertEqual(ch.suite_finale(pd.Series([1, 2])), 1)
        self.assertEqual(ch.suite_finale(pd.Series([], dtype=float)), 0)
        self.assertEqual(ch.plus_longue_suite(pd.Series([1, 1, 2, 3, 3, 3, 4])), 3)
        self.assertEqual(ch.plus_longue_suite(pd.Series([5])), 1)
        self.assertEqual(ch.plus_longue_suite(pd.Series([], dtype=float)), 0)

    @staticmethod
    def zero(s, nom, d):
        if s == NOUVEAU and nom in ("database", "database_sa"):
            d.loc[derniere_valeur(d, "bal"), "bal"] = 0.0
        return d

    def test_zero_inhabituel(self):
        ch.C["unusual_zero"] = False
        al = lancer_entrees(self.fabriquer(self.zero), self.tmp, NOUVEAU)
        self.assertNotIn("unusual zero", self.checks(al))
        ch.C["unusual_zero"] = True
        al = lancer_entrees(self.fabriquer(self.zero), self.tmp, NOUVEAU)
        x = al[(al.series == "bal") & (al.check == "unusual zero")]
        self.assertEqual(len(x), 1, al.to_string())
        self.assertEqual(x.severity.iloc[0], "2")
        self.assertIn("exactly 0", x.detail.iloc[0])

    def test_zero_deja_vu_sans_alerte(self):
        """A series that already had an exact 0 in its 10 years before: a new 0 is not unusual."""
        def m(s, nom, d):
            d = self.zero(s, nom, d)
            if nom in ("database", "database_sa"):
                d.loc[d.index[100], "bal"] = 0.0  # history: an old exact 0, in every week
            return d
        ch.C["unusual_zero"] = True
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        self.assertNotIn("unusual zero", self.checks(al, "bal"))

    def test_zero_serie_en_niveau_laisse_a_valeur_impossible(self):
        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                d.loc[derniere_valeur(d, "lvl"), "lvl"] = 0.0
            return d
        ch.C["unusual_zero"] = True
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        self.assertIn("impossible value", self.checks(al, "lvl"))
        self.assertNotIn("unusual zero", self.checks(al, "lvl"))

    @staticmethod
    def repetitions(gel):
        """The balance repeats often in its history (every 8th month equals the one before: about 12%, so the rule
        "repeated value" is off for it; longest run 2); with gel, the new month and the one before repeat the value
        before them: a run of 3."""
        def m(s, nom, d):
            if nom in ("database", "database_sa"):
                idx = d.index[d.bal.notna()]
                for k in range(8, len(idx) - 3, 8):
                    d.loc[idx[k], "bal"] = d.loc[idx[k - 1], "bal"]
                if gel and s == NOUVEAU:
                    d.loc[idx[-2:], "bal"] = d.loc[idx[-3], "bal"]
            return d
        return m

    def test_repetition_longue(self):
        ch.C["long_repeat"] = True
        al = lancer_entrees(self.fabriquer(self.repetitions(True)), self.tmp, NOUVEAU)
        self.assertNotIn("repeated value", self.checks(al, "bal"))  # the usual rule is off for this series
        x = al[(al.series == "bal") & (al.check == "long repeat")]
        self.assertEqual(len(x), 1, al.to_string())
        self.assertIn("3 identical values in a row", x.detail.iloc[0])
        self.assertIn("longest run in the 10 years before: 2", x.detail.iloc[0])
        ch.C["long_repeat"] = False
        al = lancer_entrees(self.fabriquer(self.repetitions(True)), self.tmp, NOUVEAU)
        self.assertNotIn("long repeat", self.checks(al))

    def test_repetition_habituelle_sans_alerte(self):
        ch.C["long_repeat"] = True
        for s in (NOUVEAU, DERNIERE):
            al = lancer_entrees(self.fabriquer(self.repetitions(False)), self.tmp, s)
            self.assertNotIn("long repeat", self.checks(al), s)

    def test_repetition_deja_signalee_une_seule_alerte(self):
        """A series where the usual rule applies: one "repeated value", no "long repeat" on top."""
        def m(s, nom, d):
            if s == NOUVEAU and nom in ("database", "database_sa"):
                i = derniere_valeur(d, "lvl")
                d.loc[i, "lvl"] = d.loc[d.index[d.index.get_loc(i) - 1], "lvl"]
            return d
        ch.C["long_repeat"] = True
        al = lancer_entrees(self.fabriquer(m), self.tmp, NOUVEAU)
        self.assertIn("repeated value", self.checks(al, "lvl"))
        self.assertNotIn("long repeat", self.checks(al, "lvl"))

    def test_fenetres_en_periodes(self):
        """Variant W: late data after 2 periods, i.e. 6 months for the quarterly series instead of 4."""
        lim = {}
        for w in (False, True):
            ch.C["windows_in_periods"] = w
            # the quarterly series stops k months before its usual latest quarter
            for k in (0, 3, 6):
                def m(s, nom, d, k=k):
                    if nom in ("database", "database_sa", "database_tf"):
                        fin = d.loc[d.qtr.notna(), "date"].max() - pd.DateOffset(months=k)
                        d.loc[d.date > fin, "qtr"] = np.nan
                    return d
                al = lancer_entrees(self.fabriquer(m), self.tmp)
                lim[(w, k)] = "late data" in self.checks(al, "qtr")
        # one quarter missing: 5 months behind the usual lag; late today (4 months), not with W (6 months)
        self.assertEqual(lim, {(False, 0): False, (False, 3): True, (False, 6): True,
                               (True, 0): False, (True, 3): False, (True, 6): True}, lim)
        self.assertEqual(ch.semaines_historique_publications(), 313)  # 24 quarters of 13 weeks
        ch.C["windows_in_periods"] = False
        self.assertEqual(ch.semaines_historique_publications(), ch.C["release_history_weeks"])
