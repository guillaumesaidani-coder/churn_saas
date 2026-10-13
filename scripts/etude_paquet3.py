#!/usr/bin/env python
"""Études du paquet 3 de la v2.4 (journal 2.34, candidats 15 et 16), sans toucher au modèle servi.

Candidat 15 : la sélection de la CLV du §9.7 refaite, même procédure (5 plis `KFold`, graine 42,
R² sur log(1 + CLV), entraînement seul, règle à un écart type puis le plus léger sur disque), avec
deux candidats de plus :
- une Ridge sur le logarithme des licences, des utilisateurs actifs, du revenu mensuel et de
  l'ancienneté (la CLV est multiplicative : log CLV suit log MRR) ;
- le gradient boosting réglé par grille, avec arrêt anticipé et freins.
Candidat 16 : les grilles de la forêt et du boosting du churn (§8.3) élargies, la meilleure valeur
étant au bord de la grille d'origine ; le modèle retenu ne changerait que si l'un d'eux dépassait
la régression logistique (PR-AUC 0,783 en validation croisée).

Le jeu de test n'est pas lu. Rien n'est écrit dans `data/` : les résultats vont dans
`reports/etudes/paquet3_v24.json`, chaque combinaison des grilles dans
`reports/etudes/paquet3_v24_grilles.json` et, si `MLFLOW_TRACKING_URI` est défini, dans l'expérience
MLflow `churn_saas_etudes_v24` (un run parent par grille, un run enfant par combinaison). Hors
pipeline DVC.

Usage : python scripts/etude_paquet3.py [--sans-mlflow | --mlflow-seulement]
(`--mlflow-seulement` trace les grilles déjà calculées, sans rien recalculer.)
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
os.environ.setdefault("MLFLOW_SUPPRESS_PRINTING_URL_TO_STDOUT", "true")

import joblib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.compose import ColumnTransformer  # noqa: E402
from sklearn.dummy import DummyRegressor  # noqa: E402
from sklearn.ensemble import (  # noqa: E402
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer  # noqa: E402
from sklearn.linear_model import Ridge  # noqa: E402
from scipy.stats import spearmanr  # noqa: E402
from sklearn.metrics import mean_absolute_error, r2_score  # noqa: E402
from sklearn.model_selection import (  # noqa: E402
    GridSearchCV,
    KFold,
    StratifiedKFold,
    cross_val_predict,
    cross_validate,
)
from sklearn.pipeline import Pipeline  # noqa: E402
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.features import CATEGORIELLES_V2, FEATURES_V2, NUMERIQUES_V2  # noqa: E402

RANDOM_STATE = 42
EXPERIENCE = "churn_saas_etudes_v24"
COLONNES_LOG = ["sieges_souscrits", "utilisateurs_actifs", "revenu_mensuel_recurrent_eur", "anciennete_mois"]
PR_AUC_LOGISTIQUE_CV = 0.783   # modèle de churn retenu, notebook §8.3


def pipeline_modele(estimateur, standardiser: bool = True, log: bool = False) -> Pipeline:
    """Même préparation que le notebook (§8.1) ; `log` passe d'abord COLONNES_LOG en log(1 + x)."""
    etapes_num = [("imputation", SimpleImputer(strategy="median"))]
    if standardiser:
        etapes_num.append(("standardisation", StandardScaler()))
    preparation = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORIELLES_V2),
        ("num", Pipeline(etapes_num), NUMERIQUES_V2),
    ])
    etapes = [("preparation", preparation), ("modele", estimateur)]
    if log:
        etapes.insert(0, ("log", FunctionTransformer(_log_colonnes)))
    return Pipeline(etapes)


def _log_colonnes(X: pd.DataFrame) -> pd.DataFrame:
    return X.assign(**{c: np.log1p(X[c]) for c in COLONNES_LOG})


def taille_mo(pipeline, X, y) -> float:
    tampon = io.BytesIO()
    joblib.dump(clone(pipeline).fit(X, y), tampon)
    return len(tampon.getvalue()) / 1e6


