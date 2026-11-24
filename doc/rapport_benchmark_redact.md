# Rapport d'Évaluation : Benchmark REDACT (Français)

*Généré le **2026-11-24 22:50:06** — Split `full` (543 documents, 2 configuration(s)).*

## 1. Résultats Globaux (Mode Partial)

| Configuration / Modèle | Précision | Rappel | F1-score | F2-score | Δ Rappel vs Regex | Latence Médiane (P50) | Latence Moyenne | Taux Dégradé |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Regex Baseline** | 89.3% | 13.5% | **23.5%** | 16.3% | Référence | 0.00s | 0.00s | 0.0% (0/543) |
| qwen3-8-27b (Hybrid, reasoning=none) | 47.6% | 75.3% | **58.4%** | 67.5% | **+61.8%** | 7.87s | 9.68s | 0.0% (0/543) |

## 2. Comparaison Multi-Modes (Exact, Partial, Fuzzy)

| Configuration | Exact F1 | Exact F2 | Partial F1 | Partial F2 | Fuzzy F1 | Fuzzy F2 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Regex Baseline | 23.4% | 16.2% | 23.5% | 16.3% | 23.4% | 16.3% |
| qwen3-8-27b (Hybrid, reasoning=none) | 53.7% | 62.1% | 58.4% | 67.5% | 56.6% | 65.5% |

## 3. Pourcentage Détecté et Métriques par Type de PII

### Tableau Comparatif par Type de PII (Mode Partial)

| Type de PII | Attendus (Gold) | % Détecté (Regex Baseline) | % Détecté (qwen3-8-27b (Hybrid, reasoning=none)) | F1 (Regex Baseline) | F1 (qwen3-8-27b (Hybrid, reasoning=none)) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `ADRESSE_IP` | 58 | 69.0% | 69.0% | 71.4% | 71.4% |
| `ADRESSE_POSTALE` | 450 | 0.0% | 98.0% | 0.0% | 85.3% |
| `ASSOCIATION` | 0 | - | - | - | - |
| `AUTRE_IDENTIFIANT` | 0 | - | - | - | - |
| `CARTE_BANCAIRE` | 80 | 5.0% | 5.0% | 9.5% | 9.5% |
| `CARTE_IDENTITE` | 0 | - | - | - | - |
| `COORDONNEES_GPS` | 15 | 73.3% | 73.3% | 84.6% | 84.6% |
| `DATE` | 735 | 0.0% | 88.8% | 0.0% | 42.4% |
| `DATE_NAISSANCE` | 360 | 0.0% | 98.6% | 0.0% | 97.4% |
| `EMAIL` | 869 | 95.6% | 95.6% | 96.2% | 96.2% |
| `ENTREPRISE` | 617 | 0.0% | 90.3% | 0.0% | 31.8% |
| `IBAN` | 0 | - | - | - | - |
| `NATIONALITE` | 164 | 0.0% | 79.9% | 0.0% | 68.2% |
| `NOM` | 2276 | 0.0% | 28.7% | 0.0% | 34.0% |
| `NOM_COMPLET` | 2055 | 0.0% | 97.9% | 0.0% | 98.9% |
| `NUMERO_ETUDIANT` | 0 | - | - | - | - |
| `PASSEPORT` | 81 | 72.8% | 72.8% | 82.5% | 82.5% |
| `PERMIS_CONDUIRE` | 5 | 20.0% | 20.0% | 33.3% | 33.3% |
| `PLAQUE_IMMATRICULATION` | 0 | - | - | - | - |
| `POSTE` | 261 | 0.0% | 87.7% | 0.0% | 45.5% |
| `PRENOM` | 2192 | 0.0% | 83.9% | 0.0% | 71.3% |
| `PSEUDO` | 112 | 0.0% | 74.1% | 0.0% | 35.9% |
| `SECURITE_SOCIALE` | 242 | 56.2% | 56.2% | 71.8% | 71.8% |
| `TELEPHONE` | 548 | 93.4% | 93.4% | 94.9% | 94.9% |
| `VILLE` | 674 | 0.0% | 49.5% | 0.0% | 21.2% |

### Détail des Détections par Type de PII — **Regex Baseline** (Mode Partial)

