"""Lecture des fichiers bruts et mise à la maille mensuelle.

"""

from __future__ import annotations

from collections.abc import Iterator

import pandas as pd

from . import config

TAILLE_MORCEAU = 500_000

COL_FOYER = "LCLid"
COL_JOUR = "day"
COL_KWH = "energy_sum"
COL_RELEVES = "energy_count"


def entete_quotidien() -> list[str]:
    return list(pd.read_csv(config.QUOTIDIEN, nrows=0).columns)


def parcourir_quotidien(
    colonnes: list[str] | None = None, taille: int = TAILLE_MORCEAU
) -> Iterator[pd.DataFrame]:
    lecteur = pd.read_csv(
        config.QUOTIDIEN,
        usecols=colonnes,
        chunksize=taille,
        parse_dates=[COL_JOUR] if colonnes is None or COL_JOUR in colonnes else None,
    )
    with lecteur:
        yield from lecteur


def auditer_quotidien(taille: int = TAILLE_MORCEAU) -> tuple[pd.DataFrame, dict]:

    colonnes = [COL_FOYER, COL_JOUR, COL_KWH, COL_RELEVES]
    morceaux, lignes_lues = [], 0

    for bloc in parcourir_quotidien(colonnes, taille):
        lignes_lues += len(bloc)
        bloc = bloc.assign(
            _incomplet=bloc[COL_RELEVES].fillna(0).lt(config.RELEVES_PAR_JOUR).astype("int64")
        )
        morceaux.append(
            bloc.groupby(COL_FOYER, observed=True).agg(
                premier=(COL_JOUR, "min"),
                dernier=(COL_JOUR, "max"),
                lignes=(COL_JOUR, "size"),
                kwh=(COL_KWH, "sum"),
                releves=(COL_RELEVES, "sum"),
                jours_incomplets=("_incomplet", "sum"),
            )
        )

    brut = pd.concat(morceaux)
    resume = brut.groupby(level=0, observed=True).agg(
        premier=("premier", "min"),
        dernier=("dernier", "max"),
        lignes=("lignes", "sum"),
        kwh=("kwh", "sum"),
        releves=("releves", "sum"),
        jours_incomplets=("jours_incomplets", "sum"),
    )

    resume["jours_attendus"] = (resume["dernier"] - resume["premier"]).dt.days + 1
    resume["completude"] = resume["lignes"] / resume["jours_attendus"]

    totaux = {
        "lignes": lignes_lues,
        "foyers": len(resume),
        "premier_jour": resume["premier"].min(),
        "dernier_jour": resume["dernier"].max(),
        "lignes_recomposees": int(resume["lignes"].sum()),
    }
    return resume.sort_index(), totaux


def lire_foyers() -> pd.DataFrame:
    return pd.read_csv(config.FOYERS)


def lire_meteo() -> pd.DataFrame:
    return pd.read_csv(config.METEO, parse_dates=["time"])


def lire_feries() -> pd.DataFrame:
    return pd.read_csv(config.FERIES, parse_dates=["Bank holidays"])


def agreger_mensuel(taille: int = TAILLE_MORCEAU) -> tuple[pd.DataFrame, dict]:


    colonnes = [COL_FOYER, COL_JOUR, COL_KWH, COL_RELEVES, "energy_mean"]
    morceaux: list[pd.DataFrame] = []
    somme_kwh = 0.0
    somme_moyenne_x_releves = 0.0
    lignes_lues = 0

    for bloc in parcourir_quotidien(colonnes, taille):
        lignes_lues += len(bloc)
        somme_kwh += float(bloc[COL_KWH].sum())
        somme_moyenne_x_releves += float(
            (bloc["energy_mean"].fillna(0) * bloc[COL_RELEVES].fillna(0)).sum()
        )
        bloc = bloc.assign(mois=bloc[COL_JOUR].dt.to_period("M"))
        morceaux.append(
            bloc.groupby([COL_FOYER, "mois"], observed=True).agg(
                kwh=(COL_KWH, "sum"),
                releves=(COL_RELEVES, "sum"),
                jours=(COL_JOUR, "size"),
            )
        )

    mensuel = (
        pd.concat(morceaux)
        .groupby(level=[0, 1], observed=True)
        .sum()
        .reset_index()
        .rename(columns={COL_FOYER: "LCLid"})
    )

    mensuel["jours_du_mois"] = mensuel["mois"].dt.days_in_month
    mensuel["couverture"] = mensuel["releves"] / (
        mensuel["jours_du_mois"] * config.RELEVES_PAR_JOUR
    )
    mensuel["retenu"] = mensuel["couverture"] >= config.SEUIL_COUVERTURE
    # Remise a l'echelle : un mois couvert a 97 % est corrige de 3 %.
    mensuel[config.CIBLE] = mensuel["kwh"] / mensuel["couverture"]

    diagnostic = {
        "lignes_quotidiennes": lignes_lues,
        "lignes_mensuelles": len(mensuel),
        "foyers": mensuel["LCLid"].nunique(),
        "mois_distincts": mensuel["mois"].nunique(),
        "kwh_quotidien": somme_kwh,
        "kwh_mensuel": float(mensuel["kwh"].sum()),
        "kwh_moyenne_x_releves": somme_moyenne_x_releves,
        "retenus": int(mensuel["retenu"].sum()),
        "jetes": int((~mensuel["retenu"]).sum()),
        "couverture_max": float(mensuel["couverture"].max()),
    }
    return mensuel.sort_values(["LCLid", "mois"]).reset_index(drop=True), diagnostic


def balayer_couverture(
    mensuel: pd.DataFrame, foyers: pd.DataFrame, seuils=config.SEUILS_COUVERTURE
) -> pd.DataFrame:


    avec_groupe = mensuel.merge(foyers[["LCLid", "Acorn_grouped"]], on="LCLid", how="left")
    lignes = []
    for seuil in seuils:
        garde = avec_groupe["couverture"] >= seuil
        part = (
            avec_groupe.assign(jete=~garde).groupby("Acorn_grouped", observed=True)["jete"].mean()
        )
        lignes.append(
            {
                "seuil": seuil,
                "mois_retenus": int(garde.sum()),
                "part_jetee": float((~garde).mean()),
                **{f"jete_{g}": float(part.get(g, float("nan"))) for g in part.index},
            }
        )
    return pd.DataFrame(lignes).set_index("seuil")


def marquer_vacance(mensuel: pd.DataFrame) -> pd.DataFrame:
    sortie = mensuel.sort_values(["LCLid", "mois"]).copy()
    sortie["vacant"] = sortie["kwh"] == 0

    rupture = sortie["vacant"] != sortie.groupby("LCLid")["vacant"].shift()
    serie = rupture.cumsum()
    taille = sortie.groupby(["LCLid", serie])["vacant"].transform("size")

    sortie["duree_vacance"] = taille.where(sortie["vacant"], 0)
    sortie["vacance_prolongee"] = sortie["vacant"] & (
        sortie["duree_vacance"] >= config.SEUIL_VACANCE_MOIS
    )
    mediane = sortie.groupby("LCLid")[config.CIBLE].transform("median")
    sortie["foyer_surtout_vide"] = mediane < 1.0
    return sortie
