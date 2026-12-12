"""
Règles de calcul de la paie.

Ce module ne contient QUE des calculs : il ne lit rien et n'écrit rien dans la base.
C'est volontaire : des fonctions « pures » (mêmes entrées -> même résultat) sont
faciles à comprendre et à tester.

ATTENTION : les taux ci-dessous sont SIMPLIFIÉS et donnés à titre d'exemple
(ordre de grandeur du système français). Ils ne remplacent pas un vrai logiciel
de paie ni l'avis d'un expert-comptable.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

# ---------------------------------------------------------------------------
# Constantes : on les met en haut du fichier pour les modifier facilement.
# ---------------------------------------------------------------------------

HEURES_MENSUELLES = 151.67      # 35 h/semaine x 52 semaines / 12 mois
JOURS_OUVRES_MENSUELS = 21.67   # nombre moyen de jours travaillés dans un mois
MAJORATION_HEURES_SUP = 1.25    # une heure supplémentaire est payée 125 %

# Prime d'ancienneté : 1 % du salaire de base par année, à partir de 3 ans, plafonnée à 15 %.
ANCIENNETE_ANNEES_MIN = 3
ANCIENNETE_TAUX_PAR_AN = 0.01
ANCIENNETE_TAUX_MAX = 0.15

# La CSG et la CRDS ne s'appliquent pas sur 100 % du brut, mais sur 98,25 %.
ASSIETTE_CSG = 0.9825

# Cotisations payées par le salarié : (libellé, taux, assiette)
# assiette "brut" = on applique le taux sur le salaire brut
# assiette "csg"  = on applique le taux sur 98,25 % du brut
COTISATIONS_SALARIALES = [
    ("Assurance vieillesse", 0.0690, "brut"),
    ("Retraite complémentaire", 0.0401, "brut"),
    ("CSG déductible", 0.0680, "csg"),
    ("CSG/CRDS non déductible", 0.0290, "csg"),
]

# Ce libellé est spécial : il est retiré du net mais reste soumis à l'impôt.
LIBELLE_NON_DEDUCTIBLE = "CSG/CRDS non déductible"

# Cotisations payées par l'employeur (elles ne baissent pas le salaire net,
# mais elles font partie du coût total d'un agent pour l'administration).
COTISATIONS_PATRONALES = [
    ("Assurance maladie", 0.0700, "brut"),
    ("Assurance vieillesse", 0.1045, "brut"),
    ("Allocations familiales", 0.0345, "brut"),
    ("Assurance chômage", 0.0405, "brut"),
    ("Retraite complémentaire", 0.0601, "brut"),
]


def arrondir(montant):
    """
    Arrondit un montant au centime, « comme à l'école » : 56,985 -> 56,99.

    Pourquoi pas simplement round(montant, 2) ? Parce que l'ordinateur stocke
    56,985 sous la forme 56,98499999... et round() donnerait alors 56,98.
    On passe donc par Decimal (calcul décimal exact) en partant du texte
    du nombre arrondi à 9 décimales, puis on arrondit au demi supérieur.
    """
    exact = Decimal(f"{montant:.9f}")
    return float(exact.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# ---------------------------------------------------------------------------
# Structures de données
# ---------------------------------------------------------------------------
# Une « dataclass » est une façon simple de regrouper plusieurs valeurs
# sous un même nom (un peu comme une fiche avec des cases à remplir).

@dataclass
class LigneCotisation:
    libelle: str
    base: float      # montant sur lequel on applique le taux
    taux: float      # ex : 0.069 pour 6,90 %
    montant: float   # base x taux


@dataclass
class ResultatPaie:
    salaire_base: float
    prime_anciennete: float
    primes: float
    montant_heures_sup: float
    retenue_absences: float
    brut: float
    lignes_salariales: list = field(default_factory=list)
    lignes_patronales: list = field(default_factory=list)
    total_cotisations_salariales: float = 0.0
    total_cotisations_patronales: float = 0.0
    net_avant_impot: float = 0.0
    net_imposable: float = 0.0
    impot: float = 0.0
    net_a_payer: float = 0.0
    cout_employeur: float = 0.0


# ---------------------------------------------------------------------------
# Petites fonctions de calcul
# ---------------------------------------------------------------------------

def annees_anciennete(date_embauche, date_reference):
    """
    Nombre d'années COMPLÈTES entre la date d'embauche et la date de référence.
    Exemple : embauche le 15/06/2020, référence le 01/06/2026 -> 5 ans (pas encore 6).
    """
    annees = date_reference.year - date_embauche.year
    # Si l'anniversaire d'embauche n'est pas encore passé cette année, on retire 1.
    if (date_reference.month, date_reference.day) < (date_embauche.month, date_embauche.day):
        annees -= 1
    return max(annees, 0)


def calculer_prime_anciennete(salaire_base, annees):
    """Prime d'ancienneté selon la règle définie dans les constantes."""
    if annees < ANCIENNETE_ANNEES_MIN:
        return 0.0
    taux = min(annees * ANCIENNETE_TAUX_PAR_AN, ANCIENNETE_TAUX_MAX)
    return arrondir(salaire_base * taux)


