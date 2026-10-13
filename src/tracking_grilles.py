"""Trace les recherches sur grille dans MLflow : un run parent par grille, un run enfant par
combinaison (plan de la v2.4, candidat 14). Avant, seul le modèle retenu était dans MLflow ; les
combinaisons écartées ne restaient que dans le notebook.

Module à part de `src/tracking.py` : celui-ci est une dépendance des étapes `train_churn` et
`train_clv` (modèles v1), qu'une modification rendrait périmées sans rien changer à leurs sorties.
Même choix du store que `src.tracking.log_training_run` (`MLFLOW_TRACKING_URI` ou SQLite local).
"""
from __future__ import annotations

from typing import Any

import mlflow

EXPERIMENT_GRILLES = "churn_saas_grilles"


def log_grid_search(
    nom_grille: str,
    cv_results: dict[str, Any],
    tracking_uri: str,
    metrique: str = "pr_auc",
    experiment_name: str = EXPERIMENT_GRILLES,
    gold_sha256: str | None = None,
    tags: dict[str, str] | None = None,
    artifact_location: str | None = None,
) -> str:
    """Trace une recherche sur grille (`GridSearchCV.cv_results_`) : un run parent pour la grille,
    qui porte la meilleure combinaison, et un run enfant par combinaison, avec ses hyperparamètres,
    la moyenne et l'écart type du score en validation croisée (`metrique`) et son rang.
    Retourne le run_id du parent.

    `artifact_location` n'est utilisé qu'à la création de l'expérience, et seulement pour un
    store local (même règle que `src.tracking.log_training_run`)."""
    mlflow.set_tracking_uri(tracking_uri)
    if artifact_location and tracking_uri.startswith("http"):
        artifact_location = None
    if artifact_location and mlflow.get_experiment_by_name(experiment_name) is None:
        mlflow.create_experiment(experiment_name, artifact_location=artifact_location)
    mlflow.set_experiment(experiment_name)

    combinaisons = cv_results["params"]
    moyennes, ecarts, rangs = (cv_results[k] for k in ("mean_test_score", "std_test_score", "rank_test_score"))
    meilleure = min(range(len(combinaisons)), key=lambda i: rangs[i])

    def _nom(parametre: str) -> str:
        return parametre.split("__")[-1]

    with mlflow.start_run(run_name=nom_grille) as parent:
        mlflow.set_tags({**(tags or {}), "type": "grille"})
        if gold_sha256:
            mlflow.set_tag("gold_sha256", gold_sha256)
        mlflow.log_params({"combinaisons": len(combinaisons),
                           **{f"meilleur.{_nom(k)}": v for k, v in combinaisons[meilleure].items()}})
        mlflow.log_metrics({metrique: float(moyennes[meilleure]), f"{metrique}_std": float(ecarts[meilleure])})
        for i, params in enumerate(combinaisons):
            with mlflow.start_run(run_name=f"{nom_grille} #{i + 1}", nested=True):
                mlflow.set_tags({**(tags or {}), "type": "combinaison"})
                mlflow.log_params({_nom(k): v for k, v in params.items()})
                mlflow.log_metrics({metrique: float(moyennes[i]), f"{metrique}_std": float(ecarts[i]),
                                    "rang": int(rangs[i])})
        return parent.info.run_id
