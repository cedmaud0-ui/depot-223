"""
Tests automatiques. Lancement :   python3 -m unittest -v

Un test appelle une fonction avec des valeurs connues et vérifie le résultat
avec assertEqual (égal), assertAlmostEqual (égal à quelques centimes près), etc.
Si un calcul est cassé par une modification, le test échoue et prévient.
"""

import unittest
from datetime import date

from admin_paie import database as db
from admin_paie import paie
from admin_paie.bulletin import euros, generer_bulletin


class TestCalculsPaie(unittest.TestCase):

    def test_anciennete_anniversaire_pas_encore_passe(self):
        self.assertEqual(paie.annees_anciennete(date(2020, 6, 15), date(2026, 6, 1)), 5)
        self.assertEqual(paie.annees_anciennete(date(2020, 6, 15), date(2026, 7, 1)), 6)

    def test_prime_anciennete(self):
        self.assertEqual(paie.calculer_prime_anciennete(2000, 2), 0)      # moins de 3 ans
        self.assertEqual(paie.calculer_prime_anciennete(2000, 5), 100)    # 5 %
        self.assertEqual(paie.calculer_prime_anciennete(2000, 30), 300)   # plafond 15 %

    def test_paie_simple_sans_variable(self):
        r = paie.calculer_paie(2000, date(2025, 1, 1), "2026-12")
        self.assertEqual(r.brut, 2000)
        # 6,90 % + 4,01 % sur 2000 = 218,20 ; 9,70 % sur 1965 = 190,61
        self.assertAlmostEqual(r.total_cotisations_salariales, 408.81)
        self.assertAlmostEqual(r.net_avant_impot, 1591.19)
        self.assertEqual(r.impot, 0)
        self.assertEqual(r.net_a_payer, r.net_avant_impot)
        # Patronal : 7 + 10,45 + 3,45 + 4,05 + 6,01 = 30,96 % de 2000
        self.assertAlmostEqual(r.total_cotisations_patronales, 619.20)
        self.assertAlmostEqual(r.cout_employeur, 2619.20)

    def test_heures_sup_absences_primes_et_impot(self):
        r = paie.calculer_paie(1516.70, date(2025, 1, 1), "2026-12",
                               heures_sup=10, jours_absence=1, primes=50, taux_impot=0.1)
        self.assertAlmostEqual(r.montant_heures_sup, 125.0)   # 10 € de l'heure x 10 h x 1,25
        self.assertAlmostEqual(r.retenue_absences, 69.99)     # 1516,70 / 21,67
        self.assertAlmostEqual(r.brut, 1516.70 + 125 + 50 - 69.99)
        self.assertGreater(r.net_imposable, r.net_avant_impot)  # CSG non déductible réintégrée
        self.assertAlmostEqual(r.impot, round(r.net_imposable * 0.1, 2))
        self.assertAlmostEqual(r.net_a_payer, round(r.net_avant_impot - r.impot, 2))

    def test_brut_jamais_negatif(self):
        r = paie.calculer_paie(2000, date(2025, 1, 1), "2026-12", jours_absence=40)
        self.assertEqual(r.brut, 0)
        self.assertEqual(r.net_a_payer, 0)

    def test_valeurs_interdites(self):
        with self.assertRaises(ValueError):
            paie.calculer_paie(-1, date(2025, 1, 1), "2026-12")
        with self.assertRaises(ValueError):
            paie.calculer_paie(2000, date(2025, 1, 1), "2026-12", taux_impot=5)

    def test_format_euros(self):
        self.assertEqual(euros(1234.5), "1 234,50 €")


class TestBaseDeDonnees(unittest.TestCase):

    def setUp(self):
        # setUp s'exécute avant CHAQUE test : on repart d'une base vide, en mémoire.
        self.conn = db.connecter(":memory:")
        db.charger_demo(self.conn)

    def tearDown(self):
        self.conn.close()

    def test_demo_chargee(self):
        self.assertEqual(len(db.lister_employes(self.conn)), 5)
        self.assertEqual(len(db.lister_services(self.conn)), 3)

    def test_matricule_en_double_refuse(self):
        with self.assertRaises(ValueError):
            db.ajouter_employe(self.conn, "A001", "X", "Y", "Z", 1, "2020-01-01", 2000)

    def test_variables_prises_en_compte_et_remplacees(self):
        db.saisir_variables(self.conn, 1, "2026-12", primes=100)
        db.saisir_variables(self.conn, 1, "2026-12", primes=200)   # remplace la 1re saisie
        _, r = db.calculer_paie_employe(self.conn, 1, "2026-12")
        self.assertEqual(r.primes, 200)

    def test_paie_mensuelle_et_masse_salariale(self):
        resultats = db.lancer_paie_mensuelle(self.conn, "2026-12")
        self.assertEqual(len(resultats), 5)
        # Relancer la paie ne crée pas de doublons : les bulletins sont mis à jour.
        db.lancer_paie_mensuelle(self.conn, "2026-12")
        self.assertEqual(len(db.lister_bulletins(self.conn, periode="2026-12")), 5)

        lignes = db.masse_salariale(self.conn, "2026-12")
        total_brut = sum(l["total_brut"] for l in lignes)
        self.assertAlmostEqual(total_brut, sum(r.brut for _, r in resultats), places=2)

    def test_agent_parti_exclu_de_la_paie_mais_historique_conserve(self):
        db.lancer_paie_mensuelle(self.conn, "2026-11")
        db.desactiver_employe(self.conn, 4)
        resultats = db.lancer_paie_mensuelle(self.conn, "2026-12")
        self.assertEqual(len(resultats), 4)
        self.assertEqual(len(db.lister_bulletins(self.conn, employe_id=4)), 1)

    def test_modification_salaire(self):
        db.modifier_employe(self.conn, 2, salaire_base=2500)
        self.assertEqual(db.trouver_employe(self.conn, 2)["salaire_base"], 2500)
        with self.assertRaises(ValueError):
            db.modifier_employe(self.conn, 2, matricule="B999")  # champ non modifiable

    def test_periode_invalide(self):
        with self.assertRaises(ValueError):
            db.calculer_paie_employe(self.conn, 1, "12-2026")

    def test_bulletin_texte(self):
        employe, r = db.calculer_paie_employe(self.conn, 1, "2026-12")
        texte = generer_bulletin(employe, r, "2026-12")
        self.assertIn("NET À PAYER", texte)
        self.assertIn("décembre 2026", texte)
        self.assertIn("Prime d'ancienneté", texte)   # embauchée en 2012


if __name__ == "__main__":
    unittest.main()