def calculer_heures_sup(salaire_base, heures):
    """Heures supplémentaires = taux horaire x heures x 125 %."""
    taux_horaire = salaire_base / HEURES_MENSUELLES
    return arrondir(taux_horaire * heures * MAJORATION_HEURES_SUP)


def calculer_retenue_absences(salaire_base, jours):
    """Retenue pour absence non payée = salaire d'une journée x nombre de jours."""
    salaire_journalier = salaire_base / JOURS_OUVRES_MENSUELS
    return arrondir(salaire_journalier * jours)


def calculer_cotisations(brut, bareme):
    """
    Applique un barème (liste de cotisations) sur le salaire brut.
    Renvoie la liste des lignes détaillées et leur total.
    """
    lignes = []
    for libelle, taux, assiette in bareme:
        base = brut * ASSIETTE_CSG if assiette == "csg" else brut
        base = arrondir(base)
        lignes.append(LigneCotisation(libelle, base, taux, arrondir(base * taux)))
    total = arrondir(sum(ligne.montant for ligne in lignes))
    return lignes, total


# ---------------------------------------------------------------------------
# Fonction principale
# ---------------------------------------------------------------------------

def calculer_paie(salaire_base, date_embauche, periode,
                  heures_sup=0.0, jours_absence=0.0, primes=0.0, taux_impot=0.0):
    """
    Calcule le bulletin de paie complet d'un agent pour un mois donné.

    Paramètres :
      salaire_base  : salaire mensuel de base (en euros)
      date_embauche : objet date (pour l'ancienneté)
      periode       : texte "AAAA-MM", ex "2026-12"
      heures_sup    : nombre d'heures supplémentaires dans le mois
      jours_absence : nombre de jours d'absence NON payés
      primes        : primes exceptionnelles du mois (en euros)
      taux_impot    : taux du prélèvement à la source, ex 0.05 pour 5 %

    Étapes (comme sur une vraie fiche de paie) :
      1. salaire brut = base + ancienneté + primes + heures sup - absences
      2. on retire les cotisations salariales -> net avant impôt
      3. on calcule le net imposable et l'impôt prélevé à la source
      4. net à payer = net avant impôt - impôt
    """
    # Vérifications de base : on refuse les valeurs qui n'ont pas de sens.
    if salaire_base < 0 or heures_sup < 0 or jours_absence < 0 or primes < 0:
        raise ValueError("Les montants, heures et jours ne peuvent pas être négatifs.")
    if not 0 <= taux_impot <= 1:
        raise ValueError("Le taux d'impôt doit être compris entre 0 et 1 (ex : 0.05 pour 5 %).")

    # On prend le 1er jour du mois de paie comme date de référence pour l'ancienneté.
    annee, mois = (int(x) for x in periode.split("-"))
    date_reference = date(annee, mois, 1)

    # 1. Salaire brut
    prime_anc = calculer_prime_anciennete(salaire_base, annees_anciennete(date_embauche, date_reference))
    montant_hs = calculer_heures_sup(salaire_base, heures_sup)
    retenue = calculer_retenue_absences(salaire_base, jours_absence)
    # max(..., 0) : le brut ne peut pas devenir négatif, même avec beaucoup d'absences.
    brut = arrondir(max(salaire_base + prime_anc + primes + montant_hs - retenue, 0))

    # 2. Cotisations
    lignes_sal, total_sal = calculer_cotisations(brut, COTISATIONS_SALARIALES)
    lignes_pat, total_pat = calculer_cotisations(brut, COTISATIONS_PATRONALES)
    net_avant_impot = arrondir(brut - total_sal)

    # 3. Net imposable : la CSG/CRDS non déductible est réintégrée.
    non_deductible = sum(l.montant for l in lignes_sal if l.libelle == LIBELLE_NON_DEDUCTIBLE)
    net_imposable = arrondir(net_avant_impot + non_deductible)
    impot = arrondir(net_imposable * taux_impot)

    # 4. Net à payer
    net_a_payer = arrondir(net_avant_impot - impot)

    return ResultatPaie(
        salaire_base=arrondir(salaire_base),
        prime_anciennete=prime_anc,
        primes=arrondir(primes),
        montant_heures_sup=montant_hs,
        retenue_absences=retenue,
        brut=brut,
        lignes_salariales=lignes_sal,
        lignes_patronales=lignes_pat,
        total_cotisations_salariales=total_sal,
        total_cotisations_patronales=total_pat,
        net_avant_impot=net_avant_impot,
        net_imposable=net_imposable,
        impot=impot,
        net_a_payer=net_a_payer,
        cout_employeur=arrondir(brut + total_pat),
    )
