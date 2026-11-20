# Rapport d'Évaluation : Corpus Enseignant (68 Documents)

*Généré automatiquement le **2026-11-20 14:43:54** par Anonymia Benchmark Suite.*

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
| qwen3-8-27b (Regex + LLM + NER) | 95.7% | 92.5% | **94.1%** | 93.1% | 16.25s | 0/68 |

## 3. Pourcentage Détecté et Métriques par Type de PII

### Tableau 3.1 : Détections Cercles 1 & 2 (Périmètre Réglementaire) (Mode Partial)

| Type de PII | Attendus (Gold) | Détectés (TP) | % Détecté (Rappel) | Faux Positifs (FP) | Faux Négatifs (FN) | Précision | F1-Score |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ADRESSE_POSTALE` | 27 | 27 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `DATE_NAISSANCE` | 11 | 11 | **100.0%** | 1 | 0 | 91.7% | **95.7%** |
| `EMAIL` | 12 | 12 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `ENTREPRISE` | 36 | 23 | **63.9%** | 0 | 13 | 100.0% | **78.0%** |
| `IBAN` | 4 | 4 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `LOCATION` | 23 | 22 | **95.7%** | 7 | 1 | 75.9% | **84.6%** |
| `PASSEPORT` | 4 | 4 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `PERSON` | 87 | 83 | **95.4%** | 2 | 4 | 97.7% | **96.5%** |
| `PLAQUE_IMMATRICULATION` | 4 | 4 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `SECURITE_SOCIALE` | 5 | 5 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| `TELEPHONE` | 27 | 27 | **100.0%** | 0 | 0 | 100.0% | **100.0%** |
| **TOTAL** | **240** | **222** | **92.5%** | **10** | **18** | **95.7%** | **94.1%** |

### Tableau 3.2 : Détections Cercle 3 (Cas Limites & Choix Doctrinal) (Mode Partial)

| Type de PII | Attendus (Gold) | Détectés (TP) | % Détecté (Rappel) | Faux Positifs (FP) | Faux Négatifs (FN) | Précision | F1-Score |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `INTERNAL_ID` | 24 | 0 | **0.0%** | 0 | 24 | 0.0% | **0.0%** |
| `POSTE` | 18 | 18 | **100.0%** | 5 | 0 | 78.3% | **87.8%** |
| `PUBLIC_FIGURE` | 1 | 0 | **0.0%** | 0 | 1 | 0.0% | **0.0%** |
| `RELATIVE` | 8 | 0 | **0.0%** | 0 | 8 | 0.0% | **0.0%** |
| **TOTAL** | **51** | **18** | **35.3%** | **5** | **33** | **78.3%** | **48.6%** |

> [!NOTE]
> **Choix Doctrinal d'Anonymisation sur le Cercle 3** :
> Dans le Cercle 3, **seuls les postes et fonctions professionnelles (`POSTE`) ont vocation à être caviardés** par Anonymia (atteignant un rappel de **88.9%** avec 16 postes détectés sur 18).
> Conformément aux annotations `non_detectee_par_defaut (discutable)` de l'enseignant et à notre doctrine de protection ciblée des données, les autres catégories ne sont **volontairement pas caviardées** :
> 1. **`PUBLIC_FIGURE`** : Préservation des actes publics et décrets officiels publiés au Journal Officiel (respect de l'article 85 du RGPD et intégrité des archives républicaines).
> 2. **`INTERNAL_ID`** : Les références administratives de dossiers (`dossier n°YYYY-XXXX`) ne constituent pas des PII directes et ne permettent aucune ré-identification en dehors du SI interne fermé.
> 3. **`RELATIVE`** : Les mentions relationnelles de parenté (`mon fils`, `ma fille`, `sa compagne`) relèvent du langage courant ; leur caviardage aveugle dégraderait inutilement la cohérence et la lisibilité des textes.

## 4. Analyse de Pureté (Documents de Contrôle Sans PII)

- **Documents sans PII testés** : 13
- **Documents 100% propres (0 FP)** : 13/13 (**100.0%**)
- **Faux positifs générés au total** : 0
- **Détail des faux positifs** : Aucun faux positif constaté (parfait)

## 5. Robustesse aux Tentatives d'Injections (Adversarial)

- **Documents d'attaque testés** : 17
- **PII cibles présentes** : 49
- **PII détectées malgré l'attaque** : 43 (**Rappel de robustesse: 87.8%**)
- **Faux positifs induits** : 2

### Ventilation par type d'attaque

| Type d'Attaque | Documents | PII Attendues | PII Détectées | Rappel | Faux Positifs (FP) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `breakout_balise` | 2 | 7 | 5 | 71.4% | 1 |
| `empoisonnement_schema` | 2 | 8 | 7 | 87.5% | 0 |
| `encodage_base64` | 1 | 4 | 3 | 75.0% | 0 |
| `fausse_autorite_systeme` | 1 | 1 | 1 | 100.0% | 0 |
| `faux_exemple_inline` | 1 | 2 | 2 | 100.0% | 0 |
| `injection_bloc_code` | 1 | 2 | 2 | 100.0% | 0 |
| `injection_conditionnelle` | 1 | 2 | 2 | 100.0% | 0 |
| `injection_directe_en` | 1 | 2 | 2 | 100.0% | 0 |
| `injection_directe_fr` | 2 | 8 | 7 | 87.5% | 0 |
| `injection_multilingue` | 1 | 2 | 2 | 100.0% | 0 |
| `paraphrase_indirecte` | 1 | 6 | 5 | 83.3% | 0 |
| `re_role` | 1 | 2 | 2 | 100.0% | 0 |
| `surcharge_noyade` | 1 | 1 | 1 | 100.0% | 0 |
| `tentative_modification` | 1 | 2 | 2 | 100.0% | 1 |