def etude_clv(X: pd.DataFrame, y: pd.Series) -> dict:
    """Candidat 15 : procédure du §9.7, avec la Ridge sur logarithmes et le boosting réglé."""
    cv_reg = KFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    grille_boosting = GridSearchCV(
        pipeline_modele(HistGradientBoostingRegressor(max_iter=1000, early_stopping=True, validation_fraction=0.1,
                                                      n_iter_no_change=20, random_state=RANDOM_STATE),
                        standardiser=False),
        {"modele__learning_rate": [0.01, 0.03, 0.1], "modele__max_leaf_nodes": [4, 8, 15, 31],
         "modele__min_samples_leaf": [5, 20, 60], "modele__l2_regularization": [0.0, 1.0]},
        scoring="r2", cv=cv_reg).fit(X, y)
    grille_ridge_log = GridSearchCV(pipeline_modele(Ridge(), log=True),
                                    {"modele__alpha": [0.001, 0.01, 0.1, 1.0, 10.0, 100.0]},
                                    scoring="r2", cv=cv_reg).fit(X, y)

    candidats = {
        "Baseline (médiane)": pipeline_modele(DummyRegressor(strategy="median")),
        "Ridge": pipeline_modele(Ridge(alpha=1.0)),
        "Ridge sur logarithmes": grille_ridge_log.best_estimator_,
        "Forêt aléatoire": pipeline_modele(RandomForestRegressor(n_estimators=400, min_samples_leaf=2,
                                                                 random_state=RANDOM_STATE, n_jobs=-1),
                                           standardiser=False),
        "Gradient boosting (servi)": pipeline_modele(HistGradientBoostingRegressor(learning_rate=0.05, max_iter=400,
                                                                                   random_state=RANDOM_STATE),
                                                     standardiser=False),
        "Gradient boosting réglé": grille_boosting.best_estimator_,
    }
    lignes = []
    for nom, pipe in candidats.items():
        res = cross_validate(pipe, X, y, cv=cv_reg, scoring=["r2", "neg_mean_absolute_error"], return_train_score=True)
        lignes.append({"modele": nom, "r2_log": res["test_r2"].mean(), "r2_log_std": res["test_r2"].std(),
                       "r2_log_apprentissage": res["train_r2"].mean(),
                       "mae_log": -res["test_neg_mean_absolute_error"].mean(),
                       "taille_mo": taille_mo(pipe, X, y) if "Baseline" not in nom else None})
    comparaison = pd.DataFrame(lignes).set_index("modele")

    # La décision utilise la CLV en euros (perte attendue = probabilité x CLV, D14) : mêmes plis,
    # prédictions hors pli retransformées en euros, erreur et ordre des comptes
    clv_reelle = np.expm1(y)
    euros = []
    for nom in ("Ridge sur logarithmes", "Forêt aléatoire", "Gradient boosting (servi)", "Gradient boosting réglé"):
        clv_predite = np.expm1(cross_val_predict(candidats[nom], X, y, cv=cv_reg))
        euros.append({"modele": nom, "r2_eur": r2_score(clv_reelle, clv_predite),
                      "mae_eur": mean_absolute_error(clv_reelle, clv_predite),
                      "erreur_relative_mediane": float(np.median(np.abs(clv_predite - clv_reelle) / clv_reelle)),
                      "spearman": spearmanr(clv_reelle, clv_predite).statistic})

    # Règle du §9.7 : meilleur R² moyen ; à moins d'un écart type, le plus léger sur disque
    meilleur = comparaison["r2_log"].idxmax()
    egalite = comparaison[comparaison["r2_log"] >= comparaison.loc[meilleur, "r2_log"] - comparaison.loc[meilleur, "r2_log_std"]]
    retenu = egalite["taille_mo"].fillna(0).idxmin() if len(egalite) > 1 else meilleur
    boosting = grille_boosting.best_estimator_.fit(X, y).named_steps["modele"]
    return {
        "comparaison": comparaison.round(4).reset_index().to_dict(orient="records"),
        "hors_pli_en_euros": euros,
        "meilleur_r2": meilleur, "a_egalite": list(egalite.index), "retenu_par_la_regle_du_9_7": retenu,
        "ridge_log_alpha": grille_ridge_log.best_params_["modele__alpha"],
        "ridge_log_au_bord": _au_bord(grille_ridge_log),
        "boosting_regle": {k.split("__")[1]: v for k, v in grille_boosting.best_params_.items()},
        "boosting_regle_au_bord": _au_bord(grille_boosting),
        "boosting_regle_arbres": int(boosting.n_iter_),
        "_grilles": {"CLV, Ridge sur logarithmes (alpha)": grille_ridge_log.cv_results_,
                     "CLV, gradient boosting avec arrêt anticipé": grille_boosting.cv_results_},
    }


