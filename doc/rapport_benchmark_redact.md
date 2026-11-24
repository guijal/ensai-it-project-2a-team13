# Rapport d'Évaluation : Benchmark REDACT (Français)

*Généré automatiquement le **2026-11-24 20:43:47** par Anonymia Benchmark Suite.*

> [!WARNING]
> **Rapport d'évaluation partielle** : Ce benchmark a été exécuté sur un échantillon restreint de **2 documents** (`--limit 2`).

## 1. Contexte de l'Évaluation

| Paramètre | Valeur |
| :--- | :--- |
| **Jeu de données** | REDACT FR (Split: `sample`) |
| **Documents évalués** | 2 |
| **Filtre disclosed** | `Non (toutes entités)` |
| **Contexte max alloué** | 8 192 tokens (8k) |
| **Timeout max autorisé** | Jusqu'à 600s (10 minutes) |
| **Nombre de configurations testées** | 2 |

## 2. Résultats Globaux (Mode Partial)

| Configuration / Modèle | Précision | Rappel | F1-score | F2-score | Δ Rappel vs Regex | Latence Médiane (P50) | Latence Moyenne | Taux Dégradé |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Regex Baseline** | 80.0% | 5.1% | **9.6%** | 6.3% | Référence | 0.00s | 0.00s | 0.0% (0/2) |
| qwen3-8-27b (Hybrid) | 43.7% | 75.6% | **55.4%** | 66.0% | **+70.5%** | 42.66s | 42.66s | 0.0% (0/2) |

## 3. Comparaison Multi-Modes (Exact, Partial, Fuzzy)

| Configuration | Exact F1 | Exact F2 | Partial F1 | Partial F2 | Fuzzy F1 | Fuzzy F2 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Regex Baseline | 9.6% | 6.3% | 9.6% | 6.3% | 9.6% | 6.3% |
| qwen3-8-27b (Hybrid) | 54.5% | 64.9% | 55.4% | 66.0% | 54.5% | 64.9% |

## 4. Pourcentage Détecté et Métriques par Type de PII

### Tableau Comparatif par Type de PII (Mode Partial)

| Type de PII | Attendus (Gold) | % Détecté (Regex Baseline) | % Détecté (qwen3-8-27b (Hybrid)) | F1 (Regex Baseline) | F1 (qwen3-8-27b (Hybrid)) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `ADRESSE_POSTALE` | 2 | 0.0% | 100.0% | 0.0% | 57.1% |
| `ASSOCIATION` | 0 | - | 0.0% | - | 0.0% |
| `AUTRE_IDENTIFIANT` | 0 | - | 0.0% | - | 0.0% |
| `DATE` | 3 | 0.0% | 100.0% | 0.0% | 24.0% |
| `DATE_NAISSANCE` | 2 | 0.0% | 100.0% | 0.0% | 100.0% |
| `EMAIL` | 3 | 100.0% | 100.0% | 100.0% | 100.0% |
| `ENTREPRISE` | 2 | 0.0% | 100.0% | 0.0% | 22.2% |
| `IBAN` | 0 | 0.0% | 0.0% | 0.0% | 0.0% |
| `NATIONALITE` | 3 | 0.0% | 100.0% | 0.0% | 100.0% |
| `NOM` | 22 | 0.0% | 22.7% | 0.0% | 35.7% |
| `NOM_COMPLET` | 17 | 0.0% | 100.0% | 0.0% | 100.0% |
| `POSTE` | 1 | 0.0% | 100.0% | 0.0% | 33.3% |
| `PRENOM` | 18 | 0.0% | 100.0% | 0.0% | 78.3% |
| `TELEPHONE` | 1 | 100.0% | 100.0% | 100.0% | 100.0% |
| `VILLE` | 4 | 0.0% | 50.0% | 0.0% | 15.4% |

### Détail des Détections par Type de PII — **Regex Baseline** (Mode Partial)

| Type de PII | Attendus (Gold) | Détectés (TP) | % Détecté (Rappel) | Faux Positifs (FP) | Faux Négatifs (FN) | Précision | F1-Score |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ADRESSE_POSTALE` | 2 | 0 | **0.0%** | 0 | 2 | 0.0% | **0.0%** |
| `DATE` | 3 | 0 | **0.0%** | 0 | 3 | 0.0% | **0.0%** |
| `DATE_NAISSANCE` | 2 | 0 | **0.0%** | 0 | 2 | 0.0% | **0.0%** |
| `EMAIL` | 3 | 3 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `ENTREPRISE` | 2 | 0 | **0.0%** | 0 | 2 | 0.0% | **0.0%** |
| `IBAN` | 0 | 0 | **0.0%** | 1 | 0 | 0.0% | **0.0%** |
| `NATIONALITE` | 3 | 0 | **0.0%** | 0 | 3 | 0.0% | **0.0%** |
| `NOM` | 22 | 0 | **0.0%** | 0 | 22 | 0.0% | **0.0%** |
| `NOM_COMPLET` | 17 | 0 | **0.0%** | 0 | 17 | 0.0% | **0.0%** |
| `POSTE` | 1 | 0 | **0.0%** | 0 | 1 | 0.0% | **0.0%** |
| `PRENOM` | 18 | 0 | **0.0%** | 0 | 18 | 0.0% | **0.0%** |
| `TELEPHONE` | 1 | 1 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `VILLE` | 4 | 0 | **0.0%** | 0 | 4 | 0.0% | **0.0%** |
| **TOTAL** | **78** | **4** | **5.1%** | **1** | **74** | **80.0%** | **9.6%** |

### Détail des Détections par Type de PII — **qwen3-8-27b (Hybrid)** (Mode Partial)

| Type de PII | Attendus (Gold) | Détectés (TP) | % Détecté (Rappel) | Faux Positifs (FP) | Faux Négatifs (FN) | Précision | F1-Score |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ADRESSE_POSTALE` | 2 | 2 | **100.0%** | 3 | 0 | 40.0% | **57.1%** |
| `ASSOCIATION` | 0 | 0 | **0.0%** | 2 | 0 | 0.0% | **0.0%** |
| `AUTRE_IDENTIFIANT` | 0 | 0 | **0.0%** | 2 | 0 | 0.0% | **0.0%** |
| `DATE` | 3 | 3 | **100.0%** | 19 | 0 | 13.6% | **24.0%** |
| `DATE_NAISSANCE` | 2 | 2 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `EMAIL` | 3 | 3 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `ENTREPRISE` | 2 | 2 | **100.0%** | 14 | 0 | 12.5% | **22.2%** |
| `IBAN` | 0 | 0 | **0.0%** | 1 | 0 | 0.0% | **0.0%** |
| `NATIONALITE` | 3 | 3 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `NOM` | 22 | 5 | **22.7%** | 1 | 17 | 83.3% | **35.7%** |
| `NOM_COMPLET` | 17 | 17 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `POSTE` | 1 | 1 | **100.0%** | 4 | 0 | 20.0% | **33.3%** |
| `PRENOM` | 18 | 18 | **100.0%** | 10 | 0 | 64.3% | **78.3%** |
| `TELEPHONE` | 1 | 1 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `VILLE` | 4 | 2 | **50.0%** | 20 | 2 | 9.1% | **15.4%** |
| **TOTAL** | **78** | **59** | **75.6%** | **76** | **19** | **43.7%** | **55.4%** |
