"""
Export Excel (.xlsx) de la paie d'un mois.

On utilise la bibliothèque « openpyxl » (à installer : pip install openpyxl).
Vocabulaire openpyxl :
  - Workbook  = le classeur (le fichier Excel entier)
  - Worksheet = une feuille (un onglet en bas d'Excel)
  - Cell      = une case, repérée par sa colonne (lettre) et sa ligne (nombre), ex : "B3"

Le classeur produit contient 3 feuilles :
  1. « Journal de paie »   : une ligne par bulletin + une ligne de TOTAL
  2. « Masse salariale »   : les totaux par service
  3. « Agents »            : la liste du personnel actif
"""

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import database as db

# Format d'affichage des montants dans Excel : 1 234,56 €
# (Excel adapte automatiquement les séparateurs à la langue de l'ordinateur.)
FORMAT_EUROS = '#,##0.00 "€"'
FORMAT_POURCENT = "0.00%"

# Styles réutilisés : en-tête bleu foncé avec texte blanc en gras.
STYLE_ENTETE = {
    "font": Font(bold=True, color="FFFFFF"),
    "fill": PatternFill("solid", fgColor="1F4E78"),
    "alignment": Alignment(horizontal="center", vertical="center", wrap_text=True),
}
BORDURE_HAUT = Border(top=Side(style="thin"))


def _ecrire_tableau(feuille, entetes, lignes, colonnes_euros=(), colonnes_pourcent=(), total=True):
    """
    Écrit un tableau (en-têtes + lignes) dans une feuille et le met en forme.

    colonnes_euros    : numéros des colonnes à afficher en euros (1 = colonne A)
    colonnes_pourcent : numéros des colonnes à afficher en pourcentage
    total             : si True, ajoute une ligne TOTAL avec des formules =SOMME(...)
    """
    feuille.append(entetes)                  # append ajoute une ligne à la suite
    for cellule in feuille[1]:               # feuille[1] = toute la ligne 1
        cellule.font = STYLE_ENTETE["font"]
        cellule.fill = STYLE_ENTETE["fill"]
        cellule.alignment = STYLE_ENTETE["alignment"]

    for ligne in lignes:
        feuille.append(list(ligne))

    derniere = feuille.max_row  # numéro de la dernière ligne remplie

    if total and lignes:
        ligne_total = derniere + 1
        feuille.cell(row=ligne_total, column=1, value="TOTAL").font = Font(bold=True)
        for col in colonnes_euros:
            lettre = get_column_letter(col)  # 3 -> "C"
            # On écrit une vraie FORMULE Excel : si l'utilisateur modifie
            # une valeur dans Excel, le total se recalcule tout seul.
            cellule = feuille.cell(row=ligne_total, column=col, value=f"=SUM({lettre}2:{lettre}{derniere})")
            cellule.font = Font(bold=True)
        for cellule in feuille[ligne_total]:
            cellule.border = BORDURE_HAUT
        derniere = ligne_total

    # Formats des nombres (à partir de la ligne 2, sous l'en-tête)
    for ligne_cellules in feuille.iter_rows(min_row=2, max_row=derniere):
        for cellule in ligne_cellules:
            if cellule.column in colonnes_euros:
                cellule.number_format = FORMAT_EUROS
            elif cellule.column in colonnes_pourcent:
                cellule.number_format = FORMAT_POURCENT

    # Largeur des colonnes : on se base sur le texte le plus long de chaque colonne.
    for numero, entete in enumerate(entetes, start=1):
        textes = [str(entete)] + [str(l[numero - 1]) for l in lignes]
        largeur = min(max(len(t) for t in textes) + 4, 40)
        feuille.column_dimensions[get_column_letter(numero)].width = max(largeur, 14)

    feuille.freeze_panes = "A2"        # l'en-tête reste visible quand on fait défiler
    feuille.row_dimensions[1].height = 32
    if lignes:
        # Ajoute les petites flèches de filtre/tri sur l'en-tête (hors ligne TOTAL).
        feuille.auto_filter.ref = f"A1:{get_column_letter(len(entetes))}{len(lignes) + 1}"


def creer_classeur(conn, periode):
    """Construit le classeur Excel de la période et renvoie l'objet Workbook."""
    db.verifier_periode(periode)
    classeur = Workbook()

    # --- Feuille 1 : journal de paie -------------------------------------------------
    feuille = classeur.active          # un classeur neuf contient déjà une feuille
    feuille.title = "Journal de paie"
    bulletins = db.lister_bulletins(conn, periode=periode)
    _ecrire_tableau(
        feuille,
        ["Matricule", "Nom", "Prénom", "Service", "Poste", "Salaire brut",
         "Cotisations salariales", "Net imposable", "Impôt (PAS)", "Net à payer",
         "Cotisations patronales", "Coût employeur"],
        [(b["matricule"], b["nom"], b["prenom"], b["service"] or "-", b["poste"], b["brut"],
          b["cotisations_salariales"], b["net_imposable"], b["impot"], b["net_a_payer"],
          b["cotisations_patronales"], b["cout_employeur"]) for b in bulletins],
        colonnes_euros=range(6, 13),
    )

    # --- Feuille 2 : masse salariale par service ---------------------------------------
    feuille = classeur.create_sheet("Masse salariale")
    _ecrire_tableau(
        feuille,
        ["Service", "Effectif", "Total brut", "Total net à payer", "Coût total employeur"],
        [(m["service"], m["effectif"], m["total_brut"], m["total_net"], m["total_cout"])
         for m in db.masse_salariale(conn, periode)],
        colonnes_euros=range(3, 6),
    )

    # --- Feuille 3 : agents --------------------------------------------------------------
    feuille = classeur.create_sheet("Agents")
    _ecrire_tableau(
        feuille,
        ["Matricule", "Nom", "Prénom", "Poste", "Service", "Date d'embauche",
         "Salaire de base", "Taux d'impôt"],
        [(e["matricule"], e["nom"], e["prenom"], e["poste"], e["service"] or "-",
          e["date_embauche"], e["salaire_base"], e["taux_impot"])
         for e in db.lister_employes(conn)],
        colonnes_euros=(7,),
        colonnes_pourcent=(8,),
        total=False,
    )

    # Petite note sur la 1re feuille, sous le tableau.
    journal = classeur["Journal de paie"]
    journal.cell(row=journal.max_row + 2, column=1,
                 value=f"Paie de {periode} — taux simplifiés, document sans valeur légale.").font = Font(italic=True)
    return classeur


def exporter_fichier(conn, periode, chemin=None):
    """Enregistre le classeur sur le disque et renvoie le chemin du fichier."""
    chemin = chemin or f"paie_{periode}.xlsx"
    creer_classeur(conn, periode).save(chemin)
    return chemin


def exporter_octets(conn, periode):
    """
    Renvoie le fichier Excel sous forme d'octets en mémoire (sans l'écrire sur le disque).
    Utile pour le site web, qui envoie directement le fichier au navigateur.
    """
    tampon = BytesIO()   # un « faux fichier » qui vit dans la mémoire
    creer_classeur(conn, periode).save(tampon)
    return tampon.getvalue()