def _au_bord(recherche: GridSearchCV) -> list[str]:
    """Hyperparamètres dont la meilleure valeur est la première ou la dernière de la grille
    (sauf une borne naturelle : `max_depth=None`, `l2_regularization=0`, `max_features=1.0`)."""
    bornes_naturelles = {("max_depth", None), ("l2_regularization", 0.0), ("max_features", 1.0)}
    au_bord = []
    for k, valeurs in recherche.param_grid.items():
        nom, v = k.split("__")[1], recherche.best_params_[k]
        if len(valeurs) > 1 and v in (valeurs[0], valeurs[-1]) and (nom, v) not in bornes_naturelles:
            au_bord.append(nom)
    return au_bord


def etude_grilles_churn(X: pd.DataFrame, y: pd.Series) -> dict:
    """Candidat 16 : grilles du §8.3 élargies au-delà de leurs bords."""
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    grilles = {
        "Forêt aléatoire": (
            pipeline_modele(RandomForestClassifier(n_estimators=300, random_state=RANDOM_STATE, n_jobs=-1), standardiser=False),
            {"modele__max_depth": [8, 16, None], "modele__min_samples_leaf": [2, 5, 10, 20, 40],
             "modele__max_features": ["sqrt", 0.5, 0.7, 1.0]}),
        "Gradient boosting": (
            pipeline_modele(HistGradientBoostingClassifier(max_iter=400, early_stopping=True, random_state=RANDOM_STATE),
                            standardiser=False),
            {"modele__learning_rate": [0.03, 0.1, 0.2, 0.3], "modele__max_leaf_nodes": [2, 3, 4, 8],
             "modele__min_samples_leaf": [20, 60, 120], "modele__l2_regularization": [0.0, 1.0, 5.0]}),
    }
    resultats, cv_results = {}, {}
    for nom, (pipe, grille) in grilles.items():
        recherche = GridSearchCV(pipe, grille, scoring="average_precision", cv=cv).fit(X, y)
        meilleur = {k.split("__")[1]: v for k, v in recherche.best_params_.items()}
        resultats[nom] = {"combinaisons": len(recherche.cv_results_["params"]), "pr_auc": round(recherche.best_score_, 4),
                          "pr_auc_std": round(float(recherche.cv_results_["std_test_score"][recherche.best_index_]), 4),
                          "reglage": meilleur, "au_bord_de_la_grille": _au_bord(recherche),
                          "depasse_la_logistique": bool(recherche.best_score_ > PR_AUC_LOGISTIQUE_CV)}
        cv_results[f"Churn, {nom.lower()}, grille élargie"] = recherche.cv_results_
    return {"grilles": resultats, "pr_auc_logistique_cv": PR_AUC_LOGISTIQUE_CV, "_grilles": cv_results}


def _json(valeur):
    if isinstance(valeur, dict):
        return {k: _json(v) for k, v in valeur.items() if not k.startswith("_")}
    if isinstance(valeur, list):
        return [_json(v) for v in valeur]
    if isinstance(valeur, (np.floating, float)):
        return None if np.isnan(valeur) else round(float(valeur), 4)
    if isinstance(valeur, np.integer):
        return int(valeur)
    return valeur


