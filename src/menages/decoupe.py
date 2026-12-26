"""decoupage train / validation / test.

"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config

JEUX = ("train", "validation", "test")


def par_foyer(
    mensuel: pd.DataFrame, foyers: pd.DataFrame, graine: int = config.GRAINE
) -> pd.Series:
    """Affecte chaque foyer a un jeu, en respectant la composition sociale.

    Le tirage est stratifié sur `Acorn_grouped` : sans cela, un groupe peu
    nombreux pourrait se retrouver sur-représenté dans le test par hasard, et
    l'audit d'équité mesurerait le tirage.
    """
    rng = np.random.default_rng(graine)
    affectation = {}

    for _, bloc in foyers.groupby(config.GROUPE_SOCIO, observed=True):
        identifiants = bloc["LCLid"].to_numpy()
        rng.shuffle(identifiants)
        n = len(identifiants)
        fin_train = int(n * config.PART_TRAIN)
        fin_valid = fin_train + int(n * config.PART_VALIDATION)
        for jeu, part in zip(
            JEUX,
            (
                identifiants[:fin_train],
                identifiants[fin_train:fin_valid],
                identifiants[fin_valid:],
            ),
            strict=True,
        ):
            affectation.update(dict.fromkeys(part, jeu))

    return mensuel["LCLid"].map(affectation).astype("string")


def temporelle(mensuel: pd.DataFrame) -> pd.Series:
    mois = pd.PeriodIndex(mensuel["mois"], freq="M")
    fin_train = pd.Period(config.FIN_TRAIN, freq="M")
    fin_valid = pd.Period(config.FIN_VALIDATION, freq="M")
    return pd.Series(
        np.select(
            [mois <= fin_train, mois <= fin_valid],
            ["train", "validation"],
            default="test",
        ),
        index=mensuel.index,
        dtype="string",
    )


def resumer(mensuel: pd.DataFrame, jeu: pd.Series, foyers: pd.DataFrame) -> pd.DataFrame:

    avec = mensuel.assign(jeu=jeu).merge(
        foyers[["LCLid", config.GROUPE_SOCIO]], on="LCLid", how="left"
    )
    table = avec.groupby("jeu", observed=True).agg(
        lignes=(config.CIBLE, "size"),
        foyers=("LCLid", "nunique"),
        premier_mois=("mois", "min"),
        dernier_mois=("mois", "max"),
        conso_moyenne=(config.CIBLE, "mean"),
    )
    parts = avec.groupby(["jeu", config.GROUPE_SOCIO], observed=True).size().unstack()
    parts = parts.div(parts.sum(axis=1), axis=0)
    return table.join(parts.add_prefix("part_")).loc[list(JEUX)]
