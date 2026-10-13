"""Tests unitaires de `src/scoring.py` (logique de `notebooks/06_implementation_scoring.ipynb`
§1-§3, réalignée sur la règle de décision D9/D10/D14 réellement exécutée dans le notebook).

Données utilisées : jamais le jeu Gold réel ni les artefacts `.joblib` -- uniquement des
DataFrames synthétiques minimaux et des modèles factices (`FakeModelChurn`/`FakeModelCLV`)
dont les sorties sont fixées à l'avance, pour pouvoir calculer l'attendu à la main.
"""
import numpy as np
import pandas as pd
import pytest

from src.scoring import (
    action_est_conforme_d3,
    arrondir_pour_export,
    assigner_priorites,
    calibrer_seuil_d9,
    recommander_action,
    scorer_batch,
    seuil_filet_d14,
)


class FakeModelChurn:
    """Modèle factice : renvoie des probabilités de churn fixées à l'avance."""

    def __init__(self, probas):
        self.probas = np.asarray(probas, dtype=float)

    def predict_proba(self, X):
        return np.column_stack([1 - self.probas, self.probas])


class FakeModelCLV:
    """Modèle factice : renvoie des prédictions en espace log1p (comme le vrai modèle CLV),
    pour que `np.expm1` dans `scorer_batch` les ramène à des CLV en euros connues à l'avance."""

    def __init__(self, predictions_log_space):
        self.predictions_log_space = np.asarray(predictions_log_space, dtype=float)

    def predict(self, X):
        return self.predictions_log_space


def _X(n):
    # Contenu sans importance : les modèles factices ignorent X, seule sa longueur compte.
    return pd.DataFrame({"feature_neutre": [0] * n})


class TestScorerBatch:
    def test_calcul_exact_de_la_perte_attendue(self):
        client_ids = pd.Series(["CLI-1", "CLI-2", "CLI-3"])
        model_churn = FakeModelChurn([0.5, 0.2, 0.9])
        model_clv = FakeModelCLV(np.log1p([1000, 500, 2000]))

        resultat = scorer_batch(_X(3), client_ids, model_churn, model_clv)

        assert resultat["client_id"].tolist() == ["CLI-1", "CLI-2", "CLI-3"]
        assert resultat["score_churn"].tolist() == [0.5, 0.2, 0.9]
        assert resultat["valeur_vie_estimee_eur"].tolist() == [1000.0, 500.0, 2000.0]
        # perte_attendue = score_churn x valeur_vie_estimee (D14)
        assert resultat["perte_attendue_eur"].tolist() == [500.0, 100.0, 1800.0]

    def test_clv_negative_est_clippee_a_zero(self):
        # expm1 d'une prédiction très négative est négatif : ne doit jamais sortir en CLV négative
        model_churn = FakeModelChurn([0.5])
        model_clv = FakeModelCLV([-5.0])

        resultat = scorer_batch(_X(1), pd.Series(["CLI-1"]), model_churn, model_clv)

        assert resultat.loc[0, "valeur_vie_estimee_eur"] == 0.0
        assert resultat.loc[0, "perte_attendue_eur"] == 0.0

    def test_ordre_des_lignes_preserve(self):
        model_churn = FakeModelChurn([0.1, 0.9, 0.5])
        model_clv = FakeModelCLV(np.log1p([100, 100, 100]))

        resultat = scorer_batch(_X(3), pd.Series(["A", "B", "C"]), model_churn, model_clv)

        assert resultat["client_id"].tolist() == ["A", "B", "C"]

    def test_score_reste_brut_jusqu_a_l_export(self):
        # Le score comparé au seuil D9 (4 décimales, 0,2832) est le score brut ; l'export l'arrondit
        # à 3 décimales (v2.4, candidat 1 : en v2.3, l'arrondi précédait la comparaison)
        resultat = scorer_batch(_X(1), pd.Series(["A"]), FakeModelChurn([0.12345]), FakeModelCLV(np.log1p([100])))

        assert resultat.loc[0, "score_churn"] == 0.12345
        assert arrondir_pour_export(resultat).loc[0, "score_churn"] == 0.123
        assert resultat.loc[0, "score_churn"] == 0.12345   # l'export ne modifie pas les résultats

    def test_clv_et_perte_arrondies_a_l_euro(self):
        resultat = scorer_batch(_X(1), pd.Series(["A"]), FakeModelChurn([0.5]), FakeModelCLV(np.log1p([1234.6])))

        assert resultat.loc[0, "valeur_vie_estimee_eur"] == 1235.0
        # perte calculée sur la CLV non arrondie : 0,5 x 1 234,6 = 617,3, puis arrondie à l'euro
        assert resultat.loc[0, "perte_attendue_eur"] == 617.0


