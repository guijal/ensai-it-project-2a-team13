# Rapport d'Évaluation : Benchmark REDACT (Français)

*Généré automatiquement le **2026-11-04 10:01:15** par Anonymia Benchmark Suite.*

## 1. Contexte de l'Évaluation

| Paramètre | Valeur |
| :--- | :--- |
| **Jeu de données** | REDACT FR (Split: `sample`) |
| **Documents évalués** | 40 |
| **Filtre disclosed** | `Non (toutes entités)` |
| **Contexte max alloué** | 8 192 tokens (8k) |
| **Timeout max autorisé** | Jusqu'à 600s (10 minutes) |
| **Nombre de configurations testées** | 1 |

## 2. Résultats Globaux (Mode Partial)

| Configuration / Modèle | Précision | Rappel | F1-score | F2-score | Δ Rappel vs Regex | Latence Médiane (P50) | Latence Moyenne | Taux Dégradé |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Regex Baseline** | 69.3% | 8.1% | **14.4%** | 9.8% | Référence | 0.00s | 0.00s | 0.0% (0/40) |

## 3. Comparaison Multi-Modes (Exact, Partial, Fuzzy)

| Configuration | Exact F1 | Exact F2 | Partial F1 | Partial F2 | Fuzzy F1 | Fuzzy F2 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Regex Baseline | 14.4% | 9.8% | 14.4% | 9.8% | 14.4% | 9.8% |

## 4. Pourcentage Détecté et Métriques par Type de PII

### Détail des Détections par Type de PII (Mode Partial)

| Type de PII | Attendus (Gold) | Détectés (TP) | % Détecté (Rappel) | Faux Positifs (FP) | Faux Négatifs (FN) | Précision | F1-Score |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ADRESSE_IP` | 1 | 0 | **0.0%** | 6 | 1 | 0.0% | **0.0%** |
| `ADRESSE_POSTALE` | 19 | 0 | **0.0%** | 0 | 19 | 0.0% | **0.0%** |
| `CARTE_BANCAIRE` | 2 | 0 | **0.0%** | 0 | 2 | 0.0% | **0.0%** |
| `COORDONNEES_GPS` | 0 | 0 | **0.0%** | 12 | 0 | 0.0% | **0.0%** |
| `DATE` | 41 | 0 | **0.0%** | 0 | 41 | 0.0% | **0.0%** |
| `DATE_NAISSANCE` | 26 | 0 | **0.0%** | 0 | 26 | 0.0% | **0.0%** |
| `EMAIL` | 38 | 34 | **89.5%** | 4 | 4 | 89.5% | **89.5%** |
| `ENTREPRISE` | 52 | 0 | **0.0%** | 0 | 52 | 0.0% | **0.0%** |
| `IBAN` | 0 | 0 | **0.0%** | 3 | 0 | 0.0% | **0.0%** |
| `NATIONALITE` | 6 | 0 | **0.0%** | 0 | 6 | 0.0% | **0.0%** |
| `NOM` | 158 | 0 | **0.0%** | 0 | 158 | 0.0% | **0.0%** |
| `NOM_COMPLET` | 155 | 0 | **0.0%** | 0 | 155 | 0.0% | **0.0%** |
| `PASSEPORT` | 2 | 1 | **50.0%** | 0 | 1 | 100.0% | **66.7%** |
| `PLAQUE_IMMATRICULATION` | 0 | 0 | **0.0%** | 2 | 0 | 0.0% | **0.0%** |
| `POSTE` | 18 | 0 | **0.0%** | 0 | 18 | 0.0% | **0.0%** |
| `PRENOM` | 153 | 0 | **0.0%** | 0 | 153 | 0.0% | **0.0%** |
| `PSEUDO` | 4 | 0 | **0.0%** | 0 | 4 | 0.0% | **0.0%** |
| `SECURITE_SOCIALE` | 9 | 5 | **55.6%** | 0 | 4 | 100.0% | **71.4%** |
| `TELEPHONE` | 22 | 21 | **95.5%** | 0 | 1 | 100.0% | **97.7%** |
| `VILLE` | 51 | 0 | **0.0%** | 0 | 51 | 0.0% | **0.0%** |
| **TOTAL** | **757** | **61** | **8.1%** | **27** | **696** | **69.3%** | **14.4%** |
