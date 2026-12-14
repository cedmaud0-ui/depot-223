"""
Accès à la base de données SQLite.

SQLite est une base de données contenue dans UN SEUL fichier (ex : administration.db).
Elle est incluse dans Python : rien à installer.

On parle à la base avec le langage SQL :
  - CREATE TABLE : crée un « tableau » (une table) avec des colonnes
  - INSERT       : ajoute une ligne
  - SELECT       : lit des lignes
  - UPDATE       : modifie des lignes
  - DELETE       : supprime des lignes

IMPORTANT (sécurité) : on ne colle jamais une valeur directement dans le texte SQL.
On écrit des « ? » et on passe les valeurs à part. Cela évite les injections SQL.
"""

import sqlite3
from datetime import date, datetime

from . import paie

# Le schéma décrit toutes les tables de l'application.
SCHEMA = """
CREATE TABLE IF NOT EXISTS services (
    id   INTEGER PRIMARY KEY AUTOINCREMENT,
    nom  TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS employes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    matricule      TEXT NOT NULL UNIQUE,
    nom            TEXT NOT NULL,
    prenom         TEXT NOT NULL,
    poste          TEXT NOT NULL,
    service_id     INTEGER REFERENCES services(id),
    date_embauche  TEXT NOT NULL,              -- format AAAA-MM-JJ
    salaire_base   REAL NOT NULL CHECK (salaire_base >= 0),
    taux_impot     REAL NOT NULL DEFAULT 0 CHECK (taux_impot BETWEEN 0 AND 1),
    actif          INTEGER NOT NULL DEFAULT 1  -- 1 = en poste, 0 = parti
);

-- Les « variables de paie » sont ce qui change chaque mois pour un agent.
CREATE TABLE IF NOT EXISTS variables_paie (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    employe_id     INTEGER NOT NULL REFERENCES employes(id),
    periode        TEXT NOT NULL,               -- format AAAA-MM
    heures_sup     REAL NOT NULL DEFAULT 0,
    jours_absence  REAL NOT NULL DEFAULT 0,
    primes         REAL NOT NULL DEFAULT 0,
    UNIQUE (employe_id, periode)                -- une seule saisie par agent et par mois
);

-- Un bulletin est le résultat figé du calcul de paie d'un mois.
CREATE TABLE IF NOT EXISTS bulletins (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    employe_id              INTEGER NOT NULL REFERENCES employes(id),
    periode                 TEXT NOT NULL,
    brut                    REAL NOT NULL,
    cotisations_salariales  REAL NOT NULL,
    cotisations_patronales  REAL NOT NULL,
    net_imposable           REAL NOT NULL,
    impot                   REAL NOT NULL,
    net_a_payer             REAL NOT NULL,
    cout_employeur          REAL NOT NULL,
    date_calcul             TEXT NOT NULL,
    UNIQUE (employe_id, periode)
);
"""


def connecter(chemin="administration.db"):
    """
    Ouvre (ou crée) la base de données et prépare les tables.
    Passer ":memory:" crée une base temporaire en mémoire (pratique pour les tests).
    """
    conn = sqlite3.connect(chemin)
    # Row permet d'écrire ligne["nom"] au lieu de ligne[2] : plus lisible.
    conn.row_factory = sqlite3.Row
    # Demande à SQLite de vérifier les liens entre tables (REFERENCES).
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


# ---------------------------------------------------------------------------
# Vérifications des saisies
# ---------------------------------------------------------------------------

def verifier_periode(periode):
    """Vérifie qu'une période est bien au format AAAA-MM (ex : 2026-12)."""
    try:
        datetime.strptime(periode, "%Y-%m")
    except ValueError:
        raise ValueError(f"Période invalide « {periode} » : utilisez le format AAAA-MM (ex : 2026-12).")


def verifier_date(texte):
    """Vérifie une date au format AAAA-MM-JJ et la renvoie sous forme d'objet date."""
    try:
        return date.fromisoformat(texte)
    except ValueError:
        raise ValueError(f"Date invalide « {texte} » : utilisez le format AAAA-MM-JJ (ex : 2021-09-01).")


# ---------------------------------------------------------------------------
# Services (directions, bureaux...)
# ---------------------------------------------------------------------------

def ajouter_service(conn, nom):
    nom = nom.strip()
    if not nom:
        raise ValueError("Le nom du service est obligatoire.")
    try:
        # « with conn » valide automatiquement (commit) si tout se passe bien.
        with conn:
            curseur = conn.execute("INSERT INTO services (nom) VALUES (?)", (nom,))
    except sqlite3.IntegrityError:
        raise ValueError(f"Le service « {nom} » existe déjà.")
    return curseur.lastrowid  # l'identifiant attribué automatiquement


def lister_services(conn):
    return conn.execute("SELECT * FROM services ORDER BY nom").fetchall()


# ---------------------------------------------------------------------------
# Employés (agents)
# ---------------------------------------------------------------------------

