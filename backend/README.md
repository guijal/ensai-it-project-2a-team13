# Backend — API

API REST en couches, construite avec [FastAPI](https://fastapi.tiangolo.com/).

## Lancement

Commandes à exécuter depuis la racine du dépôt :

```bash
uv sync --project backend --all-extras          # --all-extras inclut les dépendances de développement
uv run --project backend python backend/src/main.py
```

La documentation interactive est ensuite disponible sur `/docs` et `/redoc`.

Au premier lancement, appeler `GET /reset_database` pour initialiser le schéma.

## Architecture

Architecture **en couches**, pour séparer les responsabilités :

| Couche | Répertoire | Rôle |
| --- | --- | --- |
| Contrôleur | `controller/` | Reçoit les requêtes HTTP, valide, renvoie les codes de retour |
| Service | `service/` | Logique métier — ne connaît ni HTTP ni SQL |
| DAO | `dao/` | Accès aux données, SQL écrit à la main |
| Objet métier | `business_object/` | Entités du domaine, sans dépendance technique |
| Schéma | `schema/` | Contrat d'échange [Pydantic](https://pydantic.dev/) avec le frontend |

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
