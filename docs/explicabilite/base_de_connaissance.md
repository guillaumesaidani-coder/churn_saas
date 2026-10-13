---
type: référence
statut: à jour
mise_a_jour: 2026-10-13
sources: knowledge/base_connaissance.yaml, src/explain.py, tests/test_explain.py, scripts/mesurer_eda_entrainement.py
---

[← Documentation](../index.md)

# Base de connaissance

La base de connaissance écrit **ce que l'on sait du domaine avant de regarder le modèle**. Elle
se trouve dans un seul fichier versionné,
[`knowledge/base_connaissance.yaml`](../../knowledge/base_connaissance.yaml), et sert à deux
choses :

1. **formuler** les explications en langage métier : libellé, unité, valeur de référence ;
2. **contrôler** le modèle : un écart entre ce qu'il a appris et ce que l'on sait (variable exclue
   présente, effet de sens contraire, variable qui porte presque toute l'explication, valeur hors
   plage) signale une erreur possible dans les données, la préparation ou le modèle.

## Contenu

| Section | Contenu | Source |
|---|---|---|
| `variables` | Pour chacune des 20 variables du modèle : libellé, type, unité, décimales, plage, modalités, **sens attendu**, justification | Dictionnaire de l'énoncé (§2.1), EDA du notebook (§6), raisonnement métier |
| `exclusions` | 16 colonnes interdites dans le modèle, chacune avec sa catégorie et sa raison | Notebook §6 et §7 |
| `decisions` | Libellés des règles D9, D10, D14, D3 (les **valeurs** restent dans `scoring_manifest.json`) | [Décisions](../cadrage/decisions/index.md) |
| `controles` | Gravité de chaque contrôle, seuil de concentration (50 %) | Fixés a priori |

Extrait :

```yaml
variables:
  derniere_connexion_jours:
    libelle: Jours depuis la dernière connexion
    type: numerique
    unite: j
    decimales: 0
    plage: [0, 200]          # dictionnaire de l'énoncé
    sens_attendu: hausse     # une valeur plus élevée augmente le risque
    justification: Désengagement ; l'EDA montre des connexions moins récentes chez les comptes qui résilient.
    sources: [enonce, eda, metier]
exclusions:
  sante_compte_fin_periode: {categorie: fuite, raison: "Calculée en fin de période, après la décision (AUC univariée 0,999)."}
```

## Le sens attendu

`sens_attendu` décrit l'effet attendu d'une **hausse** de la variable sur le risque de churn :

| Valeur | Signification | Contrôle de sens |
|---|---|---|
| `hausse` | Une valeur plus élevée augmente le risque | Oui |
| `baisse` | Une valeur plus élevée diminue le risque | Oui |
| `indetermine` | Aucune hypothèse défendable a priori (secteur, plan, licences, MRR…) | Non |

> [!IMPORTANT]
> **Règle d'or : le sens attendu vient du métier et de l'EDA, jamais des coefficients du modèle.**
> Recopier les coefficients rendrait le contrôle circulaire : il validerait toujours ce que le
> modèle a appris. La base a été rédigée **avant** le calcul des coefficients. Les sens d'origine
> « métier » restent des hypothèses à faire valider par l'équipe Customer Success.

## Limites

