# Anonymia — Projet Informatique 2A ENSAI

**Anonymia** est une plateforme souveraine d'automatisation de la detection et du caviardage de donnees a caractere personnel (PII) contenues dans des documents textuels administratifs. Elle garantit la confidentialite des traitements grace a une approche hybride (Regex + LLM souverain) et une protection anti-injection de prompt en 3 couches.

---

## Structure du projet

| Element | Role |
| --- | --- |
| `backend/` | API REST asynchrone FastAPI, organisee en couches decouplees |
| `frontend/` | Interface graphique Streamlit multi-pages avec controle d'acces (RBAC) |
| `data/` | Scripts SQL de creation et de peuplement de la base PostgreSQL |
| `doc/` | Suivi de projet, diagrammes UML (cas d'utilisation, classes, sequence) et rapports |
| `.github/workflows/` | Pipeline d'integration continue (linting, tests et securite) |

### Architecture du Frontend (Streamlit)

L'interface utilisateur (`frontend/src/`) est structuree selon les ecrans fonctionnels specifies dans le rapport d'analyse :
- **Accueil (`app.py`) :** Tableau de bord de synthese, statut de connectivite et navigation rapide.
- **Authentification (`pages/1_Authentification.py`) :** Connexion, inscription et profils demo pour tester les habilitations.
- **Caviardage (`pages/2_Caviardage.py`) :** Saisie directe ou fichier `.txt`, choix de detection (Regex / Hybride LLM), strategie (Balises / Pseudonymes), alertes de securite en cas d'injection, mode degrade, comparaison avant/apres et telechargement.
- **Historique & Audit (`pages/3_Historique_Audit.py`) :** Registre de tracabilite sans texte brut ni PII (reserve aux superviseurs et administrateurs).
- **Administration (`pages/4_Administration.py`) :** Gestion des comptes (desactivation logique `actif = false`), roles et sessions actives.
- **Configuration LLM (`pages/5_Configuration.py`) :** Selection de l'infrastructure d'inference souveraine (Ollama local ou API SSPCloud) et reglage des delais d'expiration.

### Decoupage en couches du backend

```text
backend/src/
  controller/        Exposition HTTP : routes FastAPI, validation, codes de retour
  service/           Logique metier — ne connait ni HTTP ni SQL
  dao/               Acces aux donnees : SQL ecrit a la main avec psycopg (sans ORM)
  business_object/   Objets metier
  schema/            Modeles Pydantic — contrat d'echange avec le frontend
  utils/             Journalisation, variables d'environnement, securite
```

Le sens des dependances est strict : `controller` → `service` → `dao`.

---

## Installation

Les dependances sont gerees avec [uv](https://docs.astral.sh/uv/) :

```bash
uv sync --project backend
uv sync --project frontend --all-extras
```

## Configuration

```bash
cp .env.example .env
```

Puis completer les valeurs. **`.env` n'est jamais commite.**

## Lancement

Dans deux terminaux distincts :

```bash
# Terminal 1 : API Backend (FastAPI)
uv run --project backend python backend/src/main.py           # http://localhost:5000/docs

# Terminal 2 : Interface Frontend (Streamlit)
cd frontend && uv run --project . streamlit run src/app.py    # http://localhost:8000
```

Au premier lancement, appeler `GET http://localhost:5000/reset_database` pour initialiser le schema.

### Avec Docker

```bash
docker compose up --build -d     # backend, frontend et PostgreSQL
docker compose logs -f backend
docker compose down
```

### Sur le SSP Cloud

Lancer un service **VSCode-python** en ouvrant les ports 5000 et 8000, puis cloner ce depot et ouvrir le dossier comme racine de l'explorateur. Le script `onyxia_setup.sh` installe les extensions utiles.

Les services ne sont pas accessibles via *localhost* depuis un navigateur local : utiliser les URL publiques fournies par Onyxia (**Mes services** → **Ouvrir**).

---

## Qualite et Integration Continue

Les commandes suivantes sont executees par l'integration continue a chaque *push* :

```bash
# Backend : tests, couverture et linting
uv run --project backend coverage run -m pytest
uv run --project backend coverage report
uv run --project backend ruff check backend/src backend/tests
uv run --project backend bandit -r backend/src

# Frontend : linting et tests unitaires
uv run --project frontend ruff check frontend/src frontend/tests
uv run --project frontend pytest -c frontend/pyproject.toml frontend/tests
```

L'etat du pipeline est consultable dans l'onglet **Actions** du depot GitHub.
