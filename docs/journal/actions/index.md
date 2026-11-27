---
type: journal
statut: historique
source: JOURNAL_MLOPS.md (découpé le 2026-09-29)
---

[← Sommaire du journal](../index.md)

# 2. Actions réalisées, pas à pas

Une note par action, dans l'ordre chronologique. Les renvois du type « §2.18 » dans le texte
désignent ces notes ; les renvois « §9.6 », « §10.2 »… désignent les sections du notebook de
certification.

- [2.1 Sauvegarde préalable](2.01_sauvegarde_prealable.md)
- [2.2 Git : initialisation et `.gitignore`](2.02_git_initialisation.md)
- [2.3 MLflow branché sur les entraînements](2.03_mlflow_entrainements.md)
- [2.4 DVC : données brutes et pipeline](2.04_dvc_donnees_et_pipeline.md)
- [2.5 Dépendances figées](2.05_dependances_figees.md)
- [2.6 Docker](2.06_docker.md)
- [2.7 CI GitHub Actions (`.github/workflows/ci.yml`)](2.07_ci_github_actions.md)
- [2.8 README et commits](2.08_readme_et_commits.md)
- [2.9 Push vers GitHub (2026-09-23)](2.09_push_github.md)
- [2.10 Retrait de `Livrables/` et recréation du dépôt GitHub](2.10_retrait_livrables.md)
- [2.11 Remote DVC sur DagsHub et `dvc push` (2026-09-23)](2.11_remote_dvc_dagshub.md)
- [2.12 MLflow sur le serveur DagsHub (2026-09-23)](2.12_mlflow_dagshub.md)
- [2.13 Notebook unique de certification (2026-09-23)](2.13_notebook_certification.md)
- [2.14 Code poussé aussi vers DagsHub : page de données consultable (2026-09-23)](2.14_code_sur_dagshub.md)
- [2.15 Release GitHub v2.0 : lien vers les données sans compte (2026-09-23)](2.15_release_v2.md)
- [2.16 L'API et Docker servent le modèle v2 (2026-09-23)](2.16_api_docker_v2.md)
- [2.17 Le système de décision nommé comme 3ᵉ brique dans le notebook (2026-09-23)](2.17_systeme_de_decision.md)
- [2.18 Support de soutenance v2 (2026-09-23)](2.18_support_soutenance_v2.md)
- [2.19 Pipeline remis à jour et fins de ligne fixées (2026-09-24)](2.19_pipeline_et_fins_de_ligne.md)
- [2.20 Explicabilité et base de connaissance (2026-09-28)](2.20_explicabilite.md)
- [2.21 Documentation de référence dans `docs/`, coffre Obsidian (2026-09-29)](2.21_documentation.md)
- [2.22 Portrait de la donnée, distributions et matrice de corrélation (2026-09-29)](2.22_portrait_distributions_correlations.md)
- [2.23 Révision v2.1 : valeurs atypiques et incohérences (2026-09-29)](2.23_revision_v21_incoherences.md)
- [2.24 Rejeu officiel de la v2.1, vérification de la documentation, publication (2026-09-30)](2.24_rejeu_v21_et_publication.md)
- [2.25 Gap analysis face à InduSense, lot 0 : corrections immédiates (2026-10-01)](2.25_gap_analysis_lot0.md)
- [2.26 Lot 3 bis : couverture des indicateurs de la grille d'évaluation (2026-10-01)](2.26_lot3bis_couverture_grille.md)
- [2.27 Lot 1 : production simulée, journal des scores, alerte de dérive prouvée (2026-10-02)](2.27_lot1_production_simulee.md)
- [2.28 Arbitrages : échéance mensuelle, conservation, filet, recette, groupe témoin (2026-10-03)](2.28_arbitrages_h06_d12_d14_d15.md)
- [2.29 Lot 2 : déclencheurs, challenger contre modèle en service, évaluation en CI, revue trimestrielle (2026-10-03)](2.29_lot2_reentrainement.md)
- [2.30 Lot 3 : robustesse, sécurité et déploiement continu (2026-10-03)](2.30_lot3_robustesse_deploiement.md)
- [2.31 Lot 4 : notebook mis à jour, rejeu officiel, un défaut de l'API corrigé (2026-10-03)](2.31_lot4_notebook_rejeu.md)
- [2.32 Ancienneté au départ, features et classes de chaque modèle ; rejeu (2026-10-03)](2.32_anciennete_et_features_par_modele.md)
- [2.33 Lot 5 : la décision comme fil conducteur, échelle de production et retour sur investissement (2026-10-03)](2.33_lot5_decision_et_roi.md)
- [2.34 Plan de la v2.4 (proposé le 2026-10-13)](2.34_plan_v2.4.md)
- [2.35 Paquet 2 de la v2.4 : corrections groupées et rejeu officiel (2026-10-13)](2.35_rejeu_paquet2_v2.4.md)
- [2.36 Paquet 3 de la v2.4 : études et note de décision pour la v3 (2026-10-13)](2.36_etudes_paquet3_v2.4.md)
- [2.37 Brique CRM à trois flux et processus de mesure en quatre temps (2026-11-27)](2.37_brique_crm_et_mesure.md)

---

Précédent : [01_role_des_outils](../01_role_des_outils.md) · Suivant : [2.01_sauvegarde_prealable](2.01_sauvegarde_prealable.md)
