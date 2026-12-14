"""
Tests de l'interface web et de l'export Excel.

Flask fournit un « client de test » : un faux navigateur qui visite les pages
sans lancer de vrai serveur. On vérifie le code de réponse HTTP :
  200 = page affichée, 302 = redirection, 404 = introuvable.

Ces tests sont sautés si Flask ou openpyxl ne sont pas installés.
"""

import os
import tempfile
import unittest
from io import BytesIO

try:
    import flask  # noqa: F401
    import openpyxl
except ImportError:
    flask = None

if flask is not None:
    from admin_paie import database as db
    from admin_paie import export_excel
    from web import creer_app

PERIODE = "2026-12"


@unittest.skipIf(flask is None, "Flask et openpyxl doivent être installés")
class TestWebEtExcel(unittest.TestCase):

    def setUp(self):
        # Une base temporaire dans un dossier jetable, supprimé après chaque test.
        self.dossier = tempfile.TemporaryDirectory()
        self.chemin_db = os.path.join(self.dossier.name, "test.db")
        app = creer_app(self.chemin_db)
        app.config["TESTING"] = True
        self.client = app.test_client()

    def tearDown(self):
        self.dossier.cleanup()

    def charger_demo(self):
        self.client.post("/demo")

    # ----- Pages -----

    def test_accueil_vide_propose_la_demo(self):
        reponse = self.client.get("/")
        self.assertEqual(reponse.status_code, 200)
        self.assertIn("données de démonstration", reponse.get_data(as_text=True))

    def test_parcours_complet(self):
        self.charger_demo()
        self.assertIn("MARTIN", self.client.get("/agents").get_data(as_text=True))

        # Saisie d'une prime pour l'agent 1, puis calcul de la paie du mois.
        self.client.post(f"/agents/1/variables?periode={PERIODE}",
                         data={"heures_sup": "0", "jours_absence": "0", "primes": "150,50"})
        reponse = self.client.post(f"/paie?periode={PERIODE}", follow_redirects=True)
        texte = reponse.get_data(as_text=True)
        self.assertIn("5 bulletin(s)", texte)

        bulletin = self.client.get(f"/bulletin/1/{PERIODE}").get_data(as_text=True)
        self.assertIn("Net à payer", bulletin)
        self.assertIn("150,50 €", bulletin)

        accueil = self.client.get(f"/?periode={PERIODE}").get_data(as_text=True)
        self.assertIn("Ressources humaines", accueil)

    def test_ajout_agent_et_erreur_de_saisie(self):
        self.client.post("/services", data={"nom": "Accueil"})
        donnees = {"matricule": "B001", "nom": "durand", "prenom": "eva", "poste": "Agent d'accueil",
                   "service_id": "1", "date_embauche": "2022-04-01", "salaire_base": "1900",
                   "taux_impot": "2,5"}
        self.client.post("/agents", data=donnees)
        conn = db.connecter(self.chemin_db)
        employe = db.trouver_employe(conn, 1)
        conn.close()
        self.assertEqual(employe["nom"], "DURAND")
        self.assertAlmostEqual(employe["taux_impot"], 0.025)

        # Même matricule une 2e fois : message d'erreur, pas de plantage.
        reponse = self.client.post("/agents", data=donnees, follow_redirects=True)
        self.assertEqual(reponse.status_code, 200)
        self.assertIn("existe déjà", reponse.get_data(as_text=True))

        # Salaire qui n'est pas un nombre
        donnees.update(matricule="B002", salaire_base="beaucoup")
        reponse = self.client.post("/agents", data=donnees, follow_redirects=True)
        self.assertIn("pas un nombre valide", reponse.get_data(as_text=True))

    def test_agent_inconnu(self):
        self.assertEqual(self.client.get("/agents/999").status_code, 404)

    def test_depart_agent(self):
        self.charger_demo()
        self.client.post("/agents/4/depart")
        # On vérifie que le lien vers sa fiche a disparu de la liste du personnel.
        self.assertNotIn('href="/agents/4"', self.client.get("/agents").get_data(as_text=True))

    # ----- Excel -----

    def test_export_excel_web(self):
        self.charger_demo()
        self.client.post(f"/paie?periode={PERIODE}")
        reponse = self.client.get(f"/export/{PERIODE}.xlsx")
        self.assertEqual(reponse.status_code, 200)
        self.assertIn("paie_2026-12.xlsx", reponse.headers["Content-Disposition"])

        # On rouvre le fichier reçu avec openpyxl pour vérifier son contenu.
        classeur = openpyxl.load_workbook(BytesIO(reponse.data))
        self.assertEqual(classeur.sheetnames, ["Journal de paie", "Masse salariale", "Agents"])
        journal = classeur["Journal de paie"]
        self.assertEqual(journal["A1"].value, "Matricule")
        self.assertEqual(journal["A7"].value, "TOTAL")              # 1 en-tête + 5 agents
        self.assertEqual(journal["F7"].value, "=SUM(F2:F6)")        # formule de total du brut

    def test_export_excel_valeurs(self):
        conn = db.connecter(self.chemin_db)
        db.charger_demo(conn)
        resultats = db.lancer_paie_mensuelle(conn, PERIODE)
        classeur = export_excel.creer_classeur(conn, PERIODE)
        conn.close()
        journal = classeur["Journal de paie"]
        total_net = sum(journal.cell(row=i, column=10).value for i in range(2, 7))
        self.assertAlmostEqual(total_net, sum(r.net_a_payer for _, r in resultats), places=2)

    def test_periode_invalide_export(self):
        reponse = self.client.get("/export/decembre.xlsx", follow_redirects=True)
        self.assertIn("Période invalide", reponse.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