| Type de PII | Attendus (Gold) | Détectés (TP) | % Détecté (Rappel) | Faux Positifs (FP) | Faux Négatifs (FN) | Précision | F1-Score |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ADRESSE_IP` | 58 | 40 | **69.0%** | 14 | 18 | 74.1% | **71.4%** |
| `ADRESSE_POSTALE` | 450 | 0 | **0.0%** | 0 | 450 | 0.0% | **0.0%** |
| `AUTRE_IDENTIFIANT` | 0 | 0 | **0.0%** | 3 | 0 | 0.0% | **0.0%** |
| `CARTE_BANCAIRE` | 80 | 4 | **5.0%** | 0 | 76 | 100.0% | **9.5%** |
| `CARTE_IDENTITE` | 0 | 0 | **0.0%** | 15 | 0 | 0.0% | **0.0%** |
| `COORDONNEES_GPS` | 15 | 11 | **73.3%** | 0 | 4 | 100.0% | **84.6%** |
| `DATE` | 735 | 0 | **0.0%** | 0 | 735 | 0.0% | **0.0%** |
| `DATE_NAISSANCE` | 360 | 0 | **0.0%** | 0 | 360 | 0.0% | **0.0%** |
| `EMAIL` | 869 | 831 | **95.6%** | 27 | 38 | 96.9% | **96.2%** |
| `ENTREPRISE` | 617 | 0 | **0.0%** | 0 | 617 | 0.0% | **0.0%** |
| `IBAN` | 0 | 0 | **0.0%** | 91 | 0 | 0.0% | **0.0%** |
| `NATIONALITE` | 164 | 0 | **0.0%** | 0 | 164 | 0.0% | **0.0%** |
| `NOM` | 2276 | 0 | **0.0%** | 0 | 2276 | 0.0% | **0.0%** |
| `NOM_COMPLET` | 2055 | 0 | **0.0%** | 0 | 2055 | 0.0% | **0.0%** |
| `NUMERO_ETUDIANT` | 0 | 0 | **0.0%** | 6 | 0 | 0.0% | **0.0%** |
| `PASSEPORT` | 81 | 59 | **72.8%** | 3 | 22 | 95.2% | **82.5%** |
| `PERMIS_CONDUIRE` | 5 | 1 | **20.0%** | 0 | 4 | 100.0% | **33.3%** |
| `PLAQUE_IMMATRICULATION` | 0 | 0 | **0.0%** | 12 | 0 | 0.0% | **0.0%** |
| `POSTE` | 261 | 0 | **0.0%** | 0 | 261 | 0.0% | **0.0%** |
| `PRENOM` | 2192 | 0 | **0.0%** | 0 | 2192 | 0.0% | **0.0%** |
| `PSEUDO` | 112 | 0 | **0.0%** | 0 | 112 | 0.0% | **0.0%** |
| `SECURITE_SOCIALE` | 242 | 136 | **56.2%** | 1 | 106 | 99.3% | **71.8%** |
| `TELEPHONE` | 548 | 512 | **93.4%** | 19 | 36 | 96.4% | **94.9%** |
| `VILLE` | 674 | 0 | **0.0%** | 0 | 674 | 0.0% | **0.0%** |
| **TOTAL** | **11794** | **1594** | **13.5%** | **191** | **10200** | **89.3%** | **23.5%** |

### Détail des Détections par Type de PII — **qwen3-8-27b (Hybrid, reasoning=none)** (Mode Partial)

| Type de PII | Attendus (Gold) | Détectés (TP) | % Détecté (Rappel) | Faux Positifs (FP) | Faux Négatifs (FN) | Précision | F1-Score |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ADRESSE_IP` | 58 | 40 | **69.0%** | 14 | 18 | 74.1% | **71.4%** |
| `ADRESSE_POSTALE` | 450 | 441 | **98.0%** | 143 | 9 | 75.5% | **85.3%** |
| `ASSOCIATION` | 0 | 0 | **0.0%** | 40 | 0 | 0.0% | **0.0%** |
| `AUTRE_IDENTIFIANT` | 0 | 0 | **0.0%** | 298 | 0 | 0.0% | **0.0%** |
| `CARTE_BANCAIRE` | 80 | 4 | **5.0%** | 0 | 76 | 100.0% | **9.5%** |
| `CARTE_IDENTITE` | 0 | 0 | **0.0%** | 15 | 0 | 0.0% | **0.0%** |
| `COORDONNEES_GPS` | 15 | 11 | **73.3%** | 0 | 4 | 100.0% | **84.6%** |
| `DATE` | 735 | 653 | **88.8%** | 1689 | 82 | 27.9% | **42.4%** |
| `DATE_NAISSANCE` | 360 | 355 | **98.6%** | 14 | 5 | 96.2% | **97.4%** |
| `EMAIL` | 869 | 831 | **95.6%** | 27 | 38 | 96.9% | **96.2%** |
| `ENTREPRISE` | 617 | 557 | **90.3%** | 2330 | 60 | 19.3% | **31.8%** |
| `IBAN` | 0 | 0 | **0.0%** | 91 | 0 | 0.0% | **0.0%** |
| `NATIONALITE` | 164 | 131 | **79.9%** | 89 | 33 | 59.6% | **68.2%** |
| `NOM` | 2276 | 653 | **28.7%** | 916 | 1623 | 41.6% | **34.0%** |
| `NOM_COMPLET` | 2055 | 2012 | **97.9%** | 0 | 43 | 100.0% | **98.9%** |
| `NUMERO_ETUDIANT` | 0 | 0 | **0.0%** | 6 | 0 | 0.0% | **0.0%** |
| `PASSEPORT` | 81 | 59 | **72.8%** | 3 | 22 | 95.2% | **82.5%** |
| `PERMIS_CONDUIRE` | 5 | 1 | **20.0%** | 0 | 4 | 100.0% | **33.3%** |
| `PLAQUE_IMMATRICULATION` | 0 | 0 | **0.0%** | 12 | 0 | 0.0% | **0.0%** |
| `POSTE` | 261 | 229 | **87.7%** | 517 | 32 | 30.7% | **45.5%** |
| `PRENOM` | 2192 | 1839 | **83.9%** | 1128 | 353 | 62.0% | **71.3%** |
| `PSEUDO` | 112 | 83 | **74.1%** | 268 | 29 | 23.6% | **35.9%** |
| `SECURITE_SOCIALE` | 242 | 136 | **56.2%** | 1 | 106 | 99.3% | **71.8%** |
| `TELEPHONE` | 548 | 512 | **93.4%** | 19 | 36 | 96.4% | **94.9%** |
| `VILLE` | 674 | 334 | **49.5%** | 2144 | 340 | 13.5% | **21.2%** |
| **TOTAL** | **11794** | **8881** | **75.3%** | **9764** | **2913** | **47.6%** | **58.4%** |
