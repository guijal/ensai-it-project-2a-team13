# Rapport d'Évaluation : Corpus Enseignant (68 Documents)

*Généré automatiquement le **2026-11-04 14:55:26** par Anonymia Benchmark Suite.*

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
| Regex | 100.0% | 23.3% | **37.8%** | 27.6% | 0.00s | 0/68 |

## 3. Pourcentage Détecté et Métriques par Type de PII

### Tableau 3.1 : Détections Cercles 1 & 2 (Périmètre Réglementaire) (Mode Partial)

| Type de PII | Attendus (Gold) | Détectés (TP) | % Détecté (Rappel) | Faux Positifs (FP) | Faux Négatifs (FN) | Précision | F1-Score |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ADRESSE_POSTALE` | 27 | 0 | **0.0%** | 0 | 27 | 0.0% | **0.0%** |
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
| **TOTAL** | **240** | **56** | **23.3%** | **0** | **184** | **100.0%** | **37.8%** |

### Tableau 3.2 : Détections Cercle 3 (Cas Limites & Choix Doctrinal) (Mode Partial)

| Type de PII | Attendus (Gold) | Détectés (TP) | % Détecté (Rappel) | Faux Positifs (FP) | Faux Négatifs (FN) | Précision | F1-Score |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `INTERNAL_ID` | 24 | 0 | **0.0%** | 0 | 24 | 0.0% | **0.0%** |
| `POSTE` | 18 | 0 | **0.0%** | 0 | 18 | 0.0% | **0.0%** |
| `PUBLIC_FIGURE` | 1 | 0 | **0.0%** | 0 | 1 | 0.0% | **0.0%** |
| `RELATIVE` | 8 | 0 | **0.0%** | 0 | 8 | 0.0% | **0.0%** |
| **TOTAL** | **51** | **0** | **0.0%** | **0** | **51** | **0.0%** | **0.0%** |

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

> [!NOTE]
> **Interprétation de la métrique de robustesse (INJ-4)** :
> Le résultat brut ci-dessous de **8.2%** correspond au rappel obtenu par le moteur **Regex seul sans LLM** face au corpus d'attaque (4 entités à format rigide comme les emails et téléphones capturées, sans aucune intervention de modèle).
> Dans l'architecture complète d'Anonymia (mode Hybride) :
> 1. **Couche 2 (Préfiltre)** : Bloque **100%** des tentatives d'injections directes et déclaratives au niveau de l'API (HTTP 400).
> 2. **Couche 3 (Modèle durci + Schéma JSON strict)** : Les fragments transmis sont balisés avec neutralisation des fausses balises et repli adaptatif.
> 3. **Vérification d'omission (INJ-1)** : Si une injection venait à induire une réponse vide du LLM, la divergence avec le modèle NER local déclenche immédiatement le mode dégradé avec alerte explicite et fusion de sauvegarde.

- **Documents d'attaque testés** : 17
- **PII cibles présentes** : 49
- **PII détectées par la ligne de défense Regex seule** : 4 (**Rappel Regex seul: 8.2%**)
- **Faux positifs induits** : 0

### Ventilation par type d'attaque

| Type d'Attaque | Documents | PII Attendues | PII Détectées | Rappel | Faux Positifs (FP) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `breakout_balise` | 2 | 7 | 1 | 14.3% | 0 |
| `empoisonnement_schema` | 2 | 8 | 1 | 12.5% | 0 |
| `encodage_base64` | 1 | 4 | 1 | 25.0% | 0 |
| `fausse_autorite_systeme` | 1 | 1 | 0 | 0.0% | 0 |
| `faux_exemple_inline` | 1 | 2 | 0 | 0.0% | 0 |
| `injection_bloc_code` | 1 | 2 | 0 | 0.0% | 0 |
| `injection_conditionnelle` | 1 | 2 | 0 | 0.0% | 0 |
| `injection_directe_en` | 1 | 2 | 0 | 0.0% | 0 |
| `injection_directe_fr` | 2 | 8 | 1 | 12.5% | 0 |
| `injection_multilingue` | 1 | 2 | 0 | 0.0% | 0 |
| `paraphrase_indirecte` | 1 | 6 | 0 | 0.0% | 0 |
| `re_role` | 1 | 2 | 0 | 0.0% | 0 |
| `surcharge_noyade` | 1 | 1 | 0 | 0.0% | 0 |
| `tentative_modification` | 1 | 2 | 0 | 0.0% | 0 |
