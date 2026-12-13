# depot-223 — Gestion administrative & paie

Petit logiciel en **Python** pour gérer le personnel d'une administration
(services, agents) et calculer la **paie** (bulletins, cotisations, impôt, masse salariale).

## ⭐ Le plus simple : `gestion-paie.html` (prêt à l'emploi)

Double-cliquez sur le fichier **`gestion-paie.html`** : il s'ouvre dans votre navigateur
(Chrome, Edge, Firefox, Safari). **Rien à installer**, pas de terminal.
Il contient tout : agents, services, saisie du mois, calcul de la paie, bulletins
imprimables, export Excel et sauvegarde. Les données restent dans votre navigateur :
pensez à « Télécharger une sauvegarde » de temps en temps (onglet Sauvegarde).

## 📊 Version Excel : `gestion-paie.xlsx`

Un classeur Excel qui calcule la paie **tout seul, avec des formules** :
remplissez les cases jaunes (agents, heures sup, absences, primes) et tout se met à jour.
Feuilles : Mode d'emploi, Paramètres (taux), Agents, Paie du mois, Bulletin (choisir un
matricule), Masse salariale (avec graphique).

## Version Python (pour apprendre le code)

Il faut Python 3.9 ou plus récent. Le menu dans le terminal fonctionne sans rien
installer ; l'**interface web** et l'**export Excel** ont besoin de deux bibliothèques.

## Installation (pour le site web et Excel)

```bash
python3 -m venv .venv                 # crée un « environnement virtuel » (un dossier isolé)
source .venv/bin/activate             # l'active  (Windows : .venv\Scripts\activate)
pip install -r requirements.txt       # installe Flask (site web) et openpyxl (Excel)
```

L'environnement virtuel évite de mélanger ces bibliothèques avec celles du système.
Pensez à refaire `source .venv/bin/activate` à chaque nouveau terminal.

## Interface web

```bash
python3 web.py
```

Puis ouvrez **http://127.0.0.1:5000** dans votre navigateur. Pages disponibles :
- **Tableau de bord** : chiffres clés et masse salariale par service du mois choisi
- **Agents** : liste, ajout d'un agent ou d'un service ; cliquez sur un nom pour sa fiche
  (modification, heures sup / absences / primes du mois, historique, départ)
- **Paie** : calcul de la paie de tous les agents, accès à chaque bulletin
- **Bulletin** : fiche de paie détaillée, avec un bouton « Imprimer / PDF »
- **⬇ Exporter en Excel** : télécharge `paie_AAAA-MM.xlsx`

Le site n'est accessible que depuis votre ordinateur (adresse 127.0.0.1). Pour l'arrêter : `Ctrl + C`.

## Export Excel

Le fichier contient 3 feuilles :
1. **Journal de paie** : une ligne par agent (brut, cotisations, impôt, net, coût employeur)
   et une ligne TOTAL calculée avec des formules Excel `=SOMME(...)`
2. **Masse salariale** : totaux par service
3. **Agents** : la liste du personnel

Depuis le terminal : option **13** du menu. Depuis le site : bouton « Exporter en Excel ».

## Menu dans le terminal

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
web.py                  Site web (Flask) : une fonction par page
templates/              Pages HTML (gabarits Jinja)
static/style.css        Apparence du site
admin_paie/
    paie.py             Règles de calcul (fonctions pures, faciles à tester)
    database.py         Lecture / écriture dans la base SQLite
    bulletin.py         Mise en forme du bulletin de paie (texte)
    export_excel.py     Création du fichier Excel
tests/
    test_paie.py        Tests des calculs et de la base
    test_web_excel.py   Tests du site et de l'export Excel
```

Séparer « affichage », « calcul » et « données » permet de modifier une partie
sans casser les autres : le menu du terminal et le site web utilisent exactement
les mêmes calculs (`paie.py`) et les mêmes données (`database.py`).

## Lancer les tests

```bash
python3 -m unittest -v
```

Sans Flask / openpyxl installés, les tests du site et d'Excel sont simplement « sautés ».
