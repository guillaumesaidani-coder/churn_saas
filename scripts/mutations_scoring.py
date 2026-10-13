#!/usr/bin/env python
"""Analyse de mutation de `src/scoring.py`, sans dépendance externe (plan de la v2.4, candidat 9).

Copie `src/` et le fichier de test dans un dossier temporaire, applique une à une les mutations
ci-dessous à la copie de `src/scoring.py`, lance pytest sur le fichier de test et note si chaque
mutation est détectée (au moins un test échoue) ou si elle survit. Le dépôt n'est jamais modifié.

Résultat du 2026-10-13 : 29 mutations détectées sur 30. La survivante, M15, est équivalente :
sans compte Haute, le filet D14 ne s'applique à personne, avec ou sans le contrôle. Après les
corrections du paquet 2 (score brut comparé au seuil, Haute repérée par ligne), M04 et M18 suivent
le nouveau code et M31, M32 réintroduisent les deux défauts : 31 détectées sur 32, M15 survit.

Usage : python scripts/mutations_scoring.py [racine du dépôt] [fichier de test relatif]
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MUTATIONS = [
    ("M01 CLV négative non bornée", "valeur_vie_estimee = np.clip(valeur_vie_estimee, 0, None)", "valeur_vie_estimee = valeur_vie_estimee"),
    ("M02 expm1 remplacé par exp", "np.expm1(model_clv.predict(X))", "np.exp(model_clv.predict(X))"),
    ("M03 perte = somme au lieu du produit", "perte_attendue = score_churn * valeur_vie_estimee", "perte_attendue = score_churn + valeur_vie_estimee"),
    ("M04 score exporté à 2 décimales", "DECIMALES_SCORE_EXPORT = 3", "DECIMALES_SCORE_EXPORT = 2"),
    ("M05 rappel strictement supérieur à la cible", "score_churn >= s) >= rappel_cible", "score_churn >= s) > rappel_cible"),
    ("M06 calibration avec score strictement supérieur", "recall_score(y_true, score_churn >= s)", "recall_score(y_true, score_churn > s)"),
    ("M07 plus petit seuil valide", "float(max(seuils_valides))", "float(min(seuils_valides))"),
    ("M08 seuil 1,0 si aucun seuil valide", "if seuils_valides else 0.0", "if seuils_valides else 1.0"),
    ("M09 rappel cible par défaut 0,70", "rappel_cible: float = 0.80", "rappel_cible: float = 0.70"),
    ("M10 signalement strictement au-dessus du seuil", 'out["score_churn"] >= seuil_d9', 'out["score_churn"] > seuil_d9'),
    ("M11 tri par perte croissante", 'sort_values("perte_attendue_eur", ascending=False)', 'sort_values("perte_attendue_eur", ascending=True)'),
    ("M12 un compte Haute de trop", "signales.head(capacite_haute)", "signales.head(capacite_haute + 1)"),
    ("M13 rang compté à partir de 0", "np.arange(1, len(signales) + 1)", "np.arange(0, len(signales))"),
    ("M14 filet au sens large (>=)", 'out["perte_attendue_eur"] > haute["perte_attendue_eur"].min()', 'out["perte_attendue_eur"] >= haute["perte_attendue_eur"].min()'),
    ("M15 filet sans contrôle de compte Haute", "if filet_d14 and len(haute):", "if filet_d14:"),
    ("M16 filet sur le compte Haute le plus gros", 'haute["perte_attendue_eur"].min())', 'haute["perte_attendue_eur"].max())'),
    ("M17 filet : Moyenne et Basse inversées", '"Moyenne" if row["filet_D14"] else "Basse"', '"Basse" if row["filet_D14"] else "Moyenne"'),
    ("M18 signalés : Haute et Moyenne inversées", '"Haute" if row.name in lignes_haute else "Moyenne"', '"Moyenne" if row.name in lignes_haute else "Haute"'),
    ("M19 seuil du filet = plus gros compte Haute", "return float(haute.min()) if len(haute) else None", "return float(haute.max()) if len(haute) else None"),
    ("M20 seuil du filet 0 au lieu de None", "return float(haute.min()) if len(haute) else None", "return float(haute.min()) if len(haute) else 0.0"),
    ("M21 D3 sensible à la casse", "action_min = action.lower()", "action_min = action"),
    ("M22 D3 inversé", "return not any(mot in action_min for mot in MOTS_INTERDITS)", "return any(mot in action_min for mot in MOTS_INTERDITS)"),
    ("M23 D3 sans « automatiquement exécuté »", '    "automatiquement exécuté",\n', ""),
    ("M24 D3 sans « sans validation »", '    "sans validation",\n', ""),
    ("M25 D3 sans « résiliation appliquée »", '    "résiliation appliquée",\n', ""),
    ("M26 D3 sans « downgrade appliqué »", '    "downgrade appliqué",\n', ""),
    ("M27 D3 sans « sans intervention humaine »", '    "sans intervention humaine",\n', ""),
    ("M28 CLV arrondie au dixième", "np.round(valeur_vie_estimee, 0)", "np.round(valeur_vie_estimee, 1)"),
    ("M29 perte arrondie au dixième", "np.round(perte_attendue, 0)", "np.round(perte_attendue, 1)"),
    ("M30 action Haute et Moyenne inversées", '"Haute": "Appel personnalisé du CSM référent sous 5 jours ouvrés",\n    "Moyenne": "Email ciblé et proposition d\'un point d\'usage",', '"Haute": "Email ciblé et proposition d\'un point d\'usage",\n    "Moyenne": "Appel personnalisé du CSM référent sous 5 jours ouvrés",'),
    # Ajoutées au paquet 2 de la v2.4 : les deux défauts corrigés ne doivent pas revenir
    ("M31 score arrondi avant la comparaison au seuil (v2.3)", '"score_churn": score_churn,', '"score_churn": np.round(score_churn, 3),'),
    ("M32 Haute repérée par identifiant (v2.3)", "row.name in lignes_haute", 'row["client_id"] in set(haute["client_id"])'),
]


def main():
    racine = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    fichier_test = sys.argv[2] if len(sys.argv) > 2 else "tests/test_scoring.py"
    source = (racine / "src" / "scoring.py").read_text(encoding="utf-8")
    survivants = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        shutil.copytree(racine / "src", tmp / "src", ignore=shutil.ignore_patterns("__pycache__"))
        (tmp / "tests").mkdir()
        for nom in ["__init__.py", "conftest.py"]:
            if (racine / "tests" / nom).exists():
                shutil.copy(racine / "tests" / nom, tmp / "tests" / nom)
        shutil.copy(racine / fichier_test, tmp / fichier_test)
        if (racine / "pytest.ini").exists():
            shutil.copy(racine / "pytest.ini", tmp / "pytest.ini")
        for nom, avant, apres in MUTATIONS:
            n = source.count(avant)
            if n != 1:
                print(f"{nom} : motif trouvé {n} fois, mutation ignorée")
                continue
            (tmp / "src" / "scoring.py").write_text(source.replace(avant, apres), encoding="utf-8")
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", fichier_test],
                               cwd=tmp, capture_output=True, text=True)
            etat = "détectée" if r.returncode != 0 else "SURVIT"
            if r.returncode == 0:
                survivants.append(nom)
            print(f"{nom} : {etat}")
        (tmp / "src" / "scoring.py").write_text(source, encoding="utf-8")
    print(f"\n{len(MUTATIONS) - len(survivants)} détectées, {len(survivants)} survivantes sur {len(MUTATIONS)}")
    for s in survivants:
        print("  -", s)


if __name__ == "__main__":
    main()
