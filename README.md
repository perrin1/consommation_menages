# Consommation des ménages : haute cardinalité et équité

Estimer la consommation mensuelle d'un foyer londonien à partir de son profil,
pour deux usages : proposer un tarif au moment de la souscription, et repérer les
foyers éligibles à un programme d'accompagnement à la maîtrise de l'énergie.

Le second usage change la nature du problème. Un modèle qui sous-estime
systématiquement la consommation d'un groupe en exclut les foyers du programme.
Ce n'est plus une question de performance, c'est une question d'équité.

Données : *Smart Meters in London*, 5 566 foyers, relevés demi-horaires de
novembre 2011 à février 2014.

## Installation

```powershell
python -m venv .venv ; .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Les données viennent de Kaggle (`jeanmidev/smart-meters-in-london`). Cinq fichiers
suffisent, le dossier demi-horaire n'est pas nécessaire :

```bash
kaggle datasets download jeanmidev/smart-meters-in-london -f daily_dataset.csv -p data/raw
kaggle datasets download jeanmidev/smart-meters-in-london -f informations_households.csv -p data/raw
kaggle datasets download jeanmidev/smart-meters-in-london -f weather_daily_darksky.csv -p data/raw
kaggle datasets download jeanmidev/smart-meters-in-london -f uk_bank_holidays.csv -p data/raw
kaggle datasets download jeanmidev/smart-meters-in-london -f acorn_details.csv -p data/raw
```

## Organisation

```
src/menages/
├── config.py       chemins, groupes, seuils, protocole
├── chargement.py   lecture du quotidien, agrégation mensuelle, marquage
├── decoupe.py      découpes par foyer et temporelle
├── variables.py    variables dérivées
├── encodage.py     one-hot, cible naïf, cible validé-croisé
├── equite.py       biais par groupe, parité, égalité des chances, calibration
├── modeles.py      pipelines
└── suivi.py        MLflow
notebooks/01_audit.ipynb    partie A
```

## Décisions de conception

Trois décisions prises après l'audit, parce que les données ne sont pas tout à
fait celles qu'annonce l'énoncé.

**Le scénario retenu est la souscription.** Un foyer qui souscrit n'a pas
d'historique : le modèle n'utilise que le profil ACORN, le tarif, la météo et le
calendrier. `LCLid` n'est jamais une variable du modèle.

**La haute cardinalité se mesure sur l'identifiant, pas sur ACORN.** L'audit a
compté 19 modalités dans `Acorn` — dix-sept lettres et deux catégories poubelles
— là où l'énoncé en annonce une soixantaine. À la maille mensuelle, `ACORN-E`
pèse 34 000 lignes : la contribution d'une ligne à sa propre moyenne vaut
1/34 000, et l'encodage de cible naïf n'y fuit pas de façon mesurable. La
démonstration de D1 se fera donc sur `LCLid`, où chaque modalité ne porte qu'une
vingtaine de lignes. Il y sert de contre-exemple : on montre pourquoi on ne peut
pas l'encoder, on ne s'en sert pas pour prédire.

**Les modalités rares sont balayées** aux seuils 30, 60, 120 et 200, qui
regroupent respectivement 2, 4, 7 puis 9 modalités.

## Partie A — préparation

### Ce que contient le jeu

3 510 433 relevés quotidiens, 5 566 foyers, du 23 novembre 2011 au 28 février
2014. Aucun doublon, aucun foyer sans profil.

L'audit cherchait un biais de couverture entre groupes sociaux. Il n'y en a pas :
la complétude médiane vaut 1,000 dans les trois groupes, et `Adversity` (0,9988)
est même un peu mieux couvert que `Affluent` (0,9981). Seuls les jours amputés
diffèrent, 1,28 % contre 1,10 %. Ce résultat négatif a de la valeur : tout biais
trouvé en partie D viendra du modèle, pas des données.

Le vrai défaut du panel est ailleurs. Les compteurs n'ont pas été posés ensemble.
1 560 foyers démarrent en mai 2012, mais l'étalement court de novembre 2011 à
octobre 2013, et 1 % des foyers comptent moins de 228 jours.

| Groupe | Foyers | kWh/jour moyen | Médiane |
|---|---|---|---|
| `Adversity` | 1 816 | 8,52 | 7,50 |
| `Comfortable` | 1 507 | 10,08 | 8,93 |
| `Affluent` | 2 192 | 11,52 | 8,95 |

Chez `Affluent`, la moyenne dépasse la médiane de 29 % : la distribution est
fortement asymétrique à droite.

### Du quotidien au mensuel

Additionner les kWh d'un mois ne suffit pas, car chaque foyer a un premier et un
dernier mois tronqués, et 41 081 journées portent moins de 48 relevés. On compte
donc les relevés demi-horaires : un mois de 31 jours devrait en porter 1 488.

Les 3 510 433 lignes quotidiennes donnent 118 478 lignes foyer × mois. La somme
des kWh est conservée à 0,000001 près, `energy_sum` vaut exactement
`energy_mean × energy_count`, et aucune couverture ne dépasse 1.

L'hypothèse se vérifie : les premiers et derniers mois de chaque foyer font
11 127 lignes de couverture médiane 0,89, contre 1,00 au milieu, et 81,5 % des
mois écartés sont des mois de bord. Février 2014, lui, est complet — vingt-huit
jours, données jusqu'au 28 — et une règle du type « le dernier mois est toujours
tronqué » aurait coûté 4 920 lignes pour rien.

Le seuil de couverture n'est pas neutre, et c'est la mesure qui compte pour la
suite :

| Seuil | Mois retenus | `Adversity` écarté | `Affluent` écarté |
|---|---|---|---|
| 0,80 | 113 243 | 4,53 % | 4,37 % |
| 0,90 | 112 512 | 5,23 % | 4,95 % |
| **0,95** | **111 216** | **6,42 %** | **5,97 %** |
| 0,99 | 103 711 | 13,01 % | 12,03 % |

`Adversity` perd plus de mois que `Affluent` à tous les seuils, mais l'écart
absolu reste sous le demi-point. C'est petit et systématique : sans cette table,
on ne pourrait pas affirmer plus tard qu'un biais vient du modèle.

Seuil retenu : 0,95, parce que la remise à l'échelle ne corrige alors que 0,248 %
du total. Au-delà, on n'ajoute pas d'information, on amplifie du bruit.

### Les manquants

La grille complète compte 118 525 lignes pour 118 478 observées, soit 47 mois
absents chez 13 foyers. Ni le groupe social (p = 0,82) ni le tarif (p = 0,54) ne
montrent de lien — avec treize foyers, la formulation juste est « rien de
détectable », pas « rien ».

Le risque est l'inverse de celui qu'annonce l'énoncé. Les mois présents à zéro
kWh sont au nombre de 150, soit trois fois plus que les absences. Le danger n'est
donc pas de prendre une absence pour un zéro, mais un vrai zéro pour une
consommation normale.

`ACORN-U` a un taux de mois à zéro vingt-cinq fois supérieur à la moyenne. Ces
foyers ne sont pas classés parce que le logement est vide : l'absence de
classification et l'absence d'occupant sont le même fait. Cela justifie leur
exclusion des groupes d'équité.

### Les aberrants

Il n'y a aucun pic impossible. Le maximum demi-horaire du parc vaut 10,76 kWh,
soit 21,5 kW, sous la limite d'un branchement domestique britannique de 100 A
sous 230 V. Aucune valeur négative. Les 172 foyers qui dépassent 10 kW relèvent
du chauffage ou de la douche électrique.

Les pics relatifs n'en sont pas davantage. Le record, un mois à 104 765 fois le
médian de son foyer, vient d'un foyer dont le médian vaut zéro : un logement
majoritairement vide, occupé quelques mois. Parmi les cinquante mois à plus de dix
fois le médian, celui-ci vaut 0,08 kWh. Ce sont des changements d'état, pas des
anomalies de mesure.

Le seul aberrant du jeu est donc la vacance, et ce n'est pas une erreur : 66
séries de mois à zéro chez 38 foyers, dont 44 d'un seul mois — des vacances — et
deux de quatorze et vingt et un mois. On marque plutôt que de supprimer, et seules
les vacances d'au moins trois mois sortent de l'entraînement, soit 88 mois sur
111 216.

| Groupe | Mois | Écartés | Part |
|---|---|---|---|
| `ACORN-U` | 935 | 28 | 2,995 % |
| `Adversity` | 35 872 | 34 | 0,095 % |
| `Comfortable` | 29 730 | 22 | 0,074 % |
| `Affluent` | 44 656 | 4 | 0,009 % |

La vacance prolongée est dix fois plus fréquente chez `Adversity` que chez
`Affluent`. L'effet sur la composition du jeu est négligeable, mais le fait social
mérite d'être rapporté.

### La découpe

Deux faits commandent le choix : une saisonnalité de rapport 1,61 entre août 2013
(244 kWh) et janvier 2012 (394 kWh), et un panel qui monte en charge de 98 foyers
en décembre 2011 à 5 492 en novembre 2012.

**Par foyer**, tirage stratifié sur `Acorn_grouped` :

| Jeu | Lignes | Foyers | Conso moyenne |
|---|---|---|---|
| train | 66 698 | 3 332 | 307,5 |
| validation | 22 130 | 1 108 | 310,0 |
| test | 22 300 | 1 115 | 316,8 |

Les trois couvrent les 27 mois, les moyennes tiennent en 3 %, la composition
sociale est identique au demi-point près, et aucun foyer n'apparaît dans deux
jeux.

**Temporelle**, celle que l'énoncé demande :

| Jeu | Période | Conso moyenne |
|---|---|---|
| train | 2011-12 à 2013-02 | 320,0 |
| validation | 2013-03 à 2013-08 | 283,7 |
| test | 2013-09 à 2014-02 | 321,0 |

La validation est 11,4 % plus basse que le train et le test : elle ne contient que
du printemps et de l'été. Sélectionner un modèle dessus revient à le choisir sur
l'été pour le rapporter sur l'hiver. Avec vingt-sept mois et un rapport saisonnier
de 1,61, aucune découpe contiguë ne fait mieux — c'est une limite du jeu, pas un
réglage à corriger.

La découpe par foyer est donc la principale, puisque ce qui doit généraliser dans
le scénario de souscription, ce sont des foyers jamais vus. La temporelle est
conservée : l'énoncé la demande, et la démonstration de fuite de D1 en a besoin,
l'encodage naïf de `LCLid` n'ayant de sens que si le foyer est vu des deux côtés
de la coupure.

Sortie : `data/processed/mensuel_decoupe.parquet`, 111 128 lignes, 5 555 foyers,
27 mois.

## Avancement

| Partie | État    |
|---|---------|
| A — préparation | fait    |
| B — analyse | à faire |
| C — variables | à faire |
| D — défi central | à faire |
| E — modélisation | à faire |
| F — simulateur | à faire |

## Licence

Code sous licence MIT, voir [LICENSE](LICENSE). Les données appartiennent à
UK Power Networks (*Low Carbon London*) et ne sont pas redistribuées ici.