class TestCalibrerSeuilD9:
    def test_seuil_le_plus_haut_qui_garantit_le_rappel_cible(self):
        y_true = np.array([1, 1, 1, 1, 0, 0, 0, 0, 0, 0])
        # Les 4 positifs ont les scores les plus hauts -- seuil = score du 4e positif garantit rappel=1.0
        score = np.array([0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.05])

        seuil = calibrer_seuil_d9(y_true, score, rappel_cible=1.0)

        assert seuil == pytest.approx(0.6)

    def test_rappel_cible_plus_permissif_donne_un_seuil_plus_haut(self):
        y_true = np.array([1, 1, 1, 1, 0, 0, 0, 0, 0, 0])
        score = np.array([0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2, 0.1, 0.05])

        seuil_rappel_100 = calibrer_seuil_d9(y_true, score, rappel_cible=1.0)
        seuil_rappel_50 = calibrer_seuil_d9(y_true, score, rappel_cible=0.5)

        assert seuil_rappel_50 >= seuil_rappel_100

    def test_rappel_cible_par_defaut_est_80_pct(self):
        # 10 positifs aux scores 0,95 à 0,50 : 80 % de rappel demande les 8 premiers (seuil 0,60),
        # 70 % les 7 premiers (seuil 0,65)
        y_true = np.array([1] * 10 + [0] * 10)
        score = np.concatenate([np.arange(0.95, 0.49, -0.05), np.linspace(0.45, 0.0, 10)])

        assert calibrer_seuil_d9(y_true, score) == pytest.approx(0.60)

    def test_aucun_seuil_ne_garantit_le_rappel_cible(self):
        # Rappel cible inatteignable : le seuil retombe à 0, tous les comptes sont signalés
        y_true = np.array([1, 0, 1, 0])
        score = np.array([0.9, 0.8, 0.7, 0.6])

        assert calibrer_seuil_d9(y_true, score, rappel_cible=1.01) == 0.0


class TestAssignerPriorites:
    def test_capacite_haute_plafonne_les_comptes_signales_les_plus_prioritaires(self):
        resultats = pd.DataFrame({
            "client_id": ["A", "B", "C", "D"],
            "score_churn": [0.9, 0.8, 0.7, 0.1],  # D en dessous du seuil D9
            "perte_attendue_eur": [100, 500, 300, 50],
        })

        out = assigner_priorites(resultats, seuil_d9=0.5, capacite_haute=2)

        assert out.set_index("client_id")["priorite"].to_dict() == {
            "A": "Moyenne",  # signalé, perte 100 -- hors capacité (B et C plus prioritaires)
            "B": "Haute",    # signalé, perte 500 -- 1er
            "C": "Haute",    # signalé, perte 300 -- 2e (capacité = 2)
            "D": "Basse",    # non signalé (score < seuil)
        }

    def test_rang_perte_attendue_parmi_les_signales(self):
        resultats = pd.DataFrame({
            "client_id": ["A", "B", "C", "D"],
            "score_churn": [0.9, 0.8, 0.7, 0.1],
            "perte_attendue_eur": [100, 500, 300, 50],
        })

        out = assigner_priorites(resultats, seuil_d9=0.5, capacite_haute=2).set_index("client_id")

        assert out["rang_perte_attendue"].dropna().to_dict() == {"A": 3, "B": 1, "C": 2}
        assert pd.isna(out.loc["D", "rang_perte_attendue"])   # non signalé : pas de rang
        # Haute <=> signalé et rang <= capacité : l'explication de la décision peut s'appuyer sur le rang
        signales = out[out["signale_D9"]]
        assert ((signales["rang_perte_attendue"] <= 2) == (signales["priorite"] == "Haute")).all()

    def test_action_recommandee_correspond_a_la_priorite(self):
        resultats = pd.DataFrame({
            "client_id": ["A"], "score_churn": [0.9], "perte_attendue_eur": [100],
        })

        out = assigner_priorites(resultats, seuil_d9=0.5, capacite_haute=10)

        assert out.loc[0, "action_recommandee"] == recommander_action("Haute")

    def test_score_egal_au_seuil_est_signale(self):
        # D9 : un compte est signalé dès que son score atteint le seuil (>=), pas seulement au-dessus
        resultats = pd.DataFrame({
            "client_id": ["A", "B"], "score_churn": [0.5, 0.49], "perte_attendue_eur": [100, 100],
        })

        out = assigner_priorites(resultats, seuil_d9=0.5, capacite_haute=10).set_index("client_id")

        assert out.loc["A", "signale_D9"] and not out.loc["B", "signale_D9"]


