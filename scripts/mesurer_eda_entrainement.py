#!/usr/bin/env python
"""Refait l'EDA du §6.2 du notebook sur l'entraînement seul (plan de la v2.4, candidat 3).

Les sens attendus de la base de connaissance sourcés `eda` et la liste des leurres viennent de
l'EDA du §6.2, faite sur les 5 000 comptes, test compris. Ce script rejoue le même code (AUC
univariée, test des leurres de `src/gold.py`) sur les 5 000 comptes puis sur les 4 000 comptes
d'entraînement (découpage `assign_split`, stratifié sur le churn, graine 42, celui du Gold v2),
et compare les deux. Il ne modifie rien et ne fait pas partie du pipeline DVC.

Résultat du 2026-10-07 (machine B), retrouvé le 2026-10-13 : les 6 sens sourcés `eda` sont
identiques sur l'entraînement seul (écart d'AUC au plus 0,005) ; `jour_souscription` passe de
V = 0,045 à 0,053 et ne serait plus signalé par le test ; `secteur` passe de 0,052 à 0,062.

Usage : python scripts/mesurer_eda_entrainement.py [racine du dépôt]
"""
import sys
from pathlib import Path

import pandas as pd
from scipy import stats
from sklearn.metrics import roc_auc_score

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.bronze import load_raw  # noqa: E402
from src.explain import charger_base_connaissance  # noqa: E402
from src.gold import (  # noqa: E402
    CATEGORICAL_CANDIDATES,
    NUMERIC_CANDIDATES,
    SEUIL_CORR,
    SEUIL_CRAMER,
    assign_split,
    cramers_v,
    identify_leurres,
)
from src.silver import clean_silver  # noqa: E402

RAW_DIR = ROOT / "Examen_cas d'usage candidat"
FUITE = "sante_compte_fin_periode"
VARIABLES_NUMERIQUES = NUMERIC_CANDIDATES + [FUITE]   # liste du §6.2


def auc_univariees(df: pd.DataFrame) -> pd.DataFrame:
    """§6.2 : AUC univariée de chaque variable numérique, et son sens."""
    lignes = []
    for col in VARIABLES_NUMERIQUES:
        valides = df[[col, "churn"]].dropna()
        auc = roc_auc_score(valides["churn"], valides[col])
        lignes.append({"variable": col, "auc": max(auc, 1 - auc),
                       "sens": "hausse" if auc >= 0.5 else "baisse"})
    return pd.DataFrame(lignes).set_index("variable")


def tests_leurres(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """§6.2 : test des leurres de `src/gold.py`, avec la p-value en plus."""
    complet = df.fillna(df[NUMERIC_CANDIDATES].median())
    signales = identify_leurres(complet)
    lignes = []
    for col in NUMERIC_CANDIDATES:
        r, p = stats.pointbiserialr(complet["churn"], complet[col].astype(float))
        lignes.append({"variable": col, "effet": abs(r), "p": p, "seuil": SEUIL_CORR})
    for col in CATEGORICAL_CANDIDATES:
        table = pd.crosstab(complet[col], complet["churn"]).values
        lignes.append({"variable": col, "effet": cramers_v(table),
                       "p": stats.chi2_contingency(table)[1], "seuil": SEUIL_CRAMER})
    return pd.DataFrame(lignes).set_index("variable"), signales


def main() -> None:
    brut = load_raw(RAW_DIR / "churn_saas_complet.csv", ingested_at="mesure")
    catalogue = pd.read_csv(RAW_DIR / "catalogue_plans.csv", dtype=str, keep_default_na=False)
    silver, _ = clean_silver(brut, catalogue, impute_medians=False)
    silver["churn"] = silver["churn"].astype(int)
    entrainement = silver[assign_split(silver, test_size=0.2, random_state=42) == "train"]
    print(f"Comptes : {len(silver)} au total, {len(entrainement)} en entraînement")

    base = charger_base_connaissance()["variables"]
    eda = [nom for nom, v in base.items() if "eda" in v.get("sources", [])]
    auc_tout, auc_train = auc_univariees(silver), auc_univariees(entrainement)
    comparaison = auc_tout.join(auc_train, lsuffix="_5000", rsuffix="_4000")
    comparaison["ecart"] = (comparaison["auc_5000"] - comparaison["auc_4000"]).abs()
    comparaison["attendu"] = [base.get(v, {}).get("sens_attendu", "") for v in comparaison.index]
    print("\nAUC univariée (§6.2), 5 000 comptes et entraînement seul :")
    print(comparaison.round(3).to_string())
    identiques = sum(comparaison.loc[v, "sens_4000"] == base[v]["sens_attendu"] for v in eda)
    print(f"\nSens attendus sourcés eda retrouvés sur l'entraînement : {identiques} sur {len(eda)}")
    print(f"Écart d'AUC maximal : {comparaison['ecart'].max():.3f} ({comparaison['ecart'].idxmax()}) ;"
          f" sur les variables eda : {comparaison.loc[eda, 'ecart'].max():.3f}")
    hors_fuite = comparaison.drop(index=FUITE)
    print(f"AUC maximale hors fuite : {hors_fuite['auc_5000'].max():.3f} sur 5 000,"
          f" {hors_fuite['auc_4000'].max():.3f} sur 4 000")

    (tests_tout, signales_tout), (tests_train, signales_train) = (
        tests_leurres(silver), tests_leurres(entrainement))
    tests = tests_tout.join(tests_train.drop(columns="seuil"), lsuffix="_5000", rsuffix="_4000")
    print("\nTest des leurres (§6.2), effet = |r| point-bisérial ou V de Cramér :")
    print(tests.round(3).to_string())
    print(f"\nSignalées sur 5 000 : {signales_tout}")
    print(f"Signalées sur 4 000 : {signales_train}")


if __name__ == "__main__":
    main()
