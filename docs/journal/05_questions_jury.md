---
type: journal
statut: historique
source: JOURNAL_MLOPS.md (découpé le 2026-09-29)
---

[← Sommaire du journal](index.md)

# 5. Points d'attention et questions probables du jury

- **« Pourquoi DVC et des manifestes SHA-256 ? »** Les manifestes documentent chaque étape en
  langage métier (doublons supprimés, variable de fuite, split). DVC apporte le stockage, le rejeu
  et la comparaison entre versions. Les deux sont complémentaires.
- **« Votre pipeline est-il reproductible ? »** Oui : rejeu complet le 2026-09-23, Gold identique
  octet par octet, métriques identiques.
- **Stage `rgpd`** : il génère un nouveau sel à chaque exécution, donc de nouveaux pseudonymes. Ce
  n'est pas bloquant, car la pseudonymisation n'est pas appliquée par défaut
  (`appliquee_par_defaut: false`). À dire si on te pose la question.
- **Store MLflow local** : ses chemins d'artefacts sont des chemins Windows. C'est pourquoi le
  conteneur `pipeline` utilise un store séparé (`mlruns_docker/`). Le vrai store partagé, ce sera
  DagsHub.
- **Seuil** : en v2 (v2.1), le seuil opérationnel D9 vaut 0,283. Il est calculé sur des prédictions hors
  pli du jeu d'entraînement et donne un rappel de 82,5 % sur le test
  (`data/model_v2/scoring_manifest.json`). Le seuil v1 (0,282) avait été calibré sur le test :
  c'est un défaut corrigé, à ne pas présenter comme une réussite.
- **« Pourquoi pas SHAP ou LIME ? »** Pour une régression logistique, les contributions
  coefficient × écart à la moyenne sont exactement les valeurs SHAP ; LIME n'apporterait qu'une
  approximation d'un modèle déjà lisible. SHAP deviendra nécessaire si le modèle retenu n'est plus
  linéaire (et dès maintenant pour expliquer la CLV).
- **« Votre base de connaissance n'est-elle pas circulaire ? »** Non : les sens attendus viennent
  du métier et de l'EDA (effets pris un par un), pas des coefficients, et la base l'interdit
  explicitement. Preuve qu'elle n'est pas complaisante : elle a levé deux avertissements sur le
  modèle retenu.
- **« Une contribution est-elle une cause ? »** Non : elle décrit ce que le modèle a appris ;
  ajouter une intégration à un compte ne réduit pas mécaniquement son risque.
- **« Que se passe-t-il si un futur modèle contient une fuite ? »** Le notebook s'arrête (§15.3),
  `/ready` répond 503 et le test de fumée de la CI échoue : le modèle ne peut pas être servi.

## Mise à jour du lot 5 (2026-10-04)

Les points ci-dessus datent de la v2.1, d'avant le filet de sécurité, la révision de D15 et le
travail sur le retour sur investissement. Le seuil D9 cité plus haut n'a pas changé : 0,283 est
**0,2832** arrondi, et les modèles v2.1 n'ont pas été réentraînés au lot 5 ; sur le test, rappel
82,5 %, précision 63,1 %.

- **« Pourquoi un filet de sécurité en plus du seuil D9 ? »** Le seuil D9 ne regarde que le score de
  churn, pas la valeur : un compte très précieux mais juste sous le seuil n'entrait jamais dans la
  liste. Exemple réel du cycle de test : CLI-003986, score 0,253 (sous 0,2832), perte attendue
  81,9 k€ contre 5,3 k€ pour le 150ᵉ compte Haute — parti avec une perte réelle de 403 k€. Le filet
  fait passer en Moyenne (email) tout compte sous le seuil dont la perte attendue dépasse celle du
  dernier compte Haute. Effet mesuré sur le cycle de test : couverture de la perte réelle 86 % → 95 %,
  comptes en Moyenne 215 → 350 ([D14](../cadrage/decisions/D14.md)).
- **« Le modèle de churn apporte-t-il vraiment quelque chose, ou est-ce la CLV qui fait le travail ? »**
  La variance du log(CLV estimée) vaut 24 fois celle du log(score de churn) : 84 % de la liste Haute
  serait obtenue en triant les comptes signalés par CLV seule (validation croisée, 3 % des comptes
  appelés). Le modèle de churn décide surtout
  **qui entre** dans la liste (le filtre D9) ; c'est la CLV qui décide **l'ordre**. Les deux rôles
  sont distincts et à nommer comme tels, pas à confondre.
- **« Le seuil D9 (rappel ≥ 80 %) a-t-il un coût ? »** Oui, mesuré : sans ce filtre, en triant tous
  les comptes par perte attendue, la liste capte 55 % de la perte réelle contre 47 % avec le filtre
  ([D9](../cadrage/decisions/D09.md)). Le filtre coûte environ 8 points de perte captée et rapporte
  6 points de précision des appels (69 % des appelés partent, contre 63 % sans filtre), avec un
  rappel visé de 80 % sur la classe churn ; c'est un arbitrage soumis à la direction CS, pas encore
  tranché. Présenté comme tel, pas comme une évidence.