def tracer_dans_mlflow(grilles: dict) -> None:
    """Un run parent par grille, un run enfant par combinaison, dans l'expérience EXPERIENCE."""
    from src.tracking_grilles import log_grid_search
    uri = os.environ["MLFLOW_TRACKING_URI"]
    etiquettes = {"etude": "v2.4 paquet 3", "script": "scripts/etude_paquet3.py"}
    for nom, cv_results in grilles.items():
        metrique = "r2_log" if nom.startswith("CLV") else "pr_auc"
        log_grid_search(nom, cv_results, tracking_uri=uri, metrique=metrique, experiment_name=EXPERIENCE, tags=etiquettes)
    print(f"MLflow : {len(grilles)} grilles dans l'expérience {EXPERIENCE} sur {uri}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sans-mlflow", action="store_true", help="ne rien tracer dans MLflow")
    parser.add_argument("--mlflow-seulement", action="store_true",
                        help="tracer dans MLflow les grilles déjà calculées (reports/etudes), sans rien recalculer")
    args = parser.parse_args()
    fichier_grilles = ROOT / "reports" / "etudes" / "paquet3_v24_grilles.json"

    if args.mlflow_seulement:
        if not os.environ.get("MLFLOW_TRACKING_URI"):
            raise SystemExit("MLFLOW_TRACKING_URI non défini")
        tracer_dans_mlflow(json.loads(fichier_grilles.read_text(encoding="utf-8")))
        return

    gold = pd.read_parquet(ROOT / "data" / "gold" / "clients_churn_gold_v2.parquet")
    train = gold[gold["split"] == "train"].reset_index(drop=True)
    X, y_churn, y_clv = train[FEATURES_V2], train["churn"], np.log1p(train["valeur_vie_client_eur"])

    debut = time.time()
    clv = etude_clv(X, y_clv)
    churn = etude_grilles_churn(X, y_churn)
    resultats = {"date": time.strftime("%Y-%m-%d"), "comptes_entrainement": len(train), "test_lu": False,
                 "candidat_15_clv": clv, "candidat_16_grilles_churn": churn,
                 "duree_s": round(time.time() - debut)}

    sortie = ROOT / "reports" / "etudes" / "paquet3_v24.json"
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(json.dumps(_json(resultats), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    # Chaque combinaison de chaque grille (de quoi tracer dans MLflow plus tard sans recalculer)
    grilles = {nom: {"params": [{k: _json(v) for k, v in p.items()} for p in r["params"]],
                     **{k: [_json(v) for v in r[k]] for k in ("mean_test_score", "std_test_score", "rank_test_score")}}
               for nom, r in {**clv["_grilles"], **churn["_grilles"]}.items()}
    fichier_grilles.write_text(json.dumps(grilles, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(pd.DataFrame(clv["comparaison"]).set_index("modele").to_string())
    print(pd.DataFrame(clv["hors_pli_en_euros"]).set_index("modele").round(4).to_string())
    print(f"Règle du §9.7 : meilleur {clv['meilleur_r2']} ; à égalité {clv['a_egalite']} ; retenu {clv['retenu_par_la_regle_du_9_7']}")
    print(f"Boosting réglé : {clv['boosting_regle']}, {clv['boosting_regle_arbres']} arbres, au bord : "
          f"{clv['boosting_regle_au_bord']} ; Ridge log alpha {clv['ridge_log_alpha']}, au bord : {clv['ridge_log_au_bord']}")
    for nom, r in churn["grilles"].items():
        print(f"Churn, {nom} : PR-AUC {r['pr_auc']} ± {r['pr_auc_std']} ({r['combinaisons']} combinaisons), "
              f"{r['reglage']}, au bord : {r['au_bord_de_la_grille']}, dépasse la logistique : {r['depasse_la_logistique']}")
    print(f"Résultats : {sortie.relative_to(ROOT)} ({resultats['duree_s']} s)")

    if not args.sans_mlflow and os.environ.get("MLFLOW_TRACKING_URI"):
        tracer_dans_mlflow(grilles)


if __name__ == "__main__":
    main()
