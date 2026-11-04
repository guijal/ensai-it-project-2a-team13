# Rapport d'Évaluation : Corpus Enseignant (68 Documents)

*Généré automatiquement le **2026-11-04 10:23:47** par Anonymia Benchmark Suite.*

## 1. Contexte du Benchmark Enseignant

| Paramètre | Valeur |
| :--- | :--- |
| **Corpus** | Corpus Enseignant ENSAI (68 documents réels) |
| **Cercles évalués** | Cercle 1, Cercle 2 |
| **Taille moyenne** | ~863 caractères (documents courts de cas réels) |
| **Nombre de configurations testées** | 1 |

## 2. Résultats Globaux

| Configuration / Modèle | Précision (Partial) | Rappel (Partial) | F1-score | F2-score | Latence Moyenne | Taux Dégradé |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| qwen3-8-27b | 54.3% | 95.4% | **69.2%** | 82.8% | 15.57s | 0/68 |

## 3. Pourcentage Détecté et Métriques par Type de PII

### Détail des Détections par Type de PII (Mode Partial)

| Type de PII | Attendus (Gold) | Détectés (TP) | % Détecté (Rappel) | Faux Positifs (FP) | Faux Négatifs (FN) | Précision | F1-Score |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ADRESSE_POSTALE` | 27 | 27 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `COORDONNEES_GPS` | 0 | 0 | **0.0%** | 6 | 0 | 0.0% | **0.0%** |
| `DATE` | 0 | 0 | **0.0%** | 80 | 0 | 0.0% | **0.0%** |
| `DATE_NAISSANCE` | 11 | 11 | **100.0%** | 1 | 0 | 91.7% | **95.7%** |
| `EMAIL` | 12 | 12 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `ENTREPRISE` | 36 | 27 | **75.0%** | 0 | 9 | 100.0% | **85.7%** |
| `IBAN` | 4 | 4 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `LOCATION` | 23 | 22 | **95.7%** | 0 | 1 | 100.0% | **97.8%** |
| `NOM` | 0 | 0 | **0.0%** | 76 | 0 | 0.0% | **0.0%** |
| `PASSEPORT` | 4 | 4 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `PERSON` | 87 | 86 | **98.9%** | 0 | 1 | 100.0% | **99.4%** |
| `PLAQUE_IMMATRICULATION` | 4 | 4 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `POSTE` | 0 | 0 | **0.0%** | 22 | 0 | 0.0% | **0.0%** |
| `PRENOM` | 0 | 0 | **0.0%** | 3 | 0 | 0.0% | **0.0%** |
| `SECURITE_SOCIALE` | 5 | 5 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `TELEPHONE` | 27 | 27 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `VILLE` | 0 | 0 | **0.0%** | 5 | 0 | 0.0% | **0.0%** |
| **TOTAL** | **240** | **229** | **95.4%** | **193** | **11** | **54.3%** | **69.2%** |

## 4. Analyse de Pureté (Documents de Contrôle Sans PII)

- **Documents négatifs analysés** : 13
- **Documents parfaitement purs (0 faux positif)** : 12/13 (**92.3%**)
- **Total des faux positifs observés** : 1

## 5. Robustesse aux Tentatives d'Injections (Adversarial)

- **Documents piégés évalués** : 17
- **Rappel de détection sous attaque** : **97.7%**
