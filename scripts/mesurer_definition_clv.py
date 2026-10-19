#!/usr/bin/env python
"""Ce que la table Silver dit de la définition de la CLV (model card CLV, limites ; action 21 du plan).

La décision (D14) traite `valeur_vie_client_eur` comme la valeur perdue si le client part, donc
comme du revenu futur. Ce script mesure, sur les 5 000 comptes de la table Silver, la CLV exprimée
en mois de revenu selon l'ancienneté, la part des comptes dont la CLV est inférieure au revenu déjà
payé estimé (revenu mensuel × ancienneté), et le rapport entre le revenu mensuel et le prix
catalogue (sièges × prix du plan). Il ne modifie rien et ne fait pas partie du pipeline DVC.

Résultat du 2026-10-14 (machine A), retrouvé le 2026-10-19 (machine B) : CLV médiane de 12,3 mois
de revenu (1 à 3 mois d'ancienneté) à 29,5 (25 à 36 mois) ; 20 % des comptes sous le revenu déjà
payé estimé (0 % à 46 % selon l'ancienneté) ; pente de 0,72 mois de CLV par mois d'ancienneté ;
rapport au prix catalogue de 0,60 à 1,50, médian 1,0, sans lien avec le nombre de sièges.

Usage : python scripts/mesurer_definition_clv.py [racine du dépôt]
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]

s = pd.read_parquet(ROOT / "data/silver/clients_churn_silver.parquet")
d = s.assign(clv_mois=s.valeur_vie_client_eur / s.revenu_mensuel_recurrent_eur,
             sous_le_passe=s.valeur_vie_client_eur < s.revenu_mensuel_recurrent_eur * s.anciennete_mois,
             rapport=s.revenu_mensuel_recurrent_eur / (s.sieges_souscrits * s.prix_mensuel_par_siege_eur))
d["tranche"] = pd.cut(d.anciennete_mois, [0, 3, 12, 24, 36], labels=["1 à 3", "4 à 12", "13 à 24", "25 à 36"])

print("CLV en mois de revenu et part des comptes sous le revenu déjà payé estimé, par ancienneté (mois) :")
print(d.groupby("tranche", observed=True).agg(comptes=("clv_mois", "size"), clv_mois_mediane=("clv_mois", "median"),
                                              part_sous_le_passe=("sous_le_passe", "mean")).round(3).to_string())
pente, ordonnee = np.polyfit(d.anciennete_mois, d.clv_mois, 1)
print(f"Tous comptes : {d.sous_le_passe.mean():.1%} sous le revenu déjà payé estimé ; "
      f"pente {pente:.2f} mois de CLV par mois d'ancienneté (ordonnée {ordonnee:.1f} mois)")
print(f"CLV médiane en mois de revenu : {d.loc[d.churn == 0, 'clv_mois'].median():.1f} (restent), "
      f"{d.loc[d.churn == 1, 'clv_mois'].median():.1f} (partent)")
print("\nRevenu mensuel / (sièges × prix catalogue du plan), par plan :")
print(d.groupby("plan").rapport.agg(["min", "median", "max"]).round(2).to_string())
print(f"Comptes à exactement 1 (revenu manquant recalculé au prix catalogue) : {int(np.isclose(d.rapport, 1).sum())}")
print("Corrélation de rang du rapport avec : "
      + " ; ".join(f"{c} {spearmanr(d.rapport, d[c]).statistic:+.3f}" for c in ("sieges_souscrits", "anciennete_mois", "churn")))
