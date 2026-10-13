#!/usr/bin/env python
"""Score un cycle mensuel à partir d'un export CRM brut, et le trace dans le journal des scores.

Étapes : export brut -> même chaîne qu'à l'entraînement (`preparer_lot`) -> modèles v2 et règle
de décision D9/D10/D14 avec filet (`scorer_cycle`) -> tirage des groupes de mesure D12
(`tirer_groupes_d12`) -> dérive des 17 variables numériques contre la référence (split `train`
du Gold v2) -> fichiers du cycle et entrée de journal.

Écrit :
- `<dossier de l'export>/liste_csm.parquet` : la liste transmise aux CSM, aux 5 colonnes de l'export
  CRM (identifiant, score, CLV estimée, priorité, action ; l'action tient compte du groupe D12) ;
- `<sortie>/scores/suivi_<cycle>.parquet` : le suivi de mesure par compte (identifiant, priorité,
  groupe D12, bande autour du seuil ; ni probabilité ni variables) ; seuls les `--conserver`
  derniers cycles sont gardés (2 : l'horizon d'un mois, H06, plus le cycle du rapprochement) ;
- `<dossier de l'export>/features.parquet` : les 20 variables du cycle (lues par l'exporteur de
  dérive, `scripts/export_drift_metrics.py`) ;
- `<dossier de l'export>/derive.json` : PSI et p-value KS par variable ;
- `<sortie>/journal_scores.jsonl` : une ligne par cycle, sans donnée par compte.

Usage : python scripts/scorer_cycle.py --cycle m1_stable --export data/production/m1_stable/export_crm.csv
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import joblib
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.drift import drift_table  # noqa: E402
from src.evaluation import declencheurs_cycle, top_importance  # noqa: E402
from src.explain import contributions, parts_explication  # noqa: E402
from src.features import NUMERIQUES_V2  # noqa: E402
from src.production import (  # noqa: E402
    ajouter_au_journal, entree_journal, preparer_lot, purger_scores, scorer_cycle,
)
from src.mesure_impact import (  # noqa: E402
    graine_du_cycle, resume_groupes, suivi_du_cycle, tirer_groupes_d12,
)
from src.scoring import arrondir_pour_export, seuil_filet_d14  # noqa: E402
from src.versioning import read_manifest  # noqa: E402

PSI_SEUIL_ALERTE = 0.25   # même seuil que l'alerte Prometheus (drift_alert_rules.yml)
COLONNES_LISTE_CSM = ["client_id", "score_churn", "valeur_vie_estimee_eur", "priorite", "action_recommandee"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cycle", required=True, help="identifiant du cycle, ex. 2026-11 ou m1_stable")
    parser.add_argument("--export", required=True, type=Path, help="export CRM brut du cycle (CSV)")
    parser.add_argument("--catalogue", type=Path, default=Path("Examen_cas d'usage candidat/catalogue_plans.csv"))
    parser.add_argument("--model-dir", type=Path, default=Path("data/model_v2"))
    parser.add_argument("--gold", type=Path, default=Path("data/gold/clients_churn_gold_v2.parquet"))
    parser.add_argument("--sortie", type=Path, default=Path("data/production"))
    parser.add_argument("--conserver", type=int, default=2,
                        help="nombre de cycles dont le suivi par compte est conservé (défaut : 2)")
    args = parser.parse_args()

    regle = read_manifest(args.model_dir / "scoring_manifest.json")["regle_decision"]
    seuil_d9, capacite_d10 = regle["seuil_D9_valeur"], regle["capacite_csm_D10"]
    gold_sha256 = read_manifest(args.model_dir / "model_manifest.json")["gold_sha256"]
    chemin_churn, chemin_clv = args.model_dir / "model.joblib", args.model_dir / "model_clv.joblib"

    catalogue = pd.read_csv(args.catalogue, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    X, client_ids = preparer_lot(args.export, catalogue)
    modele_churn = joblib.load(chemin_churn)
    resultats = scorer_cycle(X, client_ids, modele_churn, joblib.load(chemin_clv), seuil_d9, capacite_d10)
    graine = graine_du_cycle(args.cycle)
    resultats = tirer_groupes_d12(resultats, graine)

    gold = pd.read_parquet(args.gold)
    derive = drift_table(gold[gold["split"] == "train"], X, NUMERIQUES_V2).set_index("feature")
    en_alerte = derive.index[derive["psi"] > PSI_SEUIL_ALERTE].tolist()

    # Déclencheurs de ré-entraînement évaluables au scoring (runbook §3) : dérive d'une variable du
    # top 5 d'importance sur ce cycle, volume de signalés comparé à celui du test.
    reference = read_manifest(args.model_dir / "explication_reference.json")
    importantes = top_importance(parts_explication(contributions(modele_churn, X, reference)))
    part_reference = read_manifest(args.model_dir / "metrics.json")["part_signales_seuil_D9"]
    declencheurs = declencheurs_cycle(derive["psi"], importantes, float(resultats["signale_D9"].mean()),
                                      part_reference)

    dossier_cycle = args.export.parent
    X.assign(client_id=client_ids.values).to_parquet(dossier_cycle / "features.parquet", index=False)
    (dossier_cycle / "derive.json").write_text(json.dumps(
        {"reference": "split train du Gold v2", "seuil_alerte_psi": PSI_SEUIL_ALERTE,
         "variables": derive.round(4).to_dict(orient="index")},
        ensure_ascii=False, indent=2), encoding="utf-8")

    arrondir_pour_export(resultats)[COLONNES_LISTE_CSM].to_parquet(dossier_cycle / "liste_csm.parquet", index=False)
    dossier_scores = args.sortie / "scores"
    dossier_scores.mkdir(parents=True, exist_ok=True)
    suivi_du_cycle(resultats, args.cycle, seuil_d9).to_parquet(
        dossier_scores / f"suivi_{args.cycle}.parquet", index=False)

    entree = entree_journal(
        args.cycle, resultats, export=args.export, modele_churn=chemin_churn, modele_clv=chemin_clv,
        gold_sha256=gold_sha256, seuil_d9=seuil_d9, capacite_d10=capacite_d10,
        psi_max=derive["psi"].max(), variables_en_alerte=en_alerte)
    filet = seuil_filet_d14(resultats)
    entree.update({
        "filet_D14": {"comptes": int(resultats["filet_D14"].sum()),
                      "seuil_perte_attendue_eur": None if filet is None else round(filet, 0)},
        "protocole_D12": {"graine": graine, "effectifs": resume_groupes(resultats)},
        "top5_importance": importantes,
        "declencheurs": declencheurs,
    })
    journal = ajouter_au_journal(args.sortie / "journal_scores.jsonl", entree)
    purges = purger_scores(dossier_scores, [e["cycle"] for e in journal], args.conserver)

    print(f"Cycle {args.cycle} : {entree['comptes_scores']} comptes, {entree['comptes_signales']} signalés "
          f"({entree['part_signales']:.0%}), {entree['priorite_haute']} en priorité haute ; "
          f"modèle {entree['version_modele_churn']}")
    print(f"Filet D14 : {entree['filet_D14']['comptes']} comptes ; groupes D12 : {entree['protocole_D12']['effectifs']}")
    print(f"Dérive : PSI max {entree['psi_max']:.3f} ; variables en alerte (PSI > {PSI_SEUIL_ALERTE}) : "
          f"{en_alerte or 'aucune'}")
    actifs = [d["declencheur"] for d in declencheurs if d["actif"]]
    print(f"Top 5 d'importance : {importantes} ; déclencheurs actifs : {actifs or 'aucun'}")
    if purges:
        print(f"Suivi par compte purgé (plus de {args.conserver} cycles) : {purges}")


if __name__ == "__main__":
    main()
