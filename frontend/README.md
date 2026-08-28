# Frontend — interface graphique

Interface web construite avec [Streamlit](https://streamlit.io/), qui consomme l'API du backend.

## Lancement

```bash
uv sync --project frontend --all-extras
cd frontend
uv run --project . streamlit run src/app.py
```

## Architecture

| Élément | Rôle |
| --- | --- |
| `src/app.py` | Point d'entrée : initialise la journalisation et les variables d'environnement |
| `src/pages/` | Les écrans. Streamlit les découvre automatiquement |
| `src/utils/api_client.py` | Client centralisé pour dialoguer avec l'API du backend |
| `src/utils/auth_guard.py` | Garde de session : redirige si l'utilisateur n'est pas authentifié |
| `src/utils/log_init.py` | Initialisation des journaux et journal dédié par page |
| `src/utils/env_variables.py` | Chargement des variables d'environnement |

Le frontend ne parle **jamais** directement à la base de données : tout passe par l'API.

## Journalisation

Les journaux sont écrits dans `frontend/logs/`, au format défini par `logging_config.yml`. Ils tracent
les interactions utilisateur et les erreurs de communication avec l'API.

## Qualité du code

Le formatage à l'enregistrement par [Ruff](https://docs.astral.sh/ruff/) est activé par défaut dans
l'espace de travail (voir `.vscode/settings.json`).

```bash
uv run --project frontend ruff check frontend/src
```
