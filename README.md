# depot-223 — Gestion administrative & paie

Petit logiciel en **Python** pour gérer le personnel d'une administration
(services, agents) et calculer la **paie** (bulletins, cotisations, impôt, masse salariale).

Aucune installation n'est nécessaire : il faut seulement Python 3.9 ou plus récent.

## Lancer le programme

```bash
python3 main.py
```

Un menu s'affiche. Pour essayer rapidement :
1. choisissez **12** (charger des données de démonstration),
2. puis **8** (lancer la paie du mois) : les bulletins sont créés dans le dossier `bulletins/`,
3. puis **9** (masse salariale par service).

Les données sont enregistrées dans le fichier `administration.db` (créé automatiquement).
Pour repartir de zéro, supprimez ce fichier.

## Fonctionnalités

| Domaine | Ce que l'on peut faire |
|---|---|
| Administration | Créer des services, ajouter / modifier des agents, enregistrer un départ |
| Variables du mois | Heures supplémentaires, jours d'absence non payés, primes |
| Paie | Calcul du brut, cotisations salariales et patronales, net imposable, prélèvement à la source, net à payer |
| Documents | Bulletin de paie détaillé, export en fichier texte |
| Pilotage | Masse salariale par service, historique des bulletins d'un agent |

## Comment est calculée la paie ?

1. **Salaire brut** = salaire de base + prime d'ancienneté + primes + heures sup − absences
   - prime d'ancienneté : 1 % du salaire de base par année, à partir de 3 ans, plafond 15 %
   - heure sup = (salaire de base ÷ 151,67 h) × 125 %
   - jour d'absence = salaire de base ÷ 21,67 jours
2. **Cotisations salariales** retirées du brut → **net avant impôt**
3. **Net imposable** = net avant impôt + CSG/CRDS non déductible
4. **Impôt** = net imposable × taux personnel de l'agent
5. **Net à payer** = net avant impôt − impôt

Les cotisations patronales ne changent pas le salaire de l'agent mais donnent le
**coût total employeur**.

> ⚠️ Les taux sont **simplifiés** et servent d'exemple. Ce programme est un outil
> d'apprentissage, pas un logiciel de paie officiel. Les taux se modifient en haut
> du fichier `admin_paie/paie.py`.

## Organisation du code

```
main.py                 Menu dans le terminal (questions / affichages)
admin_paie/
    paie.py             Règles de calcul (fonctions pures, faciles à tester)
    database.py         Lecture / écriture dans la base SQLite
    bulletin.py         Mise en forme du bulletin de paie
tests/
    test_paie.py        Tests automatiques
```

Séparer « affichage », « calcul » et « données » permet de modifier une partie
sans casser les autres (par exemple, remplacer plus tard le menu par un site web).

## Lancer les tests

```bash
python3 -m unittest -v
```
