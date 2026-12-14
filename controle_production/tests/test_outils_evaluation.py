"""Tests of the evaluation tools of protocol v3 on fabricated cases with known answers (09.12.2026).

Run from controle_production/:  python3 -m unittest discover -s tests -p "test_outils_evaluation.py" -v
No data: every input is built here.
"""
import os, sys, unittest

import numpy as np
import pandas as pd

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(ICI), "banc_public"))
import outils_evaluation as oe  # noqa: E402


class Trivial(unittest.TestCase):
    def test_score_connu(self):
        # past changes 1,2,3: mean 2, sd 1 -> change 5 is 3 sd away
        self.assertAlmostEqual(oe.score_trivial([1, 2, 3], 5), 3.0)

    def test_moyenne_pas_mediane(self):
        # asymmetric history 0, 0, 3: mean 1 (not the median 0), sd sqrt(3) -> change 4 is sqrt(3) sd away
        self.assertAlmostEqual(oe.score_trivial([0, 0, 3], 4), 3 / np.sqrt(3))

    def test_signe_indifferent(self):
        self.assertAlmostEqual(oe.score_trivial([1, 2, 3], -1), 3.0)

    def test_pas_calculable(self):
        self.assertTrue(np.isnan(oe.score_trivial([2, 2, 2], 5)))   # sd 0
        self.assertTrue(np.isnan(oe.score_trivial([1], 5)))         # too short
        self.assertTrue(np.isnan(oe.score_trivial([1, 2, 3], np.nan)))

    def test_non_robuste(self):
        # one huge past change inflates the sd: the trivial score of a real jump drops, the robust one would not
        calme = oe.score_trivial([0, 1, -1, 0, 1, -1, 0], 10)
        pollue = oe.score_trivial([0, 1, -1, 0, 1, -1, 100], 10)
        self.assertGreater(calme, pollue)


class Courbes(unittest.TestCase):
    erreurs = [9, 8, 7, 3, np.nan]          # 5 injected errors, one never scored
    propres = [8.5, 4, 2, 1]               # clean items over 2 weeks

    def test_courbe(self):
        c = oe.courbe(self.erreurs, self.propres, 2)
        r = c[c.threshold == 7].iloc[0]
        self.assertEqual(r.found, 3)                     # 9, 8, 7
        self.assertAlmostEqual(r.detection, 0.6)
        self.assertAlmostEqual(r.false_per_week, 0.5)    # only 8.5 -> 1 item / 2 weeks
        self.assertEqual(c.found.max(), 4)               # the nan error is never found
        self.assertTrue((c.sort_values("threshold").false_per_week.diff().dropna() <= 0).all())

    def test_seuil_pour_charge(self):
        # 0 alert allowed: the threshold must leave 8.5 out
        t0 = oe.seuil_pour_charge(self.propres, 2, 0)
        self.assertGreater(t0, 8.5)
        # 0.5 per week over 2 weeks = 1 item allowed: 8.5 flagged, 4 left out
        t1 = oe.seuil_pour_charge(self.propres, 2, 0.5)
        self.assertTrue(4 < t1 <= 8.5)
        self.assertEqual(oe.seuil_pour_charge(self.propres, 2, 10), -np.inf)

    def test_egalites(self):
        # two clean items with the same score and a budget of one: both must be left out
        t = oe.seuil_pour_charge([5, 5, 1], 1, 1)
        self.assertGreater(t, 5)

    def test_detection_a_charge(self):
        r = oe.detection_a_charge(self.erreurs, self.propres, 2, 0)
        self.assertEqual(r["found"], 1)                  # only 9 > 8.5
        self.assertEqual(r["false_per_week"], 0)
        r = oe.detection_a_charge(self.erreurs, self.propres, 2, 0.5)
        self.assertEqual(r["found"], 3)                  # 9, 8, 7 above a threshold in (4, 8.5]
        self.assertLessEqual(r["false_per_week"], 0.5)

    def test_mcnemar(self):
        a = [True, True, True, False, True]
        b = [True, False, False, False, True]
        bb, c, p = oe.mcnemar_exact(a, b)
        self.assertEqual((bb, c), (2, 0))
        self.assertAlmostEqual(p, 0.5)                   # 2 discordant pairs, both one way: 2 * 0.5**2
        self.assertEqual(oe.mcnemar_exact(a, a)[2], 1.0)
        with self.assertRaises(ValueError):
            oe.mcnemar_exact([True], [True, False])

    def test_comparer_meme_charge(self):
        # B is A plus 1 everywhere: same ranking, same detection at any budget
        ea, pa = [5, 4, 3, 2], [3.5, 1]
        r = oe.comparer_a_charge(ea, pa, [x + 1 for x in ea], [x + 1 for x in pa], 1, 1)
        self.assertEqual(r["a"]["found"], r["b"]["found"])
        self.assertEqual((r["only_a"], r["only_b"]), (0, 0))


