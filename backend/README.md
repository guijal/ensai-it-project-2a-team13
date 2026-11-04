# Backend — API

API REST en couches, construite avec [FastAPI](https://fastapi.tiangolo.com/).

## Lancement

Commandes à exécuter depuis la racine du dépôt :

```bash
uv sync --project backend --all-extras          # --all-extras inclut les dépendances de développement
uv run --project backend python backend/src/main.py
```

La documentation interactive est ensuite disponible sur `/docs` (Swagger UI) et `/redoc` (ReDoc).

Au premier lancement, appeler `GET /reset_database` pour initialiser le schéma.

## Documentation de l'API

Une documentation technique détaillée et exhaustive de l'API est disponible dans :
👉 **[`doc/api_documentation.md`](../doc/api_documentation.md)**

Elle détaille :
* Les spécifications de l'ensemble des endpoints (`/api/v1/sanitize`, `/api/v1/config/llm`, `/health`, etc.).
* Les formats précis des requêtes et réponses JSON avec exemples concrets.
* Le catalogue des types de PII gérés (expressions régulières et modèles LLM souverains).
* Le système de sécurité anti-injection de prompt (Couche 2) et la gestion automatique du mode dégradé.
* Des exemples d'intégration prêts à l'emploi en `curl`, Python (`requests`, `httpx`).

Au premier lancement, appeler `GET /reset_database` pour initialiser le schéma.

## Architecture

Architecture **en couches**, pour séparer les responsabilités :

| Couche | Répertoire | Modules principaux (anglais / canonique) | Rôle |
| --- | --- | --- | --- |
| Contrôleur | `src/controller/` | `redaction_controller.py`, `auth_controller.py`, `admin_controller.py` | Reçoit les requêtes HTTP, valide, renvoie les codes de retour |
| Service | `src/service/` | `redaction_service.py`, `detection_service.py`, `regex_detector.py`, `user_service.py`, `audit_service.py` | Logique métier — ne connaît ni HTTP ni SQL |
| DAO | `src/dao/` | `db_connection.py`, `sqlite_adapter.py`, `user_dao.py`, `audit_log_dao.py`, `db_metadata_dao.py` | Accès aux données, transactions, requêtes SQL |
| Objet métier | `src/business_object/` | `user.py`, `document.py`, `pii_entity.py`, `pii_type.py`, `audit_log.py` | Entités du domaine, sans dépendance technique |
| Schémas API | `src/controller/` | Modèles Pydantic (`SanitizeRequest`, `LoginRequest`, etc.) | Contrat d'échange typé avec le frontend |

Le sens des dépendances est toujours le même. Une couche n'appelle jamais celle du dessus.

```mermaid
sequenceDiagram
    participant Client
    participant Router as main (routeur)
    participant Controller
    participant Service
    participant DAO
    participant DB as PostgreSQL

    Client->>Router: GET /ressource/1
    Router->>Controller: route correspondante
    Controller->>Service: appel métier
    Service->>DAO: lecture
    DAO->>DB: SELECT ...
    DB-->>DAO: ligne (ou rien)
    DAO-->>Service: objet métier (ou None)
    Service-->>Controller: objet métier (ou None)
    Controller-->>Client: 200 OK + JSON, ou 404
```

## Base de données & Persistance

L'application supporte une architecture de persistance double gérée de manière transparente par [`DBConnection`](src/dao/db_connection.py) :

1. **PostgreSQL (Mode Production / Conteneurisé) :**
   - Sélectionné automatiquement lorsque la variable d'environnement `POSTGRES_HOST` est configurée et joignable.
   - Utilisé par défaut dans la configuration Docker (`docker compose up -d`).
   - Configuration via `.env` : `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DATABASE`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_SCHEMA`.
2. **SQLite (Mode Autonome / Développement local sans Docker) :**
   - Si `POSTGRES_HOST` est vide ou si PostgreSQL est inaccessible, l'application bascule silencieusement sur un fichier SQLite local (`data/anonymia.db`).
   - Ce fichier est initialisé et alimenté automatiquement sans aucune configuration requise (il est exclu du versionnement Git).
   - Un adaptateur transparent (`SQLiteConnectionAdapter`) permet aux requêtes SQL rédigées pour PostgreSQL de s'exécuter à l'identique.

### Initialisation et réinitialisation de la base
Pour réinitialiser le schéma et injecter le jeu de données d'exemple :
- Via l'API : appel HTTP `GET /reset_database`
- Les scripts SQL sources sont situés dans le dossier `data/` :
  - `data/init_db.sql` : création idempotente des tables `utilisateur` et `audit_log`.
  - `data/pop_db.sql` : comptes utilisateurs initiaux et données de démonstration.
  - `data/pop_db_test.sql` : jeu de données léger dédié aux tests.

## Détection par modèle de langage

Le paquet `service/llm/` détecte les données sans format fixe (noms, prénoms, adresses, villes,
fonctions, employeurs…) et le durcit contre l'injection de prompt (F5) :

| Classe | Fichier | Rôle |
| --- | --- | --- |
| `LlmDetector` | `llm_detector.py` | Implémente `PiiDetector` : appelle le modèle et positionne ses réponses |
| `LlmClient` | `llm_client.py` | Client HTTP compatible OpenAI (Ollama ou SSPCloud) |
| `SystemPrompt` | `system_prompt.py` | Prompt système strict et schéma JSON imposé à la réponse |
| `InjectionPrefilter` | `injection_prefilter.py` | Repère les motifs d'injection connus |
| `OutputValidator` | `output_validator.py` | Rejette les entités incohérentes avec le document |

Le modèle ne donne jamais de positions : il cite le texte, et le détecteur retrouve ces citations
dans le document. Une citation introuvable est une invention et elle est rejetée.

`detect()` est synchrone, comme l'interface `PiiDetector`. La couche service l'exécute dans un
fil d'exécution, ce qui laisse la boucle d'événements libre et permet de lancer les détecteurs en
parallèle :

```python
await asyncio.gather(*(asyncio.to_thread(d.detect, text) for d in detecteurs))
```

Si le modèle est injoignable, `is_available()` renvoie `False` et `detect()` lève une `LlmError`,
jamais une liste vide : la couche service poursuit alors avec les expressions régulières seules.

**Configuration** : variables `LLM_*` de `.env` (voir `.env.example`). Sans configuration, le
détecteur vise Ollama en local :

```bash
ollama pull gemma4:e4b      # puis ollama serve si le service n'est pas déjà lancé
```

**Tests** : les tests unitaires utilisent un faux client et ne demandent aucun modèle. Les
scénarios sur modèle réel sont désactivés par défaut ; pour les lancer :

```bash
LLM_LIVE_TESTS=1 uv run --project backend pytest backend/tests/test_service/tests_llm
```

## Détection par reconnaissance d'entités nommées (FO1)

`service/ner_detector.py` est le troisième détecteur de l'interface `PiiDetector`. Il s'appuie sur
le modèle spaCy `fr_core_news_lg`, qui tourne en local, sans service extérieur, en quelques
millisecondes par document. Il donne directement des positions exactes, là où le LLM cite du texte
qu'il faut retrouver.

Le modèle ne connaît que quatre étiquettes, que le détecteur convertit en types de l'application :

| Étiquette | Types produits | Règle |
| --- | --- | --- |
| `PER` | `PRENOM`, `NOM` | Découpage comme le LLM (« Jean Dupont » donne deux entités) ; nom en capitales et particules reconnus (« DUPONT Jean », « de La Fontaine ») ; civilités, titres et formules de politesse écartés |
| `LOC` | `VILLE`, `ADRESSE_POSTALE` | Adresse pour une voie ou un lieu qui suit un code postal ; numéro, voie, code postal et commune contigus réunis |
| `ORG` | `ENTREPRISE`, `ASSOCIATION` | Association quand le nom ou les mots qui le précèdent le disent (« l'association… », « le club… ») |
| `MISC` | `ASSOCIATION` | Retenu seulement pour le nom d'une association |

Le modèle ne donne pas de probabilité par entité : la confiance est sa précision mesurée sur
l'étiquette, lue dans ses métadonnées (0,91 pour `PER`, 0,84 pour `LOC`, 0,79 pour `ORG`). Les
entités passent ensuite par le même `OutputValidator` que celles du LLM.

`DetectionService` ne s'en sert que si on lui fournit le détecteur, ce que fait
`redaction_controller.py`. La méthode `hybrid` lance alors les trois détecteurs : le NER complète
le LLM et le relaie quand celui-ci est indisponible. La méthode `ner` lance les regex et le NER,
sans appeler le LLM. Sans le modèle, `is_available()` renvoie `False` : en `hybrid`, la détection
continue sans le NER et sans mode dégradé ; en `ner`, elle passe en mode dégradé, avec les regex
seules.

**Installation** : spaCy et le modèle (570 Mo) forment l'extra `ner` du backend, compris dans
`--all-extras`. Le modèle est chargé à la première détection, en trois secondes environ :

```bash
uv sync --project backend --all-extras      # ou --extra dev pour se passer du NER
```

**Tests** : les tests unitaires utilisent un faux pipeline spaCy et ne demandent ni spaCy ni le
modèle. Les scénarios sur le vrai modèle sont désactivés par défaut ; pour les lancer :

```bash
NER_LIVE_TESTS=1 uv run --project backend pytest backend/tests/test_service/tests_ner
```

## Fichiers de configuration

Présents à l'identique dans `backend/` et `frontend/` :

| Fichier | Rôle |
| --- | --- |
| `logging_config.yml` | Configuration de la journalisation |
| `pyproject.toml` | Métadonnées du projet et dépendances |
| `uv.lock` | Verrouillage des versions exactes, pour des environnements reproductibles |
| `__init__.py` | Marque un répertoire comme paquet Python |

## Journalisation

Les journaux sont écrits dans `backend/logs/`, au format défini par `logging_config.yml`.

Un décorateur `@log` est disponible dans `utils/log_utils.py` : posé sur une méthode de service ou de
DAO, il enregistre automatiquement les entrées et les sorties, ce qui facilite beaucoup le suivi du
cheminement des données.

## Tests

Les tests de DAO s'exécutent sur un **schéma dédié** (`project_test_dao`), peuplé depuis
`data/pop_db_test.sql`, afin de ne jamais toucher aux données réelles.

```bash
uv run --project backend pytest -v
uv run --project backend coverage run -m pytest
uv run --project backend coverage report -m
uv run --project backend coverage html          # rapport dans coverage_report/index.html
```

## Qualité du code

Le formatage à l'enregistrement par [Ruff](https://docs.astral.sh/ruff/) est activé par défaut dans
l'espace de travail (voir `.vscode/settings.json`). Manuellement :

```bash
uv run --project backend ruff format backend/
uv run --project backend ruff check --fix backend/
uv run --project backend bandit -r backend/src     # analyse de sécurité
```

Ces trois vérifications sont rejouées par l'intégration continue à chaque *push*.
