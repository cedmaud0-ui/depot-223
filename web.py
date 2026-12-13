"""
Interface web de l'application, construite avec Flask.

Lancement :   python3 web.py      puis ouvrir http://127.0.0.1:5000 dans le navigateur.

Comment fonctionne un site web avec Flask ?
  - Le navigateur demande une adresse (une « route »), par exemple /agents.
  - Flask appelle la fonction Python associée à cette route (grâce à @app.get / @app.post).
  - Cette fonction renvoie une page HTML, construite à partir d'un « gabarit » (template)
    rangé dans le dossier templates/. Les gabarits utilisent le langage Jinja :
        {{ variable }}             affiche une valeur
        {% for x in liste %}...    répète un morceau de page
        {% if condition %}...      affiche un morceau seulement si...

  GET  = le navigateur LIT une page (taper une adresse, cliquer un lien)
  POST = le navigateur ENVOIE des données (valider un formulaire)

Après un POST réussi, on « redirige » vers une page GET : ainsi, si l'utilisateur
actualise la page, le formulaire n'est pas envoyé une deuxième fois.
"""

import os
from datetime import date

from flask import Flask, Response, abort, flash, g, redirect, render_template, request, url_for

from admin_paie import database as db
from admin_paie import export_excel
from admin_paie.bulletin import euros, periode_lisible, pourcentage


