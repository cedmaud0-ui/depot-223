"""
Paquet « admin_paie » : gestion du personnel d'une administration et calcul de la paie.

Le code est découpé en petits fichiers (on appelle ça des « modules ») :
  - database.py : enregistre et relit les données dans une base SQLite (un simple fichier).
  - paie.py     : les règles de calcul du salaire (aucun accès à la base ici).
  - bulletin.py : met en forme une fiche de paie lisible.
"""
