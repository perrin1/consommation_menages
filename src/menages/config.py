"""Source unique de vérité : chemins, groupes, seuils, protocole.

Rien d'ici ne doit être recopié dans un notebook. Un seuil recopié est un
seuil qu'on ne peut plus faire varier, et l'énoncé demande d'en tester la
sensibilité.
"""

from __future__ import annotations

from pathlib import Path

# Chemins

RACINE = Path(__file__).resolve().parents[2]

DONNEES = RACINE / "data"
BRUT = DONNEES / "raw"
INTERMEDIAIRE = DONNEES / "interim"
TRAITE = DONNEES / "processed"

MODELES = RACINE / "models"
FIGURES = RACINE / "rapports" / "figures"


# Donnees brutes

QUOTIDIEN = BRUT / "daily_dataset.csv"
FOYERS = BRUT / "informations_households.csv"
METEO = BRUT / "weather_daily_darksky.csv"
FERIES = BRUT / "uk_bank_holidays.csv"
ACORN_DETAIL = BRUT / "acorn_details.csv"


# Cible et haute cardinalite

CIBLE = "conso_mensuelle"

# SCENARIO RETENU : la souscription. Au moment ou un foyer souscrit, il n'a pas
# d'historique. Son identifiant n'existe pas encore côté distributeur. Le modèle
# livre n'utilise donc QUE le profil, le tarif, la meteo et le calendrier.
SCENARIO = "souscription"

IDENTIFIANT = "LCLid"  # 5 566 modalites. JAMAIS une variable du modèle.

# A1 a mesure 19 modalites dans Acorn, pas la soixantaine annoncee : 17 lettres
# ACORN plus deux catégories poubelles. A la maille mensuelle, ACORN-E pesera
# ~34 000 lignes, donc la contribution d'une ligne a sa propre moyenne est de
# 1/34 000 : l'encodage naïf N'Y FUIT PAS de facon mesurable.
HAUTE_CARDINALITE = "Acorn"

# La demonstration de fuite de D1-D2 se fait donc sur l'identifiant, ou chaque
# modalite ne porte qu'une vingtaine de lignes. Il sert de CONTRE-EXEMPLE :
# on montre pourquoi on ne peut pas l'encoder, on ne s'en sert pas pour predire.
CARDINALITE_DEMO = IDENTIFIANT

# D4 : en dessous de ce nombre d'observations, une modalite part dans « autre ».
SEUIL_MODALITE_RARE = 30
# Les seuils a balayer pour montrer l'effet : regroupent 2, 4, 7 puis 9 modalites.
SEUILS_RARE = (30, 60, 120, 200)

# D3 : lissage bayesien vers la moyenne globale.
# Plus m est grand, plus une modalite peu peuplee est tiree vers la moyenne.
LISSAGE_M = 20.0
PLIS_ENCODAGE = 5


# A2 : agrégation du quotidien vers le mensuel.
# Un mois de 31 jours devrait porter 31 x 48 = 1 488 relevés demi-horaires.
# La couverture est le rapport entre les relevés présents et ceux attendus ;
# elle attrape a la fois les jours absents et les jours amputés.

RELEVES_PAR_JOUR = 48

# En dessous, le mois est jete. Au-dessus, il est remis a l'echelle.
# Le seuil est haut parce que remettre a l'echelle un mois peu couvert
# n'ajoute pas d'information : ca amplifie du bruit.
SEUIL_COUVERTURE = 0.95
SEUILS_COUVERTURE = (0.80, 0.90, 0.95, 0.99)


# Equite. Deux decoupages distincts, comme l'exige D5.
# `Acorn_grouped` contient `Acorn` : ne jamais mettre les deux dans un modèle.

# A4 : aberrants.
# Un mois isole a zero peut être des vacances. Une série de 3 mois, non :
# c'est un logement vacant, et c'est un état, pas une erreur de mesure.
SEUIL_VACANCE_MOIS = 3

# Limite physique : un branchement domestique britannique monocourant tient
# 100 A sous 230 V, soit 23 kW, donc 11,5 kWh par demi-heure.
PUISSANCE_MAX_KW = 23.0


GROUPE_SOCIO = "Acorn_grouped"
GROUPES_SOCIO = ("Affluent", "Comfortable", "Adversity")
# Deux catégories poubelles, mesurées en A1 : ACORN-U (49 foyers, non classes)
# et ACORN- (2 foyers, non documente). Ce ne sont pas des groupes sociaux.
GROUPES_ECARTES = ("ACORN-U", "ACORN-")
GROUPE_TARIF = "stdorToU"  # biais de selection : les ToU ont été recrutes

# Piege 1 de l'énoncé : retirer la variable sensible ne retire pas la
# discrimination. On le demontre en predisant le groupe depuis le reste.
AUC_RECONSTITUTION_ALERTE = 0.70


# Protocole

GRAINE = 42

# Deux découpes, pas une.
#
# 1. PAR FOYER, la principale. Le scénario est la souscription : ce qui doit
#    généraliser, ce sont des foyers jamais vus, pas des mois futurs. Chaque
#    sous-ensemble couvre alors les 27 mois, donc aucun decalage saisonnier.
PART_TRAIN = 0.60
PART_VALIDATION = 0.20  # le reste va au test

# 2. TEMPORELLE, demandée par l'énoncé des qu'un axe temporel existe. Elle sert
#    aussi a la demonstration de fuite de D1 : l'encodage naïf de LCLid n'a de
#    sens que si le foyer est vu des deux côtés de la coupure.
#    Les données vont de 2011-12 a 2014-02, soit 27 mois.
FIN_TRAIN = "2013-02"  # train  : 15 mois, deux hivers
FIN_VALIDATION = "2013-08"  # valid  : 6 mois (mars a aout)
#                             test   : 6 mois (septembre a février)
#
# Attention : avec 27 mois, aucune découpe temporelle contigue ne peut donner
# deux blocs d'evaluation de même saison. Le decalage est mesure en A5.

EXPERIENCE = "consommation_menages"


def verifier() -> None:
    assert SEUIL_MODALITE_RARE > 0
    assert LISSAGE_M > 0
    assert FIN_TRAIN < FIN_VALIDATION
    assert IDENTIFIANT != HAUTE_CARDINALITE


verifier()