class TestFiletD14:
    """Filet de sécurité D14 (2026-10-03) : un compte sous le seuil dont la perte attendue dépasse
    celle du dernier compte Haute passe en Moyenne."""

    @pytest.fixture
    def resultats(self):
        return pd.DataFrame({
            "client_id": ["A", "B", "C", "D", "E"],
            "score_churn": [0.9, 0.8, 0.7, 0.3, 0.2],   # D et E sous le seuil D9 de 0,5
            "perte_attendue_eur": [100, 500, 300, 400, 200],
        })

    def test_gros_compte_sous_le_seuil_passe_en_moyenne(self, resultats):
        out = assigner_priorites(resultats, seuil_d9=0.5, capacite_haute=2).set_index("client_id")
        # Dernier compte Haute : C, perte 300. D (400) passe le filet, E (200) non.
        assert out["priorite"].to_dict() == {"A": "Moyenne", "B": "Haute", "C": "Haute", "D": "Moyenne", "E": "Basse"}
        assert out["filet_D14"].to_dict() == {"A": False, "B": False, "C": False, "D": True, "E": False}
        assert out.loc["D", "action_recommandee"] == recommander_action("Moyenne")
        assert not out.loc["D", "signale_D9"] and pd.isna(out.loc["D", "rang_perte_attendue"])

    def test_filet_desactivable_rend_la_regle_d_origine(self, resultats):
        out = assigner_priorites(resultats, seuil_d9=0.5, capacite_haute=2, filet_d14=False).set_index("client_id")
        assert out.loc["D", "priorite"] == "Basse" and not out["filet_D14"].any()

    def test_pas_de_filet_sans_compte_haute(self, resultats):
        out = assigner_priorites(resultats, seuil_d9=0.95, capacite_haute=2)
        assert (out["priorite"] == "Basse").all() and not out["filet_D14"].any()
        assert seuil_filet_d14(out) is None

    def test_seuil_du_filet_suit_le_lot(self, resultats):
        assert seuil_filet_d14(assigner_priorites(resultats, seuil_d9=0.5, capacite_haute=2)) == 300
        assert seuil_filet_d14(assigner_priorites(resultats, seuil_d9=0.5, capacite_haute=1)) == 500

    def test_perte_egale_au_dernier_compte_haute_ne_passe_pas_le_filet(self):
        # Le filet demande de *dépasser* la perte du dernier compte Haute : l'égalité ne suffit pas
        resultats = pd.DataFrame({
            "client_id": ["A", "B", "C"],
            "score_churn": [0.9, 0.8, 0.2],          # C sous le seuil D9 de 0,5
            "perte_attendue_eur": [500, 300, 300],    # C égale le dernier compte Haute (B)
        })

        out = assigner_priorites(resultats, seuil_d9=0.5, capacite_haute=2).set_index("client_id")

        assert out.loc["C", "priorite"] == "Basse" and not out.loc["C", "filet_D14"]


class TestRecommanderAction:
    @pytest.mark.parametrize("priorite", ["Haute", "Moyenne", "Basse"])
    def test_mapping_connu(self, priorite):
        action = recommander_action(priorite)
        assert isinstance(action, str) and action

    def test_priorite_inconnue_leve_une_erreur(self):
        with pytest.raises(KeyError):
            recommander_action("Critique")

    @pytest.mark.parametrize("priorite, geste", [("Haute", "Appel"), ("Moyenne", "Email"), ("Basse", "Surveillance")])
    def test_action_correspond_au_niveau(self, priorite, geste):
        # Haute = appel du CSM, Moyenne = email ciblé, Basse = surveillance (D10, D14)
        assert recommander_action(priorite).startswith(geste)


