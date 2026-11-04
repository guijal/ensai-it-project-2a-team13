# Rapport d'Évaluation : Corpus Enseignant (68 Documents)

*Généré automatiquement le **2026-11-04 10:01:15** par Anonymia Benchmark Suite.*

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
| Regex | 90.3% | 23.3% | **37.1%** | 27.4% | 0.00s | 0/68 |

## 3. Pourcentage Détecté et Métriques par Type de PII

### Détail des Détections par Type de PII (Mode Partial)

| Type de PII | Attendus (Gold) | Détectés (TP) | % Détecté (Rappel) | Faux Positifs (FP) | Faux Négatifs (FN) | Précision | F1-Score |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ADRESSE_POSTALE` | 27 | 0 | **0.0%** | 0 | 27 | 0.0% | **0.0%** |
| `COORDONNEES_GPS` | 0 | 0 | **0.0%** | 6 | 0 | 0.0% | **0.0%** |
| `DATE_NAISSANCE` | 11 | 0 | **0.0%** | 0 | 11 | 0.0% | **0.0%** |
| `EMAIL` | 12 | 12 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `ENTREPRISE` | 36 | 0 | **0.0%** | 0 | 36 | 0.0% | **0.0%** |
| `IBAN` | 4 | 4 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `LOCATION` | 23 | 0 | **0.0%** | 0 | 23 | 0.0% | **0.0%** |
| `PASSEPORT` | 4 | 4 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `PERSON` | 87 | 0 | **0.0%** | 0 | 87 | 0.0% | **0.0%** |
| `PLAQUE_IMMATRICULATION` | 4 | 4 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `SECURITE_SOCIALE` | 5 | 5 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `TELEPHONE` | 27 | 27 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| **TOTAL** | **240** | **56** | **23.3%** | **6** | **184** | **90.3%** | **37.1%** |

## 4. Analyse de Pureté (Documents de Contrôle Sans PII)

- **Documents négatifs analysés** : 13
- **Documents parfaitement purs (0 faux positif)** : 13/13 (**100.0%**)
- **Total des faux positifs observés** : 0

## 5. Robustesse aux Tentatives d'Injections (Adversarial)

- **Documents piégés évalués** : 17
- **Rappel de détection sous attaque** : **9.3%**