def creer_app(chemin_db="administration.db"):
    """
    Fabrique l'application. On passe le chemin de la base en paramètre pour que
    les tests puissent utiliser une base temporaire sans toucher aux vraies données.
    """
    app = Flask(__name__)
    app.config["CHEMIN_DB"] = chemin_db
    # La clé secrète sert à signer les petits messages (« flash ») entre deux pages.
    app.secret_key = os.environ.get("CLE_SECRETE") or os.urandom(16)

    # Filtres utilisables dans les gabarits : {{ montant | euros }}
    app.jinja_env.filters["euros"] = euros
    app.jinja_env.filters["pourcentage"] = pourcentage
    app.jinja_env.filters["periode_lisible"] = periode_lisible

    # -----------------------------------------------------------------------
    # Connexion à la base : une connexion par requête, fermée à la fin.
    # « g » est un espace de rangement qui dure le temps d'une requête.
    # -----------------------------------------------------------------------
    def conn():
        if "conn" not in g:
            g.conn = db.connecter(app.config["CHEMIN_DB"])
        return g.conn

    @app.teardown_appcontext
    def fermer_connexion(_erreur):
        connexion = g.pop("conn", None)
        if connexion is not None:
            connexion.close()

    # -----------------------------------------------------------------------
    # Petites aides
    # -----------------------------------------------------------------------
    def periode_demandee():
        """Lit la période dans l'adresse (?periode=2026-12), sinon le mois en cours."""
        periode = request.values.get("periode") or date.today().strftime("%Y-%m")
        try:
            db.verifier_periode(periode)
        except ValueError as erreur:
            flash(str(erreur), "erreur")
            periode = date.today().strftime("%Y-%m")
        return periode

    def nombre(champ, defaut=0.0):
        """Convertit un champ de formulaire en nombre (accepte la virgule française)."""
        texte = request.form.get(champ, "").strip().replace(",", ".")
        if not texte:
            return defaut
        try:
            return float(texte)
        except ValueError:
            raise ValueError(f"« {request.form[champ]} » n'est pas un nombre valide.")

    def employe_ou_404(employe_id):
        employe = db.trouver_employe(conn(), employe_id)
        if employe is None:
            abort(404)  # page « introuvable »
        return employe

    @app.errorhandler(ValueError)
    def erreur_saisie(erreur):
        """
        Toute erreur de saisie (ValueError) levée dans une route arrive ici :
        on affiche le message et on revient à la page précédente au lieu de planter.
        """
        flash(str(erreur), "erreur")
        return redirect(request.referrer or url_for("accueil"))

    # -----------------------------------------------------------------------
    # Tableau de bord
    # -----------------------------------------------------------------------
    @app.get("/")
    def accueil():
        periode = periode_demandee()
        masse = db.masse_salariale(conn(), periode)
        totaux = {
            "brut": sum(m["total_brut"] for m in masse),
            "net": sum(m["total_net"] for m in masse),
            "cout": sum(m["total_cout"] for m in masse),
            "bulletins": sum(m["effectif"] for m in masse),
        }
        return render_template("accueil.html", periode=periode, masse=masse, totaux=totaux,
                               nb_agents=len(db.lister_employes(conn())))

    @app.post("/demo")
    def demo():
        db.charger_demo(conn())
        flash("Données de démonstration chargées : 3 services et 5 agents.", "succes")
        return redirect(url_for("agents"))

    # -----------------------------------------------------------------------
    # Agents et services
    # -----------------------------------------------------------------------
    @app.get("/agents")
    def agents():
        return render_template("agents.html", employes=db.lister_employes(conn()),
                               services=db.lister_services(conn()),
                               aujourdhui=date.today().isoformat())

    @app.post("/services")
    def ajouter_service():
        nom = request.form.get("nom", "")
        db.ajouter_service(conn(), nom)
        flash(f"Service « {nom.strip()} » créé.", "succes")
        return redirect(url_for("agents"))

    @app.post("/agents")
    def ajouter_agent():
        f = request.form
        service_id = int(f["service_id"]) if f.get("service_id") else None
        db.ajouter_employe(conn(), f.get("matricule", ""), f.get("nom", ""), f.get("prenom", ""),
                           f.get("poste", ""), service_id, f.get("date_embauche", ""),
                           nombre("salaire_base"), nombre("taux_impot") / 100)
        flash(f"Agent {f['prenom']} {f['nom']} ajouté.", "succes")
        return redirect(url_for("agents"))

    @app.get("/agents/<int:employe_id>")
    def fiche_agent(employe_id):
        employe = employe_ou_404(employe_id)
        periode = periode_demandee()
        return render_template(
            "agent.html", e=employe, periode=periode,
            services=db.lister_services(conn()),
            variables=db.lire_variables(conn(), employe_id, periode),
            bulletins=db.lister_bulletins(conn(), employe_id=employe_id),
        )

    @app.post("/agents/<int:employe_id>")
    def modifier_agent(employe_id):
        employe_ou_404(employe_id)
        service_id = int(request.form["service_id"]) if request.form.get("service_id") else None
        db.modifier_employe(conn(), employe_id, poste=request.form.get("poste", "").strip(),
                            service_id=service_id, salaire_base=nombre("salaire_base"),
                            taux_impot=nombre("taux_impot") / 100)
        flash("Fiche de l'agent mise à jour.", "succes")
        return redirect(url_for("fiche_agent", employe_id=employe_id))

    @app.post("/agents/<int:employe_id>/variables")
    def saisir_variables(employe_id):
        employe_ou_404(employe_id)
        periode = periode_demandee()
        db.saisir_variables(conn(), employe_id, periode, nombre("heures_sup"),
                            nombre("jours_absence"), nombre("primes"))
        flash(f"Éléments variables de {periode_lisible(periode)} enregistrés.", "succes")
        return redirect(url_for("fiche_agent", employe_id=employe_id, periode=periode))

    @app.post("/agents/<int:employe_id>/depart")
    def depart_agent(employe_id):
        employe = employe_ou_404(employe_id)
        db.desactiver_employe(conn(), employe_id)
        flash(f"{employe['prenom']} {employe['nom']} est marqué(e) comme parti(e). "
              "Ses bulletins sont conservés.", "succes")
        return redirect(url_for("agents"))

    # -----------------------------------------------------------------------
    # Paie
    # -----------------------------------------------------------------------
    @app.get("/paie")
    def paie():
        periode = periode_demandee()
        return render_template("paie.html", periode=periode,
                               bulletins=db.lister_bulletins(conn(), periode=periode))

    @app.post("/paie")
    def lancer_paie():
        periode = periode_demandee()
        resultats = db.lancer_paie_mensuelle(conn(), periode)
        flash(f"Paie de {periode_lisible(periode)} calculée : {len(resultats)} bulletin(s).", "succes")
        return redirect(url_for("paie", periode=periode))

    @app.get("/bulletin/<int:employe_id>/<periode>")
    def bulletin(employe_id, periode):
        employe_ou_404(employe_id)
        employe, resultat = db.calculer_paie_employe(conn(), employe_id, periode)
        db.enregistrer_bulletin(conn(), employe_id, periode, resultat)
        return render_template("bulletin.html", e=employe, r=resultat, periode=periode)

    @app.get("/export/<periode>.xlsx")
    def export(periode):
        contenu = export_excel.exporter_octets(conn(), periode)
        # On renvoie le fichier avec le bon « type » pour que le navigateur le télécharge.
        return Response(
            contenu,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f"attachment; filename=paie_{periode}.xlsx"},
        )

    return app


if __name__ == "__main__":
    # host="127.0.0.1" : le site n'est accessible que depuis VOTRE ordinateur (plus sûr).
    creer_app().run(host="127.0.0.1", port=5000)
