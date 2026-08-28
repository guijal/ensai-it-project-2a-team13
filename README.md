# proj_2A_info

Structure de départ du projet informatique de 2ᵉ année de l'ENSAI.

Ce dépôt contient **l'ossature technique uniquement** : aucune fonctionnalité métier n'est encore
implémentée. Il fournit une API FastAPI, une interface Streamlit, une base PostgreSQL, l'intégration
continue et les gabarits de documentation.

## Structure

| Élément | Rôle |
| --- | --- |
| `backend/` | API, organisée en couches |
| `frontend/` | Interface graphique Streamlit |
| `data/` | Scripts SQL de création et de peuplement de la base |
| `doc/` | Suivi, diagrammes UML, rapport |
| `.github/workflows/` | Intégration continue |

### Découpage en couches du backend

```
backend/src/
  controller/        Exposition HTTP : routes FastAPI, validation, codes de retour
  service/           Logique métier — ne connaît ni HTTP ni SQL
  dao/               Accès aux données : SQL écrit à la main
  business_object/   Objets métier
  schema/            Modèles Pydantic — contrat d'échange avec le frontend
  utils/             Journalisation, variables d'environnement, sécurité
```

Le sens des dépendances est toujours le même : `controller` → `service` → `dao`. Une couche n'appelle
jamais celle qui se trouve au-dessus d'elle.

## Installation

Les dépendances sont gérées avec [uv](https://docs.astral.sh/uv/).

```bash
uv sync --project backend
uv sync --project frontend
```

## Configuration

```bash
cp .env.example .env
```

Puis compléter les valeurs. **`.env` n'est jamais commité.**

## Lancement

Dans deux terminaux :

```bash
uv run --project backend python backend/src/main.py           # http://localhost:5000/docs
cd frontend && uv run --project . streamlit run src/app.py    # http://localhost:8000
```

Au premier lancement, appeler `GET /reset_database` pour initialiser le schéma.

### Avec Docker

```bash
docker compose up --build -d     # backend, frontend et PostgreSQL
docker compose logs -f backend
docker compose down
```

### Sur le SSP Cloud

Lancer un service **VSCode-python** en ouvrant les ports 5000 et 8000, puis cloner ce dépôt et ouvrir
le dossier comme racine de l'explorateur. Le script `onyxia_setup.sh` installe les extensions utiles.

Les services ne sont pas accessibles via *localhost* depuis un navigateur local : utiliser les URL
publiques fournies par Onyxia (**Mes services** → **Ouvrir**).

## Qualité

Les mêmes commandes sont exécutées par l'intégration continue à chaque *push* :

```bash
uv run --project backend coverage run -m pytest
uv run --project backend coverage report
uv run --project backend ruff check backend/src backend/tests
uv run --project backend bandit -r backend/src
uv run --project frontend ruff check frontend/src
```

L'état du pipeline est consultable dans l'onglet **Actions** du dépôt.
