"""
Point d'entrée du programme : un menu dans le terminal.

Lancement :   python3 main.py

Ce fichier s'occupe uniquement de DIALOGUER avec l'utilisateur (questions / affichages).
Les calculs sont dans admin_paie/paie.py et les données dans admin_paie/database.py.
"""

from datetime import date

from admin_paie import database as db
from admin_paie.bulletin import euros, exporter_bulletin, generer_bulletin, description_bareme


# ---------------------------------------------------------------------------
# Petites fonctions pour poser des questions en sécurité
# ---------------------------------------------------------------------------
# input() renvoie toujours du TEXTE. Ces fonctions le convertissent et
# reposent la question tant que la réponse n'est pas valable.

def demander_texte(question, defaut=None):
    while True:
        suffixe = f" [{defaut}]" if defaut is not None else ""
        reponse = input(f"{question}{suffixe} : ").strip()
        if reponse:
            return reponse
        if defaut is not None:
            return defaut   # Entrée vide -> on garde la valeur par défaut
        print("  ⚠ Ce champ est obligatoire.")


def demander_nombre(question, defaut=None):
    while True:
        texte = demander_texte(question, None if defaut is None else str(defaut))
        try:
            # On accepte la virgule française : "12,5" devient "12.5"
            nombre = float(texte.replace(",", "."))
        except ValueError:
            print("  ⚠ Merci d'entrer un nombre (ex : 1850 ou 12,5).")
            continue
        if nombre < 0:
            print("  ⚠ Le nombre ne peut pas être négatif.")
            continue
        return nombre


def demander_periode():
    aujourd_hui = date.today().strftime("%Y-%m")
    while True:
        periode = demander_texte("Période (AAAA-MM)", aujourd_hui)
        try:
            db.verifier_periode(periode)
            return periode
        except ValueError as erreur:
            print(f"  ⚠ {erreur}")


def choisir_employe(conn):
    """Affiche les agents et renvoie l'identifiant choisi (ou None)."""
    employes = db.lister_employes(conn)
    if not employes:
        print("Aucun agent enregistré.")
        return None
    afficher_employes(employes)
    ids = {e["id"] for e in employes}
    choix = demander_nombre("Numéro (ID) de l'agent")
    if int(choix) not in ids:
        print("  ⚠ Agent introuvable.")
        return None
    return int(choix)


# ---------------------------------------------------------------------------
# Affichages
# ---------------------------------------------------------------------------

def afficher_employes(employes):
    print(f"\n{'ID':>3}  {'Matricule':<9} {'Nom':<22} {'Poste':<22} {'Service':<20} {'Salaire base':>14}")
    print("-" * 96)
    for e in employes:
        nom = f"{e['nom']} {e['prenom']}"
        print(f"{e['id']:>3}  {e['matricule']:<9} {nom:<22} {e['poste']:<22} "
              f"{(e['service'] or '-'):<20} {euros(e['salaire_base']):>14}")


# ---------------------------------------------------------------------------
# Actions du menu
# ---------------------------------------------------------------------------

def action_ajouter_service(conn):
    nom = demander_texte("Nom du service")
    db.ajouter_service(conn, nom)
    print(f"✔ Service « {nom} » créé.")


def action_ajouter_employe(conn):
    services = db.lister_services(conn)
    if not services:
        print("Créez d'abord au moins un service (option 1).")
        return
    print("\nServices disponibles :")
    for s in services:
        print(f"  {s['id']}. {s['nom']}")
    service_id = int(demander_nombre("Numéro du service"))

    matricule = demander_texte("Matricule")
    nom = demander_texte("Nom")
    prenom = demander_texte("Prénom")
    poste = demander_texte("Poste")
    date_embauche = demander_texte("Date d'embauche (AAAA-MM-JJ)", date.today().isoformat())
    salaire = demander_nombre("Salaire mensuel brut de base (€)")
    taux = demander_nombre("Taux de prélèvement à la source en % (ex : 4,5)", 0) / 100

    db.ajouter_employe(conn, matricule, nom, prenom, poste, service_id, date_embauche, salaire, taux)
    print(f"✔ Agent {prenom} {nom} ajouté.")


def action_lister_employes(conn):
    employes = db.lister_employes(conn)
    if employes:
        afficher_employes(employes)
    else:
        print("Aucun agent enregistré.")


def action_modifier_employe(conn):
    employe_id = choisir_employe(conn)
    if employe_id is None:
        return
    e = db.trouver_employe(conn, employe_id)
    print("Appuyez sur Entrée pour garder la valeur actuelle.")
    poste = demander_texte("Poste", e["poste"])
    salaire = demander_nombre("Salaire de base (€)", e["salaire_base"])
    taux = demander_nombre("Taux d'impôt en %", round(e["taux_impot"] * 100, 2)) / 100
    db.modifier_employe(conn, employe_id, poste=poste, salaire_base=salaire, taux_impot=taux)
    print("✔ Agent mis à jour.")


def action_desactiver_employe(conn):
    employe_id = choisir_employe(conn)
    if employe_id is None:
        return
    if demander_texte("Confirmer le départ de cet agent ? (o/n)", "n").lower() == "o":
        db.desactiver_employe(conn, employe_id)
        print("✔ Agent marqué comme parti (ses bulletins sont conservés).")


def action_saisir_variables(conn):
    employe_id = choisir_employe(conn)
    if employe_id is None:
        return
    periode = demander_periode()
    actuel = db.lire_variables(conn, employe_id, periode)
    hs = demander_nombre("Heures supplémentaires", actuel["heures_sup"])
    absences = demander_nombre("Jours d'absence non payés", actuel["jours_absence"])
    primes = demander_nombre("Primes exceptionnelles (€)", actuel["primes"])
    db.saisir_variables(conn, employe_id, periode, hs, absences, primes)
    print("✔ Éléments variables enregistrés.")


