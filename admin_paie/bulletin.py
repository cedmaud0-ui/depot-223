"""
Mise en forme d'un bulletin de paie sous forme de texte.

Les « f-strings » (f"...{variable}...") insèrent des valeurs dans du texte.
Après « : » on peut préciser un format :
  {x:>12}    -> aligné à droite sur 12 caractères
  {x:<30}    -> aligné à gauche sur 30 caractères
  {x:,.2f}   -> nombre avec 2 décimales et séparateur de milliers
"""

from pathlib import Path   # Path gère les chemins de fichiers proprement

from . import paie

LARGEUR = 72
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
        "août", "septembre", "octobre", "novembre", "décembre"]


def euros(montant):
    """Formate un montant à la française : 1 234,56 €"""
    texte = f"{montant:,.2f}"                       # -> "1,234.56"
    texte = texte.replace(",", " ").replace(".", ",")  # -> "1 234,56"
    return f"{texte} €"


def pourcentage(taux):
    return f"{taux * 100:.2f} %".replace(".", ",")


def periode_lisible(periode):
    """'2026-12' -> 'décembre 2026'"""
    annee, mois = periode.split("-")
    return f"{MOIS[int(mois) - 1]} {annee}"


def ligne(libelle, montant, base="", taux=""):
    return f"  {libelle:<30}{base:>14}{taux:>10}{montant:>16}"


def generer_bulletin(employe, resultat, periode, nom_administration="Mairie de Exempleville"):
    """Construit le texte complet du bulletin et le renvoie (une seule chaîne de caractères)."""
    r = resultat
    lignes = [
        "=" * LARGEUR,
        "BULLETIN DE PAIE".center(LARGEUR),
        nom_administration.center(LARGEUR),
        f"Période : {periode_lisible(periode)}".center(LARGEUR),
        "=" * LARGEUR,
        f"  Agent     : {employe['prenom']} {employe['nom']}  (matricule {employe['matricule']})",
        f"  Poste     : {employe['poste']}",
        f"  Service   : {employe['service'] or '-'}",
        f"  Embauché le {employe['date_embauche']}",
        "-" * LARGEUR,
        ligne("ÉLÉMENTS DE RÉMUNÉRATION", "Montant", "Base", "Taux"),
        "-" * LARGEUR,
        ligne("Salaire de base", euros(r.salaire_base)),
    ]
    # On n'affiche que les lignes qui concernent l'agent ce mois-ci.
    if r.prime_anciennete:
        lignes.append(ligne("Prime d'ancienneté", euros(r.prime_anciennete)))
    if r.primes:
        lignes.append(ligne("Primes", euros(r.primes)))
    if r.montant_heures_sup:
        lignes.append(ligne("Heures supplémentaires (125 %)", euros(r.montant_heures_sup)))
    if r.retenue_absences:
        lignes.append(ligne("Retenue pour absence", euros(-r.retenue_absences)))
    lignes += [
        ligne("SALAIRE BRUT", euros(r.brut)),
        "-" * LARGEUR,
        "  COTISATIONS SALARIALES",
    ]
    for c in r.lignes_salariales:
        lignes.append(ligne(c.libelle, euros(-c.montant), euros(c.base), pourcentage(c.taux)))
    lignes += [
        ligne("Total cotisations", euros(-r.total_cotisations_salariales)),
        "-" * LARGEUR,
        ligne("NET AVANT IMPÔT", euros(r.net_avant_impot)),
        ligne("Net imposable", euros(r.net_imposable)),
        ligne("Impôt prélevé à la source", euros(-r.impot), euros(r.net_imposable),
              pourcentage(employe["taux_impot"])),
        "=" * LARGEUR,
        ligne("NET À PAYER", euros(r.net_a_payer)),
        "=" * LARGEUR,
        "  Pour information - part employeur :",
    ]
    for c in r.lignes_patronales:
        lignes.append(ligne(c.libelle, euros(c.montant), euros(c.base), pourcentage(c.taux)))
    lignes += [
        ligne("Total cotisations patronales", euros(r.total_cotisations_patronales)),
        ligne("COÛT TOTAL EMPLOYEUR", euros(r.cout_employeur)),
        "-" * LARGEUR,
        "  Taux simplifiés à titre d'exemple : document sans valeur légale.",
    ]
    return "\n".join(lignes)


def exporter_bulletin(texte, employe, periode, dossier="bulletins"):
    """Écrit le bulletin dans un fichier texte et renvoie son chemin."""
    Path(dossier).mkdir(exist_ok=True)  # crée le dossier s'il n'existe pas
    chemin = Path(dossier) / f"bulletin_{employe['matricule']}_{periode}.txt"
    chemin.write_text(texte, encoding="utf-8")
    return chemin


# Rappel utile pour l'interface : le barème appliqué.
def description_bareme():
    lignes = ["Cotisations salariales :"]
    lignes += [f"  - {lib} : {pourcentage(t)} ({'98,25 % du brut' if a == 'csg' else 'brut'})"
               for lib, t, a in paie.COTISATIONS_SALARIALES]
    lignes.append("Cotisations patronales :")
    lignes += [f"  - {lib} : {pourcentage(t)}" for lib, t, a in paie.COTISATIONS_PATRONALES]
    return "\n".join(lignes)