- **« Votre critère de recette D15 est-il respecté ? »** Non, pas le critère d'origine : corrélation
  de Spearman de 0,29 entre perte attendue et perte réelle (seuil demandé : 0,7), et 14 comptes
  partis à forte perte non signalés. La cause : 72 % des pertes réelles valent 0 (comptes restés),
  tous ex æquo, ce qui écrase mécaniquement une corrélation globale même quand la liste est bonne.
  Le critère a été revu (b' : part de la perte réelle captée par Haute ≥ 75 % ; c' : part des
  comptes partis à forte perte couverts par Haute ou Moyenne ≥ 85 %) ; (c') n'est atteint qu'avec le
  filet de sécurité ([D15](../cadrage/decisions/D15.md)). À dire sans détour si la question vient :
  le critère d'origine était mal construit, pas seulement décevant.
- **« Ce critère revu est-il lui-même atteint ? »** Sur le cycle de test (150 appels pour 15 % du
  portefeuille), oui : 82 % et 91 % avec le filet. **À l'échelle de la production** (150 appels pour
  3 % de 5 000 comptes), non : 47 à 59 % selon la mesure, contre un maximum théorique de 74 à 76 %
  même pour l'oracle (la meilleure liste possible, avenir connu). Le seuil de 75 % a été conçu sur
  un cycle cinq fois plus favorable que la réalité ; il doit être reformulé en part de l'oracle
  avant le premier cycle réel, avec un seuil fixé par la direction CS — pas encore fait.
- **« Quel est le retour sur investissement du dispositif ? »** Un ratio de retour dépend d'un taux
  de succès des relances inconnu (H05 : 10, 20 ou 30 %), donc il est présenté comme tel, pas comme
  un chiffre acquis. On met en avant le **seuil de rentabilité** à la place : un cycle de production
  (150 appels, 1 755 emails, construction amortie, exploitation — H07) coûte 18 525 à 51 075 € ; il
  est remboursé dès que 0,05 à 0,15 % de la valeur couverte par les appels est préservée. Un seul
  compte parti appelé, de valeur médiane (26 k€ sur le cycle de test), paie à lui seul les 150
  appels (7 500 à 22 500 €). Les ratios de 67 à 562 fois la mise
  (selon H05) sont élevés parce que les CLV du jeu le sont : c'est le seuil de rentabilité qu'il
  faut retenir, pas le ratio.
- **« Pourquoi autant d'hypothèses (H01 à H07) plutôt que des valeurs mesurées ? »** Parce qu'il n'y
  a pas de commanditaire réel pour les trancher (coût d'une relance, taux de succès, durée de
  l'échéance confirmée par le formateur pour H06). Chaque hypothèse est étiquetée comme telle,
  testée en sensibilité quand elle pèse sur un chiffre, et remplacée par une mesure dès qu'elle
  existe (H05 par le groupe témoin D12). Voir
  [`docs/cadrage/hypotheses.md`](../cadrage/hypotheses.md) pour le détail et la robustesse de
  chacune.

## Mise à jour de la v2.4 (2026-10-13)

Trois questions sur la base de connaissance, après la mesure du 2026-10-07
([limites de la base](../explicabilite/base_de_connaissance.md#limites)).

- **« Votre EDA porte sur les 5 000 comptes, test compris : vos sens attendus ne sont-ils pas
  contaminés par le test ? »** La limite est réelle : la séparation n'arrive qu'au §7. Elle a été
  mesurée : le même code, rejoué sur les 4 000 comptes d'entraînement seuls, redonne les 6 sens
  attendus sourcés `eda` (écart d'AUC au plus 0,005). Le modèle, lui, n'est entraîné que sur
  l'entraînement ; la base sert à contrôler ses explications, pas à l'entraîner. EDA après la
  séparation prévue en v3.
- **« Votre test des leurres signale-t-il encore `jour_souscription` sur l'entraînement seul ? »**
  Non : V = 0,053, au-dessus du seuil de 0,05 (p = 0,09). Son exclusion repose alors sur le
  métier : aucun lien plausible entre le jour de souscription et la résiliation, et aucun effet
  significatif. Le seuil V < 0,05 est fragile dans les deux sens (`secteur`, gardé, vaut 0,052) ;
  un test qui tienne compte de la taille d'échantillon est prévu en v3.
- **« Les sens attendus tirés de l'EDA ont-ils une source indépendante des données ? »** Pas
  encore dans le fichier : ces 6 variables sont sourcées `[enonce, eda]`, alors que leur
  justification porte déjà un argument métier (désengagement, coût de sortie, satisfaction). La
  source `metier` leur est ajoutée au prochain rejeu (v2.4) ; les sens métier restent à faire
  valider par l'équipe Customer Success.

---

Précédent : [04_livrable_final](04_livrable_final.md) · Suivant : [06_lecons_apprises](06_lecons_apprises.md)