class Evenements(unittest.TestCase):
    def setUp(self):
        self.err = pd.DataFrame({"id": [1, 2, 3], "series": ["x", "y", "z"],
                                 "start": ["2015-01-06", "2015-01-06", "2015-01-06"],
                                 "end": ["2015-02-03", "2015-01-06", "2015-02-03"]})
        self.al = pd.DataFrame({"series": ["x", "x", "y", "z", "w"],
                                "week": ["2015-01-20", "2015-01-27", "2015-01-06", "2015-03-03", "2015-01-06"]})

    def test_un_evenement_par_erreur(self):
        ev = oe.evenements(self.err, self.al)
        self.assertEqual(len(ev), 3)                      # x alerted twice: still one event
        x = ev.set_index("id")
        self.assertTrue(x.at[1, "found"]); self.assertEqual(x.at[1, "delay_weeks"], 2)
        self.assertTrue(x.at[2, "found"]); self.assertEqual(x.at[2, "delay_weeks"], 0)
        self.assertFalse(x.at[3, "found"])                # alert after the end of the error
        self.assertTrue(np.isnan(x.at[3, "delay_weeks"]))

    def test_resume(self):
        r = oe.resume_evenements(oe.evenements(self.err, self.al))
        self.assertEqual((r["found"], r["missed"]), (2, 1))
        self.assertEqual(r["delay_mean"], 1)              # missed error left out of the delay
        self.assertEqual(r["delay_max"], 2)

    def test_alertes_deja_la(self):
        ev = oe.evenements(self.err, self.al, deja={("y", "2015-01-06")})
        self.assertFalse(ev.set_index("id").at[2, "found"])


class Effort(unittest.TestCase):
    def test_points_pour_couvrir(self):
        # impacts 0.5, 0 (genuine point), 0.3, 0.2: 80% of 1.0 reached at the 3rd point
        self.assertEqual(oe.points_pour_couvrir([0.5, 0, 0.3, 0.2], 0.8), 3)
        self.assertEqual(oe.points_pour_couvrir(oe.ordre_ideal([0.5, 0, 0.3, 0.2]), 0.8), 2)
        self.assertEqual(oe.points_pour_couvrir([0.5, 0, 0.3, 0.2], 0.5), 1)

    def test_courbe_effort_monotone(self):
        c = oe.courbe_effort([0.1, 0, 0.4, 0.5])
        self.assertAlmostEqual(c.covered.iloc[-1], 1.0)
        self.assertTrue((c.covered.diff().dropna() >= 0).all())

    def test_bootstrap(self):
        r = oe.bootstrap_reduction([10, 10, 10, 10], [5, 5, 5, 5])
        self.assertAlmostEqual(r["reduction"], 0.5)
        self.assertAlmostEqual(r["low"], 0.5); self.assertAlmostEqual(r["high"], 0.5)
        r = oe.bootstrap_reduction([10, 2, 10, 2], [2, 10, 2, 10])
        self.assertAlmostEqual(r["reduction"], 0.0)
        self.assertLess(r["low"], 0); self.assertGreater(r["high"], 0)


class Concordance(unittest.TestCase):
    def test_meme_ordre(self):
        r = oe.concordance({"a": 0.9, "b": 0.5, "c": 0.1}, {"a": 0.8, "b": 0.4, "c": 0.0, "d": 1})
        self.assertEqual(r["methods"], ["a", "b", "c"])
        self.assertAlmostEqual(r["tau"], 1.0)

    def test_ordre_inverse_et_trop_peu(self):
        self.assertAlmostEqual(oe.concordance({"a": 1, "b": 2, "c": 3}, {"a": 3, "b": 2, "c": 1})["tau"], -1.0)
        self.assertTrue(np.isnan(oe.concordance({"a": 1, "b": 2}, {"a": 1, "b": 2})["tau"]))


class Wilson(unittest.TestCase):
    def test_comme_banc(self):
        lo, hi = oe.wilson(5, 5)
        self.assertAlmostEqual(lo, 56.55, places=1)       # 5/5 -> about [0.57; 1], as in the review
        self.assertEqual(hi, 100.0)


if __name__ == "__main__":
    unittest.main()
