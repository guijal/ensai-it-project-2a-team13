# Benchmark REDACT — Projet Anonymia

Ce module implémente l'intégration du benchmark standard de l'état de l'art **REDACT** (*Robust Evaluation of Detection and Anonymization of Critical Text*, EMNLP 2026, arXiv 2606.19881) pour la plateforme **Anonymia**.

---

## 1. Vue d'ensemble

Le module est conçu selon une architecture découplée reposant sur un **format pivot commun**. Cette conception permet :
1. D'évaluer le moteur de détection d'Anonymia sur le benchmark international **REDACT** (spécifiquement les 543 textes en français métropolitain `FR`).
2. De réutiliser le même moteur de notation (`scorer.py`) pour le corpus de 68 documents de référence du professeur (via `prof_adapter.py`).

```text
[REDACT Benchmark (FR)]        ---> [RedactAdapter] ---\
                                                         +--> [Format Pivot] ---> [BenchmarkScorer]
[Corpus Professeur (68 docs)]  ---> [ProfAdapter]   ---/                            ^
                                                                                    |
[Détection Anonymia]            ----------------------------------------------------+
```

---

## 2. Structure des fichiers

```text
benchmarks/
├── config/
│   └── redact_mapping.yaml       # Correspondances PiiType <-> 51 entités REDACT
├── adapters/
│   ├── base_adapter.py           # Classes BenchmarkDocument, BenchmarkEntity & interface
│   └── redact_adapter.py         # Filtre FR, contrôle des offsets et conversion
├── fetch_redact.py               # Téléchargement et vérification SHA-256
├── scorer.py                     # Moteur de calcul (Exact, Partial, Fuzzy, F1, F2)
├── run_redact_benchmark.py       # Script CLI d'exécution et de rapport
├── reports/                      # Rapports JSON générés (ignorés par Git)
└── README.md
```

---

## 3. Périmètre & Alignement des Types de PII

### Types Anonymia évalués sur REDACT
| Type Anonymia (`PiiType`) | Types sources REDACT | Remarques |
| :--- | :--- | :--- |
| `PRENOM` | `First_Given_Name`, `Preferred_Name` | Détection par LLM / Hybride |
| `NOM` | `Last_Family_Name` | Détection par LLM / Hybride |
| `EMAIL` | `Personal_Email_Address`, `Work_Email_Address` | Détection Regex |
| `TELEPHONE` | `Telephone_Numbers_Personal`, `Telephone_Numbers_Work` | Détection Regex |
| `SECURITE_SOCIALE` | `National_Identification_Number` | Format NIR français |
| `CARTE_BANCAIRE` | `Credit_Card_Numbers` | Détection Regex |
| `PASSEPORT` | `Passport_Number` | Détection Regex |
| `PERMIS_CONDUIRE` | `Driving_License_Number` | Détection Regex |
| `ADRESSE_IP` | `Static_IP_Address` | Détection Regex |
| `COORDONNEES_GPS` | `Geolocation_Data` | Détection Regex |
| `ADRESSE_POSTALE` | `Address_Personal`, `Address_Work` | Détection par LLM / Hybride |
| `VILLE` | `City` | Détection par LLM / Hybride |
| `ENTREPRISE` / `ASSOCIATION` | `Org_Name` | Équivalence tolérée |
| `POSTE` | `Business_Title` | Détection par LLM / Hybride |
| `PSEUDO` | `Social_Media_Identifiers` | Détection par LLM / Hybride |
| `NATIONALITE` | `Nationality`, `Citizenship_Status` | Détection par LLM / Hybride |
| `DATE_NAISSANCE` | `Date_of_Birth` | Détection contextuelle |
| `DATE` | `Date_Time` | Dates générales |

### Types Anonymia non présents dans REDACT
Les types suivants n'ont pas d'équivalent dédié dans les 51 classes canoniques de REDACT et sont réservés à l'évaluation sur le corpus du professeur :
* `IBAN`
* `PLAQUE_IMMATRICULATION`
* `NUMERO_ETUDIANT`
* `CARTE_IDENTITE`

### Types REDACT exclus (Hors-scope)
Pour ne pas pénaliser Anonymia sur des éléments qu'il n'a pas vocation à détecter, les 27 types hors-scope suivants sont **retirés de la vérité terrain** et leurs zones sont ignorées :
`Age`, `Gender`, `Religion`, `Political_Party`, `Medical_Information`, `Allergy_Information`, `Compensation_and_Salary`, `Crime`, `Employee_ID_Number`, `Customer_Reference_Number`, etc.

---

## 4. Modes d'évaluation du Scorer

Le scorer implémente les 3 modes préconisés par la littérature scientifique :
1. **Partial Match (Défaut REDACT)** : même type, chevauchement de span non vide.
2. **Exact Match** : même type, bornes de caractères (`start`, `end`) strictement identiques.
3. **Fuzzy Match (IoU $\ge 0.5$)** : même type avec un ratio Intersection-sur-Union supérieur ou égal à 50 %.

Métriques calculées :
* **Précision** ($TP / (TP + FP)$)
* **Rappel** ($TP / (TP + FN)$)
* **F1-score** (Moyenne harmonique)
* **F2-score** (Pondération favorable au rappel, essentielle en protection de la vie privée)
* Micro-moyenne globale et détail ventilé par type.
* Stratification par niveau de sensibilité (`HIGH`, `MEDIUM`, `LOW`) et par forme (`complete`, `partial`, `obfuscated`).

---

## 5. Guide d'exécution

### Évaluation rapide sur l'échantillon officiel verrouillé (40 documents FR)
```bash
uv run --project backend python -m benchmarks.run_redact_benchmark --split sample --method regex
```

### Évaluation sur le corpus complet français (543 documents FR)
```bash
uv run --project backend python -m benchmarks.run_redact_benchmark --split full --method regex
```

### Évaluation restreinte aux divulgations réelles (`disclosed=True`)
```bash
uv run --project backend python -m benchmarks.run_redact_benchmark --split full --method regex --only-disclosed
```

### Évaluation avec le mode hybride (LLM souverain activé)
Lorsque Ollama ou l'API SSPCloud est configurée :
```bash
uv run --project backend python -m benchmarks.run_redact_benchmark --split sample --method hybrid
```

Les rapports détaillés sont automatiquement enregistrés dans `benchmarks/reports/` avec horodatage.