class TestConformiteD3:
    """D3 / art. 22 RGPD (NB06 §3) : jamais d'action automatique sans validation humaine."""

    @pytest.mark.parametrize("priorite", ["Haute", "Moyenne", "Basse"])
    def test_actions_reelles_sont_conformes(self, priorite):
        assert action_est_conforme_d3(recommander_action(priorite))

    @pytest.mark.parametrize(
        "action_a_risque",
        [
            "Résiliation appliquée automatiquement, sans validation du CSM",
            "Downgrade appliqué directement sur le compte",
            "Ajustement tarifaire automatiquement exécuté sans intervention humaine",
        ],
    )
    def test_formulation_automatique_est_rejetee(self, action_a_risque):
        assert not action_est_conforme_d3(action_a_risque)

    @pytest.mark.parametrize(
        "action_a_risque",
        [
            "Remise automatiquement exécutée sur le compte",
            "Geste commercial accordé sans validation",
            "Résiliation appliquée à l'échéance",
            "Downgrade appliqué au plan Starter",
            "Relance envoyée sans intervention humaine",
        ],
    )
    def test_chaque_formulation_interdite_est_rejetee_seule(self, action_a_risque):
        # Une formulation par cas : retirer un seul mot de la liste interdite fait échouer un cas
        assert not action_est_conforme_d3(action_a_risque)


class TestDefautsCorrigesV24:
    """Défauts de la v2.3 corrigés au paquet 2 de la v2.4 (journal 2.34, candidats 1 et 9). Ces
    tests étaient en échec attendu (`xfail` strict) jusqu'à la correction."""

    def test_score_brut_au_dessus_du_seuil_reste_signale(self):
        # Compte CLI-004047 du cycle de test : probabilité 0,28339, au-dessus du seuil D9 (0,2832) ;
        # en v2.3, scorer_batch l'arrondissait à 0,283 avant la comparaison : il n'était pas signalé
        resultats = scorer_batch(_X(1), pd.Series(["A"]), FakeModelChurn([0.28339]), FakeModelCLV(np.log1p([10000])))

        out = assigner_priorites(resultats, seuil_d9=0.2832, capacite_haute=150)

        assert out.loc[0, "signale_D9"]

    def test_score_brut_sous_le_seuil_reste_non_signale(self):
        # Symétrique : 0,28316 s'arrondit à 0,2832 à 4 décimales, mais reste sous le seuil
        resultats = scorer_batch(_X(1), pd.Series(["A"]), FakeModelChurn([0.28316]), FakeModelCLV(np.log1p([10000])))

        out = assigner_priorites(resultats, seuil_d9=0.2832, capacite_haute=150)

        assert not out.loc[0, "signale_D9"]

    def test_client_id_en_double_ne_depasse_pas_la_capacite(self):
        resultats = pd.DataFrame({
            "client_id": ["A", "A", "B"],
            "score_churn": [0.9, 0.8, 0.7],
            "perte_attendue_eur": [500, 100, 300],
        })

        out = assigner_priorites(resultats, seuil_d9=0.5, capacite_haute=1)

        assert (out["priorite"] == "Haute").sum() == 1
        assert out["priorite"].tolist() == ["Haute", "Moyenne", "Moyenne"]


class TestDefautsConnus:
    """Défauts connus de `src/scoring.py`, relevés par la revue critique et listés dans le plan de la
    v2.4 (journal 2.34). Chaque test décrit le comportement attendu ; il est marqué `xfail` strict
    tant que le défaut n'est pas corrigé, et fera échouer la suite le jour où il le sera : il faudra
    alors retirer la marque."""

    @pytest.mark.xfail(strict=True, reason="Plan v2.4, candidat 9 : le filtre de mots D3 laisse passer les paraphrases")
    def test_paraphrase_d_une_action_automatique_est_rejetee(self):
        assert not action_est_conforme_d3("Compte résilié d'office à l'échéance")