def ajouter_employe(conn, matricule, nom, prenom, poste, service_id,
                    date_embauche, salaire_base, taux_impot=0.0):
    verifier_date(date_embauche)
    if salaire_base < 0:
        raise ValueError("Le salaire de base ne peut pas être négatif.")
    if not 0 <= taux_impot <= 1:
        raise ValueError("Le taux d'impôt doit être compris entre 0 et 1.")
    if not (matricule.strip() and nom.strip() and prenom.strip() and poste.strip()):
        raise ValueError("Matricule, nom, prénom et poste sont obligatoires.")
    try:
        with conn:
            curseur = conn.execute(
                """INSERT INTO employes
                   (matricule, nom, prenom, poste, service_id, date_embauche, salaire_base, taux_impot)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (matricule.strip(), nom.strip().upper(), prenom.strip().title(), poste.strip(),
                 service_id, date_embauche, salaire_base, taux_impot),
            )
    except sqlite3.IntegrityError:
        raise ValueError(f"Impossible d'ajouter : le matricule « {matricule} » existe déjà "
                         "ou le service n'existe pas.")
    return curseur.lastrowid


def lister_employes(conn, actifs_seulement=True):
    # LEFT JOIN : on récupère aussi le nom du service (s'il y en a un).
    requete = """
        SELECT e.*, s.nom AS service
        FROM employes e
        LEFT JOIN services s ON s.id = e.service_id
    """
    if actifs_seulement:
        requete += " WHERE e.actif = 1"
    requete += " ORDER BY e.nom, e.prenom"
    return conn.execute(requete).fetchall()


def trouver_employe(conn, employe_id):
    return conn.execute(
        """SELECT e.*, s.nom AS service FROM employes e
           LEFT JOIN services s ON s.id = e.service_id WHERE e.id = ?""",
        (employe_id,),
    ).fetchone()  # None si aucun agent ne correspond


# Seules ces colonnes peuvent être modifiées (protection contre les erreurs).
CHAMPS_MODIFIABLES = {"poste", "service_id", "salaire_base", "taux_impot"}


def modifier_employe(conn, employe_id, **modifications):
    """
    Modifie un ou plusieurs champs d'un agent.
    Exemple : modifier_employe(conn, 3, salaire_base=2500, poste="Chef de bureau")
    """
    inconnus = set(modifications) - CHAMPS_MODIFIABLES
    if inconnus:
        raise ValueError(f"Champs non modifiables : {', '.join(sorted(inconnus))}")
    if not modifications:
        return
    # Les noms de colonnes viennent de CHAMPS_MODIFIABLES (liste sûre), les valeurs passent par « ? ».
    morceaux = ", ".join(f"{champ} = ?" for champ in modifications)
    with conn:
        conn.execute(f"UPDATE employes SET {morceaux} WHERE id = ?",
                     (*modifications.values(), employe_id))


def desactiver_employe(conn, employe_id):
    """
    On ne supprime pas un agent qui part : on le marque « inactif ».
    Ainsi, ses anciens bulletins de paie restent consultables (obligation légale d'archivage).
    """
    with conn:
        conn.execute("UPDATE employes SET actif = 0 WHERE id = ?", (employe_id,))


# ---------------------------------------------------------------------------
# Variables de paie (heures sup, absences, primes du mois)
# ---------------------------------------------------------------------------

def saisir_variables(conn, employe_id, periode, heures_sup=0.0, jours_absence=0.0, primes=0.0):
    """Enregistre (ou remplace) les éléments variables d'un agent pour un mois."""
    verifier_periode(periode)
    if heures_sup < 0 or jours_absence < 0 or primes < 0:
        raise ValueError("Les heures, jours et primes ne peuvent pas être négatifs.")
    with conn:
        # « ON CONFLICT ... DO UPDATE » : si une saisie existe déjà pour ce mois, on la met à jour.
        conn.execute(
            """INSERT INTO variables_paie (employe_id, periode, heures_sup, jours_absence, primes)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (employe_id, periode) DO UPDATE SET
                   heures_sup = excluded.heures_sup,
                   jours_absence = excluded.jours_absence,
                   primes = excluded.primes""",
            (employe_id, periode, heures_sup, jours_absence, primes),
        )


def lire_variables(conn, employe_id, periode):
    ligne = conn.execute(
        "SELECT * FROM variables_paie WHERE employe_id = ? AND periode = ?",
        (employe_id, periode),
    ).fetchone()
    if ligne is None:
        # Pas de saisie ce mois-ci : aucune heure sup, aucune absence, aucune prime.
        return {"heures_sup": 0.0, "jours_absence": 0.0, "primes": 0.0}
    return {"heures_sup": ligne["heures_sup"], "jours_absence": ligne["jours_absence"],
            "primes": ligne["primes"]}


# ---------------------------------------------------------------------------
# Calcul et enregistrement de la paie
# ---------------------------------------------------------------------------

def calculer_paie_employe(conn, employe_id, periode):
    """Calcule la paie d'un agent (sans rien enregistrer). Renvoie (employe, resultat)."""
    verifier_periode(periode)
    employe = trouver_employe(conn, employe_id)
    if employe is None:
        raise ValueError(f"Aucun agent avec l'identifiant {employe_id}.")
    variables = lire_variables(conn, employe_id, periode)
    resultat = paie.calculer_paie(
        salaire_base=employe["salaire_base"],
        date_embauche=date.fromisoformat(employe["date_embauche"]),
        periode=periode,
        taux_impot=employe["taux_impot"],
        **variables,  # « ** » déplie le dictionnaire : heures_sup=..., jours_absence=..., primes=...
    )
    return employe, resultat


def enregistrer_bulletin(conn, employe_id, periode, resultat):
    """Sauvegarde le bulletin (le remplace s'il avait déjà été calculé ce mois-ci)."""
    with conn:
        conn.execute(
            """INSERT INTO bulletins (employe_id, periode, brut, cotisations_salariales,
                   cotisations_patronales, net_imposable, impot, net_a_payer, cout_employeur, date_calcul)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (employe_id, periode) DO UPDATE SET
                   brut = excluded.brut,
                   cotisations_salariales = excluded.cotisations_salariales,
                   cotisations_patronales = excluded.cotisations_patronales,
                   net_imposable = excluded.net_imposable,
                   impot = excluded.impot,
                   net_a_payer = excluded.net_a_payer,
                   cout_employeur = excluded.cout_employeur,
                   date_calcul = excluded.date_calcul""",
            (employe_id, periode, resultat.brut, resultat.total_cotisations_salariales,
             resultat.total_cotisations_patronales, resultat.net_imposable, resultat.impot,
             resultat.net_a_payer, resultat.cout_employeur, datetime.now().isoformat(timespec="seconds")),
        )


def lancer_paie_mensuelle(conn, periode):
    """
    Calcule et enregistre la paie de TOUS les agents actifs pour un mois.
    Renvoie la liste des (employe, resultat).
    """
    resultats = []
    for employe in lister_employes(conn, actifs_seulement=True):
        emp, res = calculer_paie_employe(conn, employe["id"], periode)
        enregistrer_bulletin(conn, emp["id"], periode, res)
        resultats.append((emp, res))
    return resultats


def lister_bulletins(conn, periode=None, employe_id=None):
    # « WHERE 1 = 1 » est toujours vrai : c'est une astuce pour pouvoir ajouter
    # ensuite des filtres avec « AND ... » sans se demander si c'est le premier.
    requete = """SELECT b.*, e.matricule, e.nom, e.prenom, e.poste, s.nom AS service
                 FROM bulletins b
                 JOIN employes e ON e.id = b.employe_id
                 LEFT JOIN services s ON s.id = e.service_id
                 WHERE 1 = 1"""
    parametres = []
    if periode:
        requete += " AND b.periode = ?"
        parametres.append(periode)
    if employe_id:
        requete += " AND b.employe_id = ?"
        parametres.append(employe_id)
    requete += " ORDER BY b.periode DESC, e.nom"
    return conn.execute(requete, parametres).fetchall()


def masse_salariale(conn, periode):
    """
    Totaux d'un mois, regroupés par service (GROUP BY = « regrouper par »).
    COALESCE(x, 'Sans service') remplace une valeur vide par un texte.
    """
    return conn.execute(
        """SELECT COALESCE(s.nom, 'Sans service') AS service,
                  COUNT(*)              AS effectif,
                  SUM(b.brut)           AS total_brut,
                  SUM(b.net_a_payer)    AS total_net,
                  SUM(b.cout_employeur) AS total_cout
           FROM bulletins b
           JOIN employes e ON e.id = b.employe_id
           LEFT JOIN services s ON s.id = e.service_id
           WHERE b.periode = ?
           GROUP BY service
           ORDER BY service""",
        (periode,),
    ).fetchall()


# ---------------------------------------------------------------------------
# Données de démonstration
# ---------------------------------------------------------------------------

def charger_demo(conn):
    """Ajoute quelques services et agents fictifs pour tester rapidement."""
    if lister_employes(conn, actifs_seulement=False):
        raise ValueError("La base contient déjà des agents : démo non chargée.")
    rh = ajouter_service(conn, "Ressources humaines")
    fin = ajouter_service(conn, "Finances")
    tech = ajouter_service(conn, "Services techniques")
    ajouter_employe(conn, "A001", "Martin", "Claire", "Directrice des RH", rh, "2012-03-01", 3800, 0.08)
    ajouter_employe(conn, "A002", "Bernard", "Louis", "Gestionnaire paie", rh, "2020-09-15", 2300, 0.03)
    ajouter_employe(conn, "A003", "Dubois", "Sarah", "Comptable", fin, "2018-01-08", 2600, 0.045)
    ajouter_employe(conn, "A004", "Petit", "Karim", "Agent technique", tech, "2024-05-02", 1850, 0.0)
    ajouter_employe(conn, "A005", "Moreau", "Julie", "Technicienne", tech, "2016-11-21", 2200, 0.02)