> [!WARNING]
> **Trois limites connues, mesurées le 2026-10-07 et documentées en v2.4.**
>
> 1. **L'EDA du §6.2 porte sur les 5 000 comptes, test compris** : la séparation entraînement /
>    test n'arrive qu'au §7. Les 6 sens attendus sourcés `eda` (`anciennete_mois`,
>    `taux_adoption_pct`, `nb_integrations`, `derniere_connexion_jours`, `tickets_support_90j`,
>    `csat`) et la liste des leurres en viennent.
> 2. **Ces 6 sens n'ont pas de source indépendante des données** : sourcés `[enonce, eda]`, ils
>    sont contrôlés à partir des mêmes données que celles du modèle. Leur justification porte
>    pourtant déjà un argument métier.
> 3. **La référence au notebook n'est pas datée** : la base cite le §6.2, sans version.
>
> **Mesure.** Le même code, rejoué sur les 4 000 comptes d'entraînement seuls (découpage du Gold
> v2), donne :
>
> | Ce qui est mesuré | 5 000 comptes | Entraînement seul |
> |---|---|---|
> | Sens des 6 variables sourcées `eda` | conformes à la base | **6 sur 6 identiques** |
> | Écart d'AUC univariée sur ces 6 variables | — | au plus 0,005 (0,006 sur toutes les variables) |
> | AUC maximale hors fuite (`nb_integrations`) | 0,759 | 0,760 |
> | V de Cramér de `jour_souscription` (seuil 0,05) | 0,045, signalé (p = 0,12) | **0,053, plus signalé** (p = 0,09) |
> | V de Cramér de `secteur` (gardé) | 0,052 (p = 0,06) | 0,062 (p = 0,03) |
>
> La limite 1 est réelle mais sans effet sur les sens attendus ; elle ne joue qu'à la marge, sur
> un leurre : sur l'entraînement seul, l'exclusion de `jour_souscription` ne reposerait que sur le
> métier (aucun lien plausible entre le jour de souscription et la résiliation, et aucun effet
> significatif). Le seuil V < 0,05 est fragile dans les deux sens : `secteur`, gardé, en est
> proche. Aucune variable du modèle ne change : la liste des leurres est figée dans
> `src/features.py`.
>
> **Corrections.** v2.4, paquet 2 : source `metier` ajoutée aux 6 sens (limite 2), référence au
> notebook datée par le tag `v2.3` (limite 3), et un paragraphe à la fin du §6.2 sur le périmètre de
> l'EDA (limite 1, par la transparence). v3 : EDA sur l'entraînement seul et test des leurres qui
> tienne compte de la taille d'échantillon (p-value du khi-deux ou V corrigé du biais). Les sens
> d'origine métier restent à faire valider par l'équipe Customer Success.
>
> Mesure rejouable : `python scripts/mesurer_eda_entrainement.py` (hors pipeline DVC, ne modifie
> rien).

## Catégories d'exclusion et gravité

| Catégorie | Colonnes | Gravité si la colonne réapparaît dans un modèle |
|---|---|---|
| Identifiant | `client_id` | bloquant |
| Cible | `churn` | bloquant |
| Fuite | `sante_compte_fin_periode` | bloquant |
| Cible secondaire | `valeur_vie_client_eur` | bloquant |
| Conformité | `commentaire_csm` | bloquant |
| Leurre | 5 colonnes | bloquant |
| Redondante | `date_souscription` et 5 colonnes du catalogue | avertissement |

« Bloquant » a un effet concret : le notebook s'arrête à ses vérifications finales (§15.3) et
l'API refuse de se déclarer prête (`/ready` en 503), donc le test de fumée de la CI échoue.

## Garanties automatiques

Les tests de [`tests/test_explain.py`](../../tests/test_explain.py) vérifient que la base reste
cohérente avec le code :

- elle décrit **exactement** les 20 variables du modèle (`FEATURES_V2` de `src/features.py`) ;
- ses exclusions couvrent les leurres, les redondances, la fuite, les cibles, l'identifiant et le
  texte libre, et aucune n'est une variable du modèle ;
- chaque catégorie d'exclusion a une gravité ; chaque fiche a un libellé, un sens valide et une
  plage (ou des modalités).

## Modifier la base

1. Modifier `knowledge/base_connaissance.yaml` dans un commit relu, en justifiant le changement
   (champ `justification`, `sources`).
2. Ne jamais aligner un sens attendu sur un coefficient observé : si le modèle contredit la base,
   c'est une anomalie à **diagnostiquer** ([contrôles](controles.md)).
3. Lancer `pytest tests/test_explain.py`, puis `dvc repro -s certification` : la base est une
   dépendance de l'étape de certification.

Voir aussi : [méthode d'explication](methode.md) · [contrôles](controles.md) ·
[dictionnaire de données](../donnees/dictionnaire.md)
