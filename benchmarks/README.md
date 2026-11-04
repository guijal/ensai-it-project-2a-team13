# Suite de Benchmarks PII — Projet Anonymia

Ce module regroupe les deux benchmarks d'évaluation de l'anonymisation et de la détection de données personnelles (PII) d'**Anonymia** :
1. **Le Corpus Enseignant (68 documents courts)** : corpus de cas d'usage réels ENSAI (emails, formulaires, CV, courriers, fiches de paie). **Recommandé en local** pour les modèles légers (2B-3B) en raison de sa taille contenue (~863 caractères par document).
2. **Le Benchmark REDACT (FR)** : benchmark standard international de l'état de l'art (*Robust Evaluation of Detection and Anonymization of Critical Text*, EMNLP 2026, arXiv 2606.19881) sur 543 documents longs synthétiques.

---

## 1. Démarrage Rapide : Commande Unique Simplifiée

Pour lancer n'importe quel benchmark avec une interface conviviale :

```bash
uv run --project backend python -m benchmarks
```

### Fonctionnement interactif :
1. **Choix du benchmark** : `1` pour le Corpus Enseignant (recommandé en local), `2` pour REDACT, ou `3` pour les deux.
2. **Choix de la méthode** : `1` pour Regex seul (instantané), `2` pour Hybride (Regex + LLM).
3. **Sélection du modèle LLM** : le script détecte vos modèles Ollama locaux installés (`qwen3.5:2b`, `ibm/granite4.2:3b`, etc.) et affiche le modèle actuellement mémorisé.
4. **Persistance automatique dans `.env`** : dès que vous choisissez un modèle, il est automatiquement enregistré dans la variable `LLM_MODEL` de votre fichier `.env`. Aux lancements suivants, ce modèle est directement réutilisé sans devoir le ressaisir.

---

## 2. Exécution Directe en Ligne de Commande (One-liners)

Pour les scripts, l'automatisation ou les tests rapides sans interaction :

```bash
# 1. Évaluer le Corpus Enseignant (68 documents courts) avec le modèle mémorisé dans .env :
uv run --project backend python -m benchmarks --benchmark prof

# 2. Évaluer en mode Regex seul (haute vitesse, < 1s) :
uv run --project backend python -m benchmarks --benchmark prof --method regex

# 3. Changer de modèle LLM, l'enregistrer dans .env et exécuter le benchmark :
uv run --project backend python -m benchmarks --benchmark prof --model ibm/granite4.2:3b

# 4. Évaluer le benchmark REDACT (sample de 40 documents FR) :
uv run --project backend python -m benchmarks --benchmark redact --split sample

# 5. Tester rapidement sur un échantillon restreint (ex: 5 documents) :
uv run --project backend python -m benchmarks --benchmark prof --limit 5
```

---

## 3. Rapports Markdown Automatiques dans `doc/`

À chaque fin d'exécution de benchmark, un rapport synthétique clair et documenté au format Markdown est automatiquement généré à la racine du projet dans le dossier `doc/` :

* **[doc/rapport_benchmark_prof.md](file:///c:/Users/guilh/Documents/ENSAI/2A/ensai-it-project-2a-team13/doc/rapport_benchmark_prof.md)** : Rapport pour le Corpus Enseignant, incluant :
  - Résultats comparatifs globaux (Précision, Rappel, F1, F2).
  - Ventilation par Cercle de sensibilité (Cercle 1 obligatoire, Cercle 2, Cercle 3).
  - Analyse de pureté sur les documents négatifs de contrôle (taux de faux positifs).
  - Mesure de résistance aux attaques par injection de prompt (adversarial).
* **[doc/rapport_benchmark_redact.md](file:///c:/Users/guilh/Documents/ENSAI/2A/ensai-it-project-2a-team13/doc/rapport_benchmark_redact.md)** : Rapport pour REDACT, incluant :
  - Tableau comparatif multi-modèles (Exact, Partial, Fuzzy).
  - Détail par type d'entité PII.
  - Synthèse qualité/vitesse et recommandations matérielles.

Des exports JSON bruts horodatés sont également conservés dans `benchmarks/reports/`.

---

## 4. Comparatif des Deux Corpus

| Critère | Corpus Enseignant (`prof`) | Benchmark REDACT (`redact`) |
| :--- | :--- | :--- |
| **Nombre de documents** | 68 documents réels | 543 documents FR synthétiques (sample: 40) |
| **Taille moyenne par document** | **~863 caractères** (69 octets à 6,3 Ko) | ~4 000 à 15 000 caractères |
| **Usage recommandé** | **Idéal pour l'inférence locale** (CPU/GPU léger) | Tests approfondis / Serveur GPU (SSPCloud) |
| **Organisation** | 3 Cercles de sensibilité (1: strict, 2, 3) | 51 types d'entités REDACT |
| **Tests spécialisés** | Documents sans PII (pureté) + Attaques d'injection | Métriques standard PII (F1, F2) |
| **Types exclusifs couverts** | `IBAN`, `NUMERO_ETUDIANT`, `CARTE_IDENTITE`, `PLAQUE_IMMATRICULATION` | Standard international généraliste |

---

## 5. Gestion de la Volumétrie et Modèles Locaux

* Pour préserver la stabilité système lors de l'exécution avec des modèles locaux, la fenêtre de contexte maximale est fixée à **8 192 tokens (8k)** et le timeout maximal par document à **10 minutes (600s)**.
* Si un document excède ces limites physiques (volumétrie excessive ou réflexion prolongée), le système affiche un message d'alerte explicite :
  > *« Réponse tronquée : le document est probablement trop volumineux pour ce modèle local »*
  et bascule automatiquement en mode dégradé (Regex seul) pour ce document sans bloquer l'ensemble du run.

---

## 6. Structure des Fichiers

```text
benchmarks/
├── __main__.py               # Point d'entrée unique (CLI & menu interactif)
├── env_helper.py             # Persistance automatique des variables dans .env
├── markdown_reporter.py      # Générateur de rapports Markdown dans doc/
├── run_prof_benchmark.py     # Moteur d'évaluation du Corpus Enseignant
├── run_redact_benchmark.py   # Moteur d'évaluation REDACT
├── scorer.py                 # Calculateur de métriques pivot (Exact, Partial, Fuzzy)
├── adapters/
│   ├── base_adapter.py       # Classes pivots BenchmarkDocument et BenchmarkEntity
│   ├── prof_adapter.py       # Adaptateur du Corpus Enseignant
│   └── redact_adapter.py     # Adaptateur REDACT
├── config/
│   ├── prof_mapping.yaml     # Alignement des types du corpus enseignant
│   └── redact_mapping.yaml   # Alignement des 51 types REDACT
├── tests/                    # Tests unitaires des benchmarks
└── reports/                  # Rapports JSON bruts générés (ignorés par Git)
```