def action_bulletin_individuel(conn):
    employe_id = choisir_employe(conn)
    if employe_id is None:
        return
    periode = demander_periode()
    employe, resultat = db.calculer_paie_employe(conn, employe_id, periode)
    db.enregistrer_bulletin(conn, employe_id, periode, resultat)
    texte = generer_bulletin(employe, resultat, periode)
    print("\n" + texte)
    if demander_texte("Exporter dans un fichier ? (o/n)", "n").lower() == "o":
        print(f"✔ Bulletin enregistré : {exporter_bulletin(texte, employe, periode)}")


def action_paie_mensuelle(conn):
    periode = demander_periode()
    resultats = db.lancer_paie_mensuelle(conn, periode)
    if not resultats:
        print("Aucun agent actif.")
        return
    print(f"\n{'Agent':<26} {'Brut':>14} {'Net à payer':>14} {'Coût employeur':>16}")
    print("-" * 74)
    for employe, r in resultats:
        print(f"{employe['nom'] + ' ' + employe['prenom']:<26} {euros(r.brut):>14} "
              f"{euros(r.net_a_payer):>14} {euros(r.cout_employeur):>16}")
        exporter_bulletin(generer_bulletin(employe, r, periode), employe, periode)
    print(f"\n✔ {len(resultats)} bulletins calculés et exportés dans le dossier « bulletins ».")


def action_masse_salariale(conn):
    periode = demander_periode()
    lignes = db.masse_salariale(conn, periode)
    if not lignes:
        print("Aucun bulletin pour cette période. Lancez d'abord la paie du mois (option 8).")
        return
    print(f"\n{'Service':<24} {'Agents':>6} {'Total brut':>15} {'Total net':>15} {'Coût total':>15}")
    print("-" * 79)
    totaux = [0, 0.0, 0.0, 0.0]
    for l in lignes:
        print(f"{l['service']:<24} {l['effectif']:>6} {euros(l['total_brut']):>15} "
              f"{euros(l['total_net']):>15} {euros(l['total_cout']):>15}")
        totaux[0] += l["effectif"]
        totaux[1] += l["total_brut"]
        totaux[2] += l["total_net"]
        totaux[3] += l["total_cout"]
    print("-" * 79)
    print(f"{'TOTAL':<24} {totaux[0]:>6} {euros(totaux[1]):>15} {euros(totaux[2]):>15} {euros(totaux[3]):>15}")


def action_historique(conn):
    employe_id = choisir_employe(conn)
    if employe_id is None:
        return
    bulletins = db.lister_bulletins(conn, employe_id=employe_id)
    if not bulletins:
        print("Aucun bulletin pour cet agent.")
        return
    print(f"\n{'Période':<9} {'Brut':>14} {'Impôt':>12} {'Net à payer':>14}")
    for b in bulletins:
        print(f"{b['periode']:<9} {euros(b['brut']):>14} {euros(b['impot']):>12} {euros(b['net_a_payer']):>14}")


def action_export_excel(conn):
    # On importe ici (et pas en haut du fichier) : ainsi le reste du menu
    # fonctionne même si la bibliothèque openpyxl n'est pas installée.
    try:
        from admin_paie import export_excel
    except ImportError:
        print("⚠ Il faut installer openpyxl :  pip install -r requirements.txt")
        return
    periode = demander_periode()
    if not db.lister_bulletins(conn, periode=periode):
        print("Aucun bulletin pour cette période. Lancez d'abord la paie du mois (option 8).")
        return
    print(f"✔ Fichier Excel créé : {export_excel.exporter_fichier(conn, periode)}")


def action_demo(conn):
    db.charger_demo(conn)
    print("✔ 3 services et 5 agents fictifs ajoutés.")


# Le menu : chaque choix est associé à un texte et à une fonction.
MENU = {
    "1": ("Créer un service", action_ajouter_service),
    "2": ("Ajouter un agent", action_ajouter_employe),
    "3": ("Lister les agents", action_lister_employes),
    "4": ("Modifier un agent (poste, salaire, impôt)", action_modifier_employe),
    "5": ("Enregistrer le départ d'un agent", action_desactiver_employe),
    "6": ("Saisir heures sup / absences / primes du mois", action_saisir_variables),
    "7": ("Calculer et afficher un bulletin de paie", action_bulletin_individuel),
    "8": ("Lancer la paie du mois pour tous les agents", action_paie_mensuelle),
    "9": ("Masse salariale par service", action_masse_salariale),
    "10": ("Historique des bulletins d'un agent", action_historique),
    "11": ("Voir le barème des cotisations", lambda conn: print(description_bareme())),
    "12": ("Charger des données de démonstration", action_demo),
    "13": ("Exporter la paie du mois en Excel", action_export_excel),
}


def main():
    conn = db.connecter("administration.db")
    print("\n=== Gestion administrative & paie ===")
    while True:
        print()
        for cle, (libelle, _) in MENU.items():
            print(f"{cle:>3}. {libelle}")
        print("  0. Quitter")
        choix = input("\nVotre choix : ").strip()
        if choix == "0":
            break
        if choix not in MENU:
            print("⚠ Choix inconnu.")
            continue
        _, action = MENU[choix]
        try:
            action(conn)
        except ValueError as erreur:
            # Les erreurs « prévues » (saisie invalide...) sont affichées sans planter le programme.
            print(f"⚠ {erreur}")
    conn.close()
    print("Au revoir !")


# Ce bloc ne s'exécute que si on lance ce fichier directement (pas s'il est importé).
if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nAu revoir !")
